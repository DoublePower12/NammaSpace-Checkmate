"""Choosing which video frames to train on.

Sharpness of a frame = variance of the Laplacian (Pech-Pacheco et al. 2000) on a 640-px grey copy: blur removes the
fine edges the Laplacian responds to. But a sharp photo of a plain wall also scores low, so a raw threshold would
throw away every wall. So each frame is compared with its NEIGHBOURS in time (the same part of the room):
    relative sharpness = score / median score of the frames within +-`win` frames
~1.0 = as sharp as its neighbours, 0.5 = clearly blurrier than the frames around it (motion blur during a turn).

pick()     : extraction-time selection: sharp frames, spread evenly, and never leave a gap in the path
weights()  : training-time weights: 1 for sharp frames, lower for blurry ones (they still add coverage; ClearGS idea)
"""
import os, glob
import numpy as np, cv2


def sharpness(path, side=640):
    g = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    s = side / max(g.shape); g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else g
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def score_folder(folder):
    names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(folder, "*.jpg")) + glob.glob(os.path.join(folder, "*.png")))
    return names, np.array([sharpness(os.path.join(folder, n)) for n in names])


def relative(scores, win=7):
    s = np.asarray(scores, float); n = len(s); r = np.ones(n)
    for i in range(n):
        a, b = max(0, i - win), min(n, i + win + 1)
        r[i] = s[i] / max(np.median(s[a:b]), 1e-9)
    return r


def weights(rel, sharp=0.85, floor=0.25):
    """1.0 at or above `sharp` x neighbours; falls linearly to `floor` for very blurry frames (never 0: coverage)"""
    return np.clip(floor + (1 - floor) * (np.asarray(rel) - 0.4) / (sharp - 0.4), floor, 1.0)


def pick(rel, keep_every=2, min_rel=0.6):
    """from every `keep_every` consecutive frames keep the one with the best relative sharpness; a window whose
    best frame is still below `min_rel` is kept anyway (so the path has no hole) but flagged as blurry"""
    keep, flagged = [], []
    for i in range(0, len(rel), keep_every):
        j = i + int(np.argmax(rel[i:i + keep_every])); keep.append(j)
        if rel[j] < min_rel: flagged.append(j)
    return keep, flagged
