import numpy as np
d=np.load('dec.npz'); p=d['pos']; a=d['alpha']; s=np.exp(d['logs']); q=d['q']/np.linalg.norm(d['q'],axis=1,keepdims=True)
def normals(q,s):
    w,x,y,z=q.T
    R=np.stack([np.stack([1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],-1),np.stack([2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],-1),np.stack([2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)],-1)],1)
    k=s.argmin(1); return R[np.arange(len(k)),:,k]
c=np.median(p[a>0.3],0); R90=np.percentile(np.linalg.norm(p[a>0.3]-c,axis=1),85)
ss=np.sort(s,1); m=(a>0.3)&(np.linalg.norm(p-c,axis=1)<R90)&(ss[:,0]<0.2*ss[:,1])
n=normals(q[m],s[m]); w=ss[m,1]*ss[m,2]*a[m]
n[n[:,2]<0]*=-1
rng=np.random.default_rng(0); idx=rng.choice(len(n),min(200000,len(n)),replace=False,p=w/w.sum()); N=n[idx]
# fibonacci sphere candidates; score = number of normals within 6 deg (axis, both signs)
K=6000; i=np.arange(K)+.5; phi=np.arccos(1-i/K); th=np.pi*(1+5**.5)*i
C=np.stack([np.cos(th)*np.sin(phi),np.sin(th)*np.sin(phi),np.cos(phi)],1)
sc=np.array([(np.abs(N@cc)>np.cos(np.radians(6))).sum() for cc in C])
a1=C[sc.argmax()]
# refine a1 by mean of inliers
for _ in range(5):
    inl=N[np.abs(N@a1)>np.cos(np.radians(5))]; inl=inl*np.sign(inl@a1)[:,None]; a1=inl.mean(0); a1/=np.linalg.norm(a1)
# second axis: perpendicular to a1 maximizing support
perp=np.cross(a1,[1,0,0]); perp/=np.linalg.norm(perp); perp2=np.cross(a1,perp)
best=None
for t in np.radians(np.arange(0,180,0.5)):
    v=np.cos(t)*perp+np.sin(t)*perp2; s2=(np.abs(N@v)>np.cos(np.radians(5))).sum()
    if best is None or s2>best[0]: best=(s2,v)
a2=best[1]; a3=np.cross(a1,a2)
sup=[(np.abs(N@v)>np.cos(np.radians(5))).mean() for v in (a1,a2,a3)]
print('axes',np.round([a1,a2,a3],3).tolist(),'support',np.round(sup,3))
np.save('axes.npy',np.stack([a1,a2,a3])); np.save('c0.npy',c)
