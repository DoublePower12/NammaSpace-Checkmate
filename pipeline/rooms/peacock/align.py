import numpy as np
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation as Ro
d=np.load('dec.npz'); p=d['pos']; a=d['alpha']; s=np.exp(d['logs']); q=d['q']/np.linalg.norm(d['q'],axis=1,keepdims=True); rgb=d['rgb']
def normals(q,s):
    w,x,y,z=q.T
    R=np.stack([np.stack([1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],-1),np.stack([2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],-1),np.stack([2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)],-1)],1)
    k=s.argmin(1); return R[np.arange(len(k)),:,k]
c=np.median(p[a>0.4],0); R90=np.percentile(np.linalg.norm(p[a>0.4]-c,axis=1),90)
ss=np.sort(s,1); m=(a>0.4)&(np.linalg.norm(p-c,axis=1)<R90); flat=m&(ss[:,0]<0.25*ss[:,1])
n=normals(q[flat],s[flat]); wt=ss[flat,1]*ss[flat,2]*a[flat]
idx=np.random.default_rng(0).choice(len(n),min(150000,len(n)),replace=False,p=wt/wt.sum()); N=n[idx]
f=lambda v: -np.mean(np.max(np.abs(N@Ro.from_rotvec(v).as_matrix().T),1)**8)
best=min((minimize(f,Ro.random(random_state=i).as_rotvec(),method='Powell') for i in range(12)),key=lambda r:r.fun)
M=Ro.from_rotvec(best.x).as_matrix()
if np.linalg.det(M)<0: M[2]*=-1
print('M',M.round(3))
np.save('M.npy',M); np.save('c0.npy',c)
