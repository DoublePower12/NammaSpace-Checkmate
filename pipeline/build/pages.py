import re
S='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad'; O=S+'/site'
g=open(S+'/eg/game.html').read()
NAV='''<a class="brand" href="index.html"><span class="mark"><i class="ti ti-map-2"></i></span><b>NAMMA SPACE</b></a>
  <div class="links">
    <a %s href="index.html"><i class="ti ti-device-gamepad-2"></i><span>Escape Grid</span></a>
    <a %s href="room.html"><i class="ti ti-3d-cube-sphere"></i><span>3D room</span></a>
    <a %s href="plan.html"><i class="ti ti-layout-board"></i><span>Floor plan</span></a>
    <a %s href="capture.html"><i class="ti ti-video"></i><span>Capture</span></a>
    <a %s href="process.html"><i class="ti ti-cpu"></i><span>Processing</span></a>
    <a %s href="about.html"><i class="ti ti-info-circle"></i><span>About</span></a>
  </div>'''
def nav(on):
    keys=['grid','room','plan','capture','process','about']
    return NAV%tuple('class="on"' if k==on else '' for k in keys)
navre=re.compile(r'<a class="brand" href="index.html">.*?</div>', re.S)

# ---------- index.html = the game grid; real rooms fill the first row
g=navre.sub(lambda m: nav('grid'), g, count=1)
g=g.replace('<title>Escape Grid · Namma Space</title>','<title>Namma Space · Escape Grid</title>')
g=g.replace('<span class="kicker"><i class="ti ti-device-gamepad-2"></i> ROUND 2 · POIs + SEARCH + PATHFINDING</span>',
            '<span class="kicker"><i class="ti ti-device-gamepad-2"></i> TECHFEST IIT BOMBAY · NAMMA SPACE · ROUND 2</span>')
g=g.replace('<p class="sub">Every room someone scans becomes a level on the grid. Find the clues hidden at real spots in each 3D room, crack the door code, then route your way out of the building.</p>',
            '<p class="sub">Every room we scanned is a level. Start top-left and play along the first row: solve the riddles, find the jigsaw pieces hidden on real objects in each 3D room (4 in the first room, up to 9 in the last), and put the puzzle together to open the door.</p>')
g=g.replace("""const REAL = {
  '1,1': { id: 1, name: 'Our room', dims: '6.9 × 4.8 m', img: 'thumb_room1.jpg', key: 'Our room' },
  '2,2': { id: 2, name: 'Hostel room', dims: '5.8 × 6.8 m', img: 'thumb_room2.jpg', key: 'Hostel room' }
};
const START = '0,0', EXIT = '3,3';
const PLANNED = { '0,1': 'Corridor', '0,2': 'Study', '0,3': 'Store room', '1,0': 'Kitchen', '1,2': 'Corridor', '1,3': 'Balcony',
                  '2,0': 'Lab', '2,1': 'Washroom', '2,3': 'Lounge', '3,0': 'Gym', '3,1': 'Office', '3,2': 'Stairs' };
const DOORS = [['0,0','0,1'],['0,1','1,1'],['1,1','1,2'],['1,2','2,2'],['2,2','3,2'],['3,2','3,3'],
               ['0,1','0,2'],['0,2','0,3'],['0,3','1,3'],['0,0','1,0'],['1,0','2,0'],['2,0','2,1'],['2,1','3,1'],['3,1','3,0'],['2,2','2,3']];""",
"""const REAL = {
  '0,1': { id: 1, name: 'Our room', dims: '6.9 × 4.8 m', img: 'thumb_room1.jpg', key: 'Our room' },
  '0,2': { id: 2, name: 'Hostel room', dims: '5.8 × 6.8 m', img: 'thumb_room2.jpg', key: 'Hostel room' },
  '0,3': { id: 3, name: 'Guitar room', dims: '6.0 × 4.9 m', img: 'thumb_room3.jpg', key: 'Guitar room' }
};
// filmed and tracked, 3D model still training: shown with a real frame from its video, not playable yet
const SOON = { '1,3': { name: 'Room 4', img: 'thumb_room4.jpg' } };
const START = '0,0', EXIT = '3,3';
const PLANNED = { '1,0': 'Kitchen', '1,1': 'Corridor', '1,2': 'Study', '2,0': 'Lab', '2,1': 'Washroom', '2,2': 'Lounge', '2,3': 'Corridor',
                  '3,0': 'Gym', '3,1': 'Office', '3,2': 'Stairs' };
const DOORS = [['0,0','0,1'],['0,1','0,2'],['0,2','0,3'],['0,3','1,3'],['1,3','2,3'],['2,3','3,3'],
               ['0,0','1,0'],['1,0','1,1'],['1,1','1,2'],['1,2','2,2'],['2,2','3,2'],['3,2','3,3'],['1,0','2,0'],['2,0','2,1'],['2,1','3,1'],['3,1','3,0']];""")
g=g.replace("""    } else if (k === START || k === EXIT) {""","""    } else if (SOON[k]) {
      el.classList.add('real', 'soon');
      el.innerHTML = `<span class="badge ph">Coming soon</span><img src="${SOON[k].img}" alt="Frame from the ${SOON[k].name} video"><div class="cap"><b>${SOON[k].name}</b><small>Filmed · 3D still training</small></div>`;
    } else if (k === START || k === EXIT) {""")
g=g.replace(".tile.real.escaped { border-color: var(--yellow); }",
 ".tile.real.escaped { border-color: var(--yellow); }\n  .tile.soon { cursor: default; border-color: rgba(156,201,186,.5); border-style: dashed; box-shadow: none; }\n  .tile.soon:hover { transform: none; box-shadow: none; }\n  .tile.soon img { filter: grayscale(.6) brightness(.7); }\n  header h1 { font-size: clamp(40px, 7vw, 68px); } main { padding-top: 18px; }")
g=g.replace('Find its clues, collect the door code and open the door.','Solve the riddles, collect all the puzzle pieces and put them together at the door.')
g=g.replace('<div class="sw" style="border:2px dashed rgba(156,201,186,.6)"></i>','')
g=g.replace('<span><i class="sw" style="border:2px dashed rgba(156,201,186,.6)"></i>Placeholder slot, not scanned yet</span>',
            '<span><i class="sw" style="border:2px dashed rgba(156,201,186,.6)"></i>Placeholder or not processed yet</span>')
g=g.replace('<p class="note">Placeholder slots only show how a bigger building fits together. They contain no 3D model; each one fills in when that room is filmed and processed.</p>',
            '<p class="note">Rows 2–4 are placeholders that show how a bigger building fits together; they contain no 3D model. Room 4 has been filmed and tracked and joins the grid once its 3D model finishes training.</p>')
g=g.replace("""    <div class="panel"><i class="ti ti-map-pin"></i><b>POI tagging = clues</b><small>Clues sit at real points in each scan: furniture from the floor plan, a photo spot taken from a real video frame, and points along the filming route.</small></div>""",
"""    <div class="panel"><i class="ti ti-puzzle"></i><b>POI tagging = puzzle pieces</b><small>Each piece hides on a real object in the scan. The object's own splats were selected by region growing, so the whole object glows when you are near it. Tag your own objects the same way with one click.</small></div>""")
g=g.replace('<div class="panel"><i class="ti ti-route"></i><b>Pathfinding = Guide me</b><small>A* on the walls map routes around beds and desks, never through them. Here on the grid, it routes from room to room.</small></div>',
            '<div class="panel"><i class="ti ti-route"></i><b>Pathfinding = Guide me</b><small>A* on the walls-and-furniture map routes around beds and desks. You cannot walk through them either. Here on the grid, it routes from room to room.</small></div>')
g=g.replace("<div><small>Rooms escaped</small><b id=\"sEsc\">0/2</b></div>","<div><small>Rooms escaped</small><b id=\"sEsc\">0/3</b></div>")
g=g.replace("explored <b>${order.length}</b> of 16 tiles","explored <b>${order.length}</b> of 16 tiles")
g=g.replace('<p class="sub">','<p class="sub">',1)
g=g.replace('</main>','</main>\n<footer style="text-align:center;color:var(--muted);font-size:12.5px;padding:0 16px 30px">Namma Space · Techfest IIT Bombay 2026 · <a href="about.html">How we built it</a></footer>')
g=g.replace("ok ? 'Escaped ✓' : 'Locked'","ok ? 'Escaped ✓' : 'Play'")
assert "'0,3': { id: 3" in g and 'SOON[k]' in g
open(O+'/index.html','w').write(g)

# ---------- about.html = old home page
a=open(S+'/eg/index.html').read()
a=navre.sub(lambda m: nav('about'), a, count=1)
a=a.replace('href="game.html"','href="index.html"')
a=a.replace('<a class="cta" href="plan.html"><i class="ti ti-3d-cube-sphere"></i><b>Explore our room</b>','<a class="cta" href="room.html"><i class="ti ti-3d-cube-sphere"></i><b>Explore our rooms</b>')
open(O+'/about.html','w').write(a)

# ---------- game.html now just forwards to the grid (old links keep working)
open(O+'/game.html','w').write('<!doctype html><meta charset="utf-8"><title>Escape Grid</title><meta http-equiv="refresh" content="0; url=grid.html"><script>location.replace("grid.html")</script><a href="grid.html">Escape Grid</a>')

for p,on in [('capture.html','capture'),('process.html','process'),('plan.html','plan')]:
    t=open(S+'/eg/'+p).read()
    t=navre.sub(lambda m: nav(on), t, count=1) if p!='capture.html' else t
    t=t.replace('href="game.html"','href="index.html"')
    open(O+'/'+p,'w').write(t)
r=open(O+'/room.html').read().replace('href="game.html"','href="index.html"')
open(O+'/room.html','w').write(r)
import subprocess; print(subprocess.run(['grep','-c','game.html',*[O+'/'+x for x in ['index.html','about.html','room.html','plan.html','process.html','capture.html']]],capture_output=True,text=True).stdout)

# ---------- escape-room skin on the other pages, and the new grid page
SKIN=[('#08262b','#0e110f'),('#061d21','#08090a'),('#0f3d44','#1a1e1c'),('#145058','#262b28'),('rgba(15,61,68,','rgba(18,21,19,'),('rgba(15, 61, 68,','rgba(18, 21, 19,'),
      ('rgba(6,29,33,','rgba(8,10,9,'),('rgba(8,38,43,','rgba(12,14,13,'),('#2bb673','#3ddc84'),('#7df0b5','#8dffb9'),('#eaf7f1','#ece6d6'),
      ('#9cc9ba','#a39b88'),('#ddf3ea','#e9e2cf'),('rgba(43,182,115,','rgba(61,220,132,'),('rgba(43, 182, 115,','rgba(61, 220, 132,'),('#17855a','#1d7a48'),
      ('rgba(125,240,181,','rgba(141,255,185,'),('rgba(156,201,186,','rgba(163,155,136,'),('rgba(20,80,88,','rgba(26,30,28,')]
for p in ['about.html','plan.html','process.html','capture.html']:
    t=open(O+'/'+p).read()
    t=t.replace('<a class="brand" href="index.html"><span class="mark"><i class="ti ti-map-2"></i></span><b>NAMMA SPACE</b></a>','<a class="brand" href="index.html"><span class="mark"><i class="ti ti-door-exit"></i></span><b>NAMMA SPACE</b></a>')
    open(O+'/'+p,'w').write(t)
import shutil
shutil.copy(S+'/build/index.html', O+'/index.html')
open(O+'/labels.json','w').write('[]\n')

# ---------- the grid moves to grid.html; the home page is the landing page, now escape-room styled, with a huge ENTER THE GRID
shutil.copy(S+'/build/index.html', O+'/grid.html')
g=open(O+'/grid.html').read()
g=g.replace('<a class="on" href="index.html"><i class="ti ti-device-gamepad-2"></i><span>Escape Grid</span></a>','<a href="index.html"><i class="ti ti-home"></i><span>Home</span></a><a class="on" href="grid.html"><i class="ti ti-device-gamepad-2"></i><span>Escape Grid</span></a>')
g=g.replace("history.replaceState(null, '', 'index.html')","history.replaceState(null, '', 'grid.html')")
open(O+'/grid.html','w').write(g)
h=open(S+'/eg/index.html').read()
h=h.replace('family=Anton&family=Inter','family=Anton&family=Creepster&family=Special+Elite&family=Inter')
h=h.replace('href="game.html"','href="grid.html"')
h=re.sub(r'<a class="brand" href="index.html">.*?</div>', '''<a class="brand" href="index.html"><span class="mark"><i class="ti ti-door-exit"></i></span><b>NAMMA SPACE</b></a>
  <div class="links">
    <a href="grid.html"><i class="ti ti-device-gamepad-2"></i><span>Escape Grid</span></a>
    <a href="room.html?room=1"><i class="ti ti-3d-cube-sphere"></i><span>Explore rooms</span></a>
    <a href="plan.html"><i class="ti ti-layout-board"></i><span>Floor plans</span></a>
    <a href="capture.html"><i class="ti ti-video"></i><span>Capture</span></a>
    <a href="process.html"><i class="ti ti-cpu"></i><span>Processing</span></a>
  </div>''', h, count=1, flags=re.S)
old_ctas=h[h.index('    <span class="kicker">'):h.index('  </div>\n</header>')]
h=h.replace(old_ctas,'''    <span class="kicker sign"><i class="ti ti-lock"></i> TECHFEST IIT BOMBAY · TEAM CHECKMATE</span>
    <h1 class="display">Namma<span>Space</span></h1>
    <p class="tag">Four real rooms, filmed on a phone and rebuilt in 3D. <b class="creepy">Can you get out?</b></p>
    <a class="enter" href="grid.html"><span class="exitbox">EXIT</span><b>Enter the grid</b><small>Solve the riddles · find the puzzle pieces · open every door</small></a>
    <div class="ctas">
      <a class="cta" href="room.html?room=1"><i class="ti ti-search"></i><b>Explore &amp; search</b><small>Free roam, no game</small></a>
      <a class="cta" href="capture.html"><i class="ti ti-video"></i><b>Film a room</b><small>Live coaching while you film</small></a>
      <a class="cta" href="plan.html"><i class="ti ti-layout-board"></i><b>Floor plans</b><small>Every room from above</small></a>
    </div>
''')
h=h.replace('</style>','''  /* escape-room mood on top of the CheckMate checkerboard */
  body::after { content: ''; position: fixed; inset: 0; pointer-events: none; z-index: 5; background: radial-gradient(ellipse at 50% 40%, transparent 45%, rgba(2,10,12,.78) 100%); }
  @keyframes flick { 0%, 18%, 22%, 60%, 64%, 100% { opacity: 1; } 20%, 62% { opacity: .35; } }
  @keyframes glowp { 0%, 100% { box-shadow: 0 8px 0 #17855a, 0 0 30px rgba(43,182,115,.45); } 50% { box-shadow: 0 8px 0 #17855a, 0 0 60px rgba(43,182,115,.85); } }
  .sign { animation: flick 7s infinite; border-color: var(--green) !important; box-shadow: 0 0 18px rgba(43,182,115,.4); }
  h1.display { text-shadow: 0 0 34px rgba(43,182,115,.35), 0 5px 0 #02100f; }
  .creepy { font-family: Creepster, Impact, sans-serif; font-weight: 400; letter-spacing: .06em; color: #ff6b6b; font-size: 1.35em; text-shadow: 0 0 14px rgba(255,107,107,.5); }
  .enter { display: flex; flex-direction: column; align-items: center; gap: 6px; text-decoration: none; margin: 6px auto 18px; padding: 26px 20px 22px; border-radius: 18px;
           background: var(--green); color: var(--teal-900); border: 3px solid var(--green-light); animation: glowp 2.4s ease-in-out infinite; transition: transform .12s; }
  .enter:hover { transform: translateY(-3px) scale(1.01); } .enter:active { transform: translateY(3px); }
  .enter b { font-family: Creepster, Impact, sans-serif; font-weight: 400; font-size: clamp(36px, 6.5vw, 58px); letter-spacing: .08em; line-height: 1; }
  .enter small { font-size: 13.5px; font-weight: 600; opacity: .85; }
  .exitbox { font: 700 13px Inter, sans-serif; letter-spacing: .2em; color: #eafff2; background: #0e5c2e; border: 2px solid #b8ffd4; padding: 3px 10px; border-radius: 3px; box-shadow: 0 0 14px rgba(61,220,132,.8); animation: flick 6s infinite; }
  .center { z-index: 6; } nav { z-index: 20; }
</style>''')
open(O+'/index.html','w').write(h)
for f in ['plan.html','process.html','capture.html','about.html']:
    t=open(O+'/'+f).read().replace('href="index.html"><i class="ti ti-device-gamepad-2"></i>','href="grid.html"><i class="ti ti-device-gamepad-2"></i>')
    open(O+'/'+f,'w').write(t)

# ---------- Capture + Processing pages describe what we actually did this round
c=open(O+'/capture.html').read()
c=c.replace("  ['Three heights + corners + middle turn', 'The recommended walking path.'],",
"""  ['Three heights + corners + middle turn', 'The recommended walking path.'],
  ['Never stop recording', 'One continuous take per room. Stopping half-way split one of our rooms into separate pieces in COLMAP.'],
  ['Circle the key objects', 'Walk a slow 3/4 circle (1-1.5 m away) around anything that will become a point of interest: desk, wardrobe, bed. We skipped this once and the desk came out badly.'],""")
open(O+'/capture.html','w').write(c)
p=open(O+'/process.html').read()
i=p.index('const S = ['); j=p.index('];',i)+2
p=p[:i]+r"""const S = [
  { i: 'ti-photo', t: 'Pick the sharp frames', d: 'Frames are pulled from the video and the blurry ones are thrown out (variance of the Laplacian). In the Hostel room 11 of 156 frames were removed.', r: R => (R.frames_kept || '~150-1,200') + ' frames' },
  { i: 'ti-camera', t: 'Find where the phone was (COLMAP)', d: 'COLMAP on a free Colab GPU: sequential matching with loop detection. When a room was filmed in two videos we add bridge pairs between them so it solves as one room.', r: R => (R.frames || '?') + ' camera positions' },
  { i: 'ti-3d-cube-sphere', t: 'Train the Gaussian splats (Brush)', d: 'Brush on our own laptops grows ~2 million coloured blobs until every camera view matches the real frame. We cap image size at 1280 px so it fits in laptop memory.', r: R => '10,000-25,000 steps' },
  { i: 'ti-ruler-measure', t: 'Level, straighten and scale', d: 'Our Python scripts find the floor plane, line the walls up with the axes and set real-world size (from the phone height and known furniture sizes). The Hostel room re-scan was also lined up with its first scan to add back a corner the new video missed.', r: R => R.dims ? R.dims.w.toFixed(1) + ' × ' + R.dims.d.toFixed(1) + ' m' : 'done' },
  { i: 'ti-wand', t: 'Tidy (outside only)', d: 'Splats outside the room walls and see-through specks are dropped; nothing inside the room is removed. In the Peacock room plain backdrop planes coloured from the scan sit behind the real walls to hide holes.', r: R => R.splats ? (R.splats / 1e6).toFixed(1) + ' M splats kept' : 'done' },
  { i: 'ti-layout-board', t: 'Walls map, objects and floor plan', d: 'A 10 cm walls-and-furniture map (stops you walking through things and feeds A*), every object picked out of the scan by region growing (for search, glow and puzzle pieces), the floor plan and a capture report.', r: R => R.report ? 'Grade ' + R.report.grade + ' (' + R.report.score + '/100)' : 'done' }
];"""+p[j:]
p=p.replace('Six automatic steps turn the phone video into a room you can walk through.','Six steps turn a phone video into a room you can walk through, search and get routed in.')
p=p.replace('It runs in our free Google Colab notebook (steps 1, 2, 5, 6) and the Brush trainer on an ordinary laptop (step 3).','COLMAP runs in a free Google Colab notebook (step 2), Brush trains on an ordinary laptop (step 3), and our Python scripts do the rest (steps 1, 4, 5, 6).')
open(O+'/process.html','w').write(p)
