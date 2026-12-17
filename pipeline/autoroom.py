"""Turn a raw trained scan into a clean, level, metric, cropped room. No hand steps.

    python autoroom.py SCAN.ply --colmap sparse/0 --out out/ [--marker-scale 0.0123 | --ceiling 2.9 | --ref "x y z x y z 1.20"]

Steps (each one prints what it found, and all of it goes to out/meta.json):
  1. up        gravity from the cameras: the phone is held upright, so the mean 'down' of all frames points at the floor
  2. floor     the biggest horizontal plane below every camera; its normal refines 'up'
  3. walls     yaw from a histogram of wall normals (mod 90 deg), so walls line up with x and z
  4. scale     metres per model unit, from (best first) a printed marker, a tape-measured ceiling height,
               or the SOP's camera height (median frame height = 1.35 m)
  5. crop      the strongest wall plane on each side of the camera path, plus floor and ceiling, with a small margin
  6. floaters  drop faint giant splats, then splats in small 3D islands, then lone faint splats in open air
  7. export    floor at y=0, room centre at x=z=0, written as .splat sorted for streaming, plus a top-view preview
"""
import argparse, json, os, sys, time
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Ro

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import io3d

SOP_CAM_HEIGHT = 1.35          # metres: median phone height in our SOP (waist, chest and above-head loops)


def log(*a):
    print("  ", *a, flush=True)


def local_ground(P, a, Cy, span):
    """For floors that are not one plane (tiered seating, steps): under each camera, the densest surface in a
    narrow column below it is the ground it stood on. Returns (median camera height above its own ground,
    a low ground level to use as y = 0), or (None, None)."""
    from scipy.spatial import cKDTree
    if Cy is None or len(Cy) < 10: return None, None
    q = a > 0.3; Pq, aq = P[q], a[q]
    if len(Pq) < 1000: return None, None
    tree = cKDTree(Pq[:, [0, 2]]); R = 0.03 * span
    hs, gs = [], []
    for c in Cy[np.linspace(0, len(Cy) - 1, min(250, len(Cy))).astype(int)]:
        idx = tree.query_ball_point([c[0], c[2]], R)
        if len(idx) < 30: continue
        ys, w = Pq[idx, 1], aq[idx]; m = ys < c[1] - 0.05 * R
        ys, w = ys[m], w[m]
        if len(ys) < 20: continue
        lo = ys.min(); nb = max(8, int((c[1] - lo) / (0.25 * R)))
        hist, ed = np.histogram(ys, bins=nb, range=(lo, c[1]), weights=w)
        j = int(np.argmax(hist)); g = 0.5 * (ed[j] + ed[j + 1])
        hs.append(c[1] - g); gs.append(g)
    if len(hs) < 10: return None, None
    return float(np.median(hs)), float(np.percentile(gs, 10))


def normals_of(g):
    """normal of each splat = its rotation's axis with the smallest scale; flatness = smallest / middle scale"""
    w, x, y, z = g["q"].T
    R = np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], -1),
                  np.stack([2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], -1),
                  np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1)], 1)
    k = g["scale"].argmin(1)
    n = R[np.arange(len(k)), :, k]
    ss = np.sort(g["scale"], 1)
    return n, ss[:, 0] / (ss[:, 1] + 1e-12), ss[:, 1] * ss[:, 2]


def peaks(vals, wts, lo, hi, bins, smooth=2):
    h, e = np.histogram(vals, bins=bins, range=(lo, hi), weights=wts)
    if smooth:
        h = ndimage.gaussian_filter1d(h.astype(float), smooth)
    c = (e[:-1] + e[1:]) / 2
    is_pk = (h > np.roll(h, 1)) & (h >= np.roll(h, -1)); is_pk[[0, -1]] = False
    idx = np.nonzero(is_pk)[0]
    return [(float(c[i]), float(h[i])) for i in idx[np.argsort(-h[idx])]], h, c


def rot_between(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b); v = np.cross(a, b); s = np.linalg.norm(v); c = a @ b
    if s < 1e-9:
        return np.eye(3) if c > 0 else Ro.from_rotvec(np.pi * np.array([1, 0, 0])).as_matrix()
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / s ** 2)


def run(scan, colmap=None, out="out", marker_scale=None, ceiling=None, ref=None, name="room", margin=0.12, preview=True, max_splats=1_500_000):
    T = {}; t0 = time.time(); os.makedirs(out, exist_ok=True); meta = dict(source=os.path.basename(scan))
    g = io3d.read_ply(scan) if scan.endswith(".ply") else io3d.read_splat(scan)
    n0 = len(g["pos"]); log(f"loaded {n0:,} splats"); T["load"] = time.time() - t0

    # ---------------------------------------------------------------- 1. up from the cameras
    t = time.time()
    if colmap:
        cam = io3d.read_transforms_json(colmap) if colmap.endswith(".json") else io3d.read_colmap(colmap, with_points=False)
        # COLMAP sometimes "places" a few blurry frames hundreds of metres away; they wreck the floor search
        Cc = cam["centers"]; dc = np.linalg.norm(Cc - np.median(Cc, 0), axis=1); ok = dc <= max(4 * np.percentile(dc, 90), 1e-6)
        if (~ok).any():
            n0 = len(Cc)
            for k, v in list(cam.items()):
                if isinstance(v, np.ndarray) and len(v) == n0: cam[k] = v[ok]
                elif isinstance(v, list) and len(v) == n0: cam[k] = [x for x, o in zip(v, ok) if o]
            log(f"dropped {(~ok).sum()} cameras placed far outside the room")
        C = cam["centers"]; up = -cam["down"].mean(0); upq = np.linalg.norm(up); up /= upq
        log(f"{len(C)} cameras; gravity agreement {upq:.2f} (1 = every frame held perfectly upright)")
    else:
        C = None; up = np.array([0, 1.0, 0]); log("no cameras given: assuming +y is up")

    # rough pre-clean so giant faint blobs don't vote
    keep = g["alpha"] > 0.02
    smax = g["scale"].max(1); keep &= smax < np.percentile(smax[keep], 99.7)
    g = io3d.subset(g, keep)
    n, flat, area = normals_of(g)
    p = g["pos"]; a = g["alpha"]
    ctr = np.median(C, 0) if C is not None else np.median(p[a > 0.3], 0)
    R0 = rot_between(up, np.array([0, 1.0, 0]))
    P = (p - ctr) @ R0.T; N = n @ R0.T
    Cy = ((C - ctr) @ R0.T) if C is not None else None

    # ---------------------------------------------------------------- 2. floor plane and ceiling
    good = (a > 0.3) & (flat < 0.5)
    if Cy is not None:
        lo2, hi2 = Cy[:, [0, 2]].min(0), Cy[:, [0, 2]].max(0)
        pad = 0.15 * float(np.max(hi2 - lo2))          # walking down a corridor: the camera path is a thin line,
        lo2, hi2 = lo2 - pad, hi2 + pad                # so 'under the cameras' must reach a little to each side
    else:
        lo2, hi2 = np.percentile(P[a > 0.3][:, [0, 2]], 20, 0), np.percentile(P[a > 0.3][:, [0, 2]], 80, 0)
    foot = (P[:, 0] > lo2[0]) & (P[:, 0] < hi2[0]) & (P[:, 2] > lo2[1]) & (P[:, 2] < hi2[1])   # under the camera path
    horiz = good & foot & (np.abs(N[:, 1]) > np.cos(np.radians(12)))
    pk = []; local_h = None
    if good.sum() >= 100 and horiz.sum() >= 50:
        ylo, yhi = np.percentile(P[good, 1], [0.5, 99.5])
        pk, _, _ = peaks(P[horiz, 1], a[horiz], ylo, yhi, 400)
    else:                                   # short training leaves few flat splats: find the floor without them
        log(f"few flat splats under the camera path ({int(horiz.sum())}): finding the floor from all splats below the cameras")
    cam_lo = Cy[:, 1].min() if Cy is not None else np.median(P[:, 1])
    cam_hi = Cy[:, 1].max() if Cy is not None else np.median(P[:, 1])
    below = [q for q in pk if q[0] < cam_lo]
    if below:
        strong = max(q[1] for q in below)
        fy = min(q[0] for q in below if q[1] >= 0.3 * strong)    # the lowest strong plane: beds and tables sit above it
    else:                                                        # no clear floor plane: use the bottom of the scan under the camera path
        sel = (a > 0.3) & foot & (P[:, 1] < cam_lo)
        if sel.sum() < 100:
            sel = (a > 0.05) & foot & (P[:, 1] < cam_lo)        # looser: faint splats count too
        if sel.sum() < 100:
            raise RuntimeError("no floor found below the cameras (scan too sparse or blurry)")
        # no single floor plane (tiers, steps, or a short training): find the ground right under each camera instead
        local_h, fy = local_ground(P, a, Cy, float(np.max(hi2 - lo2)))
        if local_h is None:
            fy = float(np.percentile(P[sel, 1], 3)); log("no clear floor plane: using the bottom of the scan")
        else:
            log(f"no clear floor plane: ground found under each camera (cameras {local_h:.3f} units above it)")
    # refine the floor normal with a plane fit to its splats
    # refine 'up' with the normals of every flat horizontal surface (floor, bed, tables) under the camera path
    fn = np.array([0, 1.0, 0])
    for it in range(3):
        hs = good & foot & ((N @ fn) > np.cos(np.radians(10 if it else 15)))
        if hs.sum() < 20:                                 # too few flat splats to refine: keep gravity from the phone
            fn = np.array([0, 1.0, 0]); break
        fn = (N[hs] * (a[hs] * area[hs])[:, None]).sum(0); fn /= np.linalg.norm(fn)
    if np.degrees(np.arccos(fn[1])) > 8 or local_h is not None:   # not believable, or no single floor: keep gravity from the phone
        fn = np.array([0, 1.0, 0])
    mu = np.array([0, fy, 0.0])
    R1 = rot_between(fn, np.array([0, 1.0, 0]))
    P = (P - mu) @ R1.T; N = N @ R1.T; Cy = ((Cy - mu) @ R1.T) if Cy is not None else None
    tilt = np.degrees(np.arccos(np.clip(fn[1], -1, 1)))
    foot = (P[:, 0] > lo2[0]) & (P[:, 0] < hi2[0]) & (P[:, 2] > lo2[1]) & (P[:, 2] < hi2[1])
    horiz = good & foot & (np.abs(N[:, 1]) > np.cos(np.radians(10)))
    pk = []
    if good.sum() >= 100 and horiz.sum() >= 50:     # too few flat splats: no ceiling plane, use the top of the scan below
        pk, _, _ = peaks(P[horiz, 1], a[horiz], np.percentile(P[good, 1], 0.5), np.percentile(P[good, 1], 99.5), 400)
    cam_hi = Cy[:, 1].max() if Cy is not None else 0
    above = [q for q in pk if q[0] > cam_hi]
    ceil_u = None
    if above:
        strong = max(q[1] for q in above)
        ceil_u = max(q[0] for q in above if q[1] >= 0.3 * strong)   # the highest strong plane: lamps and shelves hang below it
    log(f"floor found; gravity vs floor normal differ by {tilt:.1f} deg (floor wins)")
    T["level"] = time.time() - t

    # ---------------------------------------------------------------- 3. walls -> yaw
    t = time.time()
    # walls are long straight lines from above: find the yaw that makes the x and z histograms of
    # everything between knee and ceiling height as peaky as possible
    ytop_u = ceil_u if ceil_u else np.percentile(P[a > 0.3, 1], 95)
    band = (a > 0.3) & (P[:, 1] > 0.12 * ytop_u) & (P[:, 1] < 0.9 * ytop_u)
    Q = P[band][:, [0, 2]]
    Q = Q[np.random.default_rng(0).choice(len(Q), min(300000, len(Q)), replace=False)]
    binw = ytop_u / 50                       # about 5 cm in a normal room

    def peakiness(deg):
        t_ = np.radians(deg); sc = 0
        for v in (Q[:, 0] * np.cos(t_) + Q[:, 1] * np.sin(t_), -Q[:, 0] * np.sin(t_) + Q[:, 1] * np.cos(t_)):
            h, _ = np.histogram(v, bins=int((v.max() - v.min()) / binw) + 1); sc += (h.astype(float) ** 2).sum()
        return sc / len(Q) ** 2
    coarse = [(peakiness(d), d) for d in np.arange(0, 90, 0.5)]
    best = max(coarse)[1]
    fine = [(peakiness(d), d) for d in np.arange(best - 0.5, best + 0.5, 0.05)]
    th = np.radians(max(fine)[1])
    sharp = max(fine)[0] / np.median([c[0] for c in coarse])
    Ry = Ro.from_euler("y", th).as_matrix()      # rotates the dominant wall normal onto +x
    P = P @ Ry.T; N = N @ Ry.T; Cy = (Cy @ Ry.T) if Cy is not None else None
    log(f"walls squared to the axes, yaw {np.degrees(th):.2f} deg (line strength {sharp:.2f}; under 1.3 means no clear walls)")
    T["walls"] = time.time() - t

    # ---------------------------------------------------------------- 4. scale
    t = time.time()
    if marker_scale:
        k, how = float(marker_scale), "printed marker"
    elif ceiling and ceil_u:
        k, how = ceiling / ceil_u, f"tape-measured ceiling {ceiling} m"
    elif ref:
        x1, y1, z1, x2, y2, z2, d = ref
        k, how = d / np.linalg.norm(np.subtract([x1, y1, z1], [x2, y2, z2])), "reference distance"
    elif Cy is not None:
        k, how = SOP_CAM_HEIGHT / (local_h if local_h else np.median(Cy[:, 1])), f"SOP camera height guess ({SOP_CAM_HEIGHT} m): NOT RELIABLE, measure something"
    else:
        k, how = 1.0, "none (model units)"
    P *= k
    if Cy is not None:
        Cy = Cy * k
    ceil_m = ceil_u * k if ceil_u else None
    log(f"scale {k:.4f} m/unit from {how}" + (f"; ceiling comes out at {ceil_m:.2f} m" if ceil_m else ""))
    meta["scale"] = dict(m_per_unit=k, method=how, ceiling_m=ceil_m)
    T["scale"] = time.time() - t

    # ---------------------------------------------------------------- 5. crop to the room
    t = time.time()
    climbed = Cy is not None and np.ptp(np.percentile(Cy[:, 1], [5, 95])) >= 1.0     # stairs: walls go up with the steps
    band = (a > 0.3) & (P[:, 1] > 0.3) & (P[:, 1] < (ceil_m * 0.9 if ceil_m else (np.percentile(P[good if good.sum() >= 100 else a > 0.3, 1], 99) if climbed else 2.2)))
    box = {}
    for ax, nm in ((0, "x"), (2, "z")):
        v = P[band, ax]; lo, hi = np.percentile(v, [0.2, 99.8])
        pk, _, _ = peaks(v, None, lo, hi, int((hi - lo) / 0.05) + 1, smooth=1)
        cmin, cmid, cmax = (Cy[:, ax].min(), np.median(Cy[:, ax]), Cy[:, ax].max()) if Cy is not None else (0, 0, 0)
        span = max(cmax - cmin, 2.0)
        side = {}
        for sgn, ok in ((-1, lambda q: cmin - span < q[0] < cmid), (1, lambda q: cmid < q[0] < cmax + span)):
            cand = [q for q in pk if ok(q)]
            if not cand:
                side[sgn] = lo if sgn < 0 else hi; continue
            strong = max(q[1] for q in cand)
            cand = [q[0] for q in cand if q[1] >= 0.25 * strong]
            side[sgn] = min(cand) if sgn < 0 else max(cand)       # outermost strong line = the wall behind the furniture
        if climbed or sharp < 1.15:
            # no clear wall lines (a stairwell, an odd shape): keep everything solid, not a guessed line
            dense = band & (a > 0.5); lo2, hi2 = np.percentile(P[dense, ax], [1, 99])
            side = {-1: min(side[-1], lo2), 1: max(side[1], hi2)}
        if Cy is not None and climbed:                            # stairs: never cut through where you walked
            c5, c95 = np.percentile(Cy[:, ax], [3, 97]); side = {-1: min(side[-1], c5), 1: max(side[1], c95)}
        box[nm] = (side[-1], side[1])
    ytop = ceil_m if ceil_m else np.percentile(P[good if good.sum() >= 100 else a > 0.3, 1], 99.5)
    X, Y, Z = P.T
    inside = (X > box["x"][0] - margin) & (X < box["x"][1] + margin) & (Z > box["z"][0] - margin) & (Z < box["z"][1] + margin) \
        & (Y > -margin) & (Y < ytop + margin)
    log(f"room {box['x'][1]-box['x'][0]:.2f} x {box['z'][1]-box['z'][0]:.2f} x {ytop:.2f} m; kept {inside.mean()*100:.0f}% of splats")
    T["crop"] = time.time() - t

    # ---------------------------------------------------------------- 6. floaters
    t = time.time()
    s = g["scale"] * k
    m = inside.copy()
    # a) huge faint splats (haze)
    m &= ~((s.max(1) > 0.25) & (a < 0.35))
    # b) small 3D islands: 8 cm voxels of solid splats, keep components joined to the main structure
    vox = 0.08
    sol = m & (a > 0.25)
    ij = np.floor((P - P[sol].min(0)) / vox).astype(int)
    dims = ij[sol].max(0) + 1
    occ = np.zeros(dims, bool); occ[tuple(ij[sol].T)] = True
    lab, nl = ndimage.label(ndimage.binary_dilation(occ), structure=np.ones((3, 3, 3)))
    lab = lab * occ
    sizes = np.bincount(lab.ravel()); sizes[0] = 0
    keep_lab = sizes >= max(30, 0.002 * sizes.sum())
    ok = (ij >= 0).all(1) & (ij < dims).all(1)
    island = np.zeros(len(P), bool)
    ii = np.where(ok & m)[0]
    island[ii] = ~keep_lab[lab[tuple(ij[ii].T)]]
    # splats with no voxel of their own (faint) inherit their voxel's verdict: empty voxel -> check below
    m &= ~island
    # c) lone faint splats in open air: fewer than 4 neighbours within 6 cm
    faint = m & (a < 0.5)
    tree = cKDTree(P[m])
    cnt = tree.query_ball_point(P[faint], 0.06, return_length=True)
    lone = np.zeros(len(P), bool); lone[np.where(faint)[0][cnt < 4]] = True
    m &= ~lone
    # d) anything where the phone itself was: the camera path is empty air by definition
    nearcam = np.zeros(len(P), bool)
    if Cy is not None:
        sq = np.array([1, 0.5, 1])                     # a squashed sphere: 25 cm round the phone, 50 cm up and down (head, hands)
        tc = cKDTree(Cy * sq); dc, _ = tc.query(P * sq, distance_upper_bound=0.3)
        nearcam = m & (dc < 0.25)
        m &= ~nearcam
    log(f"floaters removed: {int(inside.sum() - m.sum()):,} "
        f"(haze {int(((s.max(1) > 0.25) & (a < 0.35) & inside).sum()):,}, islands {int(island.sum()):,}, lone {int(lone.sum()):,}, "
        f"on the camera path {int(nearcam.sum()):,})")
    T["floaters"] = time.time() - t

    # ---------------------------------------------------------------- 7. export
    t = time.time()
    cx, cz = (box["x"][0] + box["x"][1]) / 2, (box["z"][0] + box["z"][1]) / 2
    P[:, 0] -= cx; P[:, 2] -= cz
    Rtot = Ry @ R1 @ R0
    qr = (Ro.from_matrix(Rtot) * Ro.from_quat(g["q"][:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]
    outg = dict(pos=P[m].astype(np.float32), scale=s[m].astype(np.float32), q=qr[m].astype(np.float32),
                rgb=g["rgb"][m], alpha=g["alpha"][m])
    if max_splats and len(outg["pos"]) > max_splats:      # download budget: drop the splats that add least to the picture
        imp = outg["alpha"] * np.cbrt(outg["scale"].prod(1)) ** 2
        top = np.argsort(-imp)[:max_splats]; outg = {k2: v[top] for k2, v in outg.items()}
        log(f"kept the {max_splats:,} most visible splats (download budget)")
    path = os.path.join(out, name + ".splat"); nw = io3d.write_splat(path, outg)
    hx, hz = (box["x"][1] - box["x"][0]) / 2, (box["z"][1] - box["z"][0]) / 2
    meta.update(splats_in=n0, splats_out=int(nw), dims=dict(w=round(2 * hx, 2), d=round(2 * hz, 2), h=round(float(ytop), 2)),
                half=[hx, hz], floor_tilt_deg=round(float(tilt), 2), wall_sharpness=round(float(sharp), 2),
                transform=dict(center_in=ctr.tolist(), R=Rtot.tolist(), floor_origin=mu.tolist(), scale=k, shift=[cx, 0, cz]))
    if Cy is not None:
        cams = Cy.copy(); cams[:, 0] -= cx; cams[:, 2] -= cz
        np.save(os.path.join(out, name + "_cams.npy"), cams)
        if "R" in cam:                                   # filming path with the direction the phone faced, for the tour
            fwd = cam["R"][:, 2, :] @ Rtot.T
            yaw = np.arctan2(-fwd[:, 0], -fwd[:, 2])
            step = max(1, len(cams) // 120)
            meta["path"] = [[round(float(x), 2), round(float(z), 2), round(float(yw), 3)] for (x, _, z), yw in zip(cams[::step], yaw[::step])]
            # every frame's pose in room coordinates: the AR page lines the live camera up with one of these photos
            try:
                pitch = np.arcsin(np.clip(fwd[:, 1], -1, 1)); vw = []
                for i, nm in enumerate(cam.get("names", [])):
                    md, cw, ch, prm = cam["cameras"][int(cam["cam_of"][i])]
                    fy = prm[1] if md in (1, 4, 5, "PINHOLE", "OPENCV", "FULL_OPENCV") else prm[0]
                    vw.append(dict(name=nm, p=[round(float(v), 3) for v in cams[i]], yaw=round(float(yaw[i]), 4), pitch=round(float(pitch[i]), 4),
                                   fov=round(float(np.degrees(2 * np.arctan(ch / 2 / fy))), 2), aspect=round(cw / ch, 4)))
                json.dump(vw, open(os.path.join(out, name + "_views.json"), "w"))
            except Exception as e:
                log(f"(no per-frame views: {e})")
        meta["camera_height_median_m"] = round(float(np.median(Cy[:, 1])), 2)
    T["export"] = time.time() - t
    if preview:
        top_view(outg, os.path.join(out, name + "_top.png"), hx, hz, cams if Cy is not None else None)
    meta["seconds"] = {k2: round(v, 1) for k2, v in T.items()}; meta["seconds"]["total"] = round(time.time() - t0, 1)
    json.dump(meta, open(os.path.join(out, name + "_meta.json"), "w"), indent=1)
    log(f"wrote {path}: {nw:,} splats, {os.path.getsize(path)/1e6:.0f} MB in {meta['seconds']['total']} s")
    return meta, outg


def top_view(g, path, hx, hz, cams=None, W=900):
    from PIL import Image, ImageDraw
    size = 2 * max(hx, hz) + 1.0
    p = g["pos"]; c = g["rgb"]; al = g["alpha"]; msk = (p[:, 1] < 2.0) & (al > 0.1)
    p = p[msk]; c = c[msk]; o = np.argsort(p[:, 1]); p = p[o]; c = c[o]
    u = ((p[:, 0] / size) + .5) * W; v = ((p[:, 2] / size) + .5) * W
    ok = (u >= 0) & (u < W) & (v >= 0) & (v < W)
    img = np.zeros((W, W, 3), np.uint8); img[:] = (8, 38, 43)
    img[v[ok].astype(int), u[ok].astype(int)] = (c[ok] * 255).astype(np.uint8)
    im = Image.fromarray(img); d = ImageDraw.Draw(im)
    k = W / size
    d.rectangle([(-hx / size + .5) * W, (-hz / size + .5) * W, (hx / size + .5) * W, (hz / size + .5) * W], outline=(247, 195, 70), width=2)
    if cams is not None:
        for x, _, z in cams[::4]:
            d.ellipse([(x / size + .5) * W - 2, (z / size + .5) * W - 2, (x / size + .5) * W + 2, (z / size + .5) * W + 2], fill=(235, 80, 80))
    for i in range(int(size) + 1):   # 1 m ticks
        x = (i - size / 2) / size * W + W / 2
        d.line([x, W - 12, x, W - 4], fill=(200, 200, 200))
    im.save(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan"); ap.add_argument("--colmap"); ap.add_argument("--out", default="out"); ap.add_argument("--name", default="room")
    ap.add_argument("--marker-scale", type=float, help="metres per model unit, from scale_marker.py")
    ap.add_argument("--ceiling", type=float, help="tape-measured floor-to-ceiling height in metres")
    ap.add_argument("--ref", type=float, nargs=7, metavar=("X1", "Y1", "Z1", "X2", "Y2", "Z2", "METRES"))
    ap.add_argument("--margin", type=float, default=0.12)
    ap.add_argument("--max-splats", type=int, default=1_500_000, help="download budget (about 32 bytes each)")
    A = ap.parse_args()
    run(A.scan, A.colmap, A.out, A.marker_scale, A.ceiling, A.ref, A.name, A.margin, max_splats=A.max_splats)
