import numpy as np, sys, json
sys.path.insert(0,'/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/tools')
from splatio import *
from scipy.spatial.transform import Rotation as Ro
d=np.load('dec.npz'); P=np.load('P_lev.npy'); Mf=np.load('Mf.npy')
X0,X1,Z0,Z1,CEIL=-3.6,15.5,-9.9,5.6,8.9
K=2.8/CEIL; cx,cz=(X0+X1)/2,(Z0+Z1)/2
X,Y,Z=P.T
keep=(X>X0)&(X<X1)&(Z>Z0)&(Z<Z1)&(Y>-0.35)&(Y<CEIL+0.2)
print('kept',keep.sum(),'of',len(P))
p=P[keep].copy(); p[:,0]-=cx; p[:,2]-=cz; p*=K
qx=Ro.from_matrix(Mf)
q=d['q'][keep]; q=q/np.linalg.norm(q,axis=1,keepdims=True)
qr=(qx*Ro.from_quat(q[:,[1,2,3,0]])).as_quat()[:,[3,0,1,2]]
s=np.exp(d['logs'][keep])*K; al=d['alpha'][keep]; rgb=d['rgb'][keep]
o=np.argsort(-(s.prod(1)*al))
a=np.zeros(len(p),DT); a['p']=p[o]; a['s']=s[o]; a['c'][:,:3]=np.clip(rgb[o]*255,0,255); a['c'][:,3]=np.clip(al[o]*255,0,255)
a['r']=np.clip(qr[o]*128+128,0,255).astype(np.uint8)
write_splat('room3.splat',a)
dims=dict(w=round((X1-X0)*K,2),d=round((Z1-Z0)*K,2),h=2.8)
json.dump(dict(dims=dims,half=[(X1-X0)*K/2,(Z1-Z0)*K/2]),open('room3_meta.json','w')); print(dims)
