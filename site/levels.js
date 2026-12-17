// Walk levels from the mesh (pipeline walls3d.py): every 10 cm cell can hold up to K floor heights, so a floor can
// sit above another floor (stairs, landings, a mezzanine, tiered seating). Used by room.html and ar.html.
//   c: { w, h, x0, z0, res, K, lh: heights in cm per (cell, level) (-9999 = none), lc: 1 = clear of walls (routes) }
export const STEP = 0.34;                 // biggest step between neighbouring cells
export function makeLevels(c) {
  const W = c.w, H = c.h, K = c.K, res = c.res, N = W * H * K;
  const h = new Float32Array(N), cl = new Uint8Array(N);
  for (let n = 0; n < N; n++) { const v = c.lh[n]; h[n] = v <= -9000 ? NaN : v / 100; cl[n] = c.lc[n] ? 1 : 0; }
  // holes in the mesh floor (glass, dark corners, places no camera saw well): where the 2D walls map says the floor
  // is free, use its floor height there, so a hole in the mesh never blocks walking or routes
  if (c.rle && c.ground) {
    let q = 0;
    for (const tok of c.rle.split(',')) { if (!tok) continue; const free = tok[0] === '0', n = parseInt(tok.slice(1), 10);
      if (free) for (let k = q; k < q + n && k < W * H; k++) {
        let any = false; for (let l = 0; l < K; l++) if (h[k * K + l] === h[k * K + l]) { any = true; break; }
        if (!any) { h[k * K] = c.ground[k] || 0; cl[k * K] = 1; }
        // the 2D map's free cells are walkable on the floor it measured there: routes may use that level
        // (on stairs the mesh's own 'clear' test is too strict: the next treads look like obstacles)
        else for (let l = 0; l < K; l++) { const v = h[k * K + l]; if (v === v && Math.abs(v - (c.ground[k] || 0)) < 0.4) cl[k * K + l] = 1; }
      }
      q += n; }
  }
  const cell = (x, z) => [Math.floor((z - c.z0) / res), Math.floor((x - c.x0) / res)];
  const inb = (i, j) => i >= 0 && j >= 0 && i < H && j < W;
  // the level you are on: the highest floor at most 45 cm above your feet (else the lowest)
  function level(i, j, ref) {
    if (!inb(i, j)) return -1;
    let best = -1, bh = -1e9, low = -1, lowh = 1e9;
    for (let k = 0; k < K; k++) { const v = h[(i * W + j) * K + k]; if (v !== v) continue;
      if (v < lowh) { lowh = v; low = k; } if (v <= ref + 0.45 && v > bh) { bh = v; best = k; } }
    return best >= 0 ? best : low;
  }
  function ground(x, z, ref) { const [i, j] = cell(x, z), k = level(i, j, ref); return k < 0 ? null : h[(i * W + j) * K + k]; }
  function walkable(x, z, ref, tol = 0.35) {
    const [i, j] = cell(x, z); if (!inb(i, j)) return false;
    for (let k = 0; k < K; k++) { const v = h[(i * W + j) * K + k]; if (v === v && Math.abs(v - ref) <= tol) return true; }
    return false;
  }
  function clearNear(i, j, y, tol) {      // a clear level in this cell within tol of height y -> its node, else -1
    if (!inb(i, j)) return -1;
    let best = -1, bd = tol;
    for (let k = 0; k < K; k++) { const n = (i * W + j) * K + k, v = h[n]; if (v !== v || !cl[n]) continue; const d = Math.abs(v - y); if (d <= bd) { bd = d; best = n; } }
    return best;
  }
  // connected pieces of walkable floor (so a route never targets a ledge you cannot walk to)
  let comp = null;
  function components() {
    comp = new Int32Array(N).fill(-1); let id = 0;
    for (let n0 = 0; n0 < N; n0++) {
      if (comp[n0] >= 0 || h[n0] !== h[n0] || !cl[n0]) continue;
      const q = [n0]; comp[n0] = id;
      for (let p = 0; p < q.length; p++) { const n = q[p], qq = Math.floor(n / K), i = Math.floor(qq / W), j = qq % W;
        for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) { if (!di && !dj) continue;
          const m = clearNear(i + di, j + dj, h[n], STEP); if (m >= 0 && comp[m] < 0) { comp[m] = id; q.push(m); } } }
      id++;
    }
  }
  // the best floor spot near (x, z): close by AND at the right height; optionally only on piece `want`
  function nearestNode(x, z, ref, want) {
    const [ci, cj] = cell(x, z); let best = -1, bd = 1e9;
    for (let r = 0; r < 30; r++) {
      if (best >= 0 && r * res > bd) break;              // nothing farther can beat what we have
      for (let di = -r; di <= r; di++) for (let dj = -r; dj <= r; dj++) {
        if (Math.max(Math.abs(di), Math.abs(dj)) !== r) continue;
        const i = ci + di, j = cj + dj; if (!inb(i, j)) continue;
        for (let k = 0; k < K; k++) { const n = (i * W + j) * K + k, v = h[n]; if (v !== v || !cl[n]) continue;
          if (want !== undefined && comp[n] !== want) continue;
          const dv = Math.abs(v - ref); if (dv > 1.6) continue;
          const cost = r * res + dv * 1.5; if (cost < bd) { bd = cost; best = n; } }
      }
    }
    return best;
  }
  const xz = n => { const q = Math.floor(n / K), i = Math.floor(q / W), j = q % W; return [c.x0 + (j + .5) * res, c.z0 + (i + .5) * res, h[n]]; };
  function lineOK(a, b) {                 // straight walk a -> b stays on clear floor at the interpolated height
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.ceil(L / 0.05));
    if (Math.abs(b[2] - a[2]) > 0.9 * L + 0.1) return false;              // steeper than stairs: not a straight walk
    for (let s = 1; s < n; s++) { const t = s / n, [i, j] = cell(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t);
      if (clearNear(i, j, a[2] + (b[2] - a[2]) * t, 0.22) < 0) return false; }
    return true;
  }
  // A* over (cell, level): 8 directions, steps of at most STEP between neighbours. Returns [[x, z, floorHeight], ...]
  function astar(ax, az, aref, bx, bz, bref) {
    if (!comp) components();
    const s = nearestNode(ax, az, aref); if (s < 0) return null;
    const t = nearestNode(bx, bz, bref, comp[s]); if (t < 0) return null;      // the target on the piece of floor you can walk to
    const g = new Float32Array(N).fill(Infinity), from = new Int32Array(N).fill(-1), done = new Uint8Array(N);
    const tq = Math.floor(t / K), ti = Math.floor(tq / W), tj = tq % W, th = h[t];
    const hx = n => { const q = Math.floor(n / K), di = Math.abs(Math.floor(q / W) - ti), dj = Math.abs(q % W - tj); return (Math.max(di, dj) + .4142 * Math.min(di, dj)) * res + Math.abs(h[n] - th); };
    const heap = [], push = (f, n) => { heap.push([f, n]); let k = heap.length - 1; while (k > 0) { const p = (k - 1) >> 1; if (heap[p][0] <= heap[k][0]) break; [heap[p], heap[k]] = [heap[k], heap[p]]; k = p; } };
    const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { heap[0] = last; let k = 0; for (;;) { const l = 2 * k + 1, r = l + 1; let m = k; if (l < heap.length && heap[l][0] < heap[m][0]) m = l; if (r < heap.length && heap[r][0] < heap[m][0]) m = r; if (m === k) break; [heap[m], heap[k]] = [heap[k], heap[m]]; k = m; } } return top; };
    g[s] = 0; push(hx(s), s); let explored = 0;
    while (heap.length) {
      const [, n] = pop(); if (done[n]) continue; done[n] = 1; explored++; if (n === t) break;
      const q = Math.floor(n / K), i = Math.floor(q / W), j = q % W, y = h[n];
      for (let di = -1; di <= 1; di++) for (let dj = -1; dj <= 1; dj++) {
        if (!di && !dj) continue;
        const m = clearNear(i + di, j + dj, y, STEP); if (m < 0) continue;
        if (di && dj && (clearNear(i + di, j, y, STEP) < 0 || clearNear(i, j + dj, y, STEP) < 0)) continue;   // no corner cutting
        const ng = g[n] + (di && dj ? 1.4142 : 1) * res + Math.abs(h[m] - y) * 1.5;
        if (ng < g[m]) { g[m] = ng; from[m] = n; push(ng + hx(m), m); }
      }
    }
    if (from[t] < 0 && s !== t) return null;
    const nodes = []; for (let n = t; n >= 0; n = from[n]) { nodes.push(xz(n)); if (n === s) break; }
    nodes.reverse();
    const out = [nodes[0]]; let a = 0;           // string pulling, keeping heights
    while (a < nodes.length - 1) { let b = nodes.length - 1; while (b > a + 1 && !lineOK(nodes[a], nodes[b])) b--; out.push(nodes[b]); a = b; }
    const pts = out.map(p => [p[0], p[1], p[2]]); pts.explored = explored;
    return pts;
  }
  return { K, ground, walkable, astar, nearestNode, h, cl };
}
