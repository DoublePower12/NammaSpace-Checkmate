/* ---------- objects of each room: real splats grown out from a seed on each object ---------- */
let objs = [], hiObj = null, hiUntil = 0;
function customObjects(r) {
  // a room added to a shared game: the host hands its clues over (sessionStorage), or the owner's own tags are used
  try { const s = sessionStorage.getItem('ns-room-objects:' + r.name); if (s) return JSON.parse(s); } catch (e) {}
  try {
    const mine = JSON.parse(store.get('ns-pois:' + r.name) || '[]');
    return mine.filter(P => P.cat === 'Clue' || P.cat === 'Exit').map(P => Object.assign({}, P, P.cat === 'Exit' ? { door: true } : {}));
  } catch (e) { return []; }
}
async function loadObjects(r) {
  objs = [];
  if (!r.objects && !r.custom) return;
  try {
    let list;
    if (r.objects) { const res = await fetch(r.objects, { cache: 'no-store' }); if (!res.ok) return; list = await res.json(); }
    else list = customObjects(r);
    objs = list.map(o => {
      const pts = new Float32Array(o.pts || []);
      let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
      for (let i = 0; i < pts.length; i += 3) { x0 = Math.min(x0, pts[i]); x1 = Math.max(x1, pts[i]); z0 = Math.min(z0, pts[i + 2]); z1 = Math.max(z1, pts[i + 2]); }
      if (!pts.length) { x0 = x1 = o.x; z0 = z1 = o.z; }
      return Object.assign({}, o, { pts, bb: { x0, x1, z0, z1 } });
    });
  } catch (e) { objs = []; }
  objs.forEach(o => {
    if (labels.some(L => L.name === o.name)) return;
    const L = { name: o.name, info: o.door ? 'Exit' : o.cat, x: o.x, y: o.y, z: o.z, _obj: o };
    labels.push(L); o._L = L;
  });
}
function boxDist(o, x, z) {
  const dx = Math.max(o.bb.x0 - x, 0, x - o.bb.x1), dz = Math.max(o.bb.z0 - z, 0, z - o.bb.z1);
  return Math.hypot(dx, dz);
}

/* ---------- quests: clue objects per room, each hides one jigsaw piece ---------- */
let PCOLS = 3, PROWS = 2;
const GRIDS = { 4: [2, 2], 6: [3, 2], 8: [4, 2], 9: [3, 3] };   // puzzle layout for each piece count
// rooms are numbered in this order; each one has more pieces to find than the last
const ORDER = ['Guitar room', 'Peacock room', 'Hostel room', 'Our room'];
// the rules are the same on every level; a harder level just has more pieces to find
const RULES = { glow: 1.8, guides: Infinity, inOrder: false, penalty: 0, decoys: false };
const LEVELS = [
  Object.assign({ name: 'Easy',   pieces: 4 }, RULES),
  Object.assign({ name: 'Medium', pieces: 6 }, RULES),
  Object.assign({ name: 'Hard',   pieces: 8 }, RULES),
  Object.assign({ name: 'Expert', pieces: 9 }, RULES)];
function levelOf(name) { const i = ORDER.indexOf(name); return LEVELS[Math.max(0, i)] || LEVELS[0]; }
let LV = LEVELS[0];
function shuffle(a) { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
function makeQuest(r) {
  const key = r.name, q = { room: key, clues: [], door: null, puzzle: r.puzzle || '' };
  objs.forEach(o => {
    if (o.riddle) q.clues.push({ id: key + ':' + o.name, name: o.name, riddle: o.riddle, obj: o, x: o.x, y: o.y, z: o.z });
    if (o.door) q.door = { name: o.name, obj: o, x: o.x, y: o.y, z: o.z };
  });
  if (!q.door && r.start) q.door = { name: 'Exit', x: r.start[0], y: 1.2, z: r.start[2], obj: null };
  q.decoys = objs.filter(o => !o.riddle && !o.door && o.cat !== 'Door' && o.cat !== 'Window').map(o => ({ name: o.name, obj: o, x: o.x, z: o.z, _decoy: true }));
  LV = r.custom ? LEVELS[0] : levelOf(key);
  [PCOLS, PROWS] = GRIDS[q.clues.length] || [q.clues.length, 1];
  gstate.found = gstate.found || {}; gstate.escaped = gstate.escaped || {}; gstate.pieces = gstate.pieces || {};
  if (!gstate.pieces[key] || gstate.pieces[key].length !== q.clues.length) gstate.pieces[key] = shuffle(q.clues.map((_, i) => i));
  q.clues.forEach((c, i) => { c.piece = gstate.pieces[key][i]; });
  // a run older than 12 hours is stale (e.g. a test from last week): start the clock again
  if (!gstate.t0 || Date.now() - gstate.t0 > 12 * 3600e3) gstate.t0 = Date.now();
  gstate.rt = gstate.rt || {}; if (!gstate.rt[key] || Date.now() - gstate.rt[key] > 12 * 3600e3) gstate.rt[key] = Date.now();
  gstore.save(gstate);
  return q;
}

/* ---------- jigsaw pieces cut from the room's puzzle picture ---------- */
let puzzleImg = null, pieceCanvases = [];
function edgeSigns() {
  if (!gstate.edges) gstate.edges = {};
  const k = quest.room, E0 = gstate.edges[k];
  if (!E0 || E0.H.length !== PROWS - 1 || E0.V.length !== PROWS || (E0.V[0] || []).length !== PCOLS - 1) {
    const H = [], V = [];
    for (let r = 0; r < PROWS - 1; r++) { H.push([]); for (let c = 0; c < PCOLS; c++) H[r].push(Math.random() < .5 ? 1 : -1); }
    for (let r = 0; r < PROWS; r++) { V.push([]); for (let c = 0; c < PCOLS - 1; c++) V[r].push(Math.random() < .5 ? 1 : -1); }
    gstate.edges[k] = { H, V }; gstore.save(gstate);
  }
  return gstate.edges[k];
}
function edge(ctx, ax, ay, bx, by, s, S) {
  // tab size comes from the piece's SHORT side (S), so tall or wide pieces never get tabs bigger than their margin
  if (!s) { ctx.lineTo(bx, by); return; }
  const dx = bx - ax, dy = by - ay, L = Math.hypot(dx, dy), ux = dx / L, uy = dy / L, nx = uy, ny = -ux, h = 0.3 * S * s;
  const P = d => [ax + ux * (L / 2 + d * S), ay + uy * (L / 2 + d * S)];
  const a = P(-0.14), b = P(0.14), c1 = P(-0.28), c2 = P(0.28);
  ctx.lineTo(a[0], a[1]);
  ctx.bezierCurveTo(c1[0] + nx * h, c1[1] + ny * h, c2[0] + nx * h, c2[1] + ny * h, b[0], b[1]);
  ctx.lineTo(bx, by);
}
function piecePath(ctx, r, c, pw, ph, m) {
  const E = edgeSigns();
  const top = r > 0 ? -E.H[r - 1][c] : 0, bot = r < PROWS - 1 ? E.H[r][c] : 0;
  const left = c > 0 ? -E.V[r][c - 1] : 0, right = c < PCOLS - 1 ? E.V[r][c] : 0;
  const S = Math.min(pw, ph);
  ctx.beginPath(); ctx.moveTo(m, m);
  edge(ctx, m, m, m + pw, m, top, S); edge(ctx, m + pw, m, m + pw, m + ph, right, S);
  edge(ctx, m + pw, m + ph, m, m + ph, bot, S); edge(ctx, m, m + ph, m, m, left, S); ctx.closePath();
}
function makePieces(W) {
  const H = W * puzzleImg.height / puzzleImg.width, pw = W / PCOLS, ph = H / PROWS, m = Math.ceil(Math.min(pw, ph) * 0.3) + 3;   // tab peak is 0.225 x short side, plus room for the outline
  const out = [];
  for (let r = 0; r < PROWS; r++) for (let c = 0; c < PCOLS; c++) {
    const cv = document.createElement('canvas'); cv.width = pw + 2 * m; cv.height = ph + 2 * m;
    const x = cv.getContext('2d'); piecePath(x, r, c, pw, ph, m); x.save(); x.clip();
    x.drawImage(puzzleImg, m - c * pw, m - r * ph, W, H);
    x.restore(); x.lineWidth = 2.5; x.strokeStyle = 'rgba(255,255,255,.85)'; piecePath(x, r, c, pw, ph, m); x.stroke();
    cv._r = r; cv._c = c; cv._m = m; cv._pw = pw; cv._ph = ph;
    out.push(cv);
  }
  return out;
}
function pieceThumb(i, size) {
  if (!puzzleImg) return '';
  const src = makePieces(size * PCOLS)[i]; return src.toDataURL();
}
function loadPuzzleImg() {
  return new Promise(res => {
    if (!quest.puzzle) { res(); return; }
    const im = new Image(); im.onload = () => { puzzleImg = im; res(); }; im.onerror = () => res(); im.src = quest.puzzle;
  });
}

/* ---------- HUD ---------- */
function gameCSS() {
  const st = document.createElement('style');
  st.textContent = `
  #gHud{position:fixed;left:50%;top:76px;transform:translateX(-50%);z-index:60;width:min(560px,calc(100vw - 24px));
    background:rgba(6,29,33,.9);border:1px solid rgba(43,182,115,.45);border-radius:14px;padding:10px 12px;color:#eaf7f1;
    font:500 13px Inter,sans-serif;box-shadow:0 10px 30px rgba(0,0,0,.4);backdrop-filter:blur(6px)}
  #gHud .row{display:flex;align-items:center;gap:8px}
  body.comparing #gHud,body.comparing #gPrompt{display:none!important}
  #gHead{cursor:grab;user-select:none;touch-action:none} #gHead:active{cursor:grabbing}
  #gHud .grip{color:rgba(156,201,186,.6);font-size:16px}
  #gHud .lv{font:700 10.5px Inter,sans-serif;letter-spacing:.08em;padding:3px 7px;border-radius:99px;background:rgba(255,107,107,.15);color:#ffb3b3;border:1px solid rgba(255,107,107,.4)}
  #gHud button.mini{padding:4px 7px;margin-left:4px}
  #gHud .small{display:none;margin-top:6px;color:#cfe9df;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  #gHud.min{width:min(480px,calc(100vw - 24px))} #gHud .row{flex-wrap:nowrap;white-space:nowrap} #gHud.min .full{display:none} #gHud.min .small{display:block}
  #gHud .k{font:400 12px Anton,Impact,sans-serif;letter-spacing:.12em;color:#7df0b5}
  #gHud .t{margin-left:auto;font-variant-numeric:tabular-nums;color:#f2c94c}
  #gTray{display:flex;gap:6px;margin:8px 0}
  #gTray .slot{flex:1;aspect-ratio:1.25;border-radius:9px;background:rgba(125,240,181,.08);border:1px dashed rgba(125,240,181,.35);display:grid;place-items:center;color:rgba(156,201,186,.6);font-size:18px;overflow:hidden}
  #gTray .slot.on{border:1px solid #f2c94c;background:rgba(242,201,76,.12)}
  #gTray .slot img{width:100%;height:100%;object-fit:contain}
  #gHud .msg{color:#cfe9df;min-height:18px;line-height:1.4}
  #gHud .msg b{color:#f2c94c}
  #gHud .btns{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}
  #gHud button,#gCard button{border:1px solid rgba(43,182,115,.5);background:rgba(15,61,68,.9);color:#eaf7f1;border-radius:9px;
    padding:7px 10px;font:600 12.5px Inter,sans-serif;cursor:pointer;display:inline-flex;gap:6px;align-items:center}
  #gHud button.main,#gCard button.main{background:#2bb673;color:#08262b;border-color:#2bb673}
  #gCard{position:fixed;inset:0;z-index:80;display:grid;place-items:center;background:rgba(3,14,16,.6)}
  #gCard.hidden,#gPrompt.hidden{display:none}
  #gCard .box{width:min(460px,calc(100vw - 28px));max-height:calc(100vh - 40px);overflow:auto;background:#08262b;border:1px solid rgba(43,182,115,.5);border-radius:16px;padding:16px;color:#eaf7f1;font:500 14px Inter,sans-serif}
  #gCard .box.wide{width:min(720px,calc(100vw - 28px))}
  #gCard h3{margin:0 0 6px;font:400 22px Anton,Impact,sans-serif;letter-spacing:.06em;color:#7df0b5}
  #gCard .riddle{background:#061d21;border-left:3px solid #f2c94c;border-radius:8px;padding:10px 12px;margin:10px 0;font-style:italic;color:#fdf3cf}
  #gCard .pieceBig{display:block;margin:6px auto;max-width:60%;filter:drop-shadow(0 6px 16px rgba(0,0,0,.5))}
  #jig{position:relative;margin:10px auto 0;user-select:none;touch-action:none}
  #jig .board{position:absolute;left:0;top:0;border-radius:8px;background:rgba(125,240,181,.06);outline:2px dashed rgba(125,240,181,.35)}
  #jig canvas.pc{position:absolute;cursor:grab;filter:drop-shadow(0 4px 8px rgba(0,0,0,.55))}
  #jig canvas.pc.locked{cursor:default;filter:none}
  #gPrompt{position:fixed;left:50%;bottom:120px;transform:translateX(-50%);z-index:61;background:#2bb673;color:#08262b;
    font:700 14px Inter,sans-serif;padding:10px 16px;border-radius:99px;box-shadow:0 5px 0 #17855a;cursor:pointer}
  .tag.game .pill{background:#f2c94c;color:#08262b;border-color:#f2c94c}
  .tag.game.done .pill{background:#2bb673;color:#08262b}
  .tag.game.door .pill{background:#3ba7ff;color:#08262b}`;
  document.head.appendChild(st);
}
function gameDOM() {
  const hud = document.createElement('div'); hud.id = 'gHud';
  hud.innerHTML = `<div class="row" id="gHead" title="Drag to move"><i class="ti ti-grip-vertical grip"></i><span class="k">ESCAPE GRID</span><b id="gRoom"></b><span class="lv" id="gLv"></span><span class="t" id="gTime">0:00</span>
    <button class="mini" id="gMin" title="Minimise"><i class="ti ti-minus"></i></button></div>
    <div class="small" id="gSmall"></div>
    <div class="full"><div id="gTray"></div><div class="msg" id="gMsg"></div>
    <div class="btns"><button class="main" id="gGuide"><i class="ti ti-route"></i>Guide me</button>
    <button id="gShow"><i class="ti ti-map-pin"></i>Show route only</button>
    <a href="grid.html" style="text-decoration:none"><button><i class="ti ti-layout-grid"></i>Back to grid</button></a></div></div>`;
  document.body.appendChild(hud);
  // minimise, and drag it anywhere by its top bar; both remembered
  const pos = (() => { try { return JSON.parse(localStorage.getItem('ns-hud') || '{}'); } catch (e) { return {}; } })();
  const save = () => { try { localStorage.setItem('ns-hud', JSON.stringify(pos)); } catch (e) {} };
  const place = () => { if (pos.x != null) { hud.style.left = Math.max(4, Math.min(innerWidth - 120, pos.x)) + 'px'; hud.style.top = Math.max(4, Math.min(innerHeight - 50, pos.y)) + 'px'; hud.style.transform = 'none'; } };
  if (pos.min) hud.classList.add('min'); place(); addEventListener('resize', place);
  $('gMin').onclick = e => { e.stopPropagation(); hud.classList.toggle('min'); pos.min = hud.classList.contains('min'); save(); $('gMin').innerHTML = pos.min ? '<i class="ti ti-plus"></i>' : '<i class="ti ti-minus"></i>'; };
  if (pos.min) $('gMin').innerHTML = '<i class="ti ti-plus"></i>';
  $('gSmall').onclick = () => $('gMin').click();
  let dr = null;
  $('gHead').addEventListener('pointerdown', e => { if (e.target.closest('button')) return; const r = hud.getBoundingClientRect(); dr = [e.clientX - r.left, e.clientY - r.top]; $('gHead').setPointerCapture(e.pointerId); });
  $('gHead').addEventListener('pointermove', e => { if (!dr) return; pos.x = e.clientX - dr[0]; pos.y = e.clientY - dr[1]; place(); });
  $('gHead').addEventListener('pointerup', () => { if (dr) { dr = null; save(); } });
  $('gHead').addEventListener('dblclick', () => { delete pos.x; delete pos.y; save(); hud.style.left = ''; hud.style.top = ''; hud.style.transform = ''; });
  const card = document.createElement('div'); card.id = 'gCard'; card.className = 'hidden'; card.innerHTML = '<div class="box" id="gBox"></div>';
  document.body.appendChild(card);
  const pr = document.createElement('div'); pr.id = 'gPrompt'; pr.className = 'hidden'; document.body.appendChild(pr);
  pr.onclick = () => gInteract();
  $('gGuide').onclick = () => gGuide(true);
  $('gShow').onclick = () => gGuide(false);
}
function nextClue() { return quest ? quest.clues.find(c => !gstate.found[c.id]) : null; }
function gTarget() { return nextClue() || quest.door; }
function guidesLeft() { const used = (gstate.guides && gstate.guides[quest.room]) || 0; return LV.guides - used; }
function gGuide(walk) {
  const T = gTarget(); if (!T) return;
  if (T !== quest.door && guidesLeft() <= 0) { toast(`No guides left on ${LV.name}. Solve the riddle yourself, or look at the floor plan (M).`, 4500); return; }
  if (T !== quest.door && LV.guides !== Infinity) { gstate.guides = gstate.guides || {}; gstate.guides[quest.room] = (gstate.guides[quest.room] || 0) + 1; gstore.save(gstate); }
  // stand next to the object, not inside it
  let goal = [T.x, T.z];
  if (T.obj && T.obj.bb) { const b = T.obj.bb; goal = [Math.min(Math.max(camera.position.x, b.x0 - 0.5), b.x1 + 0.5), Math.min(Math.max(camera.position.z, b.z0 - 0.5), b.z1 + 0.5)]; }
  const p = astar(camera.position.x, camera.position.z, goal[0], goal[1]);
  if (!p) { toast('No walkable route found to ' + T.name + '.'); return; }
  gpath = p; gHints++;
  $('map').classList.remove('hidden');
  toast('Route to ' + T.name + ': ' + pathLength(p).toFixed(1) + ' m around walls and furniture (A* checked ' + p.explored + ' cells).', 4500);
  if (walk) followPath(p, [T.x, T.z], () => { gpath = null; });
}
function gRender() {
  if (!quest) return;
  $('gRoom').textContent = quest.room;
  $('gLv').textContent = 'LEVEL ' + (ORDER.indexOf(quest.room) + 1 || '·') + ' · ' + LV.name.toUpperCase();
  const gl = guidesLeft(); $('gGuide').innerHTML = '<i class="ti ti-route"></i>Guide me' + (LV.guides === Infinity ? '' : ` (${Math.max(0, gl)} left)`);
  $('gGuide').disabled = gl <= 0 && !!nextClue();
  const n = quest.clues.length, f = quest.clues.filter(c => gstate.found[c.id]).length;
  $('gTray').innerHTML = quest.clues.map(c => gstate.found[c.id] && puzzleImg
    ? `<div class="slot on"><img src="${c._thumb || (c._thumb = pieceThumb(c.piece, 70))}" alt="piece"></div>`
    : `<div class="slot"><i class="ti ti-puzzle"></i></div>`).join('');
  const N = nextClue();
  $('gMsg').innerHTML = gstate.escaped[quest.room] ? 'Room escaped ✓ Head back to the grid for the next room.'
    : N ? `Piece ${f + 1} of ${n} · <b>Riddle:</b> ${esc(N.riddle)}`
    : `All ${n} pieces found. Go to the <b>${esc(quest.door.name)}</b> and put the puzzle together to open it.`;
  $('gSmall').innerHTML = `<i class="ti ti-puzzle"></i> ${f}/${n} · ` + (N ? esc(N.riddle) : 'Go to the ' + esc(quest.door.name));
}
function gCard(html, wide) { $('gBox').className = 'box' + (wide ? ' wide' : ''); $('gBox').innerHTML = html; $('gCard').classList.remove('hidden'); }
function gClose() { $('gCard').classList.add('hidden'); }
function gInteract() {
  if (!gNear) return;
  const c = gNear;
  if (c === quest.door) {
    const all = quest.clues.every(x => gstate.found[x.id]);
    if (!all) {
      const left = quest.clues.filter(x => !gstate.found[x.id]).length;
      gCard(`<h3>Locked</h3><p>The ${esc(c.name.toLowerCase())} opens when the ${quest.clues.length}-piece puzzle is complete. ${left} piece${left > 1 ? 's' : ''} still hidden in this room.</p><button class="main" id="gOk">OK</button>`);
      $('gOk').onclick = gClose; return;
    }
    openJigsaw(); return;
  }
  if (c._decoy || (LV.inOrder && c !== nextClue())) {
    if (LV.penalty) { gstate.rt[quest.room] -= LV.penalty * 1000; gstore.save(gstate); }
    gCard(`<h3>Nothing here…</h3><p>You search the <b>${esc(c.name)}</b> but find nothing${c._decoy ? '' : ' yet'}.${LV.penalty ? ` <span style="color:#ffb3b3">+${LV.penalty} s</span>` : ''}</p>${nextClue() ? `<div class="riddle">${esc(nextClue().riddle)}</div>` : ''}<button class="main" id="gOk">Keep looking</button>`);
    $('gOk').onclick = gClose; return;
  }
  gstate.found[c.id] = true; gstore.save(gstate);
  if (c.obj && c.obj._L) { c.obj._L.info = 'piece found ✓'; buildTags(); markCustom(); labels.forEach(L => { if (L._game && L._el && (L._game === quest.door || gstate.found[L._game.id])) L._el.classList.add('game', gstate.found[L._game.id] ? 'done' : 'door'); }); }
  const N = nextClue(), f = quest.clues.filter(x => gstate.found[x.id]).length;
  gCard(`<h3>Puzzle piece found!</h3><p style="margin:0">Hidden at the <b>${esc(c.name)}</b> · piece ${f} of ${quest.clues.length}</p>
    ${puzzleImg ? `<img class="pieceBig" src="${pieceThumb(c.piece, 120)}" alt="puzzle piece">` : ''}
    ${N ? `<p style="margin:8px 0 0">Next riddle:</p><div class="riddle">${esc(N.riddle)}</div>` : `<div class="riddle">That's every piece! Take them to the ${esc(quest.door.name)}.</div>`}
    <button class="main" id="gOk">Got it</button>`);
  $('gOk').onclick = gClose; gRender();
}
function openJigsaw() {
  if (!puzzleImg) { escapeRoom(); return; }
  // size the board so the board AND every tray piece fit on screen without scrolling
  const asp = puzzleImg.height / puzzleImg.width, n = PCOLS * PROWS;
  const JW = Math.min(720, innerWidth - 28) - 36, avail = Math.min(innerHeight, 900) - 230;
  const fit = (W, rows) => { const H = W * asp, pw = W / PCOLS, ph = H / PROWS, m = Math.ceil(Math.min(pw, ph) * 0.3) + 3;
    return { H, m, cw: pw + 2 * m, ch: ph + 2 * m, total: H + 2 * m + 12 + rows * (ph + 2 * m) + (rows - 1) * 6 }; };
  const best = rows => { const per = Math.ceil(n / rows); let W = Math.max(160, Math.min(460, innerWidth - 90));
    while (W > 160 && (fit(W, rows).total > avail || per * fit(W, rows).cw * 0.85 > JW)) W -= 8; return W; };
  // one row of tray pieces when the screen is wide enough to make the board bigger that way, else two
  const W1 = best(1), W2 = n > 3 ? best(2) : 0, rows = W2 > W1 ? 2 : 1, W = Math.max(W1, W2), perRow = Math.ceil(n / rows);
  const F = fit(W, rows), H = F.H, m = F.m, pcs = makePieces(W), trayY = H + 2 * m + 12;
  const ox = (JW - W - 2 * m) / 2;
  gCard(`<h3>Put the puzzle together</h3><p style="margin:0;color:#9cc9ba">Drag each piece to where it belongs. The picture shows where you're going next.</p>
    <div id="jig" style="width:${JW}px;height:${F.total}px"><div class="board" style="left:${ox + m}px;top:${m}px;width:${W}px;height:${H}px"></div></div>
    <div style="margin-top:8px;display:flex;gap:6px"><button id="gNo">Close</button></div>`, true);
  $('gNo').onclick = gClose;
  const jig = $('jig'), order = shuffle(pcs.map((_, i) => i));
  let placed = 0;
  order.forEach((idx, k) => {
    const cv = pcs[idx]; cv.className = 'pc';
    const inRow = Math.min(perRow, n - Math.floor(k / perRow) * perRow), gap = Math.min((JW - cv.width) / Math.max(1, inRow - 1), cv.width + 14);
    const x0 = (JW - (cv.width + gap * (inRow - 1))) / 2;   // pieces laid out in a tray under the board, centred
    cv._home = [x0 + (k % perRow) * gap, trayY + Math.floor(k / perRow) * (F.ch + 6)];
    cv.style.left = cv._home[0] + 'px'; cv.style.top = cv._home[1] + 'px';
    cv._goal = [ox + cv._c * cv._pw, cv._r * cv._ph];
    jig.appendChild(cv);
    let drag = null;
    cv.addEventListener('pointerdown', e => {
      if (cv.classList.contains('locked')) return;
      cv.setPointerCapture(e.pointerId); jig.appendChild(cv);
      drag = [e.clientX - cv.offsetLeft, e.clientY - cv.offsetTop];
    });
    cv.addEventListener('pointermove', e => { if (!drag) return; cv.style.left = (e.clientX - drag[0]) + 'px'; cv.style.top = (e.clientY - drag[1]) + 'px'; });
    cv.addEventListener('pointerup', () => {
      if (!drag) return; drag = null;
      if (Math.hypot(cv.offsetLeft - cv._goal[0], cv.offsetTop - cv._goal[1]) < 32) {
        cv.style.left = cv._goal[0] + 'px'; cv.style.top = cv._goal[1] + 'px'; cv.classList.add('locked'); placed++;
        if (placed === pcs.length) setTimeout(escapeRoom, 500);
      }
    });
  });
  window.NS.pieces = () => pcs.map(cv => { const r = cv.getBoundingClientRect(), j = jig.getBoundingClientRect(); return { x: r.left + 20, y: r.top + r.height / 2, gx: j.left + cv._goal[0] + 20, gy: j.top + cv._goal[1] + r.height / 2 }; });
  window.NS.solve = () => { pcs.forEach(cv => { cv.style.left = cv._goal[0] + 'px'; cv.style.top = cv._goal[1] + 'px'; cv.classList.add('locked'); }); };
}
function escapeRoom() {
  gstate.escaped[quest.room] = Date.now(); gstore.save(gstate); gRender();
  const secs = Math.round((Date.now() - gstate.t0) / 1000);
  gCard(`<h3>Room escaped!</h3>${puzzleImg ? `<img src="${quest.puzzle}" style="width:100%;border-radius:10px;margin:8px 0" alt="">` : ''}
    <p>Time so far ${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, '0')} · hints used ${gHints}.</p><a href="grid.html"><button class="main">Back to the grid</button></a>`);
}
async function gameSetup(r) {
  if (!GAME) return;
  if (!$('gHud')) { gameCSS(); gameDOM(); }
  const oi = ORDER.indexOf(r.name);   // every room is open; the order only sets the difficulty
  buildNav(); gpath = null;
  quest = makeQuest(r);
  await loadPuzzleImg();
  quest.clues.forEach(c => { if (c.obj && c.obj._L) { c.obj._L._game = c; if (gstate.found[c.id]) c.obj._L.info = 'piece found ✓'; } });
  if (quest.door && quest.door.obj && quest.door.obj._L) { quest.door.obj._L._game = quest.door; quest.door.obj._L.info = 'puzzle lock'; }
  buildTags(); renderFind();
  labels.forEach(L => { if (L._game && L._el) { if (L._game === quest.door || gstate.found[L._game.id]) L._el.classList.add('game'); if (L._game === quest.door) L._el.classList.add('door'); if (gstate.found[L._game.id]) L._el.classList.add('done'); } });
  gRender();
  const N = nextClue();
  const WHY = {
    Easy: 'The first room has 4 pieces to find, so a small 2 \u00d7 2 puzzle.',
    Medium: 'Harder than Easy: 6 pieces to find (a 3 \u00d7 2 puzzle), so more riddles to solve and more of the room to search.',
    Hard: 'Harder than Medium: 8 pieces (a 4 \u00d7 2 puzzle) spread around the largest room, and a bigger jigsaw to put together.',
    Expert: 'The hardest: 9 pieces (a 3 \u00d7 3 puzzle) hidden among 15 objects, and the biggest jigsaw.' };
  const rules = `<b>Level ${oi + 1 || 1} \u00b7 ${LV.name}.</b> ${r.custom ? '' : WHY[LV.name] || ''} The rules are the same on every level: the object you need glows when you get close, and Guide me is unlimited.`;
  if (N) gCard(`<h3>${esc(quest.room)} · Level ${oi + 1 || 1}</h3><p>${quest.clues.length} jigsaw pieces are hidden on real objects in this room. Solve each riddle, walk up to the object and press <b>G</b> (or tap the green button). Put all the pieces together at the ${esc(quest.door.name)} to get out.</p><p style="font-size:13px;color:#cfe9df">${rules}</p><div class="riddle">${esc(N.riddle)}</div><button class="main" id="gOk">Start</button>`);
  else gCard(`<h3>${esc(quest.room)}</h3><p>You have every piece. Head to the ${esc(quest.door.name)}.</p><button class="main" id="gOk">OK</button>`);
  $('gOk').onclick = gClose;
}
let gTick = 0;
function gameTick() {
  if (!GAME || !quest || ++gTick % 6) return;
  const s = Math.round(((gstate.escaped[quest.room] || Date.now()) - ((gstate.rt && gstate.rt[quest.room]) || Date.now())) / 1000);   // time in this room
  $('gTime').textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  gNear = null;
  const px = camera.position.x, pz = camera.position.z;
  // which way you're looking (flat on the floor)
  const fx = -Math.sin(yaw), fz = -Math.cos(yaw);
  const score = (o, d) => {   // distance + a small penalty for things behind/beside you
    const cx = o.obj ? (o.obj.bb.x0 + o.obj.bb.x1) / 2 : o.x, cz = o.obj ? (o.obj.bb.z0 + o.obj.bb.z1) / 2 : o.z;
    const L = Math.hypot(cx - px, cz - pz) || 1, cos = ((cx - px) * fx + (cz - pz) * fz) / L;
    return d + (1 - cos) * 0.45;
  };
  const cands = [];
  for (const c of quest.clues) if (!gstate.found[c.id]) cands.push(c);
  if (LV.decoys) cands.push(...quest.decoys);
  const distOf = o => o.obj ? boxDist(o.obj, px, pz) : Math.hypot(o.x - px, o.z - pz);
  // 1) the object you clicked wins if you're close enough to reach it
  const info = $('infoCard'), picked = info && !info.classList.contains('hidden') ? ($('infoTitle').textContent || '') : '';
  // 0) with every piece found, the exit door wins whenever you're close to it (or clicked it)
  const allFound = quest.door && !gstate.escaped[quest.room] && quest.clues.every(c => gstate.found[c.id]);
  if (allFound) { const dd = distOf(quest.door); if (dd < 1.8 || (picked === quest.door.name && dd < 2.5)) gNear = quest.door; }
  if (!gNear && picked) { const o = cands.find(c => c.name === picked); if (o && distOf(o) < 2.0) gNear = o; }
  // 2) otherwise the best object in reach, preferring what's in front of you
  if (!gNear) {
    let bs = 1e9;
    for (const o of cands) { const d = distOf(o); if (d >= 1.8) continue; const sc = score(o, d); if (sc < bs) { bs = sc; gNear = o; } }
  }
  if (!gNear && quest.door && !gstate.escaped[quest.room] && quest.clues.every(c => gstate.found[c.id])) {
    const d = quest.door.obj ? boxDist(quest.door.obj, px, pz) : Math.hypot(quest.door.x - px, quest.door.z - pz);
    if (d < 1.4) gNear = quest.door;
  }
  const pr = $('gPrompt');
  const label = gNear ? (gNear === quest.door ? 'Open the ' : 'Search the ') + gNear.name + '  (G)' : '';
  // when the object card is open, put the button inside it so it never covers "Walk here"
  let ib = $('infoSearch');
  if (!ib && info) { ib = document.createElement('button'); ib.id = 'infoSearch'; ib.className = 'ghost'; ib.style.cssText = 'margin-top:10px;width:100%;background:#2bb673;color:#08262b;font-weight:700;border:0'; ib.onclick = () => gInteract(); info.appendChild(ib); }
  if (picked) {
    pr.classList.add('hidden');
    if (ib) { ib.textContent = label; ib.style.display = gNear && $('gCard').classList.contains('hidden') ? '' : 'none'; }
  } else {
    if (ib) ib.style.display = 'none';
    if (gNear && $('gCard').classList.contains('hidden')) { pr.textContent = label; pr.classList.remove('hidden'); }
    else pr.classList.add('hidden');
  }
}
function gameDrawMap() {
  if (!GAME || !quest) return;
  if (quest.door) {
    const [u, v] = worldToMap(quest.door.x, quest.door.z);
    mctx.save(); mctx.fillStyle = '#3ba7ff'; mctx.strokeStyle = '#08262b'; mctx.lineWidth = 3;
    mctx.beginPath(); mctx.roundRect ? mctx.roundRect(u - 11, v - 11, 22, 22, 5) : mctx.rect(u - 11, v - 11, 22, 22); mctx.fill(); mctx.stroke();
    mctx.fillStyle = '#08262b'; mctx.font = '700 15px Inter, sans-serif'; mctx.textAlign = 'center'; mctx.textBaseline = 'middle'; mctx.fillText('⇥', u, v + 1);
    mctx.restore();
  }
  if (!gpath) return;
  mctx.save(); mctx.strokeStyle = '#f2c94c'; mctx.lineWidth = 5; mctx.setLineDash([10, 8]); mctx.lineCap = 'round';
  mctx.beginPath(); gpath.forEach((p, i) => { const [u, v] = worldToMap(p[0], p[1]); i ? mctx.lineTo(u, v) : mctx.moveTo(u, v); }); mctx.stroke();
  const e = gpath[gpath.length - 1], [u, v] = worldToMap(e[0], e[1]);
  mctx.setLineDash([]); mctx.fillStyle = '#f2c94c'; mctx.beginPath(); mctx.arc(u, v, 9, 0, Math.PI * 2); mctx.fill();
  mctx.restore();
}
addEventListener('keydown', e => {
  if (!GAME || (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA'))) return;
  if (e.code === 'KeyG') { e.preventDefault(); gInteract(); }
  if (e.code === 'KeyH') { e.preventDefault(); gGuide(true); }
});

/* ==========================================================================
   3D-ANCHORED EFFECTS: whole-object glow, floor rings and A* arrows.
   Drawn on an overlay canvas from projected 3D points, so they sit in the
   room but never change the scan itself.
   ========================================================================== */
const gfx = document.createElement('canvas'); gfx.id = 'gfx';
gfx.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:12';
$('tags').before(gfx);   // above the flashlight darkness, below the tags and panels
window.NS = { path: () => gpath, quest: () => quest, objs: () => objs, pose: () => [camera.position.x, camera.position.y, camera.position.z, yaw, pitch],
  setPose: (x, z, yw, pt) => { stopAuto(); camera.position.set(x, EYE, z); yaw = yw; pitch = pt || 0; }, near: () => gNear && gNear.name,
  interact: () => gInteract(), blocked: (x, z) => bodyBlocked(x, z) };
const gx = gfx.getContext('2d');
function sizeGfx() { const r = Math.min(devicePixelRatio || 1, 2); gfx.width = innerWidth * r; gfx.height = innerHeight * r; gx.setTransform(r, 0, 0, r, 0, 0); }
sizeGfx(); addEventListener('resize', sizeGfx);
const pv = new THREE.Vector3();
function proj(x, y, z) {
  pv.set(x, y, z);
  const dx = x - camera.position.x, dy = y - camera.position.y, dz = z - camera.position.z;
  const fx = -Math.sin(yaw) * Math.cos(pitch), fy = Math.sin(pitch), fz = -Math.cos(yaw) * Math.cos(pitch);
  if (dx * fx + dy * fy + dz * fz < 0.15) return null;          // behind or too close to the camera
  pv.project(camera);
  return [(pv.x * .5 + .5) * innerWidth, (-pv.y * .5 + .5) * innerHeight];
}
function losFree(x, z) {
  if (typeof solidAt !== 'function' || !solid) return true;
  const dx = x - camera.position.x, dz = z - camera.position.z, d = Math.hypot(dx, dz);
  for (let t = 0.3; t < d - 0.6; t += 0.1) if (solidAt(camera.position.x + dx * t / d, camera.position.z + dz * t / d)) return false;
  return true;
}
const FLOOR_Y = 0.03;
function floorRing(c, color, t, R0) {
  gx.save(); gx.globalCompositeOperation = 'lighter'; gx.strokeStyle = color; gx.lineWidth = 3; gx.globalAlpha = 0.6 * (0.75 + 0.25 * Math.sin(t * 3));
  gx.beginPath(); let ok = 0;
  for (let k = 0; k <= 40; k++) {
    const a = k / 40 * Math.PI * 2, R = R0 + 0.06 * Math.sin(t * 2);
    const s = proj(c.x + Math.cos(a) * R, FLOOR_Y, c.z + Math.sin(a) * R);
    if (!s) { ok = 0; continue; }
    ok ? gx.lineTo(s[0], s[1]) : gx.moveTo(s[0], s[1]); ok = 1;
  }
  gx.stroke(); gx.restore();
}
const spriteCache = {};
function sprite(color) {
  if (spriteCache[color]) return spriteCache[color];
  const s = document.createElement('canvas'); s.width = s.height = 64; const x = s.getContext('2d');
  const g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, '#ffffff'); g.addColorStop(0.3, color); g.addColorStop(1, 'rgba(0,0,0,0)');
  x.fillStyle = g; x.fillRect(0, 0, 64, 64); return (spriteCache[color] = s);
}
// the whole object lights up: every splat that belongs to it is drawn again as a soft additive dot
// The object's own splats are drawn as a solid silhouette on a small offscreen canvas,
// blurred into a halo, and the inside is cut away again, so you get a clean rim of light
// around the whole object (like a highlighted item in a game) instead of blotchy dots.
const gMask = document.createElement('canvas'), gHalo = document.createElement('canvas');
const FILTER_OK = (() => { const t = document.createElement('canvas').getContext('2d'); t.filter = 'blur(2px)'; return t.filter === 'blur(2px)'; })();
function glowObject(o, color, t, strength) {
  if (!o) return;
  if (!o.pts || o.pts.length < 30) { floorRing(o, color, t, 0.4); return; }
  const k = 0.5, W = Math.ceil(innerWidth * k), H = Math.ceil(innerHeight * k);
  if (gMask.width !== W || gMask.height !== H) { gMask.width = gHalo.width = W; gMask.height = gHalo.height = H; }
  const m = gMask.getContext('2d'), h = gHalo.getContext('2d', { willReadFrequently: true });
  m.clearRect(0, 0, W, H); m.fillStyle = '#fff';
  const focal = innerHeight / 2 / Math.tan(camera.fov * Math.PI / 360), n = o.pts.length / 3;
  if (!o._sp) {   // typical gap between the object's sample points, so the dots always join into one solid shape
    let y0 = 1e9, y1 = -1e9; for (let i = 1; i < o.pts.length; i += 3) { y0 = Math.min(y0, o.pts[i]); y1 = Math.max(y1, o.pts[i]); }
    const ex = Math.max(.05, o.bb.x1 - o.bb.x0), ez = Math.max(.05, o.bb.z1 - o.bb.z0), ey = Math.max(.05, y1 - y0);
    const area = ex * ey + ez * ey + ex * ez;   // rough surface area of the box around it
    o._sp = Math.min(0.09, Math.max(0.02, Math.sqrt(area / n) * 1.1));
  }
  let drawn = 0;
  for (let i = 0; i < n; i++) {
    const px = o.pts[3 * i], py = o.pts[3 * i + 1], pz = o.pts[3 * i + 2];
    const sp = proj(px, py, pz); if (!sp) continue;
    const dd = Math.max(0.3, Math.hypot(px - camera.position.x, py - camera.position.y, pz - camera.position.z));
    const r = Math.max(1.5, Math.min(70, o._sp * focal / dd)) * k;
    m.beginPath(); m.arc(sp[0] * k, sp[1] * k, r, 0, 6.2832); m.fill(); drawn++;
  }
  if (!drawn) return;
  // solidify: soften the dots into one shape, then cut it at half strength so the edge is a single clean line
  if (FILTER_OK) {
    h.clearRect(0, 0, W, H); h.filter = 'blur(3px)'; h.drawImage(gMask, 0, 0); h.filter = 'none';
    const id = h.getImageData(0, 0, W, H), dd = id.data;
    for (let i = 3; i < dd.length; i += 4) dd[i] = dd[i] > 70 ? 255 : 0;
    m.clearRect(0, 0, W, H); m.putImageData(id, 0, 0);
  }
  m.globalCompositeOperation = 'source-in'; m.fillStyle = color; m.fillRect(0, 0, W, H); m.globalCompositeOperation = 'source-over';
  h.clearRect(0, 0, W, H);
  if (FILTER_OK) { h.filter = 'blur(6px)'; h.drawImage(gMask, 0, 0); h.drawImage(gMask, 0, 0); h.filter = 'none'; }
  else { for (const [dx, dy] of [[-3, 0], [3, 0], [0, -3], [0, 3], [-2, -2], [2, 2], [-2, 2], [2, -2]]) h.drawImage(gMask, dx, dy); }
  h.globalCompositeOperation = 'destination-out'; h.globalAlpha = 0.95; h.drawImage(gMask, 0, 0); h.globalAlpha = 1; h.globalCompositeOperation = 'source-over';
  const pulse = 0.75 + 0.25 * Math.sin(t * 3 + o.x * 5), st = strength || 1;
  gx.save(); gx.globalCompositeOperation = 'lighter'; gx.imageSmoothingEnabled = true;
  gx.globalAlpha = Math.min(1, 0.85 * pulse * st); gx.drawImage(gHalo, 0, 0, innerWidth, innerHeight);   // the rim
  gx.globalAlpha = Math.min(1, 0.07 * pulse * st); gx.drawImage(gMask, 0, 0, innerWidth, innerHeight);   // faint tint on the object
  gx.restore();
}
function seen(o) {
  if ((gTick % 10 === 0) || o._los === undefined) o._los = losFree(o.x, o.z);
  return o._los;
}
function drawArrows(t) {
  if (!gpath || gpath.length < 2) return;
  const px = camera.position.x, pz = camera.position.z;
  const end = gpath[gpath.length - 1];
  if (Math.hypot(end[0] - px, end[1] - pz) < 0.7 && !auto) { gpath = null; return; }
  let best = 0, bd = 1e9;
  for (let k = 0; k < gpath.length - 1; k++) {
    const a = gpath[k], b = gpath[k + 1], vx = b[0] - a[0], vz = b[1] - a[1], L2 = vx * vx + vz * vz || 1;
    const u = Math.max(0, Math.min(1, ((px - a[0]) * vx + (pz - a[1]) * vz) / L2));
    const d = Math.hypot(a[0] + vx * u - px, a[1] + vz * u - pz); if (d < bd) { bd = d; best = k; }
  }
  gx.save(); gx.globalCompositeOperation = 'lighter'; gx.lineCap = 'round'; gx.lineJoin = 'round';
  let s0 = 0;
  for (let k = best; k < gpath.length - 1; k++) {
    const a = gpath[k], b = gpath[k + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]); if (!L) continue;
    const ux = (b[0] - a[0]) / L, uz = (b[1] - a[1]) / L, nx = -uz, nz = ux;
    for (let s = (k === best ? 0.2 : (0.45 - (s0 % 0.45))); s < L; s += 0.45) {
      const cx = a[0] + ux * s, cz = a[1] + uz * s, d = Math.hypot(cx - px, cz - pz);
      if (d < 1.0 || d > 12) continue;
      const tip = proj(cx + ux * 0.16, FLOOR_Y, cz + uz * 0.16);
      const l = proj(cx - ux * 0.08 + nx * 0.16, FLOOR_Y, cz - uz * 0.08 + nz * 0.16);
      const r = proj(cx - ux * 0.08 - nx * 0.16, FLOOR_Y, cz - uz * 0.08 - nz * 0.16);
      if (!tip || !l || !r) continue;
      const wave = 0.45 + 0.55 * Math.max(0, Math.sin((s0 + s) * 2.2 - t * 5));
      gx.globalAlpha = Math.min(1, 1.6 / d + 0.25) * wave;
      gx.strokeStyle = '#f2c94c'; gx.lineWidth = Math.max(3, Math.min(12, 22 / d));
      gx.beginPath(); gx.moveTo(l[0], l[1]); gx.lineTo(tip[0], tip[1]); gx.lineTo(r[0], r[1]); gx.stroke();
    }
    s0 += L;
  }
  gx.restore();
}
function gameFrame() {
  gx.clearRect(0, 0, innerWidth, innerHeight);
  const t = performance.now() / 1000, px = camera.position.x, pz = camera.position.z;
  drawArrows(t);
  if (GAME && quest) {
    // unfound clue objects glow yellow once you are close and can see them (so you still have to solve the riddle)
    { const N = nextClue(); if (LV.glow && N && N.obj && boxDist(N.obj, px, pz) < LV.glow && seen(N.obj)) glowObject(N.obj, '#f2c94c', t); }   // only the object the current riddle points to, once you're close
    if (quest.door && !gstate.escaped[quest.room]) {
      const all = quest.clues.every(c => gstate.found[c.id]);
      const D = quest.door.obj || quest.door; D.bb = D.bb || { x0: D.x, x1: D.x, z0: D.z, z1: D.z };
      if (all) glowObject(D, '#7df0b5', t, 1.4);
    }
  }
  if (hiObj && performance.now() < hiUntil) glowObject(hiObj, '#7df0b5', t, 1.2);
  if (tagPreview) glowObject(tagPreview, '#ff9f43', t, 1.5);
  pois.forEach(P => { if (P.pts && P.pts.length && Math.hypot(P.x - px, P.z - pz) < 5) glowObject(P, '#ff9f43', t, 0.7); });
}

/* ==========================================================================
   POI TAGGING: click an object, the app grows the selection over the
   object's own splats (close by + similar colour), then you name it.
   Saved per room in this browser, searchable, reachable with A*, and it glows.
   ========================================================================== */
let pois = [], tagMode = false, tagPreview = null, splatData = null, splatDataFor = null;
const POI_CATS = ['Furniture', 'Door', 'Window', 'Device', 'Clue', 'Exit', 'Other'];
const poiKey = () => 'ns-pois:' + (room ? room.name : '');
function packPoi(P) { const o = { name: P.name, cat: P.cat, x: +P.x.toFixed(3), y: +P.y.toFixed(3), z: +P.z.toFixed(3) }; if (P.riddle) o.riddle = P.riddle; if (P.pts) o.pts = Array.from(P.pts, v => +v.toFixed(3)); return o; }
function withBox(P) {
  P.pts = new Float32Array(P.pts || []);
  let x0 = P.x, x1 = P.x, z0 = P.z, z1 = P.z;
  for (let i = 0; i < P.pts.length; i += 3) { x0 = Math.min(x0, P.pts[i]); x1 = Math.max(x1, P.pts[i]); z0 = Math.min(z0, P.pts[i + 2]); z1 = Math.max(z1, P.pts[i + 2]); }
  P.bb = { x0, x1, z0, z1 }; return P;
}
function loadPois() {
  try { pois = JSON.parse(store.get(poiKey()) || '[]'); } catch (e) { pois = []; }
  pois = pois.map(withBox);
  pois.forEach(P => { if (!labels.some(L => L.name === P.name)) labels.push(Object.assign(P, { _custom: true, info: P.cat })); });
}
function savePois() { try { store.set(poiKey(), JSON.stringify(pois.map(packPoi))); } catch (e) { toast('Could not save in this browser (storage full).'); } }
async function getSplatData() {
  if (splatData && splatDataFor === room.file) return splatData;
  const buf = await (await fetch(room.url || room.file)).arrayBuffer();
  const n = Math.floor(buf.byteLength / 32), f = new Float32Array(buf, 0, n * 8), u = new Uint8Array(buf);
  const P = new Float32Array(n * 3), C = new Uint8Array(n * 4);
  for (let i = 0; i < n; i++) { P[3 * i] = f[8 * i]; P[3 * i + 1] = f[8 * i + 1]; P[3 * i + 2] = f[8 * i + 2]; C.set(u.subarray(32 * i + 24, 32 * i + 28), 4 * i); }
  splatData = { n, P, C }; splatDataFor = room.file; return splatData;
}
// what did you click? march along the click ray until it meets a 5 cm cell that really holds splats
const TAG_A = 18;
function occupancy(D) {
  if (D.occ) return D.occ;
  const V = 0.05, occ = new Map();
  for (let i = 0; i < D.n; i++) {
    if (D.C[4 * i + 3] < TAG_A) continue;
    const k = ((Math.floor(D.P[3 * i] / V) + 2048) * 4096 + (Math.floor(D.P[3 * i + 1] / V) + 2048)) * 4096 + (Math.floor(D.P[3 * i + 2] / V) + 2048);
    occ.set(k, (occ.get(k) || 0) + 1);
  }
  return (D.occ = occ);
}
function pickSplat(D, cx, cy) {
  const occ = occupancy(D), d = rayFromClick(cx, cy), o = camera.position, V = 0.05, ceil = (room && room.ceil) || 2.7;
  // exact hit first; if the click landed just beside a thin object, accept the nearest cell within 5 cm, then 10 cm of the ray
  for (const w of [0, 1, 2]) {
    for (let t = 0.25; t < 8; t += 0.025) {
      const x = o.x + d[0] * t, y = o.y + d[1] * t, z = o.z + d[2] * t;
      if (y < 0.1 || y > ceil - 0.1) break;
      const ix = Math.floor(x / V), iy = Math.floor(y / V), iz = Math.floor(z / V);
      for (let a = -w; a <= w; a++) for (let b = -w; b <= w; b++) for (let c = -w; c <= w; c++) {
        if ((occ.get(((ix + a + 2048) * 4096 + (iy + b + 2048)) * 4096 + (iz + c + 2048)) || 0) >= 3) return [(ix + a + .5) * V, (iy + b + .5) * V, (iz + c + .5) * V];
      }
    }
  }
  return hitFromClick(cx, cy);
}
// same idea as the offline object builder: 5 cm voxels, flood out from the clicked spot while the colour stays similar
function growRegion(D, seed, tol, maxR) {
  const V = 0.05, amin = TAG_A, ceil = (room && room.ceil) || 2.7, cells = new Map();
  for (let i = 0; i < D.n; i++) {
    if (D.C[4 * i + 3] < amin) continue;
    const x = D.P[3 * i], y = D.P[3 * i + 1], z = D.P[3 * i + 2];
    if (y < 0.12 || y > ceil - 0.12 || Math.hypot(x - seed[0], z - seed[2]) > maxR + 0.1 || Math.abs(y - seed[1]) > maxR + 0.5) continue;
    const k = ((Math.floor(x / V) + 2048) * 4096 + (Math.floor(y / V) + 2048)) * 4096 + (Math.floor(z / V) + 2048);
    let c = cells.get(k); if (!c) { c = { s: [0, 0, 0], n: 0, idx: [], k }; cells.set(k, c); }
    c.s[0] += D.C[4 * i]; c.s[1] += D.C[4 * i + 1]; c.s[2] += D.C[4 * i + 2]; c.n++; c.idx.push(i);
  }
  const key = (a, b, c) => ((a + 2048) * 4096 + (b + 2048)) * 4096 + (c + 2048);
  const ix = Math.floor(seed[0] / V), iy = Math.floor(seed[1] / V), iz = Math.floor(seed[2] / V);
  let start = [];
  for (let w = 1; w <= 5 && !start.length; w++) for (let a = -w; a <= w; a++) for (let b = -w; b <= w; b++) for (let c = -w; c <= w; c++) { const k = key(ix + a, iy + b, iz + c); if (cells.has(k)) start.push(k); }
  if (!start.length) return [];
  const seenK = new Set(start), q = start.slice(), sum = [0, 0, 0]; let cnt = 0;
  start.forEach(k => { const c = cells.get(k); sum[0] += c.s[0] / c.n; sum[1] += c.s[1] / c.n; sum[2] += c.s[2] / c.n; cnt++; });
  for (let qi = 0; qi < q.length; qi++) {
    const k = q[qi], cz = (k % 4096) - 2048, cy = (Math.floor(k / 4096) % 4096) - 2048, cx = Math.floor(k / 4096 / 4096) - 2048;
    for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (let c = -1; c <= 1; c++) {
      if (!a && !b && !c) continue;
      const nk = key(cx + a, cy + b, cz + c); if (seenK.has(nk)) continue;
      const cl = cells.get(nk); if (!cl) continue;
      if (Math.hypot((cx + a + .5) * V - seed[0], (cz + c + .5) * V - seed[2]) > maxR) continue;
      const m = [cl.s[0] / cl.n, cl.s[1] / cl.n, cl.s[2] / cl.n];
      if (Math.hypot(m[0] - sum[0] / cnt, m[1] - sum[1] / cnt, m[2] - sum[2] / cnt) > tol) continue;
      seenK.add(nk); q.push(nk); sum[0] += m[0]; sum[1] += m[1]; sum[2] += m[2]; cnt++;
    }
  }
  const out = []; seenK.forEach(k => { const c = cells.get(k); if (c) c.idx.forEach(i => out.push(i)); });
  return out;
}
function regionToObj(D, ids, at) {
  const keep = ids.length > 1500 ? ids.filter((_, i) => i % Math.ceil(ids.length / 1500) === 0) : ids;
  const pts = new Float32Array(keep.length * 3); let sx = 0, sz = 0, ymax = 0;
  keep.forEach((i, k) => { pts[3 * k] = D.P[3 * i]; pts[3 * k + 1] = D.P[3 * i + 1]; pts[3 * k + 2] = D.P[3 * i + 2]; sx += D.P[3 * i]; sz += D.P[3 * i + 2]; ymax = Math.max(ymax, D.P[3 * i + 1]); });
  const n = keep.length || 1;
  return withBox({ x: keep.length ? sx / n : at[0], y: keep.length ? Math.min(ymax + 0.15, 2.3) : at[1], z: keep.length ? sz / n : at[2], pts });
}
function poiCSS() {
  const st = document.createElement('style');
  st.textContent = `
  #poiBtn{position:fixed;left:16px;bottom:206px;z-index:30;border:1px solid rgba(43,182,115,.55);background:rgba(8,38,43,.9);color:#eaf7f1;
    border-radius:12px;padding:10px 14px;font:600 13px Inter,sans-serif;display:flex;gap:7px;align-items:center;cursor:pointer;box-shadow:0 6px 18px rgba(0,0,0,.35)}
  #poiBtn.on{background:#2bb673;color:#08262b}
  body.tagging canvas{cursor:crosshair}
  #poiHint{position:fixed;left:50%;top:14px;transform:translateX(-50%);z-index:70;background:#2bb673;color:#08262b;font:700 13px Inter,sans-serif;padding:9px 14px;border-radius:99px}
  #poiForm{position:fixed;left:16px;top:84px;z-index:85}
  @media (max-width:900px){#poiForm{left:50%;top:auto;bottom:16px;transform:translateX(-50%)}}
  #poiForm .box{width:min(380px,calc(100vw - 28px));background:#08262b;border:1px solid rgba(43,182,115,.5);border-radius:16px;padding:16px;color:#eaf7f1;font:500 13px Inter,sans-serif;display:grid;gap:9px;box-shadow:0 12px 30px rgba(0,0,0,.5)}
  #poiForm h3{margin:0;font:400 20px Anton,Impact,sans-serif;letter-spacing:.06em;color:#ff9f43}
  #poiForm input[type=text]{height:40px;border-radius:10px;border:1px solid rgba(43,182,115,.45);background:#061d21;color:#eaf7f1;padding:0 12px;font:inherit;font-size:14px}
  #poiForm input[type=range]{width:100%;accent-color:#ff9f43}
  #poiForm textarea{border-radius:10px;border:1px solid rgba(43,182,115,.45);background:#061d21;color:#eaf7f1;padding:8px 10px;font:500 13px 'Special Elite',Inter,sans-serif;resize:vertical}
  #poiForm textarea.hidden{display:none}
  #poiForm .cats{display:flex;flex-wrap:wrap;gap:6px}
  #poiForm .cats button{border:1px solid rgba(43,182,115,.45);background:#0f3d44;color:#eaf7f1;border-radius:99px;padding:6px 10px;font:600 12px Inter,sans-serif;cursor:pointer}
  #poiForm .cats button.on{background:#2bb673;color:#08262b}
  #poiForm .row{display:flex;gap:8px;justify-content:flex-end}
  #poiForm .row button{border:1px solid rgba(43,182,115,.5);background:#0f3d44;color:#eaf7f1;border-radius:9px;padding:8px 12px;font:600 13px Inter,sans-serif;cursor:pointer}
  #poiForm .row button.main{background:#2bb673;color:#08262b}
  .tag.custom .pill{background:#ff9f43;color:#08262b;border-color:#ff9f43}`;
  document.head.appendChild(st);
}
function poiDOM() {
  const b = document.createElement('button'); b.id = 'poiBtn'; b.innerHTML = '<i class="ti ti-map-pin-plus"></i>Tag an object';
  b.onclick = () => setTagMode(!tagMode); document.body.appendChild(b);
  const h = document.createElement('div'); h.id = 'poiHint'; h.className = 'hidden'; h.textContent = 'Click an object in the room to select it · Esc to cancel'; document.body.appendChild(h);
  const f = document.createElement('div'); f.id = 'poiForm'; f.className = 'hidden';
  f.innerHTML = `<div class="box"><h3>Tag this object</h3>
    <small style="color:#9cc9ba" id="poiWhere">Selecting…</small>
    <label style="display:grid;gap:4px"><span>Selection: <b id="poiTolV">match colour</b> · move until the whole object glows</span><input type="range" id="poiTol" min="25" max="120" value="60"></label>
    <label style="display:grid;gap:4px"><span>Reach: <b id="poiRV">0.8 m</b></span><input type="range" id="poiR" min="0.3" max="1.6" step="0.1" value="0.8"></label>
    <input type="text" id="poiName" placeholder="Name, e.g. Study lamp" maxlength="40">
    <div class="cats" id="poiCats">${POI_CATS.map((c, i) => `<button data-c="${c}" class="${i ? '' : 'on'}">${c}</button>`).join('')}</div>
    <textarea id="poiRiddle" class="hidden" rows="2" maxlength="160" placeholder="Riddle that points to this object (players see this, not the name)"></textarea>
    <small id="poiCatHelp" style="color:#9cc9ba"></small>
    <div class="row"><button id="poiExport" title="Download this room's POIs">Export</button><button id="poiCancel">Cancel</button><button class="main" id="poiSave">Save POI</button></div></div>`;
  document.body.appendChild(f);
  const catHelp = { Clue: 'Clue: a puzzle piece hides here. Write a riddle; 6 clues + 1 Exit make your room playable.', Exit: 'Exit: the door players unlock with the finished puzzle.' };
  f.querySelectorAll('#poiCats button').forEach(x => x.onclick = () => { f.querySelectorAll('#poiCats button').forEach(y => y.classList.remove('on')); x.classList.add('on');
    $('poiRiddle').classList.toggle('hidden', x.dataset.c !== 'Clue'); $('poiCatHelp').textContent = catHelp[x.dataset.c] || ''; });
  $('poiRiddle').addEventListener('keydown', e => e.stopPropagation());
  const close = () => { f.classList.add('hidden'); tagPreview = null; };
  $('poiCancel').onclick = close;
  $('poiName').addEventListener('keydown', e => { e.stopPropagation(); if (e.key === 'Enter') $('poiSave').click(); if (e.key === 'Escape') close(); });
  const regrow = () => {
    if (!f._D) return;
    const tol = +$('poiTol').value, R = +$('poiR').value;
    $('poiTolV').textContent = tol < 45 ? 'tight' : tol > 85 ? 'loose' : 'match colour'; $('poiRV').textContent = R.toFixed(1) + ' m';
    const ids = growRegion(f._D, f._at, tol, R); tagPreview = regionToObj(f._D, ids, f._at);
    $('poiWhere').textContent = ids.length ? `Selected ${ids.length.toLocaleString()} splats of the object (orange glow).` : 'Nothing selected here. Try clicking right on the object.';
  };
  $('poiTol').oninput = regrow; $('poiR').oninput = regrow;
  f._regrow = regrow;
  $('poiExport').onclick = () => {
    const blob = new Blob([JSON.stringify({ room: room.name, pois: pois.map(packPoi) })], { type: 'application/json' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'pois_' + room.name.replace(/\W+/g, '_') + '.json'; a.click();
  };
  $('poiSave').onclick = () => {
    const name = $('poiName').value.trim(); if (!name) { $('poiName').focus(); return; }
    const cat = f.querySelector('#poiCats button.on').dataset.c, sel = tagPreview || withBox({ x: f._at[0], y: f._at[1], z: f._at[2], pts: [] });
    const riddle = cat === 'Clue' ? $('poiRiddle').value.trim() : '';
    if (cat === 'Clue' && !riddle) { $('poiRiddle').focus(); toast('Write a riddle for this clue.'); return; }
    const P = Object.assign(sel, { name, cat, info: cat, _custom: true }, riddle ? { riddle } : {});
    pois.push(P); labels.push(P); savePois(); buildTags(); renderFind(); markCustom();
    close(); toast('Saved "' + name + '". It glows orange, and search (F) can walk you to it.');
  };
}
function markCustom() { labels.forEach(L => { if (L._custom && L._el) L._el.classList.add('custom'); }); }
function setTagMode(on) {
  tagMode = on; document.body.classList.toggle('tagging', on);
  $('poiBtn').classList.toggle('on', on); $('poiHint').classList.toggle('hidden', !on);
  if (on) { stopAuto(); getSplatData().catch(() => {}); }
}
let downAt = null;
async function tagAt(cx, cy) {
  setTagMode(false);
  const f = $('poiForm'); f._at = hitFromClick(cx, cy); $('poiName').value = ''; f.classList.remove('hidden');
  $('poiWhere').textContent = 'Selecting the object…';
  try { f._D = await getSplatData(); f._at = pickSplat(f._D, cx, cy); f._regrow(); } catch (e) { $('poiWhere').textContent = 'Could not read the scan; the POI will be saved as a point.'; }
  setTimeout(() => $('poiName').focus(), 50);
}
canvas.addEventListener('pointerdown', e => { downAt = [e.clientX, e.clientY]; });
canvas.addEventListener('pointerup', e => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 6) return;
  if (tagMode) { tagAt(e.clientX, e.clientY); return; }
  const L = objectAt(e.clientX, e.clientY);
  if (L) { showInfo(L); hiObj = L._obj || ((L.pts && L.pts.length) ? L : null); hiUntil = performance.now() + 4000; }
});
// click anything in the room to see its name: the object whose own splats land closest to the click,
// in front of the camera and not hidden behind a wall
function objectAt(cx, cy) {
  let best = null, bs = 1e9;
  labels.forEach(L => {
    const o = L._obj || L, pts = o.pts;
    if (Math.hypot(L.x - camera.position.x, L.z - camera.position.z) > 9 || !losFree(L.x, L.z)) return;
    let d = 1e9;
    if (pts && pts.length >= 30) {
      const n = pts.length / 3, step = Math.max(1, Math.floor(n / 600));
      for (let i = 0; i < n; i += step) { const sp = proj(pts[3 * i], pts[3 * i + 1], pts[3 * i + 2]); if (sp) d = Math.min(d, Math.hypot(sp[0] - cx, sp[1] - cy)); }
      if (d > 14) return;
    } else {
      const sp = proj(L.x, L.y, L.z); if (!sp) return; d = Math.hypot(sp[0] - cx, sp[1] - cy) + 10; if (d > 45) return;
    }
    const depth = Math.hypot(L.x - camera.position.x, L.z - camera.position.z);
    const score = d + depth * 4;            // prefer what you clicked right on, then what is nearer
    if (score < bs) { bs = score; best = L; }
  });
  return best;
}
// ?goto=Name (from the grid page search): walk straight to that object once the room is ready
const GOTO = new URLSearchParams(location.search).get('goto');
let gotoDone = false;
function tryGoto() {
  if (!GOTO || gotoDone) return;
  const q = GOTO.toLowerCase(), L = labels.find(l => l.name.toLowerCase() === q) || labels.find(l => l.name.toLowerCase().includes(q));
  if (!L) return;
  gotoDone = true; gClose && $('gCard') && gClose();
  toast('Taking you to ' + L.name + '…', 3000);
  setTimeout(() => walkTo(L), 600);
}
window.NS.tagAt = tagAt; window.NS._dbg = { hitFromClick: (...a) => hitFromClick(...a), growRegion, getSplatData, proj: (x, y, z) => proj(x, y, z), objectAt: (x, y) => { const L = objectAt(x, y); return L ? L.name : null; }, los: (x, z) => losFree(x, z) };
addEventListener('keydown', e => { if (e.code === 'Escape' && tagMode) setTagMode(false); });
poiCSS(); poiDOM();



/* ==========================================================================
   SHARED GAME: when this room is opened from a hosted game on the grid page,
   it runs inside that page. Progress and your position go up to the grid page
   (which keeps the connection to the other players); their positions come back
   and are drawn on the minimap and as name markers in the room.
   ========================================================================== */
const EMBED = window.parent !== window;
let others = [];
function toLobby(msg) { if (EMBED) try { window.parent.postMessage(Object.assign({ ns: 1 }, msg), location.origin); } catch (e) {} }
addEventListener('message', e => {
  if (e.origin !== location.origin || !e.data || !e.data.ns) return;
  if (e.data.type === 'players') others = (e.data.players || []).filter(p => p.room === (room && room.name));
});
if (EMBED) {
  // links back to the grid close the room instead of loading the grid inside it
  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a[href="grid.html"]');
    if (a) { e.preventDefault(); toLobby({ type: 'close' }); }
  }, true);
  setInterval(() => { if (room) toLobby({ type: 'pose', room: room.name, x: +camera.position.x.toFixed(2), z: +camera.position.z.toFixed(2), yaw: +yaw.toFixed(2),
    found: quest ? quest.clues.filter(c => gstate.found[c.id]).length : 0, total: quest ? quest.clues.length : 0 }); }, 250);
}
const _escapeRoom = escapeRoom;
escapeRoom = function () { _escapeRoom(); toLobby({ type: 'escaped', room: quest.room }); };
function drawOthersMap() {
  others.forEach(p => {
    const [u, v] = worldToMap(p.x, p.z);
    mctx.save(); mctx.translate(u, v); mctx.rotate(-p.yaw);
    mctx.fillStyle = p.color; mctx.strokeStyle = '#000'; mctx.lineWidth = 3;
    mctx.beginPath(); mctx.moveTo(0, -13); mctx.lineTo(9, 9); mctx.lineTo(0, 4); mctx.lineTo(-9, 9); mctx.closePath(); mctx.fill(); mctx.stroke();
    mctx.restore();
    mctx.fillStyle = p.color; mctx.font = '700 15px Inter, sans-serif'; mctx.textAlign = 'center'; mctx.fillText(p.name, u, v - 18);
  });
}
function drawOthers3D() {
  others.forEach(p => {
    const top = proj(p.x, 1.85, p.z), foot = proj(p.x, 0.05, p.z); if (!top || !foot) return;
    const hgt = Math.max(8, foot[1] - top[1]), w = hgt * 0.42;
    gx.save();
    gx.fillStyle = p.color; gx.globalAlpha = 0.85; gx.shadowColor = p.color; gx.shadowBlur = 18;
    // a little bean-shaped crewmate silhouette
    gx.beginPath(); gx.ellipse(top[0], top[1] + hgt * 0.42, w / 2, hgt * 0.42, 0, 0, 6.2832); gx.fill();
    gx.shadowBlur = 0; gx.fillStyle = 'rgba(200,235,255,.9)';
    gx.beginPath(); gx.ellipse(top[0] + w * 0.12, top[1] + hgt * 0.28, w * 0.28, hgt * 0.09, 0, 0, 6.2832); gx.fill();
    gx.globalAlpha = 1; gx.font = '700 13px Inter, sans-serif'; gx.textAlign = 'center'; gx.fillStyle = '#fff';
    gx.strokeStyle = 'rgba(0,0,0,.8)'; gx.lineWidth = 4; gx.strokeText(p.name, top[0], top[1] - 6); gx.fillText(p.name, top[0], top[1] - 6);
    gx.restore();
  });
}
const _gameFrame = gameFrame;
gameFrame = function () { _gameFrame(); if (others.length) drawOthers3D(); };
const _gameDrawMap = gameDrawMap;
gameDrawMap = function () { _gameDrawMap(); if (others.length) drawOthersMap(); };
