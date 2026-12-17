"""Meshes from a trained scan, by depth fusion (TSDF) + marching cubes.

Two sources, same fusion:
  * "3dgs":  the cleaned room.splat the site already shows (floaters removed, metres, room coordinates)
  * "2dgs":  a 2D Gaussian splatting model (flat discs that lie on surfaces), trained by train_gs.train(mode="2dgs")

For every filming position we render a depth picture from the splats, then fuse all depth pictures into a
3 cm voxel grid of signed distances to the nearest surface (TSDF), and pull the surface out with marching cubes.
Output: room_mesh_<kind>.ply (binary, vertex colours), in the same room coordinates as the site's splat.

Quality numbers written to room_mesh_<kind>.json:
  acc_cm    median distance from COLMAP's measured 3D points to the mesh (lower = more accurate)
  within5   share of those points within 5 cm of the mesh (higher = more complete)
"""
import os, json, math, time
import numpy as np, torch

# ------------------------------------------------------------------ cameras in room coordinates
def umeyama(src, dst):
    """similarity dst ~ s * Q @ src + b  (least squares)"""
    ms, md = src.mean(0), dst.mean(0); a, b = src - ms, dst - md
    U, S, Vt = np.linalg.svd(b.T @ a / len(src)); D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    Q = U @ D @ Vt; s = float((S * np.diag(D)).sum() / (a ** 2).sum(1).mean())
    return s, Q, md - s * Q @ ms


def room_transform(names, vms, views_json):
    """raw COLMAP world -> room metres, from the camera centres both sides know (views.json has every frame's
    centre in room coordinates). Returns s, Q, b and the fit error in cm."""
    vw = {v["name"]: v["p"] for v in json.load(open(views_json))}
    C = np.linalg.inv(vms)[:, :3, 3]
    idx = [i for i, n in enumerate(names) if n in vw]
    assert len(idx) >= 4, "too few frames in common with the room's views.json"
    src = C[idx]; dst = np.array([vw[names[i]] for i in idx])
    s, Q, b = umeyama(src, dst)
    err = np.linalg.norm((s * src @ Q.T + b) - dst, axis=1)
    return s, Q, b, float(np.median(err) * 100)


def room_viewmats(vms, s, Q, b):
    """world->camera matrices for room coordinates, in metres: x_cam = R Q^T (x_room - b) + s t"""
    out = vms.copy()
    R, t = vms[:, :3, :3], vms[:, :3, 3]
    RQ = R @ Q.T[None]
    out[:, :3, :3] = RQ; out[:, :3, 3] = s * t - (RQ @ b[None, :, None])[..., 0]
    return out


# ------------------------------------------------------------------ TSDF fusion
def pixel_confidence(depth, alpha, K):
    """0..1 per pixel: alpha x cos(angle between the view ray and the surface) x closeness.
    Glancing views of a wall and far-away pixels are the noisiest depth, so they count for less."""
    H, W = depth.shape; dev = depth.device
    v, u = torch.meshgrid(torch.arange(H, device=dev, dtype=torch.float32), torch.arange(W, device=dev, dtype=torch.float32), indexing="ij")
    X = torch.stack([(u - K[0, 2]) / K[0, 0] * depth, (v - K[1, 2]) / K[1, 1] * depth, depth], -1)
    dx = torch.zeros_like(X); dy = torch.zeros_like(X)
    dx[:, 1:-1] = X[:, 2:] - X[:, :-2]; dy[1:-1] = X[2:] - X[:-2]
    n = torch.nn.functional.normalize(torch.cross(dx, dy, dim=-1), dim=-1)
    ray = torch.nn.functional.normalize(X, dim=-1)
    cos = (n * ray).sum(-1).abs()
    val = depth > 0; nb = torch.zeros_like(val)                       # all 4 neighbours have depth?
    nb[1:-1, 1:-1] = val[1:-1, 2:] & val[1:-1, :-2] & val[2:, 1:-1] & val[:-2, 1:-1]
    jump = nb & ((dx[..., 2].abs() + dy[..., 2].abs()) > 0.15 * depth.clamp_min(0.1))     # depth edges: unreliable
    cos = torch.where(nb, cos, torch.full_like(cos, 0.5))               # next to a hole: no slope known, neutral trust
    cos = torch.where(jump, torch.zeros_like(cos), cos)
    close = 1.0 / (1.0 + (depth / 3.0) ** 2)
    return alpha.clamp(0, 1) * cos.clamp(0.05, 1) * close


def snap_planes(verts, faces, tol=0.025, min_frac=0.01, min_n=150):
    """Indoor rooms are mostly flat: floor, walls, ceiling, stair treads. autoroom already lines the room up with
    the axes (walls face x or z, floor faces y), so find the heights/positions where many surface points with an
    axis-facing normal sit, and move points within tol of such a plane exactly onto it. Bumpy walls become flat."""
    fn = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    vn = np.zeros_like(verts); np.add.at(vn, faces[:, 0], fn); np.add.at(vn, faces[:, 1], fn); np.add.at(vn, faces[:, 2], fn)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
    verts = verts.copy(); report = {}
    for ax, name in ((1, "floors"), (0, "walls x"), (2, "walls z")):
        sel = np.abs(vn[:, ax]) > 0.9
        if sel.sum() < min_n: continue
        c = verts[sel, ax]; lo = c.min(); bins = np.round((c - lo) / 0.01).astype(int)
        hist = np.bincount(bins).astype(float); sm = np.convolve(hist, [1, 2, 3, 2, 1], "same") / 9
        need = max(min_n, min_frac * sel.sum())
        peaks = [i for i in range(1, len(sm) - 1) if sm[i] >= sm[i - 1] and sm[i] > sm[i + 1] and hist[max(0, i - 2):i + 3].sum() >= need]
        planes = []
        for i in peaks:                                   # refine: median of the points near the peak
            m = np.abs(c - (lo + i * 0.01)) < tol
            if m.sum() >= need: planes.append(float(np.median(c[m])))
        planes = sorted(set(round(p, 4) for p in planes))
        moved = 0
        for p in planes:
            m = sel & (np.abs(verts[:, ax] - p) < tol); verts[m, ax] = p; moved += int(m.sum())
        report[name] = dict(planes=len(planes), moved=moved)
    return verts, report


class TSDF:
    def __init__(self, lo, hi, voxel=0.03, trunc=None, device="cuda"):
        self.lo = torch.tensor(lo, dtype=torch.float32, device=device); self.v = voxel; self.dev = device
        self.n = [int(math.ceil((h - l) / voxel)) + 1 for l, h in zip(lo, hi)]
        self.trunc = trunc or 4 * voxel
        N = self.n[0] * self.n[1] * self.n[2]
        self.d = torch.ones(N, device=device); self.w = torch.zeros(N, device=device); self.c = torch.zeros(N, 3, device=device)

    def centers(self, i0, i1):
        i = torch.arange(i0, i1, device=self.dev); nx, ny, nz = self.n
        x = i // (ny * nz); y = (i // nz) % ny; z = i % nz
        return torch.stack([x, y, z], 1).float() * self.v + self.lo

    def integrate(self, vm, K, depth, rgb, alpha, max_depth=12.0, chunk=4_000_000):
        """vm: 4x4 world->cam (metres); depth/alpha: HxW; rgb: HxWx3 (0..1). Pixels the splats don't cover are skipped."""
        H, W = depth.shape; vm = torch.as_tensor(vm, device=self.dev, dtype=torch.float32); K = torch.as_tensor(K, device=self.dev, dtype=torch.float32)
        ok = (alpha > 0.6) & (depth > 0.05) & (depth < max_depth); depth = torch.where(ok, depth, torch.zeros_like(depth))
        # how much to trust each pixel: solid (alpha), seen face-on (not at a glancing angle), and close
        conf = pixel_confidence(depth, alpha, K) * ok
        N = self.d.numel()
        for a in range(0, N, chunk):
            b = min(N, a + chunk); p = self.centers(a, b)
            pc = p @ vm[:3, :3].T + vm[:3, 3]; z = pc[:, 2]
            u = (pc[:, 0] / z.clamp_min(1e-6) * K[0, 0] + K[0, 2]).round().long(); v = (pc[:, 1] / z.clamp_min(1e-6) * K[1, 1] + K[1, 2]).round().long()
            vis = (z > 0.05) & (u >= 0) & (u < W) & (v >= 0) & (v < H)
            if not vis.any(): continue
            ii = torch.nonzero(vis)[:, 0]; uu, vv, zz = u[ii], v[ii], z[ii]
            d = depth[vv, uu]; sdf = d - zz; cf = conf[vv, uu]
            keep = (d > 0) & (sdf > -self.trunc) & (cf > 0.02)
            ii, sdf, uu, vv, cf = ii[keep], sdf[keep], uu[keep], vv[keep], cf[keep]
            t = (sdf / self.trunc).clamp(max=1.0); g = ii + a
            w0 = self.w[g]; w1 = w0 + cf
            self.d[g] = (self.d[g] * w0 + t * cf) / w1
            self.c[g] = (self.c[g] * w0[:, None] + rgb[vv, uu] * cf[:, None]) / w1[:, None]
            self.w[g] = w1

    def mesh(self, min_weight=0.3):
        from skimage import measure
        nx, ny, nz = self.n
        d = self.d.view(nx, ny, nz).cpu().numpy(); w = self.w.view(nx, ny, nz).cpu().numpy()
        seen = w >= min_weight
        d = np.where(seen, d, 1.0).astype(np.float32)
        if d.min() > 0: raise RuntimeError("no surface found (no depth reached the grid)")
        verts, faces, _, _ = measure.marching_cubes(d, 0.0)
        # keep only surface between two SEEN voxels: no fake back-faces where the seen band behind a wall meets unseen space
        lo_, hi_ = np.floor(verts).astype(np.int64), np.ceil(verts).astype(np.int64)
        lim = np.array(self.n) - 1; lo_ = np.clip(lo_, 0, lim); hi_ = np.clip(hi_, 0, lim)
        okv = seen[lo_[:, 0], lo_[:, 1], lo_[:, 2]] & seen[hi_[:, 0], hi_[:, 1], hi_[:, 2]]
        faces = faces[okv[faces].all(1)]
        # colour: nearest voxel
        ijk = np.clip(np.round(verts).astype(np.int64), 0, np.array(self.n) - 1)
        col = self.c.view(nx, ny, nz, 3).cpu().numpy()[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
        verts = verts * self.v + self.lo.cpu().numpy()
        return verts.astype(np.float32), faces.astype(np.int64), col.astype(np.float32)


# ------------------------------------------------------------------ mesh clean-up and output
def keep_big_parts(verts, faces, col, min_faces=400):
    """drop small loose bits (floaters become little blobs in a mesh)"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(verts); e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]]])
    _, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)
    fl = lab[faces[:, 0]]; cnt = np.bincount(fl, minlength=lab.max() + 1)
    keepf = (cnt[fl] >= min_faces) | (fl == cnt.argmax())          # always keep the biggest piece
    faces = faces[keepf]; used = np.unique(faces); remap = -np.ones(n, np.int64); remap[used] = np.arange(len(used))
    return verts[used], remap[faces], col[used], int((~keepf).sum())


def simplify(verts, faces, col, target=400_000):
    if len(faces) <= target: return verts, faces, col
    try:
        import fast_simplification
        v2, f2 = fast_simplification.simplify(verts, faces.astype(np.int32), target_reduction=1 - target / len(faces))
        from scipy.spatial import cKDTree
        _, j = cKDTree(verts).query(v2); return v2.astype(np.float32), f2.astype(np.int64), col[j]
    except ImportError:
        print("   (pip install fast-simplification to shrink the mesh; keeping it full size)"); return verts, faces, col


def write_ply(path, verts, faces, col):
    v = np.zeros(len(verts), [("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("red", "u1"), ("green", "u1"), ("blue", "u1")])
    v["x"], v["y"], v["z"] = verts.T; c = np.clip(col * 255, 0, 255).round().astype(np.uint8); v["red"], v["green"], v["blue"] = c.T
    f = np.zeros(len(faces), [("n", "u1"), ("i", "<i4", (3,))]); f["n"] = 3; f["i"] = faces
    with open(path, "wb") as fh:
        fh.write((f"ply\nformat binary_little_endian 1.0\nelement vertex {len(v)}\nproperty float x\nproperty float y\nproperty float z\n"
                  f"property uchar red\nproperty uchar green\nproperty uchar blue\nelement face {len(f)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        fh.write(v.tobytes()); fh.write(f.tobytes())


def accuracy(verts, faces, pts):
    """distance from measured points to the mesh surface (sampled densely) in cm"""
    from scipy.spatial import cKDTree
    tri = verts[faces]
    samp = np.concatenate([verts, tri.mean(1), (tri[:, 0] + tri[:, 1]) / 2, (tri[:, 1] + tri[:, 2]) / 2, (tri[:, 0] + tri[:, 2]) / 2])
    d, _ = cKDTree(samp).query(pts, distance_upper_bound=1.0)
    d = np.where(np.isfinite(d), d, 1.0)
    return round(float(np.median(d) * 100), 2), round(float((d < 0.05).mean() * 100), 1)


def preview(path, verts, faces, col, vm, K, W, H, photo=None):
    """quick software render of the mesh from one filming position, beside the real photo"""
    import cv2
    vm = np.asarray(vm); K = np.asarray(K)
    pc = verts @ vm[:3, :3].T + vm[:3, 3]; z = pc[:, 2]
    uv = pc[:, :2] / np.maximum(z, 1e-6)[:, None] * [K[0, 0], K[1, 1]] + [K[0, 2], K[1, 2]]
    img = np.full((H, W, 3), 40, np.uint8); zb = np.full((H, W), np.inf, np.float32)
    tri = faces[(z[faces] > 0.05).all(1)]
    tri = tri[np.argsort(-z[tri].mean(1))]                     # painter's order: far first
    # shade by facing direction so the shape reads (colour x light)
    n = np.cross(pc[tri[:, 1]] - pc[tri[:, 0]], pc[tri[:, 2]] - pc[tri[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    shade = 0.45 + 0.55 * np.abs(n[:, 2])
    c = np.clip(col[tri].mean(1) * shade[:, None] * 255, 0, 255).astype(np.uint8)
    pts = np.round(uv[tri] * 4).astype(np.int32)
    for p, cc in zip(pts, c):
        cv2.fillConvexPoly(img, p, cc[::-1].tolist(), lineType=cv2.LINE_8, shift=2)
    if photo is not None:
        ph = cv2.resize(np.asarray(photo)[:, :, ::-1], (W, H)); img = np.concatenate([img, ph], 1)
    cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 88])


# ------------------------------------------------------------------ renderers (depth from splats)
def splat_renderer(g, device="cuda", raster=None):
    """g: dict from io3d.read_splat (room coordinates, metres). Returns f(vm, K, W, H) -> rgb, depth, alpha"""
    if raster is None:
        from gsplat import rasterization as raster
    means = torch.tensor(g["pos"], device=device, dtype=torch.float32); quats = torch.tensor(g["q"], device=device, dtype=torch.float32)
    scales = torch.tensor(g["scale"], device=device, dtype=torch.float32); op = torch.tensor(g["alpha"], device=device, dtype=torch.float32)
    rgb = torch.tensor(g["rgb"], device=device, dtype=torch.float32)

    @torch.no_grad()
    def f(vm, K, W, H):
        vm_ = torch.as_tensor(vm, device=device, dtype=torch.float32)[None]; K_ = torch.as_tensor(K, device=device, dtype=torch.float32)[None]
        out, alpha, _ = raster(means, quats, scales, op, rgb, vm_, K_, W, H, render_mode="RGB+ED", packed=False, near_plane=0.15, far_plane=40.0)
        return out[0, ..., :3].clamp(0, 1), out[0, ..., 3], alpha[0, ..., 0]
    return f


def twodgs_renderer(params, s, device="cuda", raster=None):
    """params: the 2DGS model (raw COLMAP units); s: raw->metres. Renders in RAW coordinates with the raw view matrix,
    returns depth in metres (median depth: the sharpest surface estimate 2DGS gives)."""
    if raster is None:
        from gsplat import rasterization_2dgs as raster
    import torch.nn.functional as F
    P = {k: v.to(device) for k, v in params.items()}
    colors = torch.cat([P["sh0"], P["shN"]], 1); shd = int(round(math.sqrt(colors.shape[1]))) - 1

    @torch.no_grad()
    def f(vm_raw, K, W, H):
        vm_ = torch.as_tensor(vm_raw, device=device, dtype=torch.float32)[None]; K_ = torch.as_tensor(K, device=device, dtype=torch.float32)[None]
        rc, ra, rn, rnd, rdist, rmed, _ = raster(P["means"], F.normalize(P["quats"], dim=-1), torch.exp(P["scales"]), torch.sigmoid(P["opacities"]),
                                              colors, vm_, K_, W, H, sh_degree=shd, render_mode="RGB+ED", packed=False)
        return rc[0, ..., :3].clamp(0, 1), rmed[0, ..., 0] * s, ra[0, ..., 0]
    return f


# ------------------------------------------------------------------ the whole thing
def auto_voxel(lo, hi, finest=0.015, budget=120e6):
    """the finest voxel (1.5 cm) the GPU budget allows for this room: ~120 M voxels = 2.4 GB"""
    vol = float(np.prod(np.subtract(hi, lo)))
    return float(max(finest, round((vol / budget) ** (1 / 3) + 0.0005, 3)))


def run(kind, render, vms_room, Ks, Ws, Hs, out_dir, meta, pts_room=None, vms_render=None, voxel=None, log=print,
        device="cuda", name="room", photos=None, max_views=600, target_faces=400_000, snap=True, by_index=False):
    """render: f(vm, K, W, H) -> rgb, depth(m), alpha. vms_render: what to pass to render (raw matrices for 2DGS),
    vms_room: the same cameras in room metres (used for fusion)."""
    t0 = time.time()
    hx, hz = meta["half"]; h = meta["dims"]["h"]
    lo = [-hx - 0.05, -0.15, -hz - 0.05]; hi = [hx + 0.05, h + 0.1, hz + 0.05]
    voxel = voxel or auto_voxel(lo, hi)
    T = TSDF(lo, hi, voxel, device=device)
    log(f"   [{kind}] voxel grid {T.n[0]}x{T.n[1]}x{T.n[2]} at {voxel*100:.1f} cm")
    sel = np.linspace(0, len(vms_room) - 1, min(max_views, len(vms_room))).round().astype(int)
    vr = vms_render if vms_render is not None else vms_room
    used = 0
    for k, i in enumerate(sel):
        r = render(int(i)) if by_index else render(vr[i], Ks[i], int(Ws[i]), int(Hs[i]))
        if r is None: continue                       # a frame the GPU renderer could not draw (skipped)
        rgb, dep, al = r; used += 1
        T.integrate(vms_room[i], Ks[i], dep, rgb, al)
    t1 = time.time()
    v, f, c = T.mesh()
    v, f, c, dropped = keep_big_parts(v, f, c)
    if snap:
        v, sp = snap_planes(v, f)
        log(f"   [{kind}] flattened onto planes: " + ", ".join(f"{k} {x['planes']} ({x['moved']:,} points)" for k, x in sp.items()))
    if len(f) == 0: raise RuntimeError('the mesh came out empty')
    n_full = len(f)
    v, f, c = simplify(v, f, c, target_faces)
    path = os.path.join(out_dir, f"{name}_mesh_{kind}.ply"); write_ply(path, v, f, c)
    rep = dict(kind=kind, views=used, voxel_cm=voxel * 100, faces_full=n_full, faces=len(f), verts=len(v), loose_faces_dropped=dropped,
               fuse_s=round(t1 - t0), total_s=round(time.time() - t0), mb=round(os.path.getsize(path) / 1e6, 1))
    if pts_room is not None and len(pts_room):
        inside = (np.abs(pts_room[:, 0]) < hx) & (np.abs(pts_room[:, 2]) < hz) & (pts_room[:, 1] > -0.1) & (pts_room[:, 1] < h)
        rep["acc_cm"], rep["within5"] = accuracy(v, f, pts_room[inside])
    i = sel[len(sel) // 2]
    try:
        preview(path.replace(".ply", "_preview.jpg"), v, f, c, vms_room[i], Ks[i], int(Ws[i]), int(Hs[i]), photos[i] if photos is not None else None)
    except Exception as e:
        log(f"   (no preview: {e})")
    json.dump(rep, open(path.replace(".ply", ".json"), "w"), indent=1)
    log(f"   [{kind}] mesh {len(f):,} triangles ({rep['mb']} MB) in {rep['total_s']} s" +
        (f"; accuracy: median {rep['acc_cm']} cm from the measured points, {rep['within5']}% within 5 cm" if "acc_cm" in rep else ""))
    return path, rep


def _fake_raster(means, quats, scales, op, colors, vm, K, W, H, render_mode="RGB", packed=False, **k):
    pc = means @ vm[0, :3, :3].T + vm[0, :3, 3]; z = pc[:, 2]; ok = z > .05
    u = (pc[:, 0] / z * K[0, 0, 0] + K[0, 0, 2]).long(); v = (pc[:, 1] / z * K[0, 1, 1] + K[0, 1, 2]).long(); ok &= (u >= 0) & (u < W) & (v >= 0) & (v < H)
    dep = torch.full((H * W,), 1e9); dep.scatter_reduce_(0, (v * W + u)[ok], z[ok], "amin")
    dep = -torch.nn.functional.max_pool2d(-dep.view(1, 1, H, W), 41, 1, 20).view(-1); al = (dep < 1e8).float(); dep[dep > 1e8] = 0
    return torch.cat([torch.full((H * W, 3), .5), dep[:, None]], 1).view(1, H, W, 4), al.view(1, H, W, 1), {}


def _render_worker(job):
    """runs in its own process: render frames job['start']..end of room.splat to job['dir']/f{i}.npz, one by one"""
    import io3d
    J = json.load(open(job)); g = io3d.read_splat(J["splat"])
    fake = os.environ.get("MESH_FAKE")                    # self-test on a machine without a GPU: point renderer, and a crash at one frame
    f = splat_renderer(g, "cpu", raster=_fake_raster) if fake else splat_renderer(g, "cuda")
    if fake: torch.cuda.synchronize = lambda: None
    vms = np.load(J["vms"]); Ks = np.load(J["Ks"]); WH = np.load(J["WH"])
    for i in range(J["start"], len(vms)):
        print("FRAME", i, flush=True)
        if fake and i == int(fake): os.abort()
        rgb, dep, al = f(vms[i], Ks[i], int(WH[i, 0]), int(WH[i, 1])); torch.cuda.synchronize()
        np.savez(os.path.join(J["dir"], f"f{i}.npz"), d=dep.cpu().numpy().astype(np.float16),
                 a=(al.clamp(0, 1) * 255).byte().cpu().numpy(), c=(rgb.clamp(0, 1) * 255).byte().cpu().numpy())
    print("DONE", flush=True)


def cached_renders(splat_path, vms, Ks, Ws, Hs, cache, log=print, max_restarts=25):
    """render all frames in a child process (crash-proof). Returns f(i) -> (rgb, depth, alpha) tensors or None."""
    import subprocess, sys
    os.makedirs(cache, exist_ok=True)
    np.save(os.path.join(cache, "vms.npy"), np.asarray(vms, np.float32)); np.save(os.path.join(cache, "Ks.npy"), np.asarray(Ks, np.float32))
    np.save(os.path.join(cache, "WH.npy"), np.stack([Ws, Hs], 1).astype(np.int64))
    start, bad, here = 0, [], os.path.dirname(os.path.abspath(__file__))
    for attempt in range(max_restarts + 1):
        job = os.path.join(cache, "job.json")
        json.dump(dict(splat=splat_path, vms=os.path.join(cache, "vms.npy"), Ks=os.path.join(cache, "Ks.npy"), WH=os.path.join(cache, "WH.npy"), dir=cache, start=start), open(job, "w"))
        r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {here!r}); import mesh_gs; mesh_gs._render_worker({job!r})"],
                           capture_output=True, text=True)
        frames = [int(l.split()[1]) for l in r.stdout.splitlines() if l.startswith("FRAME")]
        if r.returncode == 0 and "DONE" in r.stdout: break
        last = frames[-1] if frames else start
        bad.append(last); start = last + 1
        log(f"   (the GPU renderer crashed on frame {last}: skipped it, carrying on from {start})" if frames else
            f"   (the GPU renderer did not start: {(r.stderr.strip().splitlines() or ['?'])[-1][:200]})")
        if not frames or start >= len(vms): break
    done = sum(os.path.exists(os.path.join(cache, f"f{i}.npz")) for i in range(len(vms)))
    log(f"   depth rendered for {done} of {len(vms)} frames" + (f" ({len(bad)} skipped)" if bad else ""))
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    def get(i):
        p_ = os.path.join(cache, f"f{i}.npz")
        if not os.path.exists(p_): return None
        z = np.load(p_)
        return (torch.from_numpy(z["c"]).to(dev).float() / 255, torch.from_numpy(z["d"].astype(np.float32)).to(dev), torch.from_numpy(z["a"]).to(dev).float() / 255)
    return get


def job_meshes(work, o, log=print, params_2dgs=None, name="room", voxel=None, device="cuda", min_obs=None, max_side=1200):
    """Both meshes for a finished job. work: the job folder (images/ + sparse/0); o: autoroom's output folder
    (room.splat, room_meta.json, room_views.json). params_2dgs: a trained 2DGS model (train_gs mode='2dgs') or None.
    Writes o/room_mesh_3dgs.ply (+ _2dgs) with .json and _preview.jpg; deploy.run then puts them on the site."""
    import train_gs, io3d
    meta = json.load(open(os.path.join(o, name + "_meta.json")))
    imgs, Ks, vms, pts, _, names = train_gs.load_colmap(work, max_side, with_names=True, **({'min_obs': min_obs} if min_obs is not None else {}))
    s, Q, b, err = room_transform(names, vms, os.path.join(o, name + "_views.json"))
    log(f"   cameras lined up with the room: median {err:.1f} cm off" + ("  (CHECK: over 5 cm)" if err > 5 else ""))
    vroom = room_viewmats(vms, s, Q, b); pts_room = s * pts @ Q.T + b
    Ws = np.array([im.shape[1] for im in imgs]); Hs = np.array([im.shape[0] for im in imgs]); photos = [im.numpy() for im in imgs]
    reps = {}
    get = cached_renders(os.path.join(o, name + ".splat"), vroom, Ks, Ws, Hs, os.path.join(o, "_depth_cache"), log=log)
    reps["3dgs"] = run("3dgs", get, vroom, Ks, Ws, Hs, o, meta, pts_room=pts_room, voxel=voxel, log=log, device=device, name=name, photos=photos, by_index=True)[1]
    if params_2dgs is not None:
        reps["2dgs"] = run("2dgs", twodgs_renderer(params_2dgs, s, device), vroom, Ks, Ws, Hs, o, meta, pts_room=pts_room, vms_render=vms,
                           voxel=voxel, log=log, device=device, name=name, photos=photos)[1]
    return reps
