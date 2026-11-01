#@title Step 1: auto-clean the Brush export -> room.splat
#@markdown **Option A (upload yourself):** leave DRIVE_LINK empty. Either drag the .ply into the
#@markdown Files panel first (wait for the upload circle to finish), or a Choose Files button appears.
#@markdown **Option B (Google Drive):** paste a share link (Anyone with the link).
DRIVE_LINK = ""  #@param {type:"string"}
#@markdown **Strength:** 1 = gentle, 2 = normal, 3 = strong
STRENGTH = 1  #@param {type:"integer"}

import os, glob, re, subprocess, numpy as np
from scipy.spatial import cKDTree

# ---------- 0. get the .ply ----------
if DRIVE_LINK.strip():
    subprocess.call('pip -q install -U gdown', shell=True)
    subprocess.call('gdown --fuzzy "' + DRIVE_LINK.strip() + '" -O input.ply', shell=True)
    SRC = 'input.ply'
else:
    cands = [p for p in glob.glob('*.ply') + glob.glob('/*.ply') if os.path.basename(p) != 'room_clean.ply']
    if cands:
        SRC = max(cands, key=os.path.getsize)
    else:
        from google.colab import files
        print('Pick your export_XXXXX.ply from the Brush folder:')
        SRC = list(files.upload().keys())[0]
print('INPUT: %s (%.0f MB)' % (SRC, os.path.getsize(SRC) / 1e6))

# ---------- 1. read the binary PLY ----------
TYPES = {'float': 'f4', 'float32': 'f4', 'double': 'f8',
         'uchar': 'u1', 'uint8': 'u1', 'char': 'i1',
         'int': 'i4', 'int32': 'i4', 'uint': 'u4',
         'uint32': 'u4', 'short': 'i2', 'ushort': 'u2'}
with open(SRC, 'rb') as fh:
    header = b''
    while not header.endswith(b'end_header\n'):
        line = fh.readline()
        if not line:
            raise SystemExit('ERROR: not a valid PLY file.')
        header += line
    lines = header.decode('ascii', 'ignore').splitlines()
    if not any('binary_little_endian' in l for l in lines):
        raise SystemExit('ERROR: expected a binary PLY from Brush.')
    count, props, in_vertex = 0, [], False
    for l in lines:
        p = l.split()
        if p[:2] == ['element', 'vertex']:
            count, in_vertex = int(p[2]), True
        elif p and p[0] == 'element':
            in_vertex = False
        elif in_vertex and p and p[0] == 'property':
            props.append((p[2], '<' + TYPES[p[1]]))
    dtype = np.dtype(props)
    expected = len(header) + count * dtype.itemsize
    actual = os.path.getsize(SRC)
    if actual < expected:
        raise SystemExit('ERROR: the file is incomplete (%.0f of %.0f MB). '
                         'The upload has not finished: wait, then run again.'
                         % (actual / 1e6, expected / 1e6))
    data = np.frombuffer(fh.read(count * dtype.itemsize), dtype=dtype, count=count)
names = data.dtype.names
need = ['x', 'y', 'z', 'opacity', 'scale_0', 'scale_1', 'scale_2',
        'rot_0', 'rot_1', 'rot_2', 'rot_3', 'f_dc_0', 'f_dc_1', 'f_dc_2']
missing = [n for n in need if n not in names]
if missing:
    raise SystemExit('ERROR: missing ' + ', '.join(missing) + '. Use the raw export from Brush.')
print('SPLATS IN: {:,}'.format(count))

xyz = np.stack([data['x'], data['y'], data['z']], 1).astype(np.float32)
alpha = 1 / (1 + np.exp(-data['opacity'].astype(np.float32)))
scales = np.stack([data['scale_0'], data['scale_1'], data['scale_2']], 1).astype(np.float32)
size = np.exp(scales).max(1)
keep = np.isfinite(xyz).all(1) & np.isfinite(alpha) & np.isfinite(size)

# ---------- 2. the cleanup rules ----------
s = max(1, min(3, int(STRENGTH)))
min_alpha = [0.02, 0.05, 0.10][s - 1]
big_pct = [99.9, 99.7, 99.3][s - 1]
box_pct = [1.0, 2.0, 3.0][s - 1]
box_pad = [0.20, 0.15, 0.08][s - 1]
lonely_k = 8
lonely_mult = [6.0, 4.0, 3.0][s - 1]

r = keep & (alpha >= min_alpha)
print('haze (faint splats) removed:    {:,}'.format(int(keep.sum() - r.sum())))
keep = r

w = keep & (alpha > 0.3)
lo = np.percentile(xyz[w], box_pct, axis=0)
hi = np.percentile(xyz[w], 100 - box_pct, axis=0)
pad = (hi - lo) * box_pad
inside = ((xyz >= lo - pad) & (xyz <= hi + pad)).all(1)
r = keep & inside
print('far-away junk removed:          {:,}'.format(int(keep.sum() - r.sum())))
keep = r

room_size = float(np.linalg.norm(hi - lo))
cap = min(np.percentile(size[keep], big_pct), room_size * [0.15, 0.10, 0.06][s - 1])
r = keep & (size <= cap)
print('giant streaks removed:          {:,}'.format(int(keep.sum() - r.sum())))
keep = r

idx = np.where(keep)[0]
if len(idx) > 1500000:
    sample = np.random.default_rng(0).choice(idx, 1500000, replace=False)
else:
    sample = idx
tree = cKDTree(xyz[sample])
d, _ = tree.query(xyz[idx], k=lonely_k + 1, workers=-1)
md = d[:, 1:].mean(1)
thr = np.median(md) * lonely_mult
lonely = np.zeros(count, bool)
lonely[idx[md > thr]] = True
r = keep & ~lonely
print('lonely floaters removed:        {:,}'.format(int(keep.sum() - r.sum())))
keep = r

print('SPLATS KEPT: {:,} of {:,} ({:.0f}%)'.format(int(keep.sum()), count, 100 * keep.mean()))

# ---------- 3. save cleaned .ply (full quality, optional) ----------
out = data[keep]
with open('room_clean.ply', 'wb') as fh:
    fh.write(re.sub(rb'element vertex \d+', b'element vertex %d' % len(out), header))
    fh.write(out.tobytes())

# ---------- 4. save room.splat for the website ----------
o = alpha[keep]
vol = np.exp(scales[keep]).prod(1)
order = np.argsort(-(vol * o))
out = out[order]
o = o[order]
SH0 = 0.28209479177387814
rec = np.zeros(len(out), dtype=[('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)])
rec['p'] = np.stack([out['x'], out['y'], out['z']], 1)
rec['s'] = np.exp(np.stack([out['scale_0'], out['scale_1'], out['scale_2']], 1))
dc = np.stack([out['f_dc_0'], out['f_dc_1'], out['f_dc_2']], 1)
rgb = np.clip((0.5 + SH0 * dc) * 255, 0, 255)
a8 = np.clip(o * 255, 0, 255)[:, None]
rec['c'] = np.concatenate([rgb, a8], 1).astype(np.uint8)
q = np.stack([out['rot_0'], out['rot_1'], out['rot_2'], out['rot_3']], 1).astype(np.float32)
q /= np.linalg.norm(q, axis=1, keepdims=True) + 1e-12
rec['q'] = np.clip(q * 128 + 128, 0, 255).astype(np.uint8)
rec.tofile('room.splat')

print('\nSAVED room.splat (%.0f MB)' % (os.path.getsize('room.splat') / 1e6))
print('Now run Step 2.')
