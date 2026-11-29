import json, re, shutil, os, sys
S='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad'
EG=S+'/eg'; OUT=S+'/site'
if os.path.exists(OUT): shutil.rmtree(OUT)
shutil.copytree(EG, OUT, ignore=shutil.ignore_patterns('room2.splat'))
shutil.copy(S+'/r2new/room2_merged.splat', OUT+'/room2.splat'); shutil.copy(S+'/r3b/room3_floor.splat', OUT+'/room3.splat')
for f in ['puzzle1.jpg','puzzle2.jpg','puzzle3.jpg','puzzle4.jpg']: shutil.copy(S+'/art/'+f, OUT+'/'+f)
for f in ['room4.splat','room4_doll.splat','floorplan4.png','thumb_room4.jpg']: shutil.copy(S+'/r4/'+f, OUT+'/'+f)
shutil.copy(S+'/r3b/room3_doll.splat', OUT+'/room3_doll.splat')
shutil.copy(S+'/objs2/objects4.json', OUT+'/objects4.json')
for f in ['objects1.json','objects2.json','objects3.json','floorplan1.png','floorplan2.png','floorplan3.png']:
    shutil.copy(S+'/objs2/'+f, OUT+'/'+f)
for f in ['thumb_room3.jpg']:
    shutil.copy(S+'/r3b/'+f, OUT+'/'+f)
h=open(EG+'/room.html').read()
def rep(old,new,count=1):
    global h
    assert h.count(old)>=1, old[:80]
    h=h.replace(old,new) if count==0 else h.replace(old,new,count)

# ---- splice the new game / glow / puzzle / tagging block
A='/* ---------- quests for each room, built from real scan data ---------- */'
B='/* ---------- typo-tolerant search over every POI ---------- */'
i=h.index(A); j=h.index(B)
old=h[i:j]
ray=old[old.index('function rayFromClick'):old.index('function poiCSS')]
blk=open(S+'/objs2/game_block.js').read()
blk=blk.replace('function poiCSS() {', ray+'function poiCSS() {',1)
h=h[:i]+blk+'\n'+h[j:]

# ---- ROOMS: new collision (walls + furniture), plans from the scans, object files, puzzle pictures, room 3
g12=json.load(open(S+'/objs2/grids12.json'))
lines=h.split('\n')
for k,ln in enumerate(lines):
    for nm,fp,obj,pz in [('Our room','floorplan1.png','objects1.json','puzzle1.jpg'),('Hostel room','floorplan2.png','objects2.json','puzzle2.jpg')]:
        if ln.lstrip().startswith("{ name: '%s'"%nm):
            ln=re.sub(r"floorplan: '[^']*'", "floorplan: '%s', objects: '%s', puzzle: '%s'"%(fp,obj,pz), ln)
            ln=ln.replace(" plan: true,","")
            ln=re.sub(r"rle: '[^']*'", "rle: '%s'"%g12[nm]['rle'], ln)
            lines[k]=ln
            if nm=='Hostel room': hostel=k
e=json.load(open(S+'/r3b/room3_entry.json')); c=e['c']
r3=("  { name: 'Guitar room', file: 'room3.splat', dollhouse: 'room3_doll.splat', ceil: 2.7, dims: { w: 5.41, d: 4.39, h: 2.70 }, video: '', floorplan: 'floorplan3.png', objects: 'objects3.json', puzzle: 'puzzle3.jpg', coverage: '', "
    "start: [%s, 1.5, %s], yaw: %s, flip: false, map: { centerX: 0, centerZ: 0, size: %.3f }, collision: { res: %s, x0: %s, z0: %s, w: %d, h: %d, rle: '%s', solid: '%s' }, path: [], views: [] }"
    %(e['start'][0],e['start'][2],e['yaw'],e['size'],c['res'],c['x0'],c['z0'],c['w'],c['h'],e['rle'],e['solid']))
if not lines[hostel].rstrip().endswith(','): lines[hostel]=lines[hostel].rstrip()+','
lines.insert(hostel+1,r3)
g4=json.load(open(S+'/r4/grid4.json')); c4=g4['c']; m4=json.load(open(S+'/r4/room4_meta.json'))
r4=("  { name: 'Peacock room', file: 'room4.splat', dollhouse: 'room4_doll.splat', ceil: %s, dims: { w: %.2f, d: %.2f, h: %.2f }, video: '', floorplan: 'floorplan4.png', objects: 'objects4.json', puzzle: 'puzzle4.jpg', coverage: '', "
    "start: [%s, 1.5, %s], yaw: 3.1416, flip: false, map: { centerX: 0, centerZ: 0, size: %.3f }, collision: { res: %s, x0: %s, z0: %s, w: %d, h: %d, rle: '%s', solid: '%s' }, path: [], views: [] }"
    %(m4['ceil'],m4['dims']['w'],m4['dims']['d'],m4['dims']['h'],g4['start'][0],g4['start'][1],g4['size'],c4['res'],c4['x0'],c4['z0'],c4['w'],c4['h'],g4['rle'],g4['solid']))
lines[hostel+1]=lines[hostel+1].rstrip()+(',' if not lines[hostel+1].rstrip().endswith(',') else '')
lines.insert(hostel+2,r4)
# video, real-vs-3D, tour and capture report for every room
import os
V=S+'/vids'
hv=json.load(open(V+'/hostel_views.json')); tours=json.load(open(V+'/tours.json'))
reps=json.load(open(V+'/reports34.json')) if os.path.exists(V+'/reports34.json') else {}
os.makedirs(OUT+'/views2',exist_ok=True)
for f in os.listdir(V+'/views2'): shutil.copy(V+'/views2/'+f, OUT+'/views2/'+f)
for f in ['room2_video.mp4','room3_video.mp4','room4_video.mp4']:
    if os.path.exists(V+'/'+f): shutil.copy(V+'/'+f, OUT+'/'+f)
for k,ln in enumerate(lines):
    s_=ln.lstrip()
    if s_.startswith("{ name: 'Hostel room'"):
        ln=ln.replace("video: ''","video: 'room2_video.mp4'",1).replace("views: []","views: "+json.dumps(hv,separators=(',',':')),1)
    for num,nm,vid in ((3,'Guitar room','room3_video.mp4'),(4,'Peacock room','room4_video.mp4')):
        if s_.startswith("{ name: '%s'"%nm):
            cv=json.load(open(V+'/colmap_views.json'))[nm]   # real camera poses from our COLMAP run: real-vs-3D photos and the filming path for the tour
            ln=ln.replace("video: ''","video: '%s'"%vid,1).replace("path: [], views: [] }","path: %s, views: %s%s }"%(json.dumps(cv['path'],separators=(',',':')),json.dumps(cv['views'],separators=(',',':')),(', report: '+json.dumps(reps[nm],separators=(',',':'))) if nm in reps else ''),1)
    lines[k]=ln
# starting views: each room opens on its clearest, best-scanned part (picked by rendering candidate views)
STARTS={'Our room':(-1.5,-0.3,-2.5,-0.15),'Hostel room':(-0.089,-1.103,-2.1739,-0.15),
        'Guitar room':(-1.9,-1.0,-1.8,-0.2),'Peacock room':(0.1,0.9,0.0,-0.2)}
for k,ln in enumerate(lines):
    for nm,(sx,sz,yw,pt) in STARTS.items():
        if ln.lstrip().startswith("{ name: '%s'"%nm):
            ln,nsub=re.subn(r"start: \[[^\]]*\], yaw: [-0-9.]+", "start: [%s, 1.5, %s], yaw: %s, pitch: %s"%(sx,sz,yw,pt), ln, count=1)
            assert nsub==1, nm
    lines[k]=ln
# collision with a clear lane to every clue (objs2/paths.py)
gf=json.load(open(S+'/objs2/grids_final.json'))
for k,ln in enumerate(lines):
    for num,nm in ((1,'Our room'),(2,'Hostel room'),(3,'Guitar room'),(4,'Peacock room')):
        if ln.lstrip().startswith("{ name: '%s'"%nm):
            lines[k]=re.sub(r"rle: '[^']*'", lambda m: "rle: '%s'"%gf[str(num)]['rle'], ln, count=1)
h='\n'.join(lines)

# ---- body-radius collision: you bump into walls AND furniture, never clip a corner
rep("function blockedAt(x, z) {", """// the player is a 0.18 m circle, not a point: test the centre and 8 points around it
const BODY_R = 0.18;
function bodyBlocked(x, z) {
  if (blockedAt(x, z)) return true;
  for (let k = 0; k < 8; k++) { const a = k * Math.PI / 4; if (blockedAt(x + Math.cos(a) * BODY_R, z + Math.sin(a) * BODY_R)) return true; }
  return false;
}
function blockedAt(x, z) {""")
rep("""  if (!blockedAt(px + dx, pz + dz)) { camera.position.x += dx; camera.position.z += dz; }
  else if (!blockedAt(px + dx, pz)) { camera.position.x += dx; }
  else if (!blockedAt(px, pz + dz)) { camera.position.z += dz; }
  camera.position.y += up * speed * dt;""","""  const stuck = bodyBlocked(px, pz);   // spawned inside something: let you walk out
  const ok = (x, z) => stuck ? !blockedAt(x, z) : !bodyBlocked(x, z);
  if (dx || dz) {
    if (ok(px + dx, pz + dz)) { camera.position.x += dx; camera.position.z += dz; }
    else if (ok(px + dx, pz)) { camera.position.x += dx; }
    else if (ok(px, pz + dz)) { camera.position.z += dz; }
  }
  // no flying through the floor or the ceiling
  const ceilY = ((room && room.ceil) || 2.7) - 0.2;
  camera.position.y = Math.max(0.4, Math.min(ceilY, camera.position.y + up * speed * dt));""")
rep("function blockedHere(x, z) { return (typeof blockedAt === 'function') ? blockedAt(x, z) : false; }",
    "function blockedHere(x, z) { return (typeof bodyBlocked === 'function') ? bodyBlocked(x, z) : false; }")

# ---- objects load before the game, search target glows
rep("loadLabels(r).then(() => { loadPois();", "loadLabels(r).then(() => loadObjects(r)).then(() => { loadPois();")
rep("function walkTo(L) {\n  stopAuto();", "function walkTo(L) {\n  stopAuto();\n  hiObj = L._obj || ((L.pts && L.pts.length) ? L : null); hiUntil = performance.now() + 9000;")

rep("}).then(markCustom);", "}).then(() => { markCustom(); tryGoto(); });")

# ---- rooms someone else hosts: room.html?src=<link to .splat/.ply>&name=<room name>
rep("loadRoom(ROOMS[startIndex]);", """const SRC = new URLSearchParams(location.search).get('src');
if (SRC) {
  const nm = new URLSearchParams(location.search).get('name') || 'Shared room';
  const r = { name: nm, file: SRC.split('?')[0].split('#')[0], url: SRC, video: '', floorplan: '', ceil: 2.8, start: [0, 1.5, 0], yaw: 0, flip: false,
    map: { centerX: 0, centerZ: 0, size: 8 }, custom: true, puzzle: 'puzzle3.jpg', views: [], path: [] };
  customRooms.push(r); loadRoom(r);
} else loadRoom(ROOMS[startIndex]);""")

# ---- loading screen: say it takes a few seconds, keep it up until the room has actually appeared
rep("function showLoader(name) {\n  $('loadWhat').textContent = 'Loading ' + name + '…';",
    "function showLoader(name) {\n  $('loadWhat').innerHTML = 'Opening <b>' + esc(name) + '</b>…<br><small>The room will appear in a few seconds. Big scans can take up to half a minute on slow Wi-Fi.</small>';\n  $('barFill').parentNode.classList.add('indet');")
rep("  $('barFill').style.width = v + '%'; $('pct').textContent = v + '%';\n}",
    "  if (v > 0) $('barFill').parentNode.classList.remove('indet');\n  $('barFill').style.width = v + '%'; $('pct').textContent = v > 0 ? (v < 100 ? 'Downloading the scan… ' + v + '%' : 'Placing the splats…') : 'Connecting…';\n}")
rep("sceneFadeInRateMultiplier: 0.3", "sceneFadeInRateMultiplier: 1.2")
rep("  roomExtras(r);\n  hideLoader();", "  roomExtras(r);\n  $('pct').textContent = 'Lighting the room…'; $('barFill').style.width = '100%';\n  await new Promise(res => setTimeout(res, 1400));   // let the splats fade in behind the loading screen\n  hideLoader();")
rep("  .bar > div { height: 100%; width: 0%; background: linear-gradient(90deg, var(--green), var(--blue)); transition: width .2s; }",
    "  .bar > div { height: 100%; width: 0%; background: linear-gradient(90deg, var(--green), var(--blue)); transition: width .2s; }\n  .bar.indet > div { width: 35% !important; animation: indet 1.2s ease-in-out infinite; }\n  @keyframes indet { 0% { transform: translateX(-100%); } 100% { transform: translateX(290%); } }\n  .loader .what small { color: var(--muted); font-size: 12.5px; }")
rep("'Tip: hold Shift to run.',", "'Tip: hold Shift to run. Something in this room is hiding a puzzle piece.',")

# ---- escape-room look: near-black stone, exit-sign green, candle amber, typewriter riddles
h=h.replace('family=Anton&family=Inter:wght@400;500;600&display=swap','family=Anton&family=Creepster&family=Special+Elite&family=Inter:wght@400;500;600;700&display=swap')
pass  # team colours kept (CheckMate teal + green)
rep("</style>", """  /* ===== escape-room skin ===== */
  #loader { background-color: #061d21 !important; background-image: radial-gradient(circle at 50% 40%, rgba(8,38,43,.35) 0%, rgba(2,10,12,.92) 75%), repeating-conic-gradient(#08262b 0 25%, #061d21 0 50%) !important; background-size: auto, 56px 56px !important; }
  .loader .logo { font-family: Creepster, Anton, sans-serif !important; letter-spacing: .05em; color: #2bb673 !important; text-shadow: 0 0 18px rgba(43,182,115,.55); animation: flick 5s infinite; }
  .loader .logo span { color: #ddf3ea !important; }
  #gCard h3, #poiForm h3 { font-family: Creepster, Anton, sans-serif !important; letter-spacing: .05em !important; font-size: 28px !important; text-shadow: 0 0 14px currentColor; }
  #gHud .k { font-family: Creepster, Anton, sans-serif !important; font-size: 17px !important; letter-spacing: .08em !important; color: #7df0b5 !important; text-shadow: 0 0 10px rgba(43,182,115,.7); animation: flick 6s infinite; }
  #gHud { border-color: rgba(43,182,115,.5) !important; box-shadow: 0 0 0 1px rgba(0,0,0,.6), 0 12px 40px rgba(0,0,0,.6), inset 0 0 40px rgba(0,0,0,.6) !important; }
  #gHud .msg, #gCard .riddle { font-family: 'Special Elite', Inter, sans-serif !important; }
  #gCard .riddle { background: #f1e6c8 !important; color: #2a2116 !important; border-left: 0 !important; border-radius: 3px !important; transform: rotate(-.6deg); box-shadow: 0 6px 14px rgba(0,0,0,.5); }
  #gCard .box { box-shadow: 0 0 60px rgba(0,0,0,.8), 0 0 0 1px rgba(43,182,115,.35) !important; }
  #gHud .t { color: #e34b4b !important; text-shadow: 0 0 8px rgba(227,75,75,.6); }
  body::after { content: ''; position: fixed; inset: 0; pointer-events: none; z-index: 11;
    background: radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,.55) 100%); }
  @keyframes flick { 0%, 19%, 21%, 62%, 64%, 100% { opacity: 1; } 20%, 63% { opacity: .45; } }
</style>""")
rep("const GAME = new URLSearchParams(location.search).has('game');","let GAME = new URLSearchParams(location.search).has('game');")
# name tags only for things near you (every object is tagged now; showing them all at once is chaos). Click anything to see its name.
rep("const vis = v3.z < 1 && Math.abs(v3.x) < 1.05 && Math.abs(v3.y) < 1.05 && d < 7 && d > 0.35 && L._seen !== false;",
    "const vis = v3.z < 1 && Math.abs(v3.x) < 1.05 && Math.abs(v3.y) < 1.05 && d < (L._custom || (L._game && L._el && L._el.classList.contains('game')) ? 7 : 2.4) && d > 0.35 && L._seen !== false;")
# dollhouse: the Hostel gets one made from its new scan; view from higher up, a bit further out, centred on the room
shutil.copy(S+'/r2new/room2_doll.splat', OUT+'/dollhouse2.splat')
rep("  dollDist = m.size * 1.15;","  dollDist = m.size * 1.45;")
rep("  const to = { yaw: yaw, pitch: -0.95 };","  const to = { yaw: yaw, pitch: -1.15 };")
rep("  const c = new THREE.Vector3(m.centerX || 0, 0.9, m.centerZ || 0);","  const c = new THREE.Vector3(m.centerX || 0, 0.5, m.centerZ || 0);")
# release build: drop the test-only hooks (the test build keeps them via objs2/game_block_test.js)
import re as _re
if 'TEST' not in os.environ:
    h=_re.sub(r"\n  window\.NS\.pieces = .*?\n","\n",h); h=_re.sub(r"\n  window\.NS\.solve = .*?\n","\n",h)
    h=_re.sub(r"window\.NS\.tagAt = tagAt; window\.NS\._dbg = .*?\n","window.NS.tagAt = tagAt;\n",h)
    h=h.replace("window.NS = {","window.NS = {   // small console API: NS.pose(), NS.setPose(x, z, yaw), NS.near(), NS.interact()\n ",1)
open(OUT+'/room.html','w').write(h)
print('room.html', len(h))
