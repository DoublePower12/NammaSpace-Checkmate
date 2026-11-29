#@title Step 3: level the room, set the start view, add walls (collision) -> site.zip
#@markdown Needs in the Files panel: **room.splat** (from Step 1), the **zip you trained in Brush** (room5_data.zip,
#@markdown or just its transforms.json) and **namma_web.zip** (the website pages).
#@markdown With the Brush zip, the Real-vs-3D photos are added automatically.
EYE_HEIGHT = 1.5   #@param {type:"number"}
PHONE_HEIGHT = 1.35  #@param {type:"number"}
STAY_NEAR_PATH = 1.2  #@param {type:"number"}
#@markdown STAY_NEAR_PATH = visitors can only walk this many metres from where the phone went while filming (sharpest views). 0 = off.
#@markdown PHONE_HEIGHT = how high you held the phone while filming (metres). Sets the real-world scale.

import os, glob, json, re, zipfile, base64, io
import numpy as np

# ---------- 0. find the inputs ----------
def find_viewer():
    for f in glob.glob('web/room.html') + glob.glob('*') + glob.glob('/*.html') + glob.glob('/*.txt'):
        if os.path.isfile(f) and os.path.getsize(f) < 5_000_000:
            try:
                t = open(f, encoding='utf-8', errors='ignore').read()
            except Exception:
                continue
            if t.lstrip().lower().startswith('<!doctype html') and '<title>Namma Space Explorer</title>' in t and 'function blockedAt' not in t:
                return f, t
    return None, None

SPLAT_IN = 'room.splat'
if not os.path.exists(SPLAT_IN):
    c = [f for f in glob.glob('*.splat') + glob.glob('/*.splat') if 'fixed' not in f]
    if not c:
        raise SystemExit('ERROR: no .splat file found. Run Step 1 or upload room.splat.')
    SPLAT_IN = max(c, key=os.path.getsize)
# the website pages (namma_web.zip): unpack once
for zf in glob.glob('*.zip') + glob.glob('/*.zip'):
    try:
        with zipfile.ZipFile(zf) as z:
            names = [os.path.basename(n) for n in z.namelist()]
            if 'room.html' in names and 'plan.html' in names:
                os.makedirs('web', exist_ok=True)
                for n in z.namelist():
                    if n.endswith('.html'):
                        open('web/' + os.path.basename(n), 'wb').write(z.read(n))
                print('Website pages from', zf)
    except Exception:
        pass
# the Brush zip (has the photos + transforms.json): unpack it once
for zf in glob.glob('*.zip') + glob.glob('/*.zip'):
    if os.path.basename(zf) == 'site.zip' or os.path.exists('zipdata/processed/transforms.json'):
        continue
    try:
        with zipfile.ZipFile(zf) as z:
            if any(n.endswith('transforms.json') for n in z.namelist()):
                z.extractall('zipdata'); print('Unpacked', zf)
    except Exception:
        pass
TJ = None
for f in glob.glob('zipdata/**/transforms.json', recursive=True) + glob.glob('transforms*.json') + glob.glob('/transforms*.json') + glob.glob('**/transforms.json', recursive=True):
    TJ = f
    break
if TJ is None:
    raise SystemExit('ERROR: transforms.json not found. Upload it (it is inside processed/ in your Brush zip).')
VIEWER, HTML = find_viewer()
if VIEWER is None:
    raise SystemExit('ERROR: viewer not found. Upload index.html / doc.html (the Namma Space Explorer file).')
print('SPLAT: %s  CAMERAS: %s  VIEWER: %s' % (SPLAT_IN, TJ, VIEWER))

# ---------- 1. load ----------
REC = np.dtype([('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)])
r = np.fromfile(SPLAT_IN, dtype=REC)
P = r['p'].astype(np.float64)
alpha = r['c'][:, 3] / 255.0
TJD = json.load(open(TJ))
def _num(fr):
    d = re.findall(r'\d+', os.path.basename(fr['file_path']))
    return int(d[-1]) if d else 0
FRAMES = sorted(TJD['frames'], key=_num)          # in filming order
M = np.array([fr['transform_matrix'] for fr in FRAMES], dtype=np.float64)
C = M[:, :3, 3]
FWD = -M[:, :3, 2]
print('SPLATS: {:,}   CAMERA POSITIONS: {}'.format(len(r), len(C)))

# ---------- 2. find the floor (plane fit under the cameras) ----------
up = M[:, :3, 1].mean(0); up /= np.linalg.norm(up)
Q = P[alpha > 0.5]
h = Q @ up
ch = np.median(C @ up)
below = h[h < ch - 0.3]
# floor = strongest layer below the cameras, ignoring mirror reflections far underneath
lim = ch - 0.7 * (ch - np.percentile(below, 5))
win = below[below > lim]
hist, edges = np.histogram(win, bins=60)
hist = np.convolve(hist, [1, 2, 3, 2, 1], 'same')
k = int(np.argmax(hist))
fl = (edges[k] + edges[k + 1]) / 2
for _ in range(3):
    band = Q[np.abs(Q @ up - fl) < 0.25 * (ch - fl) / 3.0 + 0.05]
    cen = band.mean(0)
    n = np.linalg.svd(band - cen, full_matrices=False)[2][2]
    if n @ up < 0:
        n = -n
    up, fl = n, cen @ n
S = PHONE_HEIGHT / np.median(C @ up - fl)
print('FLOOR FOUND. Scale: %.3f m per unit' % S)

# ---------- 3. align walls with the x/z axes ----------
e1 = np.cross(up, [0.0, 1.0, 0.0])
if np.linalg.norm(e1) < 1e-6:
    e1 = np.cross(up, [1.0, 0.0, 0.0])
e1 /= np.linalg.norm(e1); e2 = np.cross(up, e1)
hgt = (P @ up - fl) * S
wall = (hgt > 0.3) & (hgt < 2.0) & (alpha > 0.4)
XY = np.stack([P[wall] @ e1, P[wall] @ e2], 1) * S
best = (-1, 0.0)
for ang in np.radians(np.arange(0, 90, 0.5)):
    ca, sa = np.cos(ang), np.sin(ang)
    X = XY @ np.array([[ca, sa], [-sa, ca]])
    sc = (np.histogram(X[:, 0], bins=300)[0] ** 2).sum() + (np.histogram(X[:, 1], bins=300)[0] ** 2).sum()
    if sc > best[0]:
        best = (sc, ang)
ca, sa = np.cos(best[1]), np.sin(best[1])
ax = ca * e1 - sa * e2
az = sa * e1 + ca * e2
# world axes: x = ax, y = up, z chosen so the basis is right-handed
if np.linalg.det(np.stack([ax, up, az])) < 0:
    az = -az
R = np.stack([ax, up, az])          # rows = new axes in old coordinates

# ---------- 4. transform every splat ----------
newP = (P @ R.T)
newP[:, 1] -= fl
newP *= S
wallsXZ = newP[(newP[:, 1] > 0.3) & (newP[:, 1] < 2.0) & (alpha > 0.4)][:, [0, 2]]
lo = np.percentile(wallsXZ, 1.0, 0); hi = np.percentile(wallsXZ, 99.0, 0)
mid = (lo + hi) / 2
newP[:, 0] -= mid[0]; newP[:, 2] -= mid[1]
lo -= mid; hi -= mid
ceil = np.percentile(newP[(alpha > 0.4) & (np.abs(newP[:, 0]) < hi[0]) & (np.abs(newP[:, 2]) < hi[1])][:, 1], 99.5)

keep = (newP[:, 1] > -0.15) & (newP[:, 1] < ceil + 0.2)
keep &= (newP[:, 0] > lo[0] - 0.4) & (newP[:, 0] < hi[0] + 0.4)
keep &= (newP[:, 2] > lo[1] - 0.4) & (newP[:, 2] < hi[1] + 0.4)
print('Removed {:,} splats below the floor / outside the room (mirror ghosts, junk)'.format(int((~keep).sum())))

# rotate each splat's own orientation by R
def mat2quat(m):
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1) * 2
        return np.array([0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s])
    i = np.argmax(np.diag(m))
    if i == 0:
        s = np.sqrt(1 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        return np.array([(m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s])
    if i == 1:
        s = np.sqrt(1 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        return np.array([(m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s])
    s = np.sqrt(1 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
    return np.array([(m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s])

qr = mat2quat(R)
q = (r['q'].astype(np.float64) - 128) / 128.0
q /= np.linalg.norm(q, axis=1, keepdims=True) + 1e-12
w1, x1, y1, z1 = qr
w2, x2, y2, z2 = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
nq = np.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
               w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
               w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
               w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], 1)
nq /= np.linalg.norm(nq, axis=1, keepdims=True) + 1e-12

out = np.zeros(int(keep.sum()), dtype=REC)
out['p'] = newP[keep].astype(np.float32)
out['s'] = (r['s'][keep].astype(np.float64) * S).astype(np.float32)
out['c'] = r['c'][keep]
out['q'] = np.clip(nq[keep] * 128 + 128, 0, 255).astype(np.uint8)
out.tofile('room_fixed.splat')
print('Room size: %.1f m x %.1f m, ceiling %.1f m' % (hi[0] - lo[0], hi[1] - lo[1], ceil))

# ---------- 5. camera path in the new frame ----------
Cn = (C @ R.T); Cn[:, 1] -= fl; Cn *= S
Cn[:, 0] -= mid[0]; Cn[:, 2] -= mid[1]
Fn = FWD @ R.T

# ---------- 6. walls map (collision grid) ----------
RES = 0.1
x0, z0 = lo[0] - 0.5, lo[1] - 0.5
GW = int(np.ceil((hi[0] - lo[0] + 1.0) / RES)); GH = int(np.ceil((hi[1] - lo[1] + 1.0) / RES))
body = out[(out['p'][:, 1] > 0.25) & (out['p'][:, 1] < 1.8) & (out['c'][:, 3] > 100)]
gx = ((body['p'][:, 0] - x0) / RES).astype(int); gz = ((body['p'][:, 2] - z0) / RES).astype(int)
ok = (gx >= 0) & (gx < GW) & (gz >= 0) & (gz < GH)
dens = np.zeros((GH, GW)); np.add.at(dens, (gz[ok], gx[ok]), 1)
occupied = dens[dens > 0]
thr = max(8.0, np.percentile(occupied, 60)) if len(occupied) else 8.0
blocked = dens >= thr
# outside the room = blocked
xs = x0 + (np.arange(GW) + 0.5) * RES; zs = z0 + (np.arange(GH) + 0.5) * RES
outside = (xs[None, :] < lo[0] + 0.05) | (xs[None, :] > hi[0] - 0.05) | (zs[:, None] < lo[1] + 0.05) | (zs[:, None] > hi[1] - 0.05)
blocked |= outside
# grow obstacles by one cell (body radius), then free every spot the phone actually went
pad = blocked.copy()
pad[1:, :] |= blocked[:-1, :]; pad[:-1, :] |= blocked[1:, :]; pad[:, 1:] |= blocked[:, :-1]; pad[:, :-1] |= blocked[:, 1:]
blocked = pad
# keep visitors near the filming path, where the scan looks sharpest
if STAY_NEAR_PATH > 0:
    from scipy.ndimage import distance_transform_edt
    path = np.zeros((GH, GW), bool)
    for a, b in zip(Cn[:-1, [0, 2]], Cn[1:, [0, 2]]):
        if np.linalg.norm(b - a) > 1.5:          # jump between videos: don't draw a line
            continue
        for t in np.linspace(0, 1, 12):
            px, pz = a + (b - a) * t
            i = int((pz - z0) / RES); j = int((px - x0) / RES)
            if 0 <= i < GH and 0 <= j < GW:
                path[i, j] = True
    far = distance_transform_edt(~path) * RES > STAY_NEAR_PATH
    blocked |= far
for cx, cz in Cn[:, [0, 2]]:
    i = int((cz - z0) / RES); j = int((cx - x0) / RES)
    blocked[max(0, i - 3):i + 4, max(0, j - 3):j + 4] = False
print('Walls map: %d x %d cells, %.0f%% walkable' % (GW, GH, 100 * (~blocked).mean()))

def rle(b):
    s = ''.join('1' if v else '0' for v in b.ravel())
    return ''.join('%s%d,' % (m.group(0)[0], len(m.group(0))) for m in re.finditer(r'0+|1+', s))

# ---------- 6b. extras: solid map, filming path, coverage, report card, real-vs-3D views ----------
solid_map = dens >= thr
EXTRA_FILES = []
# filming path (for the minimap and the Tour button)
yawc = np.arctan2(-Fn[:, 0], -Fn[:, 2])
sv = np.stack([np.sin(yawc), np.cos(yawc)], 1)
kern = np.ones(7) / 7
sv = np.stack([np.convolve(sv[:, 0], kern, 'same'), np.convolve(sv[:, 1], kern, 'same')], 1)
yaws = np.arctan2(sv[:, 0], sv[:, 1])
path = []
for k in range(len(Cn)):
    if not path or np.hypot(Cn[k, 0] - path[-1][0], Cn[k, 2] - path[-1][1]) > 0.25:
        path.append([round(float(Cn[k, 0]), 2), round(float(Cn[k, 2]), 2), round(float(yaws[k]), 3)])

# coverage: how many video frames saw each part of the room (approximate, ignores occlusion)
Wimg, Himg = float(TJD.get('w', 1280)), float(TJD.get('h', 720))
fx, fy = float(TJD.get('fl_x', Wimg)), float(TJD.get('fl_y', Wimg))
Rn = np.einsum('ij,njk->nik', R, M[:, :3, :3])
rng = np.random.default_rng(0)
vis_ok = (out['c'][:, 3] > 80)
idx = np.nonzero(vis_ok)[0]
idx = rng.choice(idx, min(250000, len(idx)), replace=False)
S3 = out['p'][idx].astype(np.float64)
views_cnt = np.zeros(len(S3))
for k in range(len(Cn)):
    d = S3 - Cn[k]
    xc = d @ Rn[k][:, 0]; yc = d @ Rn[k][:, 1]; zc = -(d @ Rn[k][:, 2])
    views_cnt += (zc > 0.2) & (zc < 4.0) & (np.abs(xc) < zc * Wimg / 2 / fx) & (np.abs(yc) < zc * Himg / 2 / fy)
from scipy.ndimage import uniform_filter
size_m = float(max(hi[0] - lo[0], hi[1] - lo[1]) + 1.0)
NC = 320
cu = ((S3[:, 0] + size_m / 2) / size_m * NC).astype(int).clip(0, NC - 1)
cv_ = ((S3[:, 2] + size_m / 2) / size_m * NC).astype(int).clip(0, NC - 1)
ssum = np.zeros((NC, NC)); snum = np.zeros((NC, NC))
np.add.at(ssum, (cv_, cu), np.minimum(views_cnt, 30)); np.add.at(snum, (cv_, cu), 1)
ssum = uniform_filter(ssum, 5); snum = uniform_filter(snum, 5)
avgv = ssum / np.maximum(snum, 1e-9); has = snum > 0.02
cov = np.zeros((NC, NC, 4), np.uint8)
red, yel, grn = np.array([229, 72, 77]), np.array([242, 201, 76]), np.array([43, 182, 115])
a1 = np.clip(avgv / 4.0, 0, 1)[..., None]; a2 = np.clip((avgv - 4.0) / 6.0, 0, 1)[..., None]
colr = np.where(avgv[..., None] < 4.0, red * (1 - a1) + yel * a1, yel * (1 - a2) + grn * a2)
cov[..., :3] = colr.astype(np.uint8); cov[..., 3] = np.where(has, 200, 0)

# scan report card (rule-based capture quality, not 3D accuracy)
inroom = (np.abs(S3[:, 0]) < hi[0]) & (np.abs(S3[:, 2]) < hi[1])
cov_pct = float((views_cnt[inroom] >= 5).mean() * 100) if inroom.any() else 0.0
corners_ok = 0
for cx_, cz_ in [(lo[0], lo[1]), (lo[0], hi[1]), (hi[0], lo[1]), (hi[0], hi[1])]:
    near = np.hypot(S3[:, 0] - cx_, S3[:, 2] - cz_) < 0.8
    if near.sum() > 50 and np.median(views_cnt[near]) >= 4:
        corners_ok += 1
hrange = float(np.percentile(Cn[:, 1], 90) - np.percentile(Cn[:, 1], 10))
tilt = Fn[:, 1] / (np.linalg.norm(Fn, axis=1) + 1e-9)
down_pct, up_pct = float((tilt < -0.3).mean() * 100), float((tilt > 0.15).mean() * 100)
steps = np.linalg.norm(np.diff(Cn[:, [0, 2]], axis=0), axis=1)
smooth_pct = float(100 * (1 - (steps > 4 * np.median(steps) + 0.05).mean())) if len(steps) else 0.0
nfr = len(Cn)
items = [
    dict(name='Room coverage', value='%.0f%% of surfaces seen by 5+ frames' % cov_pct, ok=cov_pct >= 70, pts=25 * min(1, cov_pct / 85),
         tip='Great coverage.' if cov_pct >= 70 else 'Walk one more slow loop facing the walls; check the red areas on the Coverage map.'),
    dict(name='Corners', value='%d of 4 corners filmed well' % corners_ok, ok=corners_ok >= 3, pts=20 * corners_ok / 4,
         tip='All corners covered.' if corners_ok == 4 else 'Step back from each corner and sweep slowly across it.'),
    dict(name='Heights', value='phone moved through %.2f m of height' % hrange, ok=hrange >= 0.4, pts=15 * min(1, hrange / 0.5),
         tip='Good: you filmed at several heights.' if hrange >= 0.4 else 'Add a high loop (phone above your head, tilted down) and a low loop (waist height, tilted up).'),
    dict(name='Angles', value='%.0f%% tilted down, %.0f%% tilted up' % (down_pct, up_pct), ok=down_pct >= 8 and up_pct >= 5, pts=10 * min(1, (min(down_pct, 15) + min(up_pct, 10)) / 25),
         tip='Floor and ceiling both filmed.' if down_pct >= 8 and up_pct >= 5 else 'Tilt down for the floor and up for the ceiling for a few seconds each loop.'),
    dict(name='Smooth movement', value='%.0f%% of steps were smooth' % smooth_pct, ok=smooth_pct >= 95, pts=15 * min(1, smooth_pct / 97),
         tip='Nice and steady.' if smooth_pct >= 95 else 'Move slower and turn gently; big jumps leave gaps.'),
    dict(name='Frames used', value='%d frames placed in 3D' % nfr, ok=nfr >= 150, pts=15 * min(1, nfr / 180),
         tip='Plenty of frames.' if nfr >= 150 else 'Film a bit longer (3-5 minutes) or use a higher FPS.'),
]
score = int(round(sum(i['pts'] for i in items)))
grade = 'A' if score >= 85 else 'B' if score >= 70 else 'C' if score >= 55 else 'D'
report = dict(score=score, grade=grade, items=[{k: v for k, v in i.items() if k != 'pts'} for i in items])
print('\nSCAN REPORT CARD: %s (%d/100)' % (grade, score))
for i in items:
    print('  %s %s: %s' % ('OK  ' if i['ok'] else 'TIP ', i['name'], i['value']))

# real-vs-3D views: real video frames + the exact camera pose
views = []
img_root = os.path.dirname(TJ)
avail = [k for k, fr in enumerate(FRAMES) if os.path.exists(os.path.join(img_root, fr['file_path']))]
if avail:
    from PIL import Image
    os.makedirs('views', exist_ok=True)
    for f in glob.glob('views/*.jpg'):
        os.remove(f)
    pick = [avail[int(i)] for i in np.linspace(0, len(avail) - 1, min(14, len(avail)))]
    for n, k in enumerate(pick):
        im = Image.open(os.path.join(img_root, FRAMES[k]['file_path'])).convert('RGB')
        im.thumbnail((1024, 1024)); name = 'views/v%02d.jpg' % (n + 1); im.save(name, quality=82)
        EXTRA_FILES.append(name)
        f3 = Fn[k] / np.linalg.norm(Fn[k])
        views.append(dict(img=name, p=[round(float(v), 3) for v in Cn[k]], yaw=round(float(np.arctan2(-f3[0], -f3[2])), 4),
                          pitch=round(float(np.arcsin(np.clip(f3[1], -1, 1))), 4),
                          fov=round(float(2 * np.degrees(np.arctan(Himg / 2 / fy))), 3), aspect=round(Wimg / Himg, 4)))
    print('REAL-vs-3D: %d matching photo views added' % len(views))
else:
    print('REAL-vs-3D: skipped (upload the Brush zip with the photos to add it)')

# ---------- 7. start position: where filming began, looking into the room ----------
k = 0
start = [round(float(Cn[k, 0]), 3), round(float(EYE_HEIGHT), 3), round(float(Cn[k, 2]), 3)]
toC = -np.array([Cn[k, 0], Cn[k, 2]]); f2 = np.array([Fn[k, 0], Fn[k, 2]])
d = f2 / (np.linalg.norm(f2) + 1e-9)
if np.linalg.norm(toC) > 0.3:
    d = 0.5 * d + 0.5 * toC / np.linalg.norm(toC)
yaw = float(np.arctan2(-d[0], -d[1]))

# ---------- 8. minimap floor plan image ----------
size = float(max(hi[0] - lo[0], hi[1] - lo[1]) + 1.0)
N = 320
img = np.zeros((N, N, 3), np.float64)
img[:] = (8, 38, 43)
u = ((out['p'][:, 0] + size / 2) / size * N).astype(int); v = ((out['p'][:, 2] + size / 2) / size * N).astype(int)
sel = (u >= 0) & (u < N) & (v >= 0) & (v < N) & (out['p'][:, 1] > 0.05) & (out['p'][:, 1] < 2.0) & (out['c'][:, 3] > 100)
den = np.zeros((N, N)); np.add.at(den, (v[sel], u[sel]), 1)
den = np.log1p(den); den /= den.max() + 1e-9
for ch_i, (a, b) in enumerate([(8, 125), (38, 240), (43, 181)]):
    img[:, :, ch_i] = a + (b - a) * np.clip(den * 1.3, 0, 1)
fp = np.clip(img, 0, 255).astype(np.uint8)
# tiny PNG writer (no extra libraries)
import zlib, struct
def png(arr):
    raw = b''.join(b'\x00' + arr[y].tobytes() for y in range(arr.shape[0]))
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', arr.shape[1], arr.shape[0], 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
open('floorplan.png', 'wb').write(png(fp))
def png4(arr):
    raw = b''.join(b'\x00' + arr[y].tobytes() for y in range(arr.shape[0]))
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', arr.shape[1], arr.shape[0], 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
open('coverage.png', 'wb').write(png4(cov)); EXTRA_FILES.append('coverage.png')

# ---------- 9. upgrade the viewer ----------
room_js = ("{ name: 'Hostel room', file: 'room.splat', video: '', floorplan: 'floorplan.png', coverage: 'coverage.png', "
           "start: [%s, %s, %s], yaw: %.4f, flip: false, map: { centerX: 0, centerZ: 0, size: %.3f }, "
           "collision: { res: %.3f, x0: %.4f, z0: %.4f, w: %d, h: %d, rle: '%s', solid: '%s' }, "
           "path: %s, views: %s, report: %s }"
           % (start[0], start[1], start[2], yaw, size, RES, x0, z0, GW, GH, rle(blocked), rle(solid_map),
              json.dumps(path, separators=(',', ':')), json.dumps(views, separators=(',', ':')), json.dumps(report, separators=(',', ':'))))
html = re.sub(r'const ROOMS = \[.*?\n\];', 'const ROOMS = [\n  ' + room_js + '\n];', HTML, count=1, flags=re.S)

collide_js = '''
/* ---------- walls (collision) ---------- */
let wallGrid = null;
function buildGrid(r) {
  wallGrid = null;
  const c = r && r.collision; if (!c) return;
  const g = new Uint8Array(c.w * c.h); let i = 0;
  for (const run of c.rle.split(',')) { if (!run) continue; const v = run[0] === '1' ? 1 : 0, n = parseInt(run.slice(1), 10); g.fill(v, i, i + n); i += n; }
  wallGrid = { c, g };
}
function blockedAt(x, z) {
  if (!wallGrid) return false;
  const { c, g } = wallGrid;
  const j = Math.floor((x - c.x0) / c.res), i = Math.floor((z - c.z0) / c.res);
  if (i < 0 || j < 0 || i >= c.h || j >= c.w) return true;
  return g[i * c.w + j] === 1;
}
'''
html = html.replace('/* ---------- main loop ---------- */', collide_js + '\n/* ---------- main loop ---------- */', 1)
move_old = '''  camera.position.addScaledVector(fwd, f * speed * dt);
  camera.position.addScaledVector(right, s * speed * dt);'''
move_new = '''  const dx = (fwd.x * f + right.x * s) * speed * dt, dz = (fwd.z * f + right.z * s) * speed * dt;
  const px = camera.position.x, pz = camera.position.z;
  if (!blockedAt(px + dx, pz + dz)) { camera.position.x += dx; camera.position.z += dz; }
  else if (!blockedAt(px + dx, pz)) { camera.position.x += dx; }
  else if (!blockedAt(px, pz + dz)) { camera.position.z += dz; }'''
if move_old not in html:
    raise SystemExit('ERROR: this viewer version is different from expected. Send it to Claude.')
html = html.replace(move_old, move_new, 1)
html = html.replace('  loadFloorplan(r);\n', '  loadFloorplan(r);\n  buildGrid(r);\n', 1)
open('room.html', 'w', encoding='utf-8').write(html)
# room.json: data for the floor plan and processing pages
room_json = dict(name='Hostel room', map=dict(centerX=0, centerZ=0, size=round(size, 3)), floorplan='floorplan.png', coverage='coverage.png',
                 start=start, path=path, report=report, frames=int(nfr), splats=int(len(out)),
                 dims=dict(w=round(float(hi[0] - lo[0]), 2), d=round(float(hi[1] - lo[1]), 2), h=round(float(min(ceil, 3.2)), 2),
                           x0=round(float(lo[0]), 3), x1=round(float(hi[0]), 3), z0=round(float(lo[1]), 3), z1=round(float(hi[1]), 3)))
json.dump(room_json, open('room.json', 'w'))
# the other website pages, found by their titles
PAGES = {'index.html': '<title>Namma Space</title>', 'capture.html': 'Namma Space Capture Coach',
         'process.html': '<title>Processing', 'plan.html': '<title>Floor Plan'}
page_src = {}
for f in glob.glob('web/*.html') + glob.glob('*.html') + glob.glob('/*.html'):
    try:
        head = open(f, encoding='utf-8', errors='ignore').read(3000)
    except Exception:
        continue
    for name, key in PAGES.items():
        if key in head and name not in page_src:
            page_src[name] = f

# ---------- 10. site.zip ----------
with zipfile.ZipFile('site.zip', 'w', zipfile.ZIP_STORED) as z:
    z.write('room.html', 'room.html')
    z.write('room.json', 'room.json')
    z.write('room_fixed.splat', 'room.splat')
    z.write('floorplan.png', 'floorplan.png')
    for f in EXTRA_FILES:
        z.write(f, f)
    for name, f in page_src.items():
        z.write(f, name)
    print('Website pages added:', ', '.join(sorted(page_src)) or 'none (upload namma_web.zip)')
    if os.path.exists('labels.json'):
        z.write('labels.json', 'labels.json')
print('\nSTART: x=%.2f z=%.2f, eye height %.2f m, facing %.0f deg' % (start[0], start[2], start[1], np.degrees(yaw)))
print('DONE. site.zip: website + room.splat (%.0f MB) + floorplan.png' % (os.path.getsize('room_fixed.splat') / 1e6))
try:
    from google.colab import files
    files.download('site.zip')
except Exception:
    pass
