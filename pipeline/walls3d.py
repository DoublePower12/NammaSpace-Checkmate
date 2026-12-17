"""Walkable floors from the mesh, on several levels (stairs, landings, a mezzanine over a lower floor, tiered seating).

The 2D walls map (walls.py) keeps ONE floor height per 10 cm cell, so a floor above another floor cannot exist in it.
Here every cell can hold up to K floor levels found on the mesh:
  1. mesh faces that face up (within 35 deg of vertical) are floor; every face is a possible obstacle
  2. per cell, the floor heights are grouped into levels (gaps over 12 cm split them)
  3. a level is walkable if nothing sits between 25 cm and 1.8 m above it in the cell (no table top, no handrail)
  4. it is 'clear' (good for routes) if nothing sits 45 cm - 1.8 m above it within 20 cm around (keeps routes off walls)
  5. small holes in the floor are filled from the neighbours; only levels you can walk to from where the filming
     happened are kept (steps of at most 30 cm between neighbouring cells). Table tops and shelves drop out here.
Output (added to the venue's collision map and the AR room file):
  K: levels per cell, lh: heights in cm per (cell, level) (-9999 = none), lc: 1 if clear
"""
import json, math
import numpy as np

STEP = 0.30          # biggest step up/down between neighbouring cells (stairs: 15-20 cm risers)
HEAD = 1.80          # headroom needed
KNEE = 0.25          # obstacles lower than this above the floor are part of the floor (rugs, the next tread)


def read_mesh(path):
    raw = open(path, "rb").read(); i = raw.index(b"end_header\n") + 11; hdr = raw[:i].decode()
    nv = int(hdr.split("element vertex ")[1].split()[0]); nf = int(hdr.split("element face ")[1].split()[0])
    props = [l.split()[-1] for l in hdr.split("element vertex")[1].split("element face")[0].splitlines() if l.startswith("property")]
    dt = [(p, "<f4") if p in ("x", "y", "z", "nx", "ny", "nz") else (p, "u1") for p in props]
    v = np.frombuffer(raw[i:i + nv * np.dtype(dt).itemsize], dtype=dt)
    f = np.frombuffer(raw[i + nv * np.dtype(dt).itemsize:], dtype=[("n", "u1"), ("i", "<i4", (3,))], count=nf)["i"]
    return np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64), f.astype(np.int64)


def surface_points(V, F, spacing=0.03):
    """points spread over every face (vertices, centres, and extra points on big faces) + whether the face is floor-like"""
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    n = np.cross(B - A, C - A); area = np.linalg.norm(n, axis=1) / 2; n /= (2 * area[:, None] + 1e-12)
    up = n[:, 1] > math.cos(math.radians(35))       # faces pointing UP (mesh normals point into free space)
    pts, fl = [(A + B + C) / 3], [up]
    k = np.ceil(area / (spacing ** 2)).astype(int)
    big = np.nonzero(k > 1)[0]
    if len(big):
        rep = np.repeat(big, np.minimum(k[big], 50)); r = np.random.default_rng(0).random((len(rep), 2))
        r = np.where(r.sum(1, keepdims=True) > 1, 1 - r, r)
        pts.append(A[rep] + r[:, :1] * (B[rep] - A[rep]) + r[:, 1:] * (C[rep] - A[rep])); fl.append(up[rep])
    return np.concatenate(pts), np.concatenate(fl)


def levels(mesh_path, c, seeds, K=4, log=print):
    """c: the walls grid frame (x0, z0, res, w, h). seeds: [(x, y_floor_guess, z)] spots known to be walkable
    (the filming path, camera height minus ~1.5 m). Returns dict(K, lh, lc, stats)."""
    V, F = read_mesh(mesh_path)
    P, up = surface_points(V, F)
    W, H, res = c["w"], c["h"], c["res"]
    j = np.floor((P[:, 0] - c["x0"]) / res).astype(int); i = np.floor((P[:, 2] - c["z0"]) / res).astype(int)
    ok = (i >= 0) & (i < H) & (j >= 0) & (j < W); P, up, i, j = P[ok], up[ok], i[ok], j[ok]
    cell = i * W + j
    order = np.argsort(cell, kind="stable"); cell, P, up = cell[order], P[order], up[order]
    starts = np.searchsorted(cell, np.arange(W * H)); ends = np.searchsorted(cell, np.arange(W * H), side="right")
    lh = np.full((W * H, K), np.nan)
    for q in range(W * H):
        a, b = starts[q], ends[q]
        if b - a == 0: continue
        y = P[a:b, 1]; fy = np.sort(y[up[a:b]])
        if len(fy) == 0: continue
        groups = np.split(fy, np.nonzero(np.diff(fy) > 0.08)[0] + 1)
        cand = [float(np.median(g)) for g in groups if len(g) >= 2]
        good = []
        for h in cand:                                         # headroom in this cell
            if not np.any((y > h + KNEE) & (y < h + HEAD)): good.append(h)
        good = good[-K:]                                        # if more than K, keep the top ones
        lh[q, :len(good)] = good
    lh = lh.reshape(H, W, K)
    # fill small holes: a cell with no level, but most neighbours agree on one
    for _ in range(2):
        add = []
        for ii in range(1, H - 1):
            for jj in range(1, W - 1):
                if not np.isnan(lh[ii, jj, 0]): continue
                nb = lh[ii - 1:ii + 2, jj - 1:jj + 2].reshape(-1); nb = nb[~np.isnan(nb)]
                if len(nb) < 5: continue
                m = np.median(nb); close = nb[np.abs(nb - m) < 0.06]
                if len(close) >= 5: add.append((ii, jj, float(np.median(close))))
        for ii, jj, h in add: lh[ii, jj, 0] = h
    # reachable from the seeds (filming path), moving between neighbouring cells with steps <= STEP
    from collections import deque
    reach = np.zeros((H, W, K), bool); q = deque()
    for x, yf, z in seeds:
        ii, jj = int((z - c["z0"]) / res), int((x - c["x0"]) / res)
        if not (0 <= ii < H and 0 <= jj < W): continue
        hs = lh[ii, jj]; okk = ~np.isnan(hs)
        if not okk.any(): continue
        k = int(np.nanargmin(np.where(okk, np.abs(hs - yf), np.nan)))
        if abs(hs[k] - yf) < 0.6 and not reach[ii, jj, k]: reach[ii, jj, k] = True; q.append((ii, jj, k))
    while q:
        ii, jj, k = q.popleft(); h = lh[ii, jj, k]
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                a, b = ii + di, jj + dj
                if (di or dj) and 0 <= a < H and 0 <= b < W:
                    for k2 in range(K):
                        h2 = lh[a, b, k2]
                        if not np.isnan(h2) and abs(h2 - h) <= STEP and not reach[a, b, k2]:
                            reach[a, b, k2] = True; q.append((a, b, k2))
    lh[~reach] = np.nan
    # 'clear': nothing at body height within 2 cells (20 cm) of the level
    clear = np.zeros((H, W, K), bool)
    for ii in range(H):
        for jj in range(W):
            for k in range(K):
                h = lh[ii, jj, k]
                if np.isnan(h): continue
                bad = False
                for di in range(-2, 3):
                    for dj in range(-2, 3):
                        a, b = ii + di, jj + dj
                        if di * di + dj * dj > 5: continue
                        if not (0 <= a < H and 0 <= b < W): bad = True; break
                        qq = a * W + b; y = P[starts[qq]:ends[qq], 1]
                        if np.any((y > h + 0.45) & (y < h + HEAD)): bad = True; break
                        if not np.any(np.abs(lh[a, b] - h) <= STEP): bad = True; break     # an edge / drop next to it
                    if bad: break
                clear[ii, jj, k] = not bad
    n_lv = (~np.isnan(lh)).sum(-1)
    stats = dict(cells_walkable=int((n_lv > 0).sum()), cells_multi=int((n_lv > 1).sum()), clear=int(clear.sum()),
                 height_range=[round(float(np.nanmin(lh)), 2), round(float(np.nanmax(lh)), 2)] if (n_lv > 0).any() else None)
    log(f"   walk levels from the mesh: {stats['cells_walkable']} walkable cells, {stats['cells_multi']} with a floor above another, "
        f"heights {stats['height_range']} m")
    out_h = np.where(np.isnan(lh), -9999, np.round(lh * 100)).astype(int)
    return dict(K=K, lh=out_h.reshape(-1).tolist(), lc=clear.astype(int).reshape(-1).tolist(), stats=stats)


def route(L, c, a, b):
    """test helper: A* over (cell, level) from point a=(x,y,z) to b; returns [(x, h, z)] or None"""
    import heapq
    K, W, H, res = L["K"], c["w"], c["h"], c["res"]
    lh = np.array(L["lh"]).reshape(H, W, K) / 100.0; lh[lh < -90] = np.nan; lc = np.array(L["lc"]).reshape(H, W, K).astype(bool)
    def node(p):
        ii, jj = int((p[2] - c["z0"]) / res), int((p[0] - c["x0"]) / res); hs = lh[ii, jj]
        if np.all(np.isnan(hs)): return None
        return (ii, jj, int(np.nanargmin(np.abs(hs - p[1]))))
    s, t = node(a), node(b)
    if s is None or t is None: return None
    D = {s: 0}; came = {}; pq = [(0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == t: break
        if d > D[u]: continue
        ii, jj, k = u; h = lh[u]
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                aa, bb = ii + di, jj + dj
                if not (di or dj) or not (0 <= aa < H and 0 <= bb < W): continue
                for k2 in range(K):
                    h2 = lh[aa, bb, k2]
                    if np.isnan(h2) or abs(h2 - h) > STEP or not (lc[aa, bb, k2] or (aa, bb, k2) == t): continue
                    v = (aa, bb, k2); nd = d + math.hypot(di, dj) * res + abs(h2 - h)
                    if nd < D.get(v, 1e9): D[v] = nd; came[v] = u; heapq.heappush(pq, (nd, v))
    if t not in D: return None
    out = [t]
    while out[-1] != s: out.append(came[out[-1]])
    return [(c["x0"] + (j_ + .5) * res, float(lh[i_, j_, k_]), c["z0"] + (i_ + .5) * res) for i_, j_, k_ in out[::-1]]
