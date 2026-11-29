#@title Step 3: add a solid floor, ceiling and walls -> site.zip
#@markdown Run after Step 2 (needs room_fixed.splat). Floor and ceiling backing is white; walls take the room's colours. Puts a thin solid layer just behind the real floor,
#@markdown ceiling and 4 walls, coloured from the real room, so holes no longer show black / the outside.
SPACING = 0.05   #@param {type:"number"}
import os, zipfile, numpy as np
from scipy.ndimage import uniform_filter, distance_transform_edt

REC = np.dtype([('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)])
src = 'room_fixed.splat' if os.path.exists('room_fixed.splat') else 'room.splat'
r = np.fromfile(src, dtype=REC)
P = r['p'].astype(np.float64); col = r['c'][:, :3].astype(np.float64); op = r['c'][:, 3] > 100
X, Y, Z = P[:, 0], P[:, 1], P[:, 2]

# ---------- find floor and ceiling heights ----------
mid = op & (Y > 0.3) & (Y < 2.0)
lo0 = np.percentile(P[mid][:, [0, 2]], 1, 0); hi0 = np.percentile(P[mid][:, [0, 2]], 99, 0)
inside = (X > lo0[0] + 0.3) & (X < hi0[0] - 0.3) & (Z > lo0[1] + 0.3) & (Z < hi0[1] - 0.3)
H = Y[op & inside]
hf, ef = np.histogram(H[(H > -0.3) & (H < 0.4)], bins=35, range=(-0.3, 0.4))
y_floor = float(ef[np.argmax(hf)])
hc, ec = np.histogram(H[(H > 2.0) & (H < 4.0)], bins=40, range=(2.0, 4.0))
hc = np.convolve(hc, [1, 2, 1], 'same')
y_ceil = float(ec[np.argmax(hc[8:]) + 8] + 0.05)

# ---------- find the 4 walls (densest layer near each side) ----------
band = op & (Y > y_floor + 0.3) & (Y < y_ceil - 0.3)
def wall_at(v, a, b, side):
    w = v[band & (v > a) & (v < b)]
    h, e = np.histogram(w, bins=max(10, int((b - a) / 0.02)), range=(a, b))
    h = np.convolve(h, [1, 2, 3, 2, 1], 'same')
    k = int(np.argmax(h)); pos = (e[k] + e[k + 1]) / 2
    return pos - 0.03 if side < 0 else pos + 0.03          # sit just behind the real wall
# the outermost layer on each side is the real wall (dense layers further in are furniture)
def edge(v, side):
    p = np.percentile(v[band], 0.5 if side < 0 else 99.5)
    return wall_at(v, p - 0.2, p + 0.4, -1) if side < 0 else wall_at(v, p - 0.4, p + 0.2, +1)
x_min, x_max, z_min, z_max = edge(X, -1), edge(X, 1), edge(Z, -1), edge(Z, 1)
print('Room box: x %.2f..%.2f  z %.2f..%.2f  floor %.2f  ceiling %.2f  (%.1f m x %.1f m x %.1f m)'
      % (x_min, x_max, z_min, z_max, y_floor, y_ceil, x_max - x_min, z_max - z_min, y_ceil - y_floor))

# ---------- build one solid layer, coloured from the real surface next to it ----------
def layer(name, near, u, v, u0, u1, v0, v1, make_pos, scale, color=None):
    nu = int((u1 - u0) / SPACING) + 1; nv = int((v1 - v0) / SPACING) + 1
    iu = ((u[near] - u0) / SPACING).astype(int).clip(0, nu - 1)
    iv = ((v[near] - v0) / SPACING).astype(int).clip(0, nv - 1)
    cnt = np.zeros((nv, nu)); np.add.at(cnt, (iv, iu), 1)
    cs = np.zeros((nv, nu, 3))
    for k in range(3):
        np.add.at(cs[:, :, k], (iv, iu), col[near, k])
    w = uniform_filter(cnt, 9)
    avg = np.stack([uniform_filter(cs[:, :, k], 9) for k in range(3)], 2) / np.maximum(w, 1e-6)[:, :, None]
    known = w > 0.05
    if known.any():
        _, (ii, jj) = distance_transform_edt(~known, return_indices=True)
        avg = avg[ii, jj]
    else:
        avg[:] = 200
    vv, uu = np.mgrid[0:nv, 0:nu]
    uu = uu.ravel(); vv = vv.ravel()
    out = np.zeros(len(uu), dtype=REC)
    out['p'] = make_pos(u0 + (uu + 0.5) * SPACING, v0 + (vv + 0.5) * SPACING)
    out['s'] = scale
    out['c'][:, :3] = color if color is not None else np.clip(avg[vv, uu], 0, 255).astype(np.uint8)
    out['c'][:, 3] = 255
    out['q'] = [255, 128, 128, 128]
    print('%-8s %6d splats' % (name, len(out)))
    return out

s = SPACING * 0.8; t = 0.004
WHITE = [236, 234, 228]   # floor and ceiling backing: white wherever the scan is not clear
parts = [
    layer('Floor', op & (np.abs(Y - y_floor) < 0.12), X, Z, x_min, x_max, z_min, z_max,
          lambda a, b: np.stack([a, np.full_like(a, y_floor - 0.02), b], 1), [s, t, s], WHITE),
    layer('Ceiling', op & (np.abs(Y - y_ceil) < 0.25), X, Z, x_min, x_max, z_min, z_max,
          lambda a, b: np.stack([a, np.full_like(a, y_ceil), b], 1), [s, t, s], WHITE),
    layer('Wall W', op & (np.abs(X - x_min) < 0.3), Z, Y, z_min, z_max, y_floor, y_ceil,
          lambda a, b: np.stack([np.full_like(a, x_min), b, a], 1), [t, s, s]),
    layer('Wall E', op & (np.abs(X - x_max) < 0.3), Z, Y, z_min, z_max, y_floor, y_ceil,
          lambda a, b: np.stack([np.full_like(a, x_max), b, a], 1), [t, s, s]),
    layer('Wall N', op & (np.abs(Z - z_min) < 0.3), X, Y, x_min, x_max, y_floor, y_ceil,
          lambda a, b: np.stack([a, b, np.full_like(a, z_min)], 1), [s, s, t]),
    layer('Wall S', op & (np.abs(Z - z_max) < 0.3), X, Y, x_min, x_max, y_floor, y_ceil,
          lambda a, b: np.stack([a, b, np.full_like(a, z_max)], 1), [s, s, t]),
]
# drop the real splats that stick out beyond the new box (junk outside the room)
keep = (X > x_min - 0.12) & (X < x_max + 0.12) & (Z > z_min - 0.12) & (Z < z_max + 0.12) \
       & (Y > y_floor - 0.06) & (Y < y_ceil + 0.08)
print('Removed {:,} splats outside the box'.format(int((~keep).sum())))
allr = np.concatenate(parts + [r[keep]])
allr.tofile('room_boxed.splat')
print('SAVED room_boxed.splat (%.0f MB)' % (os.path.getsize('room_boxed.splat') / 1e6))

# dollhouse view: same room without the ceiling, lighter, seen from above
dm = (allr['p'][:, 1] < y_ceil - 0.3) & (allr['c'][:, 3] > 60)
didx = np.nonzero(dm)[0]
if len(didx) > 700000:
    didx = np.sort(np.random.default_rng(1).choice(didx, 700000, replace=False))
dh = allr[didx].copy()
dh['s'] *= 1.15                                  # slightly bigger splats hide the thinning
dh.tofile('dollhouse.splat')
print('SAVED dollhouse.splat (%.0f MB)' % (os.path.getsize('dollhouse.splat') / 1e6))

VIEWER_FILE = 'room.html' if os.path.exists('room.html') else 'index.html'
if os.path.exists(VIEWER_FILE):
    import re, json
    W_, D_, H_ = x_max - x_min - 0.06, z_max - z_min - 0.06, y_ceil - y_floor
    html = open(VIEWER_FILE, encoding='utf-8').read()
    html = re.sub(r"file: 'room\.splat',(?: dollhouse: '[^']*', ceil: [0-9.]+,(?: dims: \{[^}]*\},)?)?",
                  "file: 'room.splat', dollhouse: 'dollhouse.splat', ceil: %.2f, dims: { w: %.2f, d: %.2f, h: %.2f }," % (H_, W_, D_, H_), html, count=1)
    open(VIEWER_FILE, 'w', encoding='utf-8').write(html)
    if os.path.exists('room.json'):
        rj = json.load(open('room.json'))
        rj['dims'] = dict(w=round(W_, 2), d=round(D_, 2), h=round(H_, 2), x0=round(x_min + 0.03, 3), x1=round(x_max - 0.03, 3), z0=round(z_min + 0.03, 3), z1=round(z_max - 0.03, 3))
        rj['splats'] = int(len(allr))
        json.dump(rj, open('room.json', 'w'))
    print('Room: %.1f m wide x %.1f m deep x %.1f m high (%.1f m2)' % (W_, D_, H_, W_ * D_))
    old_entries = {}
    if os.path.exists('site.zip'):
        with zipfile.ZipFile('site.zip') as z:
            for n in z.namelist():
                if n not in (VIEWER_FILE, 'room.splat', 'dollhouse.splat', 'room.json'):
                    old_entries[n] = z.read(n)
    with zipfile.ZipFile('site.zip', 'w', zipfile.ZIP_STORED) as z:
        z.write(VIEWER_FILE, VIEWER_FILE)
        if os.path.exists('room.json'):
            z.write('room.json', 'room.json')
        z.write('room_boxed.splat', 'room.splat')
        z.write('dollhouse.splat', 'dollhouse.splat')
        for n, data in old_entries.items():
            z.writestr(n, data)
        if 'floorplan.png' not in old_entries and os.path.exists('floorplan.png'):
            z.write('floorplan.png', 'floorplan.png')
    print('site.zip updated: solid floor, ceiling and walls + dollhouse view')
    try:
        from google.colab import files
        files.download('site.zip')
    except Exception:
        pass
