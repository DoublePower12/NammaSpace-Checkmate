"""
tag_pois.py - tag objects (POIs) in a Gaussian-splat room scan.  Team CheckMate, Namma Space.

No AI is used: you pick each object by hand, and the script grows its 3D shape from the
scan's own splats (colour + position), then writes the objects<n>.json the website reads.

Step 1 - make a top-down map with a 0.5 m grid, to read off each object's x and z:
    python tag_pois.py map  room.splat  --out room_map.png

Step 2 - write a CSV, one object per line (header required):
    name,category,x,z,y,riddle
    Guitar,Music,-2.53,1.94,0.7,Six strings and no voice of my own...
    Bed,Furniture,-0.38,0.20,,
    Door,Door,1.30,-2.35,,EXIT
  y (seed height in metres) is optional: leave it empty and the script uses the median height
  of the splats under (x, z).  riddle is optional: empty = plain POI, EXIT = the room's door.
  Optional extra columns: maxR (grow radius, m), tol (colour tolerance, 0-255).

Step 3 - grow the shapes and write the JSON (+ a preview image to check them):
    python tag_pois.py tag  room.splat  pois.csv  --out objects4.json  --preview check.png
"""
import argparse, csv, json, sys
from collections import deque
import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw

DT = np.dtype([("p", "<f4", 3), ("s", "<f4", 3), ("c", "u1", 4), ("r", "u1", 4)])
VOX = 0.05            # voxel size used for growing (5 cm)
SEED_R = 0.35         # seed voxels are those within this distance of the picked point
MAX_PTS = 2500        # cap stored points per object (keeps the JSON small)

def read_splat(path):
    return np.fromfile(path, dtype=DT)

# ---------- region growing over 5 cm voxels ----------
def region_grow(p, col, al, seed, tol=60, maxR=0.8, amin=0.15, ymin=0.12, ymax=2.5):
    """Flood-fill neighbouring voxels whose mean colour stays within `tol` of the region's mean,
    never further than maxR (horizontally) from the seed. Returns indices of splats in the region."""
    sx, sy, sz = seed
    m = ((al > amin) & (np.hypot(p[:, 0] - sx, p[:, 2] - sz) < maxR + 0.1)
         & (p[:, 1] > ymin) & (p[:, 1] < ymax) & (np.abs(p[:, 1] - sy) < maxR + 0.4))
    idx = np.nonzero(m)[0]
    if len(idx) == 0:
        return idx
    key = np.floor(p[idx] / VOX).astype(np.int64)
    uk, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    n = len(uk)
    csum = np.zeros((n, 3)); np.add.at(csum, inv, col[idx]); cnt = np.bincount(inv, minlength=n)
    cmean = csum / cnt[:, None]
    cen = (uk + 0.5) * VOX
    lut = {tuple(k): i for i, k in enumerate(uk)}
    d = np.linalg.norm(cen - np.array(seed), axis=1)
    s0 = list(np.nonzero(d < SEED_R)[0]) or [int(np.argmin(d))]
    seen = np.zeros(n, bool); seen[s0] = True; dq = deque(s0)
    rsum = cmean[s0].sum(0); rn = len(s0)
    offs = [(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) if (a, b, c) != (0, 0, 0)]
    while dq:
        k = uk[dq.popleft()]
        for o in offs:
            j = lut.get((k[0] + o[0], k[1] + o[1], k[2] + o[2]))
            if j is None or seen[j]:
                continue
            if np.hypot(cen[j, 0] - sx, cen[j, 2] - sz) > maxR:
                continue
            if np.linalg.norm(cmean[j] - rsum / rn) > tol:
                continue
            seen[j] = True; dq.append(j); rsum += cmean[j]; rn += 1
    return idx[seen[inv]]

def keep_main_blob(pts):
    """Drop stray specks: keep the largest connected blob of 5 cm voxels (and blobs >= 15% of it)."""
    if len(pts) < 30:
        return pts
    v = np.floor(pts / VOX).astype(int); v -= v.min(0)
    G = np.zeros(v.max(0) + 1, bool); G[tuple(v.T)] = True
    lab, _ = ndimage.label(G, structure=np.ones((3, 3, 3)))
    L = lab[tuple(v.T)]; c = np.bincount(L); c[0] = 0
    return pts[c[L] >= max(0.15 * c.max(), 20)]

# ---------- top-down picture ----------
def bounds(p, al):
    q = p[(al > 0.3) & (p[:, 1] > 0.1) & (p[:, 1] < 2.0)]
    lo, hi = np.percentile(q[:, [0, 2]], 1, axis=0), np.percentile(q[:, [0, 2]], 99, axis=0)
    c = (lo + hi) / 2; size = float((hi - lo).max()) + 1.0
    return float(c[0]), float(c[1]), size

def topdown(a, cx, cz, size, W=900):
    p = a["p"]; col = a["c"]
    m = (p[:, 1] < 1.9) & (p[:, 1] > -0.3) & (col[:, 3] > 40)
    p = p[m]; col = col[m]; o = np.argsort(p[:, 1]); p = p[o]; col = col[o]   # higher splats drawn last
    u = ((p[:, 0] - cx) / size + 0.5) * W; v = ((p[:, 2] - cz) / size + 0.5) * W
    ok = (u >= 0) & (u < W) & (v >= 0) & (v < W)
    img = np.zeros((W, W, 3), np.uint8); img[:] = (12, 30, 34)
    ui, vi, cc = u[ok].astype(int), v[ok].astype(int), col[ok, :3]
    dot = 1 if ok.sum() > 400000 else 2          # sparse scans: draw each splat 2x2 px so the map is readable
    for dy in range(dot):
        for dx in range(dot):
            img.reshape(-1, 3)[np.minimum(vi + dy, W - 1) * W + np.minimum(ui + dx, W - 1)] = cc
    return Image.fromarray(img)

def to_px(x, z, cx, cz, size, W):
    return ((x - cx) / size + 0.5) * W, ((z - cz) / size + 0.5) * W

def draw_grid(im, cx, cz, size):
    W = im.width; dr = ImageDraw.Draw(im)
    for t in np.arange(np.floor((cx - size / 2) * 2) / 2, cx + size / 2, 0.5):
        x, _ = to_px(t, cz, cx, cz, size, W); major = abs(t - round(t)) < 1e-6
        dr.line([(x, 0), (x, W)], fill=(90, 160, 150) if major else (45, 80, 78))
        if major: dr.text((x + 2, 2), f"x={t:.0f}", fill=(200, 255, 240))
    for t in np.arange(np.floor((cz - size / 2) * 2) / 2, cz + size / 2, 0.5):
        _, y = to_px(cx, t, cx, cz, size, W); major = abs(t - round(t)) < 1e-6
        dr.line([(0, y), (W, y)], fill=(90, 160, 150) if major else (45, 80, 78))
        if major: dr.text((2, y + 2), f"z={t:.0f}", fill=(200, 255, 240))
    return dr

# ---------- commands ----------
def cmd_map(args):
    a = read_splat(args.splat); cx, cz, size = bounds(a["p"], a["c"][:, 3] / 255)
    im = topdown(a, cx, cz, size); draw_grid(im, cx, cz, size)
    im.save(args.out)
    print(f"saved {args.out}  (centre x={cx:.2f}, z={cz:.2f}; {size:.1f} m across; grid lines every 0.5 m)")

def read_csv(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not (r.get("name") or "").strip():
                continue
            num = lambda k: float(r[k]) if (r.get(k) or "").strip() else None
            rows.append(dict(name=r["name"].strip(), cat=(r.get("category") or "Object").strip(),
                             x=num("x"), z=num("z"), y=num("y"), riddle=(r.get("riddle") or "").strip(),
                             maxR=num("maxR"), tol=num("tol")))
    return rows

def cmd_tag(args):
    a = read_splat(args.splat); p = a["p"]
    col = a["c"][:, :3].astype(float); al = a["c"][:, 3] / 255
    rng = np.random.default_rng(0); objs = []; report = []
    for r in read_csv(args.csv):
        x, z = r["x"], r["z"]
        if r["cat"] == "Door" or r["riddle"] == "EXIT":
            pts = np.zeros((0, 3)); y = r["y"] or 1.1; found = 0   # doors are a marker only
        else:
            near = (np.hypot(p[:, 0] - x, p[:, 2] - z) < 0.3) & (al > args.amin) & (p[:, 1] > 0.08) & (p[:, 1] < 2.4)
            y = r["y"] if r["y"] is not None else (float(np.median(p[near, 1])) if near.sum() > 10 else 1.0)
            maxR = r["maxR"] or (1.2 if r["cat"] == "Furniture" else 0.8)
            ids = region_grow(p, col, al, (x, y, z), tol=r["tol"] or 60, maxR=maxR, amin=args.amin)
            pts = keep_main_blob(p[ids]) if len(ids) >= 30 else np.zeros((0, 3))
            if len(pts) < 30: pts = np.zeros((0, 3))
            found = len(pts)
            if len(pts) > MAX_PTS: pts = pts[rng.choice(len(pts), MAX_PTS, replace=False)]
        pts = pts.round(3)
        top = float(np.percentile(pts[:, 1], 95)) + 0.15 if len(pts) else y + 0.3   # label sits just above the object
        o = dict(name=r["name"], cat=r["cat"],
                 x=round(float(pts[:, 0].mean()) if len(pts) else x, 3), y=round(min(top, 2.3), 3),
                 z=round(float(pts[:, 2].mean()) if len(pts) else z, 3), pts=pts.ravel().tolist())
        if r["riddle"] == "EXIT" or r["cat"] == "Door": o["door"] = True
        elif r["riddle"]: o["riddle"] = r["riddle"]
        objs.append(o); report.append((r["name"], found, o.get("door", False)))
    with open(args.out, "w") as f:
        json.dump(objs, f, separators=(",", ":"))
    for name, n, door in report:
        flag = "   (door marker)" if door else "" if n else "   <- no shape found: check x/z, or set y / maxR / tol"
        print(f"  {name:22s} {n:6d} splats{flag}")
    print(f"wrote {len(objs)} objects to {args.out}  ({sum(1 for o in objs if 'riddle' in o)} clues, "
          f"{sum(1 for o in objs if o.get('door'))} door)")
    if args.preview:
        cx, cz, size = bounds(p, al); im = topdown(a, cx, cz, size)
        im = Image.fromarray((np.asarray(im) * 0.4).astype(np.uint8))   # dim the scan so object colours stand out
        dr = draw_grid(im, cx, cz, size); W = im.width
        for i, o in enumerate(objs):
            hue = [(255, 90, 90), (90, 220, 120), (90, 160, 255), (255, 200, 60), (220, 110, 255), (60, 230, 230)][i % 6]
            q = np.array(o["pts"]).reshape(-1, 3)
            for qx, qz in q[:, [0, 2]][::3]:
                u, v = to_px(qx, qz, cx, cz, size, W); dr.rectangle([u, v, u + 1, v + 1], fill=hue)
            u, v = to_px(o["x"], o["z"], cx, cz, size, W)
            dr.ellipse([u - 4, v - 4, u + 4, v + 4], outline=(255, 255, 255))
            dr.text((u + 6, v - 6), o["name"] + (" *" if "riddle" in o else ""), fill=(255, 255, 255))
        im.save(args.preview); print(f"preview: {args.preview}  (* = clue)")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Tag POIs in a .splat room scan (no AI; hand-picked seeds + region growing).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("map", help="top-down picture with a 0.5 m grid"); m.add_argument("splat"); m.add_argument("--out", default="room_map.png")
    t = sub.add_parser("tag", help="grow object shapes and write objects.json")
    t.add_argument("splat"); t.add_argument("csv"); t.add_argument("--out", default="objects.json")
    t.add_argument("--preview", help="save a top-down image with every tagged object drawn on it")
    t.add_argument("--amin", type=float, default=0.15, help="ignore splats fainter than this opacity (0-1)")
    args = ap.parse_args()
    {"map": cmd_map, "tag": cmd_tag}[args.cmd](args)
