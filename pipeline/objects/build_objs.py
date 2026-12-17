import sys, json, numpy as np
sys.path.insert(0,'../tools'); sys.path.insert(0,'.')
from splatio import *; from grow import region_grow
from defs import *
from PIL import Image, ImageDraw, ImageFont
E='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/'
import sys as _s
jobs=[('objects4.json',E+'r4/room4_real.splat',R4,4.42,0.3)] if 'r4' in _s.argv else [('objects1.json',E+'eg/room.splat',R1,7.717,0.08),('objects2.json',E+'eg/room2.splat',R2,8.25,0.2),('objects3.json',E+'r3b/room3.splat',R3,6.81,0.12)]
rng=np.random.default_rng(0); f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',12)
for out,sp,defs,size,AM in jobs:
    a=read_splat(sp); p=a['p']; col=a['c'][:,:3].astype(float); al=a['c'][:,3]/255
    objs=[]; img,hit,top=topdown2(a,0,0,size,768); im=Image.fromarray(img); d=ImageDraw.Draw(im)
    for k,D in enumerate(defs):
        name,cat,x,z,riddle=D[:5]; ov=D[5] if len(D)>5 else {}
        near=(np.hypot(p[:,0]-x,p[:,2]-z)<0.3)&(al>AM)&(p[:,1]>0.08)&(p[:,1]<2.4)
        y=float(np.median(p[near,1])) if near.sum()>10 else 1.0
        y=ov.get('y',y)
        if cat=='Door': ids=np.array([],int); y=1.1
        else:
            ids=region_grow(p,col,al,(x,y,z),tol=ov.get('tol',60),maxR=ov.get('maxR',0.8 if cat not in('Furniture',) else 1.2),amin=AM,seedR=0.3,ymin=0.12)
            if len(ids)<30: ids=np.array([],int)
        if len(ids)>2500: ids=rng.choice(ids,2500,replace=False)
        pts=p[ids].round(3)
        top_y=float(np.percentile(pts[:,1],95))+0.15 if len(pts) else y+0.3
        o=dict(name=name,cat=cat,x=round(float(pts[:,0].mean()) if len(pts) else x,3),y=round(min(top_y,2.3),3),z=round(float(pts[:,2].mean()) if len(pts) else z,3),
               pts=pts.ravel().tolist())
        if riddle=='EXIT': o['door']=True
        elif riddle: o['riddle']=riddle
        objs.append(o)
        c=(255,210,60) if riddle and riddle!='EXIT' else ((90,200,255) if riddle=='EXIT' else (200,200,200))
        for (px,py,pz) in pts[::3]:
            u=(px/size+.5)*768; v=(pz/size+.5)*768; d.point((u,v),fill=c)
        u=(o['x']/size+.5)*768; v=(o['z']/size+.5)*768; d.text((u+4,v-6),f"{name} ({len(pts)})",fill=(255,255,255),font=f)
    json.dump(objs,open(out,'w'),separators=(',',':'))
    im.save(out.replace('.json','_check.png')); print(out,[(o['name'],len(o['pts'])//3) for o in objs])
