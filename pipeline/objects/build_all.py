import sys, json, numpy as np
sys.path.insert(0,'../tools'); sys.path.insert(0,'.')
from splatio import *; from grow import region_grow
from defs import R1,R2,R3,R4
from scipy import ndimage
E='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/'
pk=json.load(open('picks.json'))
def extra(k): return [(n,c,x,z,None,dict(y=y,maxR=0.45,tol=55)) for n,c,x,z,y in pk[k]]
X2=[e for e in extra('r2') if e[0]!='Laptop']+[('Laptop','Device',2.45,-2.2,None,dict(y=0.82,maxR=0.3,tol=60))]
R1b=[(d if d[0]!='Bed' else ('Bed','Furniture',1.85,0.85,None,dict(y=0.45,maxR=1.4,tol=80,amin=0.03))) for d in R1]
R1b=[(d if d[0]!='Blue bean bag' else d[:5]+(dict(y=0.3,maxR=0.6,tol=80,amin=0.03),)) for d in R1b]
jobs=[(1,E+'eg/room.splat',R1b,0.08),(2,E+'r2new/room2_merged.splat',R2+X2,0.15),(3,E+'r3b/room3.splat',R3+extra('r3'),0.12),(4,E+'r4/room4_real.splat',R4+extra('r4'),0.3)]
only=[int(a) for a in sys.argv[1:]]
rng=np.random.default_rng(0)
def clean(pts):
    # drop stray specks: keep the biggest connected blob (5 cm voxels) and anything touching it
    if len(pts)<30: return pts
    v=np.floor(pts/0.05).astype(int); v-=v.min(0); G=np.zeros(v.max(0)+1,bool); G[tuple(v.T)]=True
    lab,n=ndimage.label(G,structure=np.ones((3,3,3))); L=lab[tuple(v.T)]; c=np.bincount(L); c[0]=0
    keep=c[L]>=max(0.15*c.max(),20)
    return pts[keep]
for n,sp,defs,AM in jobs:
    if only and n not in only: continue
    a=read_splat(sp); p=a['p']; col=a['c'][:,:3].astype(float); al=a['c'][:,3]/255
    objs=[]
    for D in defs:
        name,cat,x,z,riddle=D[:5]; ov=D[5] if len(D)>5 else {}
        near=(np.hypot(p[:,0]-x,p[:,2]-z)<0.3)&(al>AM)&(p[:,1]>0.08)&(p[:,1]<2.4)
        y=ov.get('y',float(np.median(p[near,1])) if near.sum()>10 else 1.0)
        if cat=='Door': pts=np.zeros((0,3)); y=1.1
        else:
            ids=region_grow(p,col,al,(x,y,z),tol=ov.get('tol',60),maxR=ov.get('maxR',0.8 if cat!='Furniture' else 1.2),amin=ov.get('amin',AM),seedR=0.35,ymin=0.12)
            pts=clean(p[ids]) if len(ids)>=30 else np.zeros((0,3))
            if len(pts)<30: pts=np.zeros((0,3))
            if len(pts)>2500: pts=pts[rng.choice(len(pts),2500,replace=False)]
        pts=pts.round(3)
        top_y=float(np.percentile(pts[:,1],95))+0.15 if len(pts) else y+0.3
        o=dict(name=name,cat=cat,x=round(float(pts[:,0].mean()) if len(pts) else x,3),y=round(min(top_y,2.3),3),z=round(float(pts[:,2].mean()) if len(pts) else z,3),pts=pts.ravel().tolist())
        if riddle=='EXIT': o['door']=True
        elif riddle: o['riddle']=riddle
        objs.append(o)
    if n==3:   # Guitar room is shown at corrected real size (x0.9)
        for o in objs:
            o['pts']=[round(v*0.9,3) for v in o['pts']]; o['x']=round(o['x']*0.9,3); o['y']=round(o['y']*0.9,3); o['z']=round(o['z']*0.9,3)
    json.dump(objs,open(f'objects{n}.json','w'),separators=(',',':'))
    print(n,[(o['name'],len(o['pts'])//3) for o in objs])
