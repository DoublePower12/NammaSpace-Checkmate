import numpy as np
from collections import deque
def region_grow(p, col, al, seed, tol=55, maxR=0.9, v=0.05, amin=0.25, ymin=0.05, ymax=2.5, seedR=0.25):
    sx,sy,sz=seed
    m=(al>amin)&(np.hypot(p[:,0]-sx,p[:,2]-sz)<maxR+0.1)&(p[:,1]>ymin)&(p[:,1]<ymax)&(np.abs(p[:,1]-sy)<maxR+0.4)
    idx=np.nonzero(m)[0]
    if len(idx)==0: return idx
    q=p[idx]; key=np.floor(q/v).astype(np.int64)
    uk,inv=np.unique(key,axis=0,return_inverse=True); inv=inv.ravel()
    n=len(uk); csum=np.zeros((n,3)); np.add.at(csum,inv,col[idx]); cnt=np.bincount(inv,minlength=n)
    cmean=csum/cnt[:,None]
    lut={tuple(k):i for i,k in enumerate(uk)}
    cen=(uk+0.5)*v
    d=np.linalg.norm(cen-np.array(seed),axis=1); s0=np.argsort(d)[:max(1,int((d<seedR).sum()))]
    s0=[i for i in s0 if d[i]<seedR] or [int(np.argmin(d))]
    seen=np.zeros(n,bool); seen[s0]=True; dq=deque(s0)
    rsum=cmean[s0].sum(0); rn=len(s0)
    offs=[(a,b,c) for a in (-1,0,1) for b in (-1,0,1) for c in (-1,0,1) if (a,b,c)!=(0,0,0)]
    while dq:
        i=dq.popleft(); k=uk[i]
        for o in offs:
            j=lut.get((k[0]+o[0],k[1]+o[1],k[2]+o[2]))
            if j is None or seen[j]: continue
            if np.hypot(cen[j,0]-sx,cen[j,2]-sz)>maxR: continue
            if np.linalg.norm(cmean[j]-rsum/rn)>tol: continue
            seen[j]=True; dq.append(j); rsum+=cmean[j]; rn+=1
    return idx[seen[inv]]
