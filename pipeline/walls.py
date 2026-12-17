"""Walls map (10 cm walk grid) straight from a cleaned room scan. No measured boxes, no hand-cleared cells.

    python walls.py out/room.splat --meta out/room_meta.json --cams out/room_cams.npy --out out/

A cell is solid when:
  1. it is outside the room box (the walls autoroom.py found), or
  2. enough opaque scan sits in it between ankle and head height (walls, furniture sides), or
  3. something flat and solid sits in it above ankle height (bed, table, sofa tops: they show up mostly as a lid), or
  4. it can't be reached on foot from where we actually walked while filming (the camera path), which
     closes the thin gaps behind wardrobes and inside cupboards that the scan never saw.
Then the walking body radius is added on top, so routes never clip a corner.

Stepped floors (lecture halls with tiered rows): the floor height is found per cell. Heights are then measured from
that local floor, steps up to 25 cm (aisle stairs) are walkable, and bigger drops (the edge of a seating tier) are walls.
A flat room is detected as flat and handled exactly as before.

Glass partitions the scan can't see: --wall "x1,z1,x2,z2" (metres, room coordinates; read them off room_grid.png,
which has a 1 m grid) adds a solid line. Repeat it for more lines.
Writes room_grid.json in the site's format ({c:{res,x0,z0,w,h}, rle}) plus a picture to check it.
"""
import argparse, json, os, sys
import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import io3d


def rle(gr):
    f = gr.ravel().astype(int); out = []; i = 0
    while i < len(f):
        j = i
        while j < len(f) and f[j] == f[i]:
            j += 1
        out.append(f"{f[i]}{j - i}"); i = j
    return ",".join(out) + ","


def ground_map(p, al, i, j, ok, H, W, res, cams=None, x0=0, z0=0, flat_tol=0.2, from_path=False):
    """Local floor height per cell: a low layer of opaque scan, smoothed over half a metre. None when the floor is flat."""
    m = ok & (al > 0.3) & (p[:, 1] < 2.5)
    if m.sum() < 1000:
        return None, None
    key = i[m] * W + j[m]; y = p[m, 1]; o = np.lexsort((y, key)); key, y = key[o], y[o]
    starts = np.r_[0, np.nonzero(np.diff(key))[0] + 1]; ends = np.r_[starts[1:], len(key)]
    gr = np.full(H * W, np.nan); cnt = ends - starts
    good = cnt >= 6
    gr[key[starts[good]]] = y[(starts + (cnt * 0.08).astype(int))[good]]          # 8th percentile height in the cell
    gr = gr.reshape(H, W); have = ~np.isnan(gr)
    if have.sum() < 20:
        return None, None
    _, (ii, jj) = ndimage.distance_transform_edt(~have, return_indices=True); gr = gr[ii, jj]   # fill empty cells
    gr = ndimage.median_filter(gr, size=5)
    # stepped only if the floor under the walked path really rises AND the camera rose with it
    # (under a wardrobe the "lowest layer" is its top, so the whole room can't be the judge)
    if cams is None or len(cams) < 5:
        return None, None
    cj = np.clip(np.floor((cams[:, 0] - x0) / res).astype(int), 0, W - 1); ci = np.clip(np.floor((cams[:, 2] - z0) / res).astype(int), 0, H - 1)
    clo, chi = np.percentile(cams[:, 1], [5, 95])
    if from_path and chi - clo >= 0.6:
        # the camera itself climbed (stairs): the path you walked IS the floor. Its height there is the camera's
        # height minus your eye height (taken on the bottom floor). Much steadier than the scan under the steps.
        from scipy.spatial import cKDTree
        bottom = cams[:, 1] < clo + 0.2; h0 = float(np.median(cams[bottom, 1]))
        gc = np.maximum(cams[:, 1] - h0, 0)
        jj, ii = np.meshgrid(np.arange(W), np.arange(H)); xy = np.c_[(x0 + (jj.ravel() + .5) * res), (z0 + (ii.ravel() + .5) * res)]
        d, k = cKDTree(cams[:, [0, 2]]).query(xy, k=min(5, len(cams)))
        near = (d[:, 0] < 0.8).reshape(H, W)
        gcam = np.median(gc[k], axis=1).reshape(H, W)
        out = np.where(near, gcam, gr)
        print(f"   stairs: the camera climbed {chi - clo:.2f} m; floor taken from the walked path (eye height {h0:.2f} m)")
        return out, near
    under = gr[ci, cj]; lo, hi = np.percentile(under, [5, 95])
    if hi - lo < flat_tol or chi - clo < 0.3 or np.corrcoef(under, cams[:, 1])[0, 1] < 0.5:
        return None, None                                                              # a flat room
    return gr, None


def build(g, hx, hz, cams=None, from_path=False, **kw):
    """The walls map. If the scan's own floor leaves most of the walked path unreachable and the camera climbed
    (a staircase whose steps came out patchy), it is redone with the floor taken from the walked path."""
    out = _build(g, hx, hz, cams, from_path=from_path, **kw)
    climb = np.ptp(np.percentile(cams[:, 1], [5, 95])) if cams is not None and len(cams) >= 5 else 0
    if not from_path and climb >= 0.6:
        c, grid, solid, reach = out
        cj = np.clip(np.floor((cams[:, 0] - c["x0"]) / c["res"]).astype(int), 0, c["w"] - 1)
        ci = np.clip(np.floor((cams[:, 2] - c["z0"]) / c["res"]).astype(int), 0, c["h"] - 1)
        frac = ndimage.binary_dilation(reach, iterations=3)[ci, cj].mean()
        if frac < 0.5 or (climb >= 1.0 and frac < 0.8):        # a real staircase: trust the walked path sooner
            print(f"   only {frac:.0%} of the walked path is reachable on the scan's own floor: using the walked path as the floor")
            out = _build(g, hx, hz, cams, from_path=True, **kw)
    return out


def _build(g, hx, hz, cams=None, res=0.1, body=0.18, ankle=0.12, head=1.8, wall=0.1, step_max=0.25, walls_extra=(), from_path=False):
    x0, z0 = -hx - 0.3, -hz - 0.3
    W = int(np.ceil((2 * hx + 0.6) / res)); H = int(np.ceil((2 * hz + 0.6) / res))
    p = g["pos"]; al = g["alpha"]
    j = np.floor((p[:, 0] - x0) / res).astype(int); i = np.floor((p[:, 2] - z0) / res).astype(int)
    ok = (i >= 0) & (j >= 0) & (i < H) & (j < W)
    gm, oncam = ground_map(p, al, i, j, ok, H, W, res, cams, x0, z0, from_path=from_path)
    if gm is not None and oncam is not None:
        ankle = max(ankle, 0.3)                                   # a step's height above the walked floor isn't an obstacle
    if gm is not None:
        # every height below is measured from the local floor, so seats on a high tier are seats, not walls
        p = p.copy(); p[ok, 1] -= gm[i[ok], j[ok]]
        print(f"   stepped floor: local floor heights from {np.percentile(gm, 5):.2f} to {np.percentile(gm, 95):.2f} m")

    # 2. opaque stuff in the body band; threshold relative to this scan's own density
    m = ok & (p[:, 1] > ankle) & (p[:, 1] < head) & (al > 0.15)
    acc = np.zeros((H, W)); np.add.at(acc, (i[m], j[m]), al[m])
    ref = np.percentile(acc[acc > 0], 90) if (acc > 0).any() else 1
    solid = acc > 0.12 * ref
    # 3. a lid: the highest opaque surface in the cell is above ankle height and covers it densely
    m2 = ok & (al > 0.4) & (p[:, 1] < head)
    top = np.full((H, W), -9.0); np.maximum.at(top, (i[m2], j[m2]), p[m2, 1])
    lid_acc = np.zeros((H, W)); near = m2 & (p[:, 1] > top[i.clip(0, H - 1), j.clip(0, W - 1)] - 0.08)
    np.add.at(lid_acc, (i[near], j[near]), al[near])
    # low furniture (a mattress on the floor) barely rises above the floor: compare the mass above
    # ankle height with the cell's total mass
    tot = np.zeros((H, W)); np.add.at(tot, (i[ok & (al > 0.15)], j[ok & (al > 0.15)]), al[ok & (al > 0.15)])
    low = ok & (al > 0.15) & (p[:, 1] > 0.08) & (p[:, 1] < head)
    lowacc = np.zeros((H, W)); np.add.at(lowacc, (i[low], j[low]), al[low])
    lid = ((top > ankle + 0.1) & (lid_acc > 0.05 * ref)) | ((lowacc > 0.15 * tot) & (lowacc > 0.03 * ref))
    solid |= lid
    solid = ndimage.binary_opening(solid, iterations=1)          # specks of noise
    solid = ndimage.binary_closing(solid, iterations=1)          # small holes in furniture
    if gm is not None:
        # the edge of a tier: a drop bigger than a stair step can't be walked
        d = np.zeros_like(gm)
        for a, b in [(0, 1), (1, 0), (0, -1), (-1, 0)]:
            d = np.maximum(d, np.abs(gm - np.roll(np.roll(gm, a, 0), b, 1)))
        cliff = d > step_max; cliff_raw = cliff.copy()
        if oncam is not None:
            cliff &= ~oncam                                       # along the walked stairs the floor is known to be walkable
        solid |= cliff
    jj0, ii0 = np.meshgrid(np.arange(W), np.arange(H))
    for (ax, az, bx, bz) in walls_extra:                          # glass partitions drawn by hand
        t = np.linspace(0, 1, int(np.hypot(bx - ax, bz - az) / (res / 3)) + 2)
        cj = np.floor((ax + (bx - ax) * t - x0) / res).astype(int); ci = np.floor((az + (bz - az) * t - z0) / res).astype(int)
        k = (ci >= 0) & (cj >= 0) & (ci < H) & (cj < W); solid[ci[k], cj[k]] = True

    # 1. outside the walls
    jj, ii = np.meshgrid(np.arange(W), np.arange(H)); xc = x0 + (jj + .5) * res; zc = z0 + (ii + .5) * res
    out = (np.abs(xc) > hx - wall) | (np.abs(zc) > hz - wall)
    solid |= out

    # body radius: the centre of a walker can't come closer than 'body' to anything solid
    r = int(np.ceil(body / res))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]; disk = (xx ** 2 + yy ** 2) * res * res <= body * body
    walked = None
    if oncam is not None and cams is not None:
        # stairs: you physically walked here, so the line between neighbouring camera spots is walkable, whatever
        # the patchy steps in the scan say (railings stay solid wherever you didn't walk)
        from scipy.spatial import cKDTree
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import minimum_spanning_tree
        walked = np.zeros((H, W), bool); xz = cams[:, [0, 2]]
        pairs = np.array(sorted(cKDTree(xz).query_pairs(3.0)))       # the walk = a tree through every camera spot (3 m: blurry turns get dropped)
        if len(pairs):
            dd = np.linalg.norm(xz[pairs[:, 0]] - xz[pairs[:, 1]], axis=1) + 1e-6
            dy = np.abs(cams[pairs[:, 0], 1] - cams[pairs[:, 1], 1])
            cost = dd + 3 * dy                                      # never "walk" across a railing to the other flight
            T = minimum_spanning_tree(coo_matrix((cost, (pairs[:, 0], pairs[:, 1])), shape=(len(xz), len(xz)))).tocoo()
            keep = {(min(a, b), max(a, b)) for a, b in zip(T.row, T.col)}
            edges = [(a, b, w) for (a, b), w, h in zip(pairs, dd, dy) if ((a, b) in keep and h < 0.25 + 0.75 * w) or (w < 0.5 and h < 0.3)]   # no steeper than a stair (~37°)
        else:
            edges = []
        scan_solid = solid.copy()
        def cellof(q):
            return (int(np.clip(np.floor((q[1] - z0) / res), 0, H - 1)), int(np.clip(np.floor((q[0] - x0) / res), 0, W - 1)))
        def detour(a, b, limit):
            # a gap in the walk (blurry frames dropped): go round what the scan shows as solid, if that's short enough
            import heapq
            s0, s1 = cellof(xz[a]), cellof(xz[b]); D = {s0: 0.0}; prev = {}; pq = [(0.0, s0)]
            while pq:
                du, u = heapq.heappop(pq)
                if u == s1:
                    out = [u]
                    while out[-1] in prev: out.append(prev[out[-1]])
                    return out
                if du > limit or du > D.get(u, 1e9):
                    continue
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        v = (u[0] + di, u[1] + dj)
                        if (di or dj) and 0 <= v[0] < H and 0 <= v[1] < W and (not scan_solid[v] or v == s1):
                            nd = du + res * (1.414 if di and dj else 1)
                            if nd < D.get(v, 1e9): D[v] = nd; prev[v] = u; heapq.heappush(pq, (nd + res * np.hypot(v[0] - s1[0], v[1] - s1[1]), v))
            return None
        for a, b, dd in edges:
                cells = detour(a, b, 3 * dd + 1.0) if dd > 0.6 else None
                if cells:
                    for q in cells: walked[q] = True
                    continue
                t = np.linspace(0, 1, int(dd / (res / 3)) + 2)
                cj = np.floor((xz[a, 0] + (xz[b, 0] - xz[a, 0]) * t - x0) / res).astype(int)
                ci = np.floor((xz[a, 1] + (xz[b, 1] - xz[a, 1]) * t - z0) / res).astype(int)
                kk = (ci >= 0) & (cj >= 0) & (ci < H) & (cj < W); walked[ci[kk], cj[kk]] = True
        walked = ndimage.binary_dilation(walked, iterations=1)   # a 30 cm wide strip along the walk
        solid &= ~walked
        solid |= cliff_raw & ~walked                              # off the walk, a big height jump (over a railing to the other flight) is a wall
    blocked = ndimage.binary_dilation(solid, structure=disk)
    if walked is not None:
        blocked &= ~walked

    # 4. reachable from the filming path
    walk = ~blocked
    lab, n = ndimage.label(walk)
    seeds = set()
    if cams is not None:
        cj = np.floor((cams[:, 0] - x0) / res).astype(int); ci = np.floor((cams[:, 2] - z0) / res).astype(int)
        okc = (ci >= 0) & (cj >= 0) & (ci < H) & (cj < W)
        ids = lab[ci[okc], cj[okc]]; ids = ids[ids > 0]
        if len(ids):
            cnt = np.bincount(ids); seeds = {k for k in np.nonzero(cnt)[0] if cnt[k] >= max(3, 0.05 * cnt.max())}
    if not seeds and n:
        sizes = ndimage.sum(walk, lab, range(1, n + 1)); seeds = {1 + int(np.argmax(sizes))}
    reach = np.isin(lab, list(seeds))
    # what the walker can't reach becomes solid too (the space behind a wardrobe), then grow it back
    grid = ~reach
    c = dict(res=res, x0=round(x0, 4), z0=round(z0, 4), w=W, h=H)
    if gm is not None:
        c["ground"] = [round(float(v), 2) for v in gm.ravel()]   # floor height per cell, for arrows on stepped floors
    return c, grid, solid, reach


def start_cell(c, reach):
    d = ndimage.distance_transform_edt(reach); i, j = np.unravel_index(np.argmax(d), d.shape)
    return c["x0"] + (j + .5) * c["res"], c["z0"] + (i + .5) * c["res"], float(d.max() * c["res"])


def picture(g, c, grid, solid, path, cams=None, px=8):
    from PIL import Image, ImageDraw
    H, W = grid.shape; im = np.zeros((H * px, W * px, 3), np.uint8); im[:] = (8, 38, 43)
    p = g["pos"]; m = (g["alpha"] > 0.2) & (p[:, 1] < 2.0); o = np.argsort(p[m, 1])
    u = ((p[m, 0][o] - c["x0"]) / c["res"] * px).astype(int); v = ((p[m, 2][o] - c["z0"]) / c["res"] * px).astype(int)
    ok = (u >= 0) & (v >= 0) & (u < W * px) & (v < H * px)
    im[v[ok], u[ok]] = (g["rgb"][m][o][ok] * 255).astype(np.uint8)
    big = np.kron(grid, np.ones((px, px), bool)); bs = np.kron(solid, np.ones((px, px), bool))
    im[big & ~bs] = (im[big & ~bs] * 0.45 + np.array([235, 80, 80]) * 0.55).astype(np.uint8)    # blocked by body radius / unreachable
    im[bs] = (im[bs] * 0.35 + np.array([247, 195, 70]) * 0.65).astype(np.uint8)                   # solid
    pil = Image.fromarray(im); d = ImageDraw.Draw(pil)
    for xm in range(int(np.ceil(c["x0"])), int(c["x0"] + W * c["res"]) + 1):          # 1 m grid, labelled in metres
        u = (xm - c["x0"]) / c["res"] * px; d.line([u, 0, u, H * px], fill=(70, 110, 110)); d.text((u + 2, 2), f"x{xm}", fill=(200, 230, 225))
    for zm in range(int(np.ceil(c["z0"])), int(c["z0"] + H * c["res"]) + 1):
        v = (zm - c["z0"]) / c["res"] * px; d.line([0, v, W * px, v], fill=(70, 110, 110)); d.text((2, v + 2), f"z{zm}", fill=(200, 230, 225))
    if cams is not None:
        for x, _, z in cams[::3]:
            u2 = (x - c["x0"]) / c["res"] * px; v2 = (z - c["z0"]) / c["res"] * px
            d.ellipse([u2 - 2, v2 - 2, u2 + 2, v2 + 2], fill=(125, 240, 181))
    pil.save(path)


def run(splat, meta, cams=None, out=".", name="room", **kw):
    g = io3d.read_splat(splat); M = json.load(open(meta)); hx, hz = M["half"]
    C = np.load(cams) if cams else None
    c, grid, solid, reach = build(g, hx, hz, C, **kw)
    sx, sz, clear = start_cell(c, reach)
    json.dump(dict(c=c, rle=rle(grid), start=[round(sx, 3), round(sz, 3)]), open(os.path.join(out, name + "_grid.json"), "w"))
    picture(g, c, grid, solid, os.path.join(out, name + "_grid.png"), C)
    print(f"   walls map {c['w']}x{c['h']} cells; walkable {reach.mean()*100:.0f}% of the box; "
          f"start ({sx:.2f}, {sz:.2f}) with {clear:.2f} m clearance")
    return c, grid


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("splat"); ap.add_argument("--meta", required=True); ap.add_argument("--cams"); ap.add_argument("--out", default=".")
    ap.add_argument("--name", default="room"); ap.add_argument("--body", type=float, default=0.18)
    ap.add_argument("--wall", action="append", default=[], help='"x1,z1,x2,z2": a solid line in metres (glass partition)')
    A = ap.parse_args()
    run(A.splat, A.meta, A.cams, A.out, A.name, body=A.body, walls_extra=[tuple(map(float, w.split(","))) for w in A.wall])
