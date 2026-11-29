import numpy as np, sys, json
sys.path.insert(0,'../tools'); from splatio import DT, write_splat
from scipy.spatial.transform import Rotation as Ro
d=np.load('dec.npz'); M=np.load('Mf0.npy'); K=0.18
P=(d['pos']@M.T+[0,8.3,0])*K
X0,X1,Z0,Z1,CEIL,FL=-1.75,1.95,-2.36,1.46,3.0,0.0
cx,cz=(X0+X1)/2,(Z0+Z1)/2
P[:,0]-=cx; P[:,2]-=cz; X0-=cx; X1-=cx; Z0-=cz; Z1-=cz
keep=(P[:,0]>X0)&(P[:,0]<X1)&(P[:,2]>Z0)&(P[:,2]<Z1)&(P[:,1]>FL-0.02)&(P[:,1]<CEIL)&(d['alpha']>=0.02)
print('kept',keep.sum(),'of',len(P))
q=d['q'][keep]; q=q/np.linalg.norm(q,axis=1,keepdims=True)
qr=(Ro.from_matrix(M)*Ro.from_quat(q[:,[1,2,3,0]])).as_quat()[:,[3,0,1,2]]
s=np.exp(d['logs'][keep])*K; al=d['alpha'][keep]; rgb=np.clip(d['rgb'][keep],0,1); p=P[keep]

# ---- painted room shell: flat discs on each plane, placed just outside all the scanned content
GREEN=np.array([0.62,0.69,0.48]); WHITE=np.array([0.82,0.81,0.74]); FLOOR=np.array([0.85,0.84,0.80]); CEILC=np.array([0.83,0.82,0.77])
sp=0.035; r=0.032; th=0.003; E=0.015
def plane(o,u,v,nu,nv,col,normal_axis):
    # grid over o + i*u*sp + j*v*sp
    i,j=np.meshgrid(np.arange(nu),np.arange(nv),indexing='ij'); i=i.ravel(); j=j.ravel()
    pts=o+np.outer(i*sp,u)+np.outer(j*sp,v)
    rng=np.random.default_rng(len(pts)); pts=pts+np.outer(rng.uniform(-.004,.004,len(pts)),u)+np.outer(rng.uniform(-.004,.004,len(pts)),v)
    sc=np.full((len(pts),3),r); sc[:,normal_axis]=th
    c=np.clip(col*(1+rng.normal(0,0.012,(len(pts),1))),0,1)
    return pts,sc,c
W,D,H=X1-X0,Z1-Z0,CEIL-FL
parts=[]
# floor (y) and ceiling
parts.append(plane(np.array([X0-E,FL-0.012,Z0-E]),np.array([1,0,0]),np.array([0,0,1]),int((W+2*E)/sp)+2,int((D+2*E)/sp)+2,FLOOR,1))
parts.append(plane(np.array([X0-E,CEIL+0.01,Z0-E]),np.array([1,0,0]),np.array([0,0,1]),int((W+2*E)/sp)+2,int((D+2*E)/sp)+2,CEILC,1))
# walls: x0, x1 (normal x), z0 (normal z, white), z1 = curtain side (green)
parts.append(plane(np.array([X0-E,FL-0.02,Z0-E]),np.array([0,1,0]),np.array([0,0,1]),int((H+0.05)/sp)+2,int((D+2*E)/sp)+2,WHITE,0))
parts.append(plane(np.array([X1+E,FL-0.02,Z0-E]),np.array([0,1,0]),np.array([0,0,1]),int((H+0.05)/sp)+2,int((D+2*E)/sp)+2,GREEN,0))   # the green wall
parts.append(plane(np.array([X0-E,FL-0.02,Z0-E]),np.array([1,0,0]),np.array([0,1,0]),int((W+2*E)/sp)+2,int((H+0.05)/sp)+2,WHITE,2))
parts.append(plane(np.array([X0-E,FL-0.02,Z1+E]),np.array([1,0,0]),np.array([0,1,0]),int((W+2*E)/sp)+2,int((H+0.05)/sp)+2,GREEN,2))
wp=np.concatenate([x[0] for x in parts]); ws=np.concatenate([x[1] for x in parts]); wc=np.concatenate([x[2] for x in parts])
print('shell splats',len(wp))
n=len(p)+len(wp)
a=np.zeros(n,DT)
a['p']=np.concatenate([p,wp]); a['s']=np.concatenate([s,ws])
a['c'][:,:3]=np.clip(np.concatenate([rgb,wc])*255,0,255).round(); a['c'][:,3]=np.concatenate([np.clip(al*255,0,255).round(),np.full(len(wp),255)])
wq=np.tile([1,0,0,0],(len(wp),1))
a['r']=np.clip(np.concatenate([qr,wq])*128+128,0,255).astype(np.uint8)
imp=-(a['c'][:,3].astype(float)*np.prod(a['s'],1)); a=a[np.argsort(imp)]
write_splat('room4.splat',a)
real=np.zeros(len(P),bool)
np.save('real_p.npy',p.astype(np.float32)); np.save('real_c.npy',np.c_[rgb,al].astype(np.float32))
meta=dict(dims=dict(w=round(W,2),d=round(D,2),h=round(H,2)),box=[X0,X1,Z0,Z1],ceil=CEIL,shift=[cx,cz],K=K)
json.dump(meta,open('room4_meta.json','w')); print(meta)
