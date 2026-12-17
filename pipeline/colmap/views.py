import numpy as np, sys, json, zipfile, io
sys.path.insert(0,'.'); from colmap import *
from PIL import Image
S='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/'
def T3():
    Mf=np.load(S+'r3b/Mf.npy'); L=np.load(S+'r3b/lev_tmp.npz'); c=np.load(S+'r3b/c0.npy'); off=float(L['off'])
    X0,X1,Z0,Z1,CEIL=-3.6,15.5,-9.9,5.6,8.9; K=2.8/CEIL*0.9; cx,cz=(X0+X1)/2,(Z0+Z1)/2
    return (lambda C: ((C-c)@Mf.T - [cx,off,cz])*K), Mf
def T4():
    M=np.load(S+'r4/Mf0.npy'); m=json.load(open(S+'r4/room4_meta.json')); K=m['K']; sx,sz=m['shift']
    return (lambda C: (C@M.T+[0,8.3,0])*K - [sx,0,sz]), M
out={}
for key,base,zf,T,box,prefix in [('Guitar room','g3','room_plus_desk_colmap.zip',T3,(-2.6,2.6,-2.0,2.1),'g'),('Peacock room','p4','room3_colmap.zip',T4,(-1.7,1.7,-1.75,1.75),'p')]:
    f,Rw=T(); cams=read_cameras(base+'/sparse/0/cameras.bin'); ims=sorted(read_images(base+'/sparse/0/images.bin'),key=lambda i:i['name'])
    fy=cams[1]['params'][1]; fov=2*np.degrees(np.arctan(540/fy))
    rows=[]
    for im in ims:
        R=qmat(im['q']); C=-R.T@np.array(im['t']); fw=R.T@np.array([0,0,1.0])
        p=f(C[None])[0]; F=Rw@fw; F/=np.linalg.norm(F)
        rows.append((im['name'],p,F))
    ins=[r for r in rows if box[0]<r[1][0]<box[1] and box[2]<r[1][2]<box[3] and 0.3<r[1][1]<2.2]
    print(key,'frames',len(rows),'inside',len(ins),'height pct',np.percentile([r[1][1] for r in rows],[10,50,90]).round(2))
    # filming path for the Tour
    path=[[round(float(r[1][0]),2),round(float(r[1][2]),2),round(float(np.arctan2(-r[2][0],-r[2][2])),3)] for r in ins[::max(1,len(ins)//70)]]
    # 12 real-vs-3D pairs spread through the capture
    z=zipfile.ZipFile('/mnt/user-data/uploads/'+zf); views=[]
    for n,i in enumerate(np.linspace(5,len(ins)-6,12).astype(int)):
        nm,p,F=ins[i]
        img=Image.open(io.BytesIO(z.read('images/'+nm))).convert('RGB').resize((1280,720),Image.LANCZOS)
        fn=f'{prefix}{n+1:02d}.jpg'; img.save('../vids/views2/'+fn,quality=82)
        views.append(dict(img='views2/'+fn,p=[round(float(v),3) for v in p],yaw=round(float(np.arctan2(-F[0],-F[2])),4),pitch=round(float(np.arcsin(np.clip(F[1],-1,1))),4),fov=round(float(fov),3),aspect=1.7778))
    out[key]=dict(views=views,path=path); print(views[0])
json.dump(out,open(S+'vids/colmap_views.json','w'))
