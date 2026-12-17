"""Real-world scale from a printed ArUco marker, using the COLMAP camera poses.

    python scale_marker.py IMAGES_DIR SPARSE_DIR --size 0.20 [--dict 4X4_50] [--every 3]

SOP: print marker_A4.png (made by `python scale_marker.py --make-marker`) at 100 %, measure its black square with a ruler
(it should be 20.0 cm), and lay it flat on the floor or tape it to a wall near the start of the walk. Film it from a few
angles in the first loop. That's all.

How it works: every frame that sees the marker gives its 4 corners in pixels. Each corner is triangulated from all those
frames with the camera poses COLMAP already solved (linear least squares, then outliers dropped), the 4 edge lengths are
measured in model units, and scale = real size / measured size. It prints the spread between frames, which is our
scale-error estimate for the abstract and the judges.
"""
import argparse, glob, os, sys
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import io3d


def aruco_dict(name):
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, "DICT_" + name))


def make_marker(path="marker_A4.png", name="4X4_50", mid=7, size_cm=20.0, dpi=300):
    """A4 page with one marker of size_cm and a 10 cm ruler to check the print scale."""
    px_cm = dpi / 2.54; W, H = int(21.0 * px_cm), int(29.7 * px_cm)
    page = np.full((H, W), 255, np.uint8)
    m = cv2.aruco.generateImageMarker(aruco_dict(name), mid, int(size_cm * px_cm))
    y0 = int(3 * px_cm); x0 = (W - m.shape[1]) // 2
    page[y0:y0 + m.shape[0], x0:x0 + m.shape[1]] = m
    ry = y0 + m.shape[0] + int(1.5 * px_cm); rx = (W - int(10 * px_cm)) // 2
    cv2.rectangle(page, (rx, ry), (rx + int(10 * px_cm), ry + 8), 0, -1)
    for k in range(11):
        x = rx + int(k * px_cm); cv2.line(page, (x, ry), (x, ry + 40), 0, 3)
    cv2.putText(page, "10 cm - print at 100%%, black square = %.0f cm" % size_cm, (rx, ry + 110), cv2.FONT_HERSHEY_SIMPLEX, 1.6, 0, 3)
    cv2.imwrite(path, page); print("wrote", path)


def undistort_pts(pts, cam):
    model, w, h, prm = cam
    model = {0: "SIMPLE_PINHOLE", 1: "PINHOLE", 2: "SIMPLE_RADIAL", 3: "RADIAL", 4: "OPENCV"}.get(model, model)
    if model == "SIMPLE_PINHOLE":
        f, cx, cy = prm; K = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1]]); D = np.zeros(4)
    elif model == "PINHOLE":
        fx, fy, cx, cy = prm; K = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]]); D = np.zeros(4)
    elif model == "SIMPLE_RADIAL":
        f, cx, cy, k1 = prm; K = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1]]); D = np.array([k1, 0, 0, 0])
    elif model == "RADIAL":
        f, cx, cy, k1, k2 = prm; K = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1]]); D = np.array([k1, k2, 0, 0])
    else:  # OPENCV
        fx, fy, cx, cy, k1, k2, p1, p2 = prm[:8]; K = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]]); D = np.array([k1, k2, p1, p2])
    n = cv2.undistortPoints(pts.reshape(-1, 1, 2).astype(np.float64), K, D).reshape(-1, 2)
    return n                                    # normalised image coordinates


def triangulate(rays):
    """rays: list of (R world->cam, t, normalised xy). Linear DLT on all views."""
    A = []
    for R, t, (x, y) in rays:
        P = np.hstack([R, t[:, None]])
        A.append(x * P[2] - P[0]); A.append(y * P[2] - P[1])
    _, _, Vt = np.linalg.svd(np.array(A)); X = Vt[-1]
    return X[:3] / X[3]


def reproj(X, R, t, xy):
    c = R @ X + t
    return np.linalg.norm(c[:2] / c[2] - xy) if c[2] > 0 else 1e9


def measure(images, sparse, size, dict_name="4X4_50", every=1, max_frames=400):
    """size: the black square's edge in metres, or (top/bottom, sides) when the print isn't perfectly square."""
    real = np.array([size[0], size[1], size[0], size[1]], float) if isinstance(size, (tuple, list)) else np.full(4, float(size))
    cam = io3d.read_colmap(sparse, with_points=False)
    det = cv2.aruco.ArucoDetector(aruco_dict(dict_name), cv2.aruco.DetectorParameters())
    obs = {}                                 # marker id -> list of (frame index, 4x2 normalised corners)
    idx = list(range(0, len(cam["names"]), every))[:max_frames]
    for k in idx:
        p = os.path.join(images, cam["names"][k])
        if not os.path.exists(p):
            continue
        im = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
        corners, ids, _ = det.detectMarkers(im)
        if ids is None:
            continue
        for c, i in zip(corners, ids.ravel()):
            obs.setdefault(int(i), []).append((k, undistort_pts(c.reshape(4, 2), cam["cameras"][int(cam["cam_of"][k])])))
    if not obs:
        sys.exit("no marker found in the frames: film it closer, flatter and in good light")
    results = []
    for mid, lst in obs.items():
        if len(lst) < 3:
            continue
        corners3 = []
        for ci in range(4):
            rays = [(cam["R"][k], cam["t"][k], xy[ci]) for k, xy in lst]
            X = triangulate(rays)
            err = np.array([reproj(X, R, t, xy) for R, t, xy in rays])
            good = err < max(3 * np.median(err), 1e-3)             # drop bad detections, re-solve
            X = triangulate([r for r, g_ in zip(rays, good) if g_]) if good.sum() >= 2 else X
            corners3.append(X)
        corners3 = np.array(corners3)
        edges = np.linalg.norm(corners3 - np.roll(corners3, -1, 0), axis=1)
        diag = np.linalg.norm(corners3[0] - corners3[2]), np.linalg.norm(corners3[1] - corners3[3])
        # per-frame-pair spread: re-triangulate from random halves of the frames to estimate error
        rng = np.random.default_rng(0); ks = []
        for _ in range(30):
            pick = rng.random(len(lst)) < 0.5
            if pick.sum() < 2:
                continue
            sub = [lst[i] for i in np.nonzero(pick)[0]]
            c3 = np.array([triangulate([(cam["R"][k], cam["t"][k], xy[ci]) for k, xy in sub]) for ci in range(4)])
            ks.append(real.sum() / np.linalg.norm(c3 - np.roll(c3, -1, 0), axis=1).sum())
        k_ = real.sum() / edges.sum()           # edges run top, right, bottom, left of the printed marker
        results.append(dict(id=mid, frames=len(lst), m_per_unit=k_, edges_m=(edges * k_).round(4).tolist(),
                            squareness=float(abs(diag[0] - diag[1]) / np.mean(diag)), spread_pct=float(np.std(ks) / k_ * 100) if ks else None))
    if not results:
        sys.exit("marker seen in fewer than 3 frames: film it from a few more angles")
    best = max(results, key=lambda r: r["frames"])
    return best, results


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="?"); ap.add_argument("sparse", nargs="?")
    ap.add_argument("--size", type=float, nargs="+", default=[0.20], help="black square edge in metres, measured on the print; two numbers if not square: top/bottom sides")
    ap.add_argument("--dict", default="4X4_50"); ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--make-marker", action="store_true")
    A = ap.parse_args()
    if A.make_marker:
        make_marker(); sys.exit()
    best, allr = measure(A.images, A.sparse, tuple(A.size) if len(A.size) == 2 else A.size[0], A.dict, A.every)
    for r in allr:
        print(f"   marker {r['id']}: {r['frames']} frames, {r['m_per_unit']:.5f} m/unit, edges {r['edges_m']} m, "
              f"spread ±{r['spread_pct']:.2f} %")
    print(f"SCALE {best['m_per_unit']:.6f}")
