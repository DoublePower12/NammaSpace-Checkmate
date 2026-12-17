# Gaussian splat training with gsplat on a COLMAP model (images/ + sparse/0). Writes a standard 3DGS .ply.
import os, time, math, json, glob
import numpy as np, torch, torch.nn.functional as F, cv2
from gsplat import rasterization
try:
    from gsplat import rasterization_2dgs
except ImportError:
    rasterization_2dgs = None
from gsplat.strategy import MCMCStrategy

RASTER = rasterization      # swapped for the pure-PyTorch reference in the CPU self-test
RASTER2D = rasterization_2dgs


# ---- COLMAP model reader in plain Python (no pycolmap here: pycolmap's CUDA 12 libraries loaded next to a CUDA 13
#      PyTorch + gsplat crash the GPU code, so training runs in its own process that never imports pycolmap)
_CAM_NP = {0: 3, 1: 4, 2: 4, 3: 5, 4: 8, 5: 8, 6: 12, 7: 5, 8: 4, 9: 5, 10: 12}
_CAM_NAME = {0: 'SIMPLE_PINHOLE', 1: 'PINHOLE', 2: 'SIMPLE_RADIAL', 3: 'RADIAL', 4: 'OPENCV', 5: 'OPENCV_FISHEYE', 6: 'FULL_OPENCV',
             7: 'FOV', 8: 'SIMPLE_RADIAL_FISHEYE', 9: 'RADIAL_FISHEYE', 10: 'THIN_PRISM_FISHEYE'}
def _qrot(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
class _Cam:
    def __init__(self, mid, w, h, p): self.model_name, self.width, self.height, self.params = _CAM_NAME[mid], w, h, np.array(p)
    def K(self):
        p = self.params
        if self.model_name in ('PINHOLE', 'OPENCV', 'OPENCV_FISHEYE', 'FULL_OPENCV', 'THIN_PRISM_FISHEYE'): fx, fy, cx, cy = p[:4]
        else: fx = fy = p[0]; cx, cy = p[1], p[2]
        return np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
def read_model(sp):
    """cameras {id: _Cam}, images [dict(name, R, t, cam, obs)], points xyz (m,3), rgb (m,3) 0..255"""
    import struct
    cams = {}
    with open(f'{sp}/cameras.bin', 'rb') as f:
        for _ in range(struct.unpack('<Q', f.read(8))[0]):
            cid, mid, w, h = struct.unpack('<iiQQ', f.read(24)); n = _CAM_NP[mid]
            cams[cid] = _Cam(mid, w, h, struct.unpack(f'<{n}d', f.read(8 * n)))
    ims = []
    with open(f'{sp}/images.bin', 'rb') as f:
        for _ in range(struct.unpack('<Q', f.read(8))[0]):
            iid, = struct.unpack('<i', f.read(4)); q = struct.unpack('<4d', f.read(32)); t = struct.unpack('<3d', f.read(24)); cid, = struct.unpack('<i', f.read(4))
            nm = b''
            while (ch := f.read(1)) != b'\x00': nm += ch
            n2, = struct.unpack('<Q', f.read(8))
            p2 = np.frombuffer(f.read(24 * n2), dtype=[('x', '<f8'), ('y', '<f8'), ('id', '<i8')])
            ims.append(dict(name=nm.decode(), R=_qrot(q), t=np.array(t), cam=cid, obs=int((p2['id'] != -1).sum())))
    xyz, rgb = [], []
    with open(f'{sp}/points3D.bin', 'rb') as f:
        for _ in range(struct.unpack('<Q', f.read(8))[0]):
            f.read(8); xyz.append(struct.unpack('<3d', f.read(24))); rgb.append(struct.unpack('<3B', f.read(3))); f.read(8)
            tl, = struct.unpack('<Q', f.read(8)); f.read(8 * tl)
    return cams, ims, np.array(xyz), np.array(rgb, np.float64)


def load_colmap(work, max_side=1600, min_obs=80, with_names=False):
    cams_m, ims_m, xyz_m, rgb_m = read_model(f'{work}/sparse/0')
    cams, imgs, Ks, vms, names = {}, [], [], [], []
    # keep only frames COLMAP placed with confidence: enough matched 3D points, and not "placed" far outside the room
    # (two such frames 2,000x away made the scene look 100x bigger, so every splat moved 100x too fast)
    ids = sorted(range(len(ims_m)), key=lambda i: ims_m[i]['name'])
    obs = np.array([ims_m[i]['obs'] for i in ids])
    Cs = np.array([-ims_m[i]['R'].T @ ims_m[i]['t'] for i in ids]); dc = np.linalg.norm(Cs - np.median(Cs, 0), axis=1)
    good = (obs >= min_obs) & (dc <= max(4 * np.percentile(dc, 90), 1e-6))
    print(f'frames used: {good.sum()} of {len(ids)} (dropped {(obs < min_obs).sum()} with under {min_obs} matched points, '
          f'{(dc > max(4 * np.percentile(dc, 90), 1e-6)).sum()} placed far outside the room)')
    for iid in [i for i, g in zip(ids, good) if g]:
        im = ims_m[iid]
        cam = cams_m[im['cam']]
        if im['cam'] not in cams:                         # undistort once per camera
            K = cam.K(); p = np.array(cam.params)
            D = np.zeros(5)
            if cam.model_name == 'OPENCV': D[:4] = p[4:8]
            elif cam.model_name in ('SIMPLE_RADIAL', 'RADIAL'): D[0] = p[3]; D[1] = p[4] if len(p) > 4 else 0
            W, H = cam.width, cam.height
            K2, roi = cv2.getOptimalNewCameraMatrix(K, D, (W, H), 0)
            m1, m2 = cv2.initUndistortRectifyMap(K, D, None, K2, (W, H), cv2.CV_32FC1)
            x, y, w, h = roi
            K2 = K2.copy(); K2[0, 2] -= x; K2[1, 2] -= y
            s = min(1.0, max_side / max(w, h)); K2[:2] *= s
            cams[im['cam']] = (m1, m2, (x, y, w, h), s, K2)
        m1, m2, (x, y, w, h), s, K2 = cams[im['cam']]
        a = cv2.imread(f'{work}/images/{im["name"]}')[:, :, ::-1]
        a = cv2.remap(a, m1, m2, cv2.INTER_LINEAR)[y:y + h, x:x + w]
        if s < 1: a = cv2.resize(a, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA)
        imgs.append(torch.from_numpy(np.ascontiguousarray(a)))          # uint8 on the CPU: 16 GB of GPU stays for splats
        M = np.eye(4); M[:3, :3] = im['R']; M[:3, 3] = im['t']; vms.append(M); Ks.append(K2); names.append(im['name'])
    pts = xyz_m; col = rgb_m / 255.0
    if with_names: return imgs, np.array(Ks, np.float32), np.array(vms, np.float32), pts, col, names
    return imgs, np.array(Ks, np.float32), np.array(vms, np.float32), pts, col


def ssim(a, b):
    """a, b: [1,3,H,W] in 0..1. 11x11 gaussian SSIM."""
    g = torch.exp(-((torch.arange(11, device=a.device) - 5) ** 2) / (2 * 1.5 ** 2)); g = (g / g.sum())
    w = (g[:, None] * g[None, :]).expand(3, 1, 11, 11)
    f = lambda x: F.conv2d(x, w, padding=5, groups=3)
    mu1, mu2 = f(a), f(b); s1 = f(a * a) - mu1 ** 2; s2 = f(b * b) - mu2 ** 2; s12 = f(a * b) - mu1 * mu2
    C1, C2 = 0.01 ** 2, 0.03 ** 2
    return (((2 * mu1 * mu2 + C1) * (2 * s12 + C2)) / ((mu1 ** 2 + mu2 ** 2 + C1) * (s1 + s2 + C2))).mean()


def save_ply(path, p, flat=False):
    means = p['means'].detach().cpu().numpy(); n = len(means)
    sh0 = p['sh0'].detach().cpu().numpy().reshape(n, 3)
    shN = p['shN'].detach().cpu().numpy().transpose(0, 2, 1).reshape(n, -1)       # 3DGS order: channel-major
    cols = [('x', means[:, 0]), ('y', means[:, 1]), ('z', means[:, 2]), ('nx', 0 * means[:, 0]), ('ny', 0 * means[:, 0]), ('nz', 0 * means[:, 0])]
    cols += [(f'f_dc_{i}', sh0[:, i]) for i in range(3)] + [(f'f_rest_{i}', shN[:, i]) for i in range(shN.shape[1])]
    cols += [('opacity', p['opacities'].detach().cpu().numpy())]
    sc = p['scales'].detach().cpu().numpy().copy()
    if flat: sc[:, 2] = np.minimum(sc[:, 0], sc[:, 1]) + math.log(0.02)     # 2DGS: a disc, 2% as thick as it is wide
    q = F.normalize(p['quats'].detach(), dim=-1).cpu().numpy()
    cols += [(f'scale_{i}', sc[:, i]) for i in range(3)] + [(f'rot_{i}', q[:, i]) for i in range(4)]
    arr = np.zeros(n, dtype=[(c, '<f4') for c, _ in cols])
    for c, v in cols: arr[c] = v
    with open(path, 'wb') as f:
        f.write(('ply\nformat binary_little_endian 1.0\nelement vertex %d\n' % n + ''.join(f'property float {c}\n' for c, _ in cols) + 'end_header\n').encode())
        f.write(arr.tobytes())


def pose_delta(v):
    """6 numbers (axis-angle rotation, shift) -> a 4x4 correction applied in front of a camera's view matrix"""
    w, t = v[:3], v[3:]; th = torch.sqrt((w * w).sum() + 1e-12); k = w / th          # (safe gradient at zero rotation)
    Kx = torch.zeros(3, 3, device=v.device, dtype=v.dtype)
    Kx[0, 1], Kx[0, 2], Kx[1, 0], Kx[1, 2], Kx[2, 0], Kx[2, 1] = -k[2], k[1], k[2], -k[0], -k[1], k[0]
    R = torch.eye(3, device=v.device, dtype=v.dtype) + torch.sin(th) * Kx + (1 - torch.cos(th)) * Kx @ Kx
    M = torch.eye(4, device=v.device, dtype=v.dtype).clone(); M[:3, :3] = R; M[:3, 3] = t
    return M[None]


def needle_loss(scales_log, mode='3dgs', max_ratio=10.0):
    """anti-needle: splats may be at most max_ratio times longer than they are wide (no penalty below that).
    Long thin splats are what you see as 'needles' or streaks when you look from a new angle.
    3DGS: longest vs middle axis (flat pancakes are fine, sticks are not). 2DGS: the disc's two axes."""
    if mode == '2dgs':
        return torch.relu((scales_log[:, 0] - scales_log[:, 1]).abs() - math.log(max_ratio)).mean()
    s = scales_log.sort(dim=-1).values
    return torch.relu(s[:, 2] - s[:, 1] - math.log(max_ratio)).mean()


def render(mode, params, colors, vm, K, W, H, sh, depth=False):
    """one picture. 3dgs -> (rgb, alpha, info, extra None); 2dgs -> extra = normals, normals from depth, distortion, median depth"""
    q = params['quats']; sc = torch.exp(params['scales']); op = torch.sigmoid(params['opacities'])
    if mode == '2dgs':
        rc, ra, rn, rnd, rdist, rmed, info = RASTER2D(params['means'], q, sc, op, colors, vm, K, W, H, sh_degree=sh,
                                                     render_mode='RGB+ED', distloss=True, packed=False)
        return rc[0, ..., :3], ra[0], info, dict(normals=rn[0], normals_d=rnd.reshape(H, W, 3), distort=rdist[0], median=rmed[0], depth=rc[0, ..., 3:])
    out, alpha, info = RASTER(params['means'], q, sc, op, colors, vm, K, W, H, sh_degree=sh, packed=False, **({'render_mode': 'RGB+ED'} if depth else {}))
    return out[0, ..., :3], alpha[0], info, (dict(depth=out[0, ..., 3:]) if depth else None)


def train(work, out_ply, steps=15000, max_side=1600, sh_max=3, log=print, test_every=8, max_splats=1_500_000, device='cuda', ckpt=None, ckpt_every=2500,
          mode='3dgs', needle_w=0.1, normal_w=0.05, dist_w=0.01,
          c2f=False, init_pts=None, init_col=None, appearance=False, pose_opt=False, frame_w=None, eval_names=None):
    """mode '3dgs': normal splats (what the website shows). '2dgs': flat discs that lie on surfaces -> much better depth, for meshes.
    needle_w: strength of the anti-needle rule (0 = off).
    Research options (all off = the tested default):
      c2f         coarse-to-fine: train on 1/4-size images first, then 1/2, then full size (structure first, detail later)
      init_pts    geometry first: extra starting splats (N x 3, same coordinates as COLMAP), e.g. points on a mesh
      appearance  per-photo brightness/colour correction (exposure changes while filming stop showing up as blotches)
      pose_opt    lets training nudge each camera's position/rotation a little (sharper edges when COLMAP is slightly off)
      frame_w     {photo name: weight} for TRAINING photos: 0 = leave out, 0.3 = counts 30% (blurry), 1 = normal.
                  The held-out photos never change, so runs stay comparable.
      eval_names  extra quality score on just these held-out photos (e.g. only the sharp ones)"""
    assert mode in ('3dgs', '2dgs'); assert mode == '3dgs' or RASTER2D is not None, 'this gsplat has no 2DGS'
    t0 = time.time()
    imgs, Ks, vms, pts, col, names = load_colmap(work, max_side, with_names=True)
    if eval_names is not None: eval_names = set(eval_names)
    n = len(imgs); test = set(range(0, n, test_every)); train_ids = [i for i in range(n) if i not in test]
    fw = np.ones(n)
    if frame_w:
        fw = np.array([float(frame_w.get(nm, 1.0)) for nm in names])
        dropped = [i for i in train_ids if fw[i] <= 0]; train_ids = [i for i in train_ids if fw[i] > 0]
        log(f'frame weights: {len(dropped)} training photos left out, {sum(1 for i in train_ids if fw[i] < 1)} down-weighted, {len(train_ids)} used')
    log(f'{n} images loaded ({len(train_ids)} train, {len(test)} held out for the quality check) in {time.time()-t0:.0f} s')
    C = np.linalg.inv(vms)[:, :3, 3]; scene_scale = float(np.percentile(np.linalg.norm(C - np.median(C, 0), axis=1), 98) * 1.1)
    log(f'scene size {scene_scale:.2f} (camera spread)')
    # start from COLMAP's sparse points, PLUS random points filling the room's box: plain walls and ceilings have no
    # features, so COLMAP puts no points there, and the trainer can never grow splats into those empty areas
    lo, hi = np.percentile(pts, 2, 0), np.percentile(pts, 98, 0); pad = (hi - lo) * 0.05; lo, hi = lo - pad, hi + pad
    n_rand = int(min(100_000, max(40_000, len(pts) // 2)))
    if init_pts is not None:                              # geometry first: splats start ON the surfaces, few random ones needed
        ip = np.asarray(init_pts, np.float64); ic = np.asarray(init_col, np.float64) if init_col is not None else np.full((len(ip), 3), np.median(col, 0))
        pts = np.concatenate([pts, ip]); col = np.concatenate([col, ic]); n_rand = 10_000
        log(f'geometry first: {len(ip):,} starting splats placed on the given surface')
    C0 = np.linalg.inv(vms)[:, :3, 3]
    rnd = np.random.default_rng(1).uniform(lo, hi, size=(n_rand * 2, 3))
    near = np.zeros(len(rnd), bool)
    for i in range(0, len(rnd), 20000):                   # drop random points within 0.5 m of any camera
        d = np.linalg.norm(rnd[i:i + 20000, None, :] - C0[None, ::4, :], axis=-1).min(1); near[i:i + 20000] = d < 0.5
    rnd = rnd[~near][:n_rand]; n_rand = len(rnd)
    pts = np.concatenate([pts, rnd]); col = np.concatenate([col, np.full((n_rand, 3), np.median(col, 0))])
    log(f'{len(pts) - n_rand:,} COLMAP points + {n_rand:,} random points filling the room box')
    P = torch.tensor(pts, dtype=torch.float32, device=device)
    d2 = torch.cdist(P, P) if len(P) < 20000 else None
    if d2 is None:   # chunked 3-NN distance
        dd = []
        for i in range(0, len(P), 4096):
            dd.append(torch.cdist(P[i:i + 4096], P).topk(4, largest=False).values[:, 1:])
        knn = torch.cat(dd)
    else:
        knn = d2.topk(4, largest=False).values[:, 1:]
    dist = knn.pow(2).mean(-1).sqrt().clamp_min(1e-6)
    N = len(P); K = (sh_max + 1) ** 2
    rgb = torch.tensor(col, dtype=torch.float32, device=device)
    params = torch.nn.ParameterDict({
        'means': torch.nn.Parameter(P), 'scales': torch.nn.Parameter(torch.log(dist * 0.1)[:, None].repeat(1, 3)),
        'quats': torch.nn.Parameter(torch.rand(N, 4, device=device)), 'opacities': torch.nn.Parameter(torch.logit(torch.full((N,), 0.5, device=device))),
        'sh0': torch.nn.Parameter(((rgb - 0.5) / 0.28209479177387814)[:, None, :]), 'shN': torch.nn.Parameter(torch.zeros(N, K - 1, 3, device=device))})
    lrs = dict(means=1.6e-4 * scene_scale, scales=5e-3, quats=1e-3, opacities=5e-2, sh0=2.5e-3, shN=2.5e-3 / 20)
    opts = {k: torch.optim.Adam([{'params': params[k], 'lr': lrs[k], 'name': k}], eps=1e-15) for k in params}
    sched = torch.optim.lr_scheduler.ExponentialLR(opts['means'], gamma=0.01 ** (1.0 / steps))
    # MCMC densification: grows steadily to max_splats by moving dead splats to where detail is missing
    # (no gradient thresholds to tune, no opacity resets)
    strat = MCMCStrategy(cap_max=max_splats, refine_start_iter=500, refine_stop_iter=int(steps * 0.8), refine_every=100)
    strat.check_sanity(params, opts); state = strat.initialize_state()
    Kt = torch.tensor(Ks, device=device); Vt = torch.tensor(vms, device=device)
    extra = {}
    if appearance:                                        # per photo: colour gain (3) + offset (3), start at 'no change'
        extra['app'] = torch.nn.Parameter(torch.zeros(n, 6, device=device))
    if pose_opt:                                          # per photo: small rotation (3, axis-angle) + shift (3)
        extra['pose'] = torch.nn.Parameter(torch.zeros(n, 6, device=device))
    xopt = {k: torch.optim.Adam([v], lr=(1e-3 if k == 'app' else 1e-4)) for k, v in extra.items()}
    rng = np.random.default_rng(0); t1 = time.time(); peak = 0; start = 0; recent = []
    # resume after a Colab disconnect: the splats are saved to Drive every few thousand steps
    if ckpt and os.path.exists(ckpt):
        ck = torch.load(ckpt, map_location=device)
        for k in params: params[k] = torch.nn.Parameter(ck['params'][k].to(device))
        for k in extra:
            if k in ck.get('extra', {}): extra[k].data.copy_(ck['extra'][k].to(device))
        opts = {k: torch.optim.Adam([{'params': params[k], 'lr': lrs[k], 'name': k}], eps=1e-15) for k in params}
        start = ck['step'] + 1
        sched = torch.optim.lr_scheduler.ExponentialLR(opts['means'], gamma=0.01 ** (1.0 / steps))
        for _ in range(start): sched.step()
        state = strat.initialize_state(); rng = np.random.default_rng(start)
        log(f'   resumed from the step-{ck["step"]} save on Drive ({len(params["means"]):,} splats)')
    for step in range(start, steps):
        i = int(rng.choice(train_ids)); gt = imgs[i].to(device, non_blocking=True).float() / 255.0; H, W = gt.shape[:2]
        Ki = Kt[i:i + 1]; Vi = Vt[i:i + 1]
        if c2f:                                           # coarse-to-fine: 1/4 size for the first quarter, 1/2 for the second
            f = 4 if step < steps * 0.25 else 2 if step < steps * 0.5 else 1
            if f > 1:
                H, W = H // f, W // f
                gt = F.interpolate(gt.permute(2, 0, 1)[None], size=(H, W), mode='area')[0].permute(1, 2, 0)
                Ki = Ki.clone(); Ki[:, :2] = Ki[:, :2] / f
        if pose_opt and step > 500:                       # nudge this photo's camera (learned)
            Vi = pose_delta(extra['pose'][i]) @ Vi
        sh = min(sh_max, step // 1000)
        colors = torch.cat([params['sh0'], params['shN']], 1)
        img, alpha, info, ex = render(mode, params, colors, Vi, Ki, W, H, sh)   # no clamp: clamped pixels get no gradient
        if appearance:
            img = img * (1 + extra['app'][i, :3]) + extra['app'][i, 3:]
        a = img.permute(2, 0, 1)[None]; b = gt.permute(2, 0, 1)[None]
        loss = (0.8 * (img - gt).abs().mean() + 0.2 * (1 - ssim(a, b))) * float(fw[i])
        loss = loss + 0.01 * torch.sigmoid(params['opacities']).mean() + 0.01 * torch.exp(params['scales'][:, :2 if mode == '2dgs' else 3]).mean()   # MCMC regularisers
        if needle_w: loss = loss + needle_w * needle_loss(params['scales'], mode)
        if appearance: loss = loss + 1e-3 * extra['app'].pow(2).mean()
        if pose_opt: loss = loss + 1e-4 * extra['pose'].pow(2).mean()
        if mode == '2dgs':                                # surfaces: disc normals must agree with the depth's slope; one surface per ray
            if step > steps * 0.45:
                nd = ex['normals_d'] * alpha.detach()
                loss = loss + normal_w * (1 - (ex['normals'] * nd).sum(-1)).mean()
            if step > steps * 0.2:
                loss = loss + dist_w * ex['distort'].mean()
        loss.backward()
        for o in list(opts.values()) + list(xopt.values()): o.step(); o.zero_grad(set_to_none=True)
        sched.step()
        strat.step_post_backward(params, opts, state, step, info, lr=sched.get_last_lr()[0])
        if step % 20 == 0:
            with torch.no_grad(): recent = (recent + [10 * math.log10(1 / max(((img.clamp(0, 1) - gt) ** 2).mean().item(), 1e-10))])[-50:]
        psnr_tr = float(np.mean(recent)) if recent else 0
        if ckpt and step > 0 and (step % ckpt_every == 0):
            torch.save({'step': step, 'params': {k: v.detach().cpu() for k, v in params.items()}, 'extra': {k: v.detach().cpu() for k, v in extra.items()}}, ckpt + '.tmp'); os.replace(ckpt + '.tmp', ckpt)
        if device == 'cuda': peak = max(peak, torch.cuda.max_memory_allocated() / 1e9)
        if step % 1000 == 0 or step == steps - 1:
            el = time.time() - t1
            log(f'   step {step:>6}/{steps}  splats {len(params["means"]):>9,}  loss {loss.item():.4f}  '
                f'train PSNR {psnr_tr:.1f} dB (avg of last 50 checks)  {el/60:.1f} min  (~{el/(step-start+1)*(steps-step-1)/60:.0f} min left)  GPU {peak:.1f} GB')
    train_s = time.time() - t1
    # quality check on the held-out frames (never trained on)
    ps = []
    with torch.no_grad():
        colors = torch.cat([params['sh0'], params['shN']], 1)
        ps_e = []
        for i in sorted(test):
            gt = imgs[i].to(device).float() / 255.0; H, W = gt.shape[:2]
            o_, _, _, _ = render(mode, params, colors, Vt[i:i + 1], Kt[i:i + 1], W, H, sh_max)
            mse = ((o_.clamp(0, 1) - gt) ** 2).mean().item(); ps.append(10 * math.log10(1 / max(mse, 1e-10)))
            if eval_names is not None and names[i] in eval_names: ps_e.append(ps[-1])
            if len(ps) == max(1, len(test) // 2):      # one held-out frame, render beside the real photo, to eyeball quality
                pair = torch.cat([o_.clamp(0, 1), gt], 1).cpu().numpy()
                cv2.imwrite(out_ply.replace('.ply', '_check.jpg'), (pair[:, :, ::-1] * 255).astype(np.uint8))
    save_ply(out_ply, params, flat=(mode == '2dgs'))
    torch.save({k: v.detach().cpu() for k, v in params.items()}, out_ply.replace('.ply', '_params.pt'))   # for meshing
    s_ = params['scales'].detach().sort(-1).values; ratio = (s_[:, 2] - s_[:, 1]).exp() if mode == '3dgs' else (params['scales'][:, 0] - params['scales'][:, 1]).detach().abs().exp()
    return dict(images=n, steps=steps, splats=len(params['means']), train_s=round(train_s), total_s=round(time.time() - t0),
                needles_pct=round(float((ratio > 10).float().mean()) * 100, 2), mode=mode,
                pose_shift=round(float(extra['pose'].detach()[:, 3:].norm(dim=1).mean()), 5) if 'pose' in extra else None,
                psnr_heldout=round(float(np.mean(ps)), 2), psnr_eval=round(float(np.mean(ps_e)), 2) if eval_names is not None and ps_e else None,
                n_eval=len(ps_e) if eval_names is not None else None, peak_gpu_gb=round(peak, 1), ply_mb=round(os.path.getsize(out_ply) / 1e6))


# ---- training in its own process ------------------------------------------------------------------------------------
# The notebook's own process has pycolmap (CUDA 12) loaded for camera poses; gsplat built for this Colab's CUDA 13
# PyTorch crashes the whole runtime when both live in one process. A separate process that never imports pycolmap
# trains fine. Output streams into the notebook as usual; if the process dies anyway, it resumes from the last save.
def _use_mocks():
    global RASTER, MCMCStrategy
    class _M:
        def __init__(self, **k): pass
        def check_sanity(self, *a): pass
        def initialize_state(self): return {}
        def step_post_backward(self, *a, **k): pass
    def _r(means, quats, scales, opac, colors, vm, K, W, H, sh_degree=0, packed=False, render_mode='RGB', **k):
        pc = means @ vm[0, :3, :3].T + vm[0, :3, 3]; col = colors[:, 0, :] * 0.282 + 0.5
        w = (opac * scales.mean(1))[:, None]; c = (col * w).sum(0) / w.sum(); return torch.ones(1, H, W, 3) * c, torch.ones(1, H, W, 1), dict(means2d=pc[None, :, :2])
    RASTER, MCMCStrategy = _r, _M


def _train_worker(job):
    J = json.load(open(job)); kw = J['kw']
    if os.environ.get('TG_MOCK'): _use_mocks()                 # self-test on a machine without a GPU
    for k in ('init_pts', 'init_col'):
        if J.get(k): kw[k] = np.load(J[k])
    r = train(J['work'], J['out_ply'], log=lambda s: print(s, flush=True), **kw)
    json.dump({k: (v.item() if hasattr(v, 'item') else v) for k, v in r.items()}, open(J['result'], 'w'))


def train_sub(work, out_ply, log=print, retries=2, **kw):
    import subprocess, sys
    jd = out_ply + '_job'; os.makedirs(jd, exist_ok=True)
    J = dict(work=work, out_ply=out_ply, result=f'{jd}/result.json', kw={})
    for k, v in kw.items():
        if k in ('init_pts', 'init_col'):
            if v is not None: np.save(f'{jd}/{k}.npy', np.asarray(v)); J[k] = f'{jd}/{k}.npy'
        else: J['kw'][k] = v
    json.dump(J, open(f'{jd}/job.json', 'w'))
    if os.path.exists(J['result']): os.remove(J['result'])
    here = os.path.dirname(os.path.abspath(__file__)); tail = []
    for attempt in range(retries + 1):
        p = subprocess.Popen([sys.executable, '-u', '-c', f"import sys; sys.path.insert(0, {here!r}); import train_gs; train_gs._train_worker({jd + '/job.json'!r})"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        for line in p.stdout:
            line = line.rstrip(); tail = (tail + [line])[-12:]
            if line and not line.startswith(('Warning', '  warn')): log(line)
        p.wait()
        if p.returncode == 0 and os.path.exists(J['result']): return json.load(open(J['result']))
        can = kw.get('ckpt') and attempt < retries
        log(f'   (the training process stopped, exit code {p.returncode}' + ('; starting it again from the last save on Drive)' if can else ')'))
        if not can: break
    raise RuntimeError('training failed: ' + ' / '.join(tail[-4:]))
