import json, re, numpy as np
from scipy import ndimage
S='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad'; O=S+'/site'
h=open(O+'/room.html').read()
rj=json.load(open(O+'/room.json'))
def unrle(s,w,hh):
    g=np.zeros(w*hh,np.uint8); i=0
    for t in s.split(','):
        if not t: continue
        n=int(t[1:]); g[i:i+n]=int(t[0]); i+=n
    return g.reshape(hh,w)
rooms=[]
for idx,nm in enumerate(['Our room','Hostel room','Guitar room','Peacock room']):
    ln=[l for l in h.split('\n') if l.lstrip().startswith("{ name: '%s'"%nm)][0]
    get=lambda pat: re.search(pat,ln).group(1)
    c=dict(res=float(get(r"res: ([\d.]+)")),x0=float(get(r"x0: (-?[\d.]+)")),z0=float(get(r"z0: (-?[\d.]+)")),w=int(get(r" w: (\d+), h")),h=int(get(r", h: (\d+), rle")))
    g=unrle(get(r"rle: '([^']*)'"),c['w'],c['h'])
    dims=dict(w=float(get(r"dims: \{ w: ([\d.]+)")),d=float(get(r"d: ([\d.]+), h")),h=float(get(r"dims: \{[^}]*h: ([\d.]+)")))
    if idx==0: D=rj['dims']
    else:
        lab,n=ndimage.label(g==0); sz=ndimage.sum(np.ones_like(lab),lab,range(1,n+1)); m=lab==(1+int(np.argmax(sz)))
        ii,jj=np.nonzero(m); cx=c['x0']+(jj.min()+jj.max()+1)/2*c['res']; cz=c['z0']+(ii.min()+ii.max()+1)/2*c['res']
        D=dict(dims, x0=round(cx-dims['w']/2,3), x1=round(cx+dims['w']/2,3), z0=round(cz-dims['d']/2,3), z1=round(cz+dims['d']/2,3))
        if idx==1: D=dict(dims, x0=-3.0, x1=2.95, z0=-3.5, z1=3.45, w=5.95, d=6.95)   # wall lines measured in the scan
    items=[]
    for o in json.load(open(O+'/objects%d.json'%(idx+1))):
        p=np.array(o['pts']).reshape(-1,3)
        name=o['name']; cat=o['cat']
        if o.get('door') or cat=='Door':
            # door leaf against the nearest wall
            dx=min(abs(o['x']-D['x0']),abs(o['x']-D['x1'])); dz=min(abs(o['z']-D['z0']),abs(o['z']-D['z1']))
            x=o['x'] if dz<dx else (D['x0'] if abs(o['x']-D['x0'])<abs(o['x']-D['x1']) else D['x1'])
            z=o['z'] if dx<=dz else (D['z0'] if abs(o['z']-D['z0'])<abs(o['z']-D['z1']) else D['z1'])
            w,d=(0.9,0.12) if dz<dx else (0.12,0.9)
            items.append(dict(name='Door',label=name if name!='Door' else ('Exit door' if o.get('door') else 'Door'),x=round(x,2),z=round(z,2),w=w,d=d,rot=0)); continue
        if len(p)>=30:
            lo=np.percentile(p,4,axis=0); hi=np.percentile(p,96,axis=0)
            x,z,w,d=(lo[0]+hi[0])/2,(lo[2]+hi[2])/2,hi[0]-lo[0],hi[2]-lo[2]
        elif idx==0 and name=='Bed': x,z,w,d=1.75,0.29,2.93,2.89     # hand-measured box, turned to match the scan
        else: x,z,w,d=o['x'],o['z'],0.6,0.6
        kind='Window' if cat=='Window' else ('Bed' if name.startswith('Bed') else 'Item')
        items.append(dict(name=kind,label=name,x=round(x,2),z=round(z,2),w=round(max(w,.15),2),d=round(max(d,.15),2),rot=0))
    R=dict(id=idx+1,name=nm,dims=D,map=dict(centerX=0,centerZ=0,size=float(get(r"size: ([\d.]+)"))),
           floorplan=get(r"floorplan: '([^']*)'"),coverage=get(r"coverage: '([^']*)'") if 'coverage:' in ln else '',items=items)
    if idx==0: R.update(path=rj['path'],report=rj['report'])
    elif idx==1:
        m=re.search(r"report: (\{.*\}) \}",ln); R['report']=json.loads(m.group(1)) if m else None
        R['path']=json.loads(re.search(r"path: (\[\[.*?\]\])",ln).group(1))
    rooms.append(R)
json.dump([dict(r,items=[]) for r in rooms],open(O+'/rooms.json','w'),separators=(',',':'))   # the drawn plan image already has the furniture
print([ (r['name'],r['dims'],len(r['items'])) for r in rooms])

p=open(S+'/eg/plan.html').read()
p=re.sub(r'<a class="brand" href="index.html">.*?</div>', open(O+'/process.html').read().split('<nav>')[1].split('</nav>')[0].strip().replace('class="on" href="process.html"','href="process.html"').replace(' href="plan.html"',' class="on" href="plan.html"',1), p, count=1, flags=re.S)
p=p.replace("const show = { dims: true, furniture: true, scan: false, path: false, coverage: false };",
            "const show = { dims: true, furniture: true, scan: true, path: false, coverage: false };\nconst RID = Math.max(1, parseInt(new URLSearchParams(location.search).get('room'), 10) || 1);")
p=p.replace("""  try { R = await (await fetch('room.json', { cache: 'no-store' })).json(); }
  catch (e) { document.querySelector('.mapbox').insertAdjacentHTML('beforeend', '<div class="err">No room data found (room.json).</div>'); return; }
  try { const r = await fetch('plan.json', { cache: 'no-store' }); if (r.ok) items = (await r.json()).items || []; } catch (e) {}
  if (EDIT) { try { const s = localStorage.getItem('ns-plan'); if (s) items = JSON.parse(s); } catch (e) {} }""",
"""  let all = [];
  try { all = await (await fetch('rooms.json', { cache: 'no-store' })).json(); R = all[Math.min(RID, all.length) - 1]; }
  catch (e) { document.querySelector('.mapbox').insertAdjacentHTML('beforeend', '<div class="err">No room data found (rooms.json).</div>'); return; }
  // furniture boxes come from each object's own splats in the scan, so they line up with the scan and its door
  items = (R.items || []).map(it => Object.assign({}, it));
  if (EDIT) { try { const s = localStorage.getItem('ns-plan-' + R.id); if (s) items = JSON.parse(s); } catch (e) {} }
  const tabs = document.createElement('div'); tabs.className = 'toggles'; tabs.style.marginBottom = '10px';
  tabs.innerHTML = all.map(r => `<a class="tg ${r.id === R.id ? 'on' : ''}" style="text-decoration:none" href="plan.html?room=${r.id}"><i class="ti ti-home"></i> Room ${r.id} · ${r.name}</a>`).join('');
  document.querySelector('.mapbox').prepend(tabs);
  document.querySelectorAll('a.enter').forEach(a => a.href = 'room.html?room=' + R.id);
  if (!R.report) { const g = document.querySelector('.grade'); if (g) g.closest('.card').style.display = 'none'; }
  if (!R.coverage) { const b = document.querySelector('.tg[data-k="coverage"]'); if (b) b.style.display = 'none'; }
  if (!(R.path && R.path.length)) { const b = document.querySelector('.tg[data-k="path"]'); if (b) b.style.display = 'none'; }""")
p=p.replace("localStorage.setItem('ns-plan', JSON.stringify(items))","localStorage.setItem('ns-plan-' + R.id, JSON.stringify(items))")
p=p.replace("if (it.name === 'Bed') {","if (it.name === 'Bed' && false) {")
p=p.replace('href="game.html"','href="index.html"')
assert "rooms.json" in p and 'RID' in p
open(O+'/plan.html','w').write(p)

# ---------- clean architectural floor plans for the minimap (no scan speckle, no glow)
from PIL import Image, ImageDraw, ImageFont
FB=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',15)
FS=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',12)
def draw_plan(R, path, W=768):
    size=R['map']['size']; cx,cz=R['map']['centerX'],R['map']['centerZ']
    P=lambda x,z: (((x-cx)/size+.5)*W, ((z-cz)/size+.5)*W)
    S=W/size
    im=Image.new('RGBA',(W,W),(6,29,33,255)); d=ImageDraw.Draw(im,'RGBA')
    D=R['dims']; x0,x1,z0,z1=D['x0'],D['x1'],D['z0'],D['z1']
    a=P(x0,z0); b=P(x1,z1)
    d.rectangle([a,b],fill=(15,61,68,255))
    g=0.5
    k=np.ceil(x0/g)*g
    while k<x1: u=P(k,0)[0]; d.line([(u,a[1]),(u,b[1])],fill=(43,182,115,40),width=1); k+=g
    k=np.ceil(z0/g)*g
    while k<z1: v=P(0,k)[1]; d.line([(a[0],v),(b[0],v)],fill=(43,182,115,40),width=1); k+=g
    # furniture: free-standing footprints from the collision map + tagged furniture along the walls, drawn as clean boxes
    from scipy import ndimage as ndi
    gf=json.load(open('/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/objs2/grids_final.json'))[str(R['id'])]; c=gf['c']
    G=unrle(gf['rle'],c['w'],c['h']).astype(bool)
    ii,jj=np.mgrid[0:c['h'],0:c['w']]; xc=c['x0']+(jj+.5)*c['res']; zc=c['z0']+(ii+.5)*c['res']
    band=~((xc>x0+0.3)&(xc<x1-0.3)&(zc>z0+0.3)&(zc<z1-0.3))
    F=ndi.binary_opening(G,iterations=1)&((xc>x0)&(xc<x1)&(zc>z0)&(zc<z1))
    lab,nl=ndi.label(F)
    objs=json.load(open(O+'/objects%d.json'%R['id']))
    def oname(mx,mz,r):
        cand=sorted((np.hypot(o['x']-mx,o['z']-mz),o['name']) for o in objs if not o.get('door') and o['cat'] not in ('Window','Wall','Door','Device','Clothes','Bag','Other'))
        return cand[0][1] if cand and cand[0][0]<r else ''
    rects=[]
    for k in range(1,nl+1):
        m=lab==k; area=m.sum()*c['res']**2
        if area<0.1 or (m&band).sum()>0.25*m.sum(): continue
        bx0,bx1=xc[m].min()-.05,xc[m].max()+.05; bz0,bz1=zc[m].min()-.05,zc[m].max()+.05
        rects.append([bx0,bz0,bx1,bz1,oname((bx0+bx1)/2,(bz0+bz1)/2,max(0.8,0.6*max(bx1-bx0,bz1-bz0)))])
    for it in R['items']:
        if it['name'] in ('Door','Window') or it['w']*it['d']<0.12: continue
        o=next((o for o in objs if o['name']==it['label']),None)
        if not o or o['cat'] not in ('Furniture','Bedding'): continue
        if any(r[0]<=it['x']<=r[2] and r[1]<=it['z']<=r[3] for r in rects): continue
        rects.append([it['x']-it['w']/2,it['z']-it['d']/2,it['x']+it['w']/2,it['z']+it['d']/2,it['label']])
    if R['id']==2:   # drawn from our own hand sketch of the hostel room, placed on the scan's walls
        rects=[[-3.0,-1.2,-1.8,3.45,'Storage'],[-3.0,-3.0,-2.5,-1.7,'Shelf'],[-2.05,-3.2,-1.0,-1.4,'Table'],
               [0.2,0.0,2.95,3.45,'Bed'],[1.3,-2.55,2.95,-0.6,'Table']]
    if R['id']==1:   # our own tape-measured furniture for Room 1 (turned to match the scan)
        rects=[r for r in rects if r[4] not in ('Bed','Desk','Window seat','Pillows','Office chair')]
        for nm,x,z,w_,d_ in [('Bed',1.75,0.29,2.93,2.89),('Desk',-1.06,1.91,1.79,0.98),('Office chair',-1.06,1.05,0.5,0.5),('Window seat',-3.17,0.03,0.95,4.68)]:
            rects.append([x-w_/2,z-d_/2,x+w_/2,z+d_/2,nm])
    if R['id']==3:   # Guitar room: the same boxes the walls map makes solid (read off the scan's top view)
        keep=[r for r in rects if r[4] in ('Desk',)]
        rects=keep+[[-1.05,-0.6,0.66,2.1,'Bed'],[-1.65,1.45,-1.05,2.15,'Nightstand'],[-0.92,-1.97,0.3,-1.35,'Dresser'],
                    [1.17,-0.225,1.61,0.375,'Chair'],[-2.07,0.08,-1.08,1.01,'Hanging chair']]
    for bx0,bz0,bx1,bz1,nm in rects:
        p_=P(max(bx0,x0),max(bz0,z0)); q_=P(min(bx1,x1),min(bz1,z1))
        d.rounded_rectangle([p_,q_],radius=5,fill=(43,182,115,60),outline=(125,240,181,255),width=2)
    for bx0,bz0,bx1,bz1,nm in rects:
        if not nm: continue
        u,v=P((bx0+bx1)/2,(bz0+bz1)/2); tw=d.textlength(nm,font=FS)
        d.rounded_rectangle([u-tw/2-4,v-9,u+tw/2+4,v+9],radius=4,fill=(6,29,33,210)); d.text((u-tw/2,v-7),nm,font=FS,fill=(234,247,241,255))
    # walls
    t=max(4,int(0.1*S))
    d.rectangle([a[0]-t,a[1]-t,b[0]+t,b[1]+t],outline=(221,243,234,255),width=t)
    # windows and doors sit in the wall
    if R['id']==2:
        R=dict(R, items=[dict(name='Window',label='Window',x=-1.5,z=-3.5,w=1.6,d=0.1),dict(name='Door',label='Door (exit)',x=-0.65,z=3.45,w=0.9,d=0.12)])
    for it in R['items']:
        if it['name']=='Window':
            dx=min(abs(it['x']-x0),abs(it['x']-x1)); dz=min(abs(it['z']-z0),abs(it['z']-z1))
            L=max(it['w'],it['d'],0.6)
            if dz<dx:
                z=z0 if abs(it['z']-z0)<abs(it['z']-z1) else z1; p=P(it['x']-L/2,z); q=P(it['x']+L/2,z)
                yy=p[1]+(-t/2 if z==z0 else t/2); d.rectangle([p[0],yy-t/2,q[0],yy+t/2],fill=(59,167,255,255)); d.line([p[0],yy,q[0],yy],fill=(6,29,33,255),width=2)
            else:
                x=x0 if abs(it['x']-x0)<abs(it['x']-x1) else x1; p=P(x,it['z']-L/2); q=P(x,it['z']+L/2)
                xx=p[0]+(-t/2 if x==x0 else t/2); d.rectangle([xx-t/2,p[1],xx+t/2,q[1]],fill=(59,167,255,255)); d.line([xx,p[1],xx,q[1]],fill=(6,29,33,255),width=2)
    for it in R['items']:
        if it['name']!='Door': continue
        L=0.85; horiz=it['w']>it['d']
        if horiz:
            z=it['z']; inward=1 if abs(z-z0)<abs(z-z1) else -1; zz=z0 if inward==1 else z1
            p=P(it['x']-L/2,zz); q=P(it['x']+L/2,zz)
            d.rectangle([p[0],p[1]-t,q[0],q[1]+t],fill=(15,61,68,255))
            r=L*S; box=[p[0]-r,p[1]-r,p[0]+r,p[1]+r]
            d.arc(box,0 if inward==1 else 270,90 if inward==1 else 360,fill=(242,201,76,255),width=2)
            d.line([p,(p[0],p[1]+inward*r)],fill=(242,201,76,255),width=3)
        else:
            x=it['x']; inward=1 if abs(x-x0)<abs(x-x1) else -1; xx=x0 if inward==1 else x1
            p=P(xx,it['z']-L/2); q=P(xx,it['z']+L/2)
            d.rectangle([p[0]-t,p[1],q[0]+t,q[1]],fill=(15,61,68,255))
            r=L*S; box=[q[0]-r,q[1]-r,q[0]+r,q[1]+r]
            d.arc(box,270 if inward==1 else 180,360 if inward==1 else 270,fill=(242,201,76,255),width=2)
            d.line([q,(q[0]+inward*r,q[1])],fill=(242,201,76,255),width=3)
        lab=it.get('label','Door'); tw=d.textlength(lab,font=FS); m=P(it['x'],it['z'])
        d.text((min(max(m[0]-tw/2,4),W-tw-4),m[1]+(14 if m[1]<W/2 else -26)),lab,font=FS,fill=(242,201,76,255))
    # scale bar
    d.line([(20,W-24),(20+S,W-24)],fill=(221,243,234,255),width=3); d.text((20,W-44),'1 m',font=FS,fill=(221,243,234,255))
    im.convert('RGB').save(path)
for R in rooms: draw_plan(R, O+'/floorplan%d.png'%R['id'])
print('floor plans drawn')
