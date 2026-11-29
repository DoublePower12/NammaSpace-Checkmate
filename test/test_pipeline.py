"""Quick self-test on sample data from the Peacock room.

Run from the repository root:
    pip install -r requirements.txt
    python test/test_pipeline.py

It checks three things the web app relies on:
 1. the .splat file reads correctly (32 bytes per splat),
 2. the walls map decodes to the right grid size,
 3. A* finds a walkable route from the room's start to every object.
"""
import json, heapq, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline', 'lib'))
from splatio import read_splat

D = os.path.join(HERE, 'sample_data')

# 1. splats
a = read_splat(os.path.join(D, 'peacock_sample.splat'))
assert a.itemsize == 32, 'each splat must be 32 bytes'
p = a['p']
print(f'splats: {len(a):,}  x {p[:,0].min():.2f}..{p[:,0].max():.2f} m  '
      f'y {p[:,1].min():.2f}..{p[:,1].max():.2f} m  z {p[:,2].min():.2f}..{p[:,2].max():.2f} m')

# 2. walls map (run-length encoded, 10 cm cells, "1" = blocked)
w = json.load(open(os.path.join(D, 'peacock_walls.json')))
c = w['grid']
cells = np.zeros(c['w'] * c['h'], np.uint8); i = 0
for t in w['rle'].split(','):
    if t:
        n = int(t[1:]); cells[i:i + n] = int(t[0]); i += n
assert i == c['w'] * c['h'], 'walls map size mismatch'
blocked = cells.reshape(c['h'], c['w']).astype(bool)
print(f'walls map: {c["w"]} x {c["h"]} cells at {c["res"]*100:.0f} cm, {(~blocked).mean():.0%} walkable')

def cell(x, z):
    return int((z - c['z0']) / c['res']), int((x - c['x0']) / c['res'])

def astar(s, goal_cells):
    goal = set(goal_cells); seen = {s: 0}; q = [(0, s)]
    while q:
        _, u = heapq.heappop(q)
        if u in goal:
            return seen[u]
        for di, dj in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            v = (u[0] + di, u[1] + dj)
            if not (0 <= v[0] < c['h'] and 0 <= v[1] < c['w']) or blocked[v]:
                continue
            g = seen[u] + (1.414 if di and dj else 1.0)
            if g < seen.get(v, 1e9):
                seen[v] = g
                h = min(abs(v[0]-t[0]) + abs(v[1]-t[1]) for t in goal)
                heapq.heappush(q, (g + h, v))
    return None

# 3. routes to every object (goal = any free cell within 0.8 m of the object)
free = list(zip(*np.nonzero(~blocked)))
start = min(free, key=lambda f: (f[0]-c['h']//2)**2 + (f[1]-c['w']//2)**2)
objs = json.load(open(os.path.join(D, 'peacock_objects.json')))
ok = 0
for o in objs:
    oi, oj = cell(o['x'], o['z'])
    goals = [f for f in free if (f[0]-oi)**2 + (f[1]-oj)**2 <= 8**2]
    d = astar(start, goals) if goals else None
    print(f'  {"OK  " if d is not None else "FAIL"} {o["name"]:16s} '
          + (f'{d*c["res"]:.1f} m walk' if d is not None else 'no route'))
    ok += d is not None
print(f'{ok}/{len(objs)} objects reachable')
sys.exit(0 if ok == len(objs) else 1)
