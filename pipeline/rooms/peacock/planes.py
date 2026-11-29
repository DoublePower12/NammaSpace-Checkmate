import numpy as np
d=np.load('dec.npz'); p=d['pos']; a=d['alpha']; rgb=np.clip(d['rgb'],0,1)
c=np.median(p[a>0.3],0); m=(a>0.3)&(np.linalg.norm(p-c,axis=1)<12)
P=p[m]; C=rgb[m]; rng=np.random.default_rng(0)
P=P[rng.choice(len(P),min(300000,len(P)),replace=False)] if len(P)>300000 else P
rem=np.ones(len(P),bool); out=[]
for k in range(8):
    Q=P[rem]; best=(0,None)
    for it in range(3000):
        i=rng.choice(len(Q),3,replace=False); n=np.cross(Q[i[1]]-Q[i[0]],Q[i[2]]-Q[i[0]]); L=np.linalg.norm(n)
        if L<1e-9: continue
        n/=L; dd=np.abs((Q-Q[i[0]])@n); cnt=(dd<0.08).sum()
        if cnt>best[0]: best=(cnt,(n,Q[i[0]]@n))
    n,off=best[1]; inl=np.abs(P@n-off)<0.08
    # refine
    X=P[inl&rem]; mu=X.mean(0); U,S,Vt=np.linalg.svd(X-mu,full_matrices=False); n=Vt[2]; off=mu@n
    inl=np.abs(P@n-off)<0.08
    out.append((n,off,int((inl&rem).sum()))); rem&=~inl
    print(k,np.round(n,3),round(float(off),2),int(out[-1][2]))
np.save('planes.npy',np.array([np.r_[n,off,cnt] for n,off,cnt in out]))
