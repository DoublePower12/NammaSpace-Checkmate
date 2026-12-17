"""Put a processed venue into the website: room.html?venue=venue/<slug>.json opens it.

    python deploy.py --site ../../site --name "LHC 101" --dir out/ [--objects out/objects.json]

Copies the cleaned scan, writes the room entry (walls map, start view, filming path, mini-map size, floor plan) and,
once, teaches room.html to open ?venue= links. Everything else in the site (search, Guide me, POI labels, floor plan,
dollhouse, multiplayer) works on the venue the same way it does on our four rooms.
"""
import argparse, json, os, re, shutil, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import io3d

PATCH_MARK = "/* venue mode (pipeline/auto/deploy.py) */"
PATCH = PATCH_MARK + """
const VENUE = new URLSearchParams(location.search).get('venue');
if (VENUE) {
  fetch(VENUE, { cache: 'no-store' }).then(res => res.json()).then(r => { ROOMS.push(r); loadRoom(r); })
    .catch(() => { toast('Could not open ' + VENUE, 6000); loadRoom(ROOMS[startIndex]); });
} else """


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "venue"


def floorplan(g, size, path, W=768):
    """top view in the mini-map's frame: u = (x/size + .5) * W, v = (z/size + .5) * W"""
    from PIL import Image
    p = g["pos"]; c = g["rgb"]; al = g["alpha"]
    m = (p[:, 1] < 1.9) & (p[:, 1] > -0.3) & (al > 0.05)
    p = p[m]; c = c[m]; al = al[m]
    u = ((p[:, 0] / size) + .5) * W; v = ((p[:, 2] / size) + .5) * W
    ok = (u >= 0) & (u < W) & (v >= 0) & (v < W); p = p[ok]; c = c[ok]; al = al[ok]
    idx = v[ok].astype(int) * W + u[ok].astype(int)
    top = np.full(W * W, -9.0); np.maximum.at(top, idx, p[:, 1])
    near = p[:, 1] > top[idx] - 0.25
    acc = np.zeros((W * W, 3)); ws = np.zeros(W * W)
    np.add.at(acc, idx[near], c[near] * al[near, None]); np.add.at(ws, idx[near], al[near])
    img = np.zeros((W * W, 3)); img[:] = (8 / 255, 38 / 255, 43 / 255); hit = ws > 0.15
    img[hit] = acc[hit] / ws[hit, None]
    Image.fromarray((img.reshape(W, W, 3) * 255).clip(0, 255).astype(np.uint8)).save(path)


def ar_room(name, entry, grid, meta, objects=None, riddles=None):
    """The AR page's room file: walk grid, start spot + facing (where filming began), room box, floor plan, places, and
    for each riddle object the exact spot on its visible face where the escape-room piece sits."""
    from collections import deque
    c = grid["c"]; W, H = c["w"], c["h"]; vals = []
    for tok in grid["rle"].strip(",").split(","):
        vals += [int(tok[0])] * int(tok[1:])
    blocked = np.array(vals, bool).reshape(H, W)
    sx, _, sz = entry["start"]; yaw = entry.get("yaw", 0.0)
    heading = (np.degrees(yaw + np.pi) + 360) % 360          # site yaw -> AR heading (degrees, 0 = +z)
    cell = lambda x, z: (int((z - c["z0"]) / c["res"]), int((x - c["x0"]) / c["res"]))
    reach = np.zeros_like(blocked); s0 = cell(sx, sz)
    if 0 <= s0[0] < H and 0 <= s0[1] < W and not blocked[s0]:
        reach[s0] = True; q = deque([s0])
        while q:
            i, j = q.popleft()
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = i + di, j + dj
                if 0 <= a < H and 0 <= b < W and not blocked[a, b] and not reach[a, b]:
                    reach[a, b] = True; q.append((a, b))
    ri, rj = np.nonzero(reach); rx = c["x0"] + (rj + .5) * c["res"]; rz = c["z0"] + (ri + .5) * c["res"]
    riddles = riddles or {}
    pois = []
    for o in (objects or []):
        if o.get("door"):
            continue
        p = dict(name=o["name"], cat=o.get("cat", ""), x=round(o["x"], 3), z=round(o["z"], 3), y=round(min(1.6, o.get("y", 1.2)), 3))
        rd = riddles.get(o["name"]) or o.get("riddle")
        if rd:
            p["riddle"] = rd
            P = np.array(o.get("pts") or [], float).reshape(-1, 3)
            if len(P) >= 10 and len(rx):
                hy = float(np.median(P[:, 1])); band = P[np.abs(P[:, 1] - hy) < 0.25]
                band = band if len(band) > 20 else P
                k = np.argmin((rx - np.median(band[:, 0])) ** 2 + (rz - np.median(band[:, 2])) ** 2); wx, wz = rx[k], rz[k]
                sp = band[np.argsort((band[:, 0] - wx) ** 2 + (band[:, 2] - wz) ** 2)[:30]].mean(0)
                v = np.array([wx - sp[0], wz - sp[2]]); v = v / (np.linalg.norm(v) + 1e-9)
                p["piece"] = dict(x=round(float(sp[0] + v[0] * .06), 3), y=round(float(np.clip(sp[1], .4, 1.8)), 3), z=round(float(sp[2] + v[1] * .06), 3))
            else:
                p["piece"] = dict(x=p["x"], y=1.0, z=p["z"])
        pois.append(p)
    hx, hz = meta["half"]
    return dict(name=name, dims=meta["dims"], grid=dict(c, rle=grid["rle"]),
                start=dict(x=round(sx, 3), z=round(sz, 3), heading_deg=round(float(heading), 1),
                           say="Stand where the filming started and face the way the camera first looked"),
                box=dict(x0=-hx, x1=hx, z0=-hz, z1=hz), plan=dict(img=entry["floorplan"], size=entry["map"]["size"], cx=0, cz=0),
                pois=pois)


def pick_views(views, n=8):
    """Photos for lining up the AR camera: held roughly level, spread out in position and facing."""
    vs = [v for v in views if abs(v.get("pitch", 0)) < 0.35] or views
    if not vs:
        return []
    F = np.array([[v["p"][0], v["p"][2], 1.2 * np.cos(v["yaw"]), 1.2 * np.sin(v["yaw"])] for v in vs])
    pick = [int(np.argmin(np.abs(F[:, :2] - F[:, :2].mean(0)).sum(1)))]
    d = np.linalg.norm(F - F[pick[0]], axis=1)
    while len(pick) < min(n, len(vs)):
        k = int(np.argmax(d)); pick.append(k); d = np.minimum(d, np.linalg.norm(F - F[k], axis=1))
    return [vs[k] for k in pick]


def ar_views(site, slug, d, room, images):
    vj = os.path.join(d, room + "_views.json")
    if not (images and os.path.exists(vj)):
        return []
    import cv2
    out = os.path.join(site, "ar", slug + "_views"); os.makedirs(out, exist_ok=True); res = []
    # 24 well-spread candidates, then the 8 with the most visible detail: a blank wall is impossible to line up
    cand = []
    for v in pick_views(json.load(open(vj)), n=24):
        im = cv2.imread(os.path.join(images, v["name"]))
        if im is None:
            continue
        sm = cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (480, 270))
        cand.append((float((cv2.Canny(sm, 60, 160) > 0).mean()), v, im))
    cand.sort(key=lambda c: -c[0])
    for i, (_, v, im) in enumerate(cand[:8]):
        s = 960 / max(im.shape[:2]); im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        fn = f"v{i + 1:02d}.jpg"; cv2.imwrite(os.path.join(out, fn), im, [cv2.IMWRITE_JPEG_QUALITY, 82])
        res.append(dict(img=f"ar/{slug}_views/{fn}", p=v["p"], yaw=v["yaw"], pitch=v.get("pitch", 0), fov=v["fov"], aspect=v["aspect"]))
    return res


def auto_places(grid):
    """No tagged objects but a stepped floor (stairs, tiered hall): the bottom and the top become places to go to."""
    c = grid["c"]
    if "ground" not in c:
        return []
    W, H = c["w"], c["h"]; flat = []
    for run in grid["rle"].split(","):
        if run:
            flat += [run[0] == "0"] * int(run[1:])
    free = np.array(flat[:W * H], bool).reshape(H, W); gm = np.array(c["ground"]).reshape(H, W)
    if free.sum() < 5:
        return []
    from scipy import ndimage
    clear = ndimage.distance_transform_edt(free)
    out = []
    for label, pick in [("Bottom of the stairs", np.argmin), ("Top of the stairs", np.argmax)]:
        g = np.where(free, gm, np.nan); target = np.nanmin(g) if pick is np.argmin else np.nanmax(g)
        cand = free & (np.abs(gm - target) < 0.15)
        i, j = np.unravel_index(np.argmax(np.where(cand, clear, -1)), cand.shape)   # the roomiest spot at that level
        x = c["x0"] + (j + .5) * c["res"]; z = c["z0"] + (i + .5) * c["res"]; y = float(gm[i, j]) + 1.0
        pts = [v for k in range(6) for v in (x + .1 * np.cos(k), y - .4 + .1 * k, z + .1 * np.sin(k))]
        out.append(dict(name=label, cat="Place", x=round(x, 3), y=round(y, 3), z=round(z, 3), pts=[round(float(v), 3) for v in pts]))
    return out


def best_mesh(d, room):
    """the mesh to use for geometry: the one more of the measured points sit on (2DGS usually)"""
    best, score = None, -1
    for k in ("2dgs", "3dgs"):
        mp = os.path.join(d, f"{room}_mesh_{k}.ply")
        if os.path.exists(mp):
            js = mp.replace(".ply", ".json"); sc = json.load(open(js)).get("within5", 0) if os.path.exists(js) else 0
            if sc > score: best, score = mp, sc
    return best


def mesh_levels(d, room, c, blocked2d, meta):
    mp = best_mesh(d, room)
    if not mp: return None
    try:
        import walls3d
        cams = np.load(os.path.join(d, room + "_cams.npy")) if os.path.exists(os.path.join(d, room + "_cams.npy")) else None
        if cams is None: return None
        feet = np.median(cams[:, 1]) - 1.45                      # phone held ~1.45 m above the floor
        seeds = [(x, y - 1.45, z) for x, y, z in cams[::3]]
        L = walls3d.levels(mp, c, seeds)
        free2d = int((~blocked2d).sum())
        if L["stats"]["cells_walkable"] < 0.5 * free2d:
            print(f"   (mesh walk levels skipped: only {L['stats']['cells_walkable']} walkable cells vs {free2d} on the 2D map)"); return None
        return dict(K=L["K"], lh=L["lh"], lc=L["lc"])
    except Exception as e:
        print("   (mesh walk levels skipped:", e, ")"); return None


def ar_occluder(d, room, site, slug, faces=60_000):
    """a light copy of the mesh without its floors, for AR occlusion (drawn invisibly: it only hides what is behind it)"""
    mp = best_mesh(d, room)
    if not mp: return None
    try:
        import walls3d, mesh_gs
        V, F = walls3d.read_mesh(mp)
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        F = F[n[:, 1] < 0.8]                                     # drop floors and treads: the route lies on them
        used = np.unique(F); rm = -np.ones(len(V), np.int64); rm[used] = np.arange(len(used)); V, F = V[used], rm[F]
        V, F, _ = mesh_gs.simplify(V.astype(np.float32), F, np.zeros((len(V), 3), np.float32), faces)
        out = os.path.join(site, "ar", slug + "_occ.ply"); os.makedirs(os.path.dirname(out), exist_ok=True)
        mesh_gs.write_ply(out, V, F, np.zeros((len(V), 3), np.float32))
        return "ar/" + slug + "_occ.ply"
    except Exception as e:
        print("   (no AR occlusion mesh:", e, ")"); return None


def run(site, name, d, objects=None, room="room", ksplat=True, riddles=None, images=None):
    slug = slugify(name); vd = os.path.join(site, "venue"); os.makedirs(vd, exist_ok=True)
    meta = json.load(open(os.path.join(d, room + "_meta.json")))
    grid = json.load(open(os.path.join(d, room + "_grid.json")))
    if not objects:
        ap_ = auto_places(grid)
        if ap_:
            objects = os.path.join(d, room + "_auto_places.json"); json.dump(ap_, open(objects, "w"))
            print("   places added automatically: " + ", ".join(o["name"] for o in ap_))
    hx, hz = meta["half"]; size = round(2 * max(hx, hz) + 0.6, 3)
    shutil.copy(os.path.join(d, room + ".splat"), os.path.join(vd, slug + ".splat"))
    g = io3d.read_splat(os.path.join(vd, slug + ".splat"))
    scan = slug + ".splat"
    if ksplat and shutil.which("node") and os.path.isdir(os.path.join(HERE, "node_modules", "@mkkellogg")):
        # 16-bit .ksplat: about a quarter smaller, so it loads faster (needs `npm install` in pipeline/auto once)
        r = subprocess.run(["node", os.path.join(HERE, "mkksplat.mjs"), os.path.join(vd, slug + ".splat"), os.path.join(vd, slug + ".ksplat"), "1"],
                           capture_output=True, text=True, cwd=HERE)
        if r.returncode == 0:
            scan = slug + ".ksplat"; os.remove(os.path.join(vd, slug + ".splat"))
        else:
            print("   (ksplat conversion failed, keeping .splat)", r.stderr[-300:])
    floorplan(g, size, os.path.join(vd, slug + "_plan.png"))
    # start where filming started (usually the door), facing the way the phone faced; else the most open spot
    sx, sz = grid["start"]; yaw = 0.0
    c = grid["c"]
    vals = []
    for tok in grid["rle"].strip(",").split(","):
        vals += [int(tok[0])] * int(tok[1:])
    gr = np.array(vals, bool).reshape(c["h"], c["w"])
    for x, z, yw in meta.get("path", [])[:15]:
        j = int((x - c["x0"]) / c["res"]); i = int((z - c["z0"]) / c["res"])
        if 0 <= i < c["h"] and 0 <= j < c["w"] and not gr[i, j]:
            sx, sz, yaw = x, z, yw; break
    entry = dict(name=name, file="venue/" + scan, ceil=meta["dims"]["h"], dims=meta["dims"], video="",
                 floorplan="venue/" + slug + "_plan.png", coverage="", start=[sx, 1.5, sz], yaw=yaw, pitch=-0.1, flip=False,
                 map=dict(centerX=0, centerZ=0, size=size),
                 collision=dict(res=c["res"], x0=c["x0"], z0=c["z0"], w=c["w"], h=c["h"], rle=grid["rle"], solid=grid["rle"], **({"ground": c["ground"]} if "ground" in c else {})),
                 path=meta.get("path", []), views=[], venue=True)
    if objects:
        shutil.copy(objects, os.path.join(vd, slug + "_objects.json")); entry["objects"] = "venue/" + slug + "_objects.json"
    # meshes made by mesh_gs.py (room_mesh_3dgs.ply / room_mesh_2dgs.ply): the viewer's Mesh button shows them
    for k in ("3dgs", "2dgs"):
        mp = os.path.join(d, f"{room}_mesh_{k}.ply")
        if os.path.exists(mp):
            shutil.copy(mp, os.path.join(vd, f"{slug}_mesh_{k}.ply"))
            info = json.load(open(mp.replace(".ply", ".json"))) if os.path.exists(mp.replace(".ply", ".json")) else {}
            entry.setdefault("meshes", {})[k] = dict(file=f"venue/{slug}_mesh_{k}.ply", **{x: info[x] for x in ("faces", "acc_cm", "within5") if x in info})
    # walk levels from the mesh: floors above floors, stairs (the viewer and AR use them when present)
    lv = mesh_levels(d, room, c, gr, meta)
    if lv: entry["collision"].update(lv)
    json.dump(entry, open(os.path.join(vd, slug + ".json"), "w"), separators=(",", ":"))
    # teach room.html the ?venue= link (once)
    rh = os.path.join(site, "room.html"); h = open(rh, encoding="utf-8").read()
    if PATCH_MARK not in h:
        anchor = "if (SRC) {"
        i = h.rindex(anchor)
        h = h[:i] + PATCH + h[i:]
        open(rh, "w", encoding="utf-8").write(h)
    # the AR page's file for this venue (navigation + escape room)
    objs = json.load(open(objects)) if objects else []
    rid = {}
    if riddles:
        import csv
        for r in csv.DictReader(open(riddles, encoding="utf-8")):
            rid[r["name"].strip()] = r["riddle"].strip()
    os.makedirs(os.path.join(site, "ar"), exist_ok=True)
    arj = ar_room(name, entry, grid, meta, objs, rid)
    if lv:
        arj["grid"].update(lv)
        # each place's floor: the highest walk level under it (a place on the mezzanine is reached on the mezzanine)
        K = lv["K"]; lh = np.array(lv["lh"]).reshape(c["h"], c["w"], K) / 100.0
        oy = {o["name"]: o.get("y", 1.0) for o in objs}
        for p_ in arj["pois"]:
            i_, j_ = int((p_["z"] - c["z0"]) / c["res"]), int((p_["x"] - c["x0"]) / c["res"])
            best = None
            for di in range(-6, 7):
                for dj in range(-6, 7):
                    a_, b_ = i_ + di, j_ + dj
                    if 0 <= a_ < c["h"] and 0 <= b_ < c["w"]:
                        for v_ in lh[a_, b_]:
                            if v_ > -90 and v_ <= oy.get(p_["name"], 1.0) + 0.3 and (best is None or v_ > best): best = float(v_)
            if best is not None:
                p_["fy"] = round(best, 2); p_["y"] = round(min(best + 1.6, oy.get(p_["name"], best + 1.2)), 3)
    occ = ar_occluder(d, room, site, slug)                   # AR: real walls and furniture hide the arrows behind them
    if occ: arj["occ"] = occ
    arj["views"] = ar_views(site, slug, d, room, images)       # photos to line the live camera up with
    json.dump(arj, open(os.path.join(site, "ar", slug + ".json"), "w"), separators=(",", ":"))
    # put the venue on the Escape Grid: it fills the next open slot (grid.html reads venue/index.json)
    thumb = "venue/" + slug + "_thumb.jpg"
    try:
        from PIL import Image
        src = os.path.join(site, arj["views"][0]["img"]) if arj.get("views") else os.path.join(d, room + "_top.png")
        im = Image.open(src).convert("RGB"); im.thumbnail((640, 640)); im.save(os.path.join(site, thumb), quality=82)
    except Exception as e:
        print("   (no thumbnail:", e, ")"); thumb = ""
    ip = os.path.join(vd, "index.json"); idx = json.load(open(ip)) if os.path.exists(ip) else []
    idx = [r for r in idx if r.get("slug") != slug] + [dict(slug=slug, key=name, label=name, href="room.html?venue=venue/" + slug + ".json", img=thumb,
           dims=f'{meta["dims"]["w"]:.1f} × {meta["dims"]["d"]:.1f} m', ar="ar.html?room=ar/" + slug + ".json")]
    json.dump(idx, open(ip, "w"), indent=1)
    print(f"   on the Escape Grid as '{name}' (venue/index.json, {len(idx)} venue room(s))")
    print(f"   AR: ar.html?room=ar/{slug}.json  ({len(arj['pois'])} places, {sum('riddle' in p for p in arj['pois'])} riddles)")
    url = f"room.html?venue=venue/{slug}.json"
    print(f"   deployed: {url}  (scan {os.path.getsize(os.path.join(vd, scan))/1e6:.0f} MB)")
    return url


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", required=True); ap.add_argument("--name", required=True); ap.add_argument("--dir", required=True)
    ap.add_argument("--objects", help="places JSON from tag_pois.py (name, cat, x, y, z, pts)")
    ap.add_argument("--riddles", help="CSV with columns name,riddle for the escape room (names as in --objects)")
    ap.add_argument("--room", default="room")
    ap.add_argument("--images", help="the frames folder (work/images): photos for the AR photo-match alignment")
    A = ap.parse_args()
    run(A.site, A.name, A.dir, A.objects, A.room, riddles=A.riddles, images=A.images)
