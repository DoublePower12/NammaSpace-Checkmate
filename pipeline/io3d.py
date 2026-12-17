"""Readers and writers for the auto pipeline.

read_ply      Brush / 3DGS .ply (plain floats) or SuperSplat / splat-transform compressed .ply
read_colmap   COLMAP sparse model (.bin or .txt): camera centres, camera 'down' vectors, sparse points
write_splat   the 32-byte .splat the site loads (position, scale, RGBA, rotation)

Every Gaussian set is a dict of numpy arrays:
  pos (n,3) float32, scale (n,3) linear metres, q (n,4) unit quaternion w,x,y,z, rgb (n,3) 0..1, alpha (n,) 0..1
"""
import os, struct
import numpy as np

SH_C0 = 0.28209479177387814
SPLAT_DT = np.dtype([("p", "<f4", 3), ("s", "<f4", 3), ("c", "u1", 4), ("r", "u1", 4)])


# ---------------------------------------------------------------- .ply
def _header(f):
    head = b""
    while not head.endswith(b"end_header\n"):
        line = f.readline()
        if not line:
            raise ValueError("not a ply file")
        head += line
    els, cur = [], None
    for l in head.decode("latin1").split("\n"):
        t = l.split()
        if not t:
            continue
        if t[0] == "element":
            cur = [t[1], int(t[2]), []]; els.append(cur)
        elif t[0] == "property":
            cur[2].append((t[1], t[-1]))
    return els


_PLY_T = {"float": "<f4", "float32": "<f4", "double": "<f8", "uint": "<u4", "uint32": "<u4", "int": "<i4",
          "uchar": "u1", "uint8": "u1", "char": "i1", "short": "<i2", "ushort": "<u2"}


def read_ply(path):
    with open(path, "rb") as f:
        els = _header(f)
        raw = {}
        for name, n, props in els:
            dt = np.dtype([(p, _PLY_T[t]) for t, p in props])
            raw[name] = np.frombuffer(f.read(n * dt.itemsize), dt, count=n)
    if "chunk" in raw:
        return _decode_compressed(raw)
    v = raw["vertex"]
    pos = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float32)
    scale = np.exp(np.stack([v["scale_0"], v["scale_1"], v["scale_2"]], 1)).astype(np.float32)
    q = np.stack([v["rot_0"], v["rot_1"], v["rot_2"], v["rot_3"]], 1).astype(np.float32)
    q /= np.linalg.norm(q, axis=1, keepdims=True) + 1e-12
    rgb = (0.5 + SH_C0 * np.stack([v["f_dc_0"], v["f_dc_1"], v["f_dc_2"]], 1)).clip(0, 1).astype(np.float32)
    alpha = (1 / (1 + np.exp(-v["opacity"].astype(np.float64)))).astype(np.float32)
    return dict(pos=pos, scale=scale, q=q, rgb=rgb, alpha=alpha)


def _decode_compressed(raw):
    ch, v = raw["chunk"], raw["vertex"]
    n = len(v); ci = np.arange(n) // 256
    un = lambda x, b: x / (2 ** b - 1)
    C = lambda k: ch[k][ci]

    def p3(val, a, b):
        x = un((val >> 21) & 2047, 11); y = un((val >> 11) & 1023, 10); z = un(val & 2047, 11)
        return np.stack([C(a + "x") + x * (C(b + "x") - C(a + "x")), C(a + "y") + y * (C(b + "y") - C(a + "y")),
                         C(a + "z") + z * (C(b + "z") - C(a + "z"))], 1)
    pos = p3(v["packed_position"], "min_", "max_")
    scale = np.exp(p3(v["packed_scale"], "min_scale_", "max_scale_"))
    r = v["packed_rotation"]; nm = 1 / (np.sqrt(2) * 0.5)
    a = (un((r >> 20) & 1023, 10) - .5) * nm; b = (un((r >> 10) & 1023, 10) - .5) * nm; c = (un(r & 1023, 10) - .5) * nm
    m = np.sqrt(np.clip(1 - (a * a + b * b + c * c), 0, 1)); L = r >> 30
    q = np.zeros((n, 4), np.float32)
    for k, o in enumerate([(m, a, b, c), (a, m, b, c), (a, b, m, c), (a, b, c, m)]):
        s = L == k; q[s] = np.stack([x[s] for x in o], 1)
    col = v["packed_color"]
    rgb = np.stack([un((col >> 24) & 255, 8), un((col >> 16) & 255, 8), un((col >> 8) & 255, 8)], 1)
    if "min_r" in ch.dtype.names:
        rgb = np.stack([C("min_r") + rgb[:, 0] * (C("max_r") - C("min_r")), C("min_g") + rgb[:, 1] * (C("max_g") - C("min_g")),
                        C("min_b") + rgb[:, 2] * (C("max_b") - C("min_b"))], 1)
    return dict(pos=pos.astype(np.float32), scale=scale.astype(np.float32), q=q, rgb=rgb.clip(0, 1).astype(np.float32),
                alpha=un(col & 255, 8).astype(np.float32))


# ---------------------------------------------------------------- .splat
def read_splat(path):
    a = np.fromfile(path, dtype=SPLAT_DT)
    q = (a["r"].astype(np.float32) - 128) / 128; q /= np.linalg.norm(q, axis=1, keepdims=True) + 1e-12
    return dict(pos=a["p"].copy(), scale=a["s"].copy(), q=q, rgb=a["c"][:, :3] / 255.0, alpha=a["c"][:, 3] / 255.0)


def write_splat(path, g):
    """sorted so the biggest, most opaque splats come first (the viewer streams the file in order)"""
    imp = -(g["scale"].prod(1) * g["alpha"])
    o = np.argsort(imp)
    a = np.zeros(len(o), SPLAT_DT)
    a["p"] = g["pos"][o]; a["s"] = g["scale"][o]
    a["c"][:, :3] = np.clip(g["rgb"][o] * 255, 0, 255).round()
    a["c"][:, 3] = np.clip(g["alpha"][o] * 255, 0, 255).round()
    a["r"] = np.clip(g["q"][o] * 128 + 128, 0, 255).astype(np.uint8)
    a.tofile(path)
    return len(a)


def subset(g, m):
    return {k: v[m] for k, v in g.items()}


# ---------------------------------------------------------------- COLMAP
def _qvec2rot(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def read_colmap(sparse_dir, with_points=True):
    """returns dict(names, centers (n,3), down (n,3) world direction of image +y, R (n,3,3) world->cam, t (n,3),
    cameras {id: (model, w, h, params)}, cam_of (n,), points (m,3) or None)"""
    b = os.path.join(sparse_dir, "images.bin")
    names, Rs, ts, cam_ids = [], [], [], []
    if os.path.exists(b):
        with open(b, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            for _ in range(n):
                _id, = struct.unpack("<i", f.read(4))
                q = struct.unpack("<4d", f.read(32)); t = struct.unpack("<3d", f.read(24)); cid, = struct.unpack("<i", f.read(4))
                nm = b""
                while True:
                    ch = f.read(1)
                    if ch == b"\x00":
                        break
                    nm += ch
                npts, = struct.unpack("<Q", f.read(8)); f.seek(24 * npts, 1)
                names.append(nm.decode()); Rs.append(_qvec2rot(q)); ts.append(t); cam_ids.append(cid)
    else:
        lines = [l for l in open(os.path.join(sparse_dir, "images.txt")) if not l.startswith("#")]
        for l in lines[::2]:
            t = l.split()
            if len(t) < 10:
                continue
            q = list(map(float, t[1:5])); tv = list(map(float, t[5:8]))
            names.append(t[9]); Rs.append(_qvec2rot(q)); ts.append(tv); cam_ids.append(int(t[8]))
    R = np.array(Rs); t = np.array(ts)
    centers = -np.einsum("nji,nj->ni", R, t)
    down = R[:, 1, :]                      # image +y axis (points down in the picture) in world coordinates
    cams = {}
    cb = os.path.join(sparse_dir, "cameras.bin")
    NP = {0: 3, 1: 4, 2: 4, 3: 5, 4: 8, 5: 8, 6: 12, 7: 5, 8: 4, 9: 5, 10: 12}
    if os.path.exists(cb):
        with open(cb, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            for _ in range(n):
                cid, model = struct.unpack("<ii", f.read(8)); w, h = struct.unpack("<QQ", f.read(16))
                cams[cid] = (model, w, h, struct.unpack(f"<{NP[model]}d", f.read(8 * NP[model])))
    elif os.path.exists(os.path.join(sparse_dir, "cameras.txt")):
        for l in open(os.path.join(sparse_dir, "cameras.txt")):
            if l.startswith("#") or not l.strip():
                continue
            t = l.split(); cams[int(t[0])] = (t[1], int(t[2]), int(t[3]), tuple(map(float, t[4:])))
    pts = None
    if with_points:
        pb = os.path.join(sparse_dir, "points3D.bin")
        if os.path.exists(pb):
            out = []
            with open(pb, "rb") as f:
                n = struct.unpack("<Q", f.read(8))[0]
                for _ in range(n):
                    rec = f.read(43); xyz = struct.unpack("<3d", rec[8:32]); tl, = struct.unpack("<Q", f.read(8))
                    f.seek(8 * tl, 1); out.append(xyz)
            pts = np.array(out)
    return dict(names=names, centers=centers, down=down, R=R, t=t, cameras=cams, cam_of=np.array(cam_ids), points=pts)


def read_transforms_json(path):
    """nerfstudio transforms.json (OpenGL camera axes): returns the same camera fields as read_colmap"""
    import json
    d = json.load(open(path)); names, C, down = [], [], []
    for fr in d["frames"]:
        M = np.array(fr["transform_matrix"])
        names.append(fr["file_path"]); C.append(M[:3, 3]); down.append(-M[:3, 1])   # OpenGL: +y is up in the image
    return dict(names=names, centers=np.array(C), down=np.array(down), points=None)


def tame_needles(g, max_ratio=8.0, min_long=0.0):
    """Shorten 'needles': splats whose longest axis is over max_ratio x their middle axis get the long axis cut to
    max_ratio x middle (same centre, colour, direction). Returns (new dict, how many were cut)."""
    s = g["scale"].copy(); o = np.argsort(s, 1); srt = np.take_along_axis(s, o, 1)
    bad = (srt[:, 2] > max_ratio * srt[:, 1]) & (srt[:, 2] > min_long)
    srt[bad, 2] = max_ratio * srt[bad, 1]
    np.put_along_axis(s, o, srt, 1)
    return dict(g, scale=s.astype(np.float32)), int(bad.sum())
