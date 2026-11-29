import numpy as np, sys, itertools
sys.path.insert(0,'../tools'); from splatio import read_splat
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation as Ro
from scipy.spatial import cKDTree
d=np.load('dec.npz'); p=d['p']; a=d['op']; s=d['sc']; q=d['q']
def normals(q,s):
    w,x,y,z=q.T
    R=np.stack([np.stack([1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],-1),np.stack([2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],-1),np.stack([2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)],-1)],1)
    k=s.argmin(1); return R[np.arange(len(k)),:,k]
c=np.median(p[a>0.4],0); R90=np.percentile(np.linalg.norm(p[a>0.4]-c,axis=1),90)
ss=np.sort(s,1); m=(a>0.4)&(np.linalg.norm(p-c,axis=1)<R90); flat=m&(ss[:,0]<0.25*ss[:,1])
n=normals(q[flat],s[flat]); wt=ss[flat,1]*ss[flat,2]*a[flat]
idx=np.random.default_rng(0).choice(len(n),min(150000,len(n)),replace=False,p=wt/wt.sum()); N=n[idx]
f=lambda v: -np.mean(np.max(np.abs(N@Ro.from_rotvec(v).as_matrix().T),1)**8)
best=min((minimize(f,Ro.random(random_state=i).as_rotvec(),method='Powell') for i in range(20)),key=lambda r:r.fun)
M=Ro.from_rotvec(best.x).as_matrix()
if np.linalg.det(M)<0: M[2]*=-1
print('M',M.round(3), 'R90',R90)
# target
o=read_splat('../site/room2.splat'); P=o['p'][o['c'][:,3]>100]
P=P[np.random.default_rng(1).choice(len(P),min(60000,len(P)),replace=False)]
src=p[(a>0.4)&(np.linalg.norm(p-c,axis=1)<R90)]; src=src[np.random.default_rng(2).choice(len(src),min(60000,len(src)),replace=False)]
tree=cKDTree(P)
cubes=[np.array(m) for m in itertools.product(*[[-1,0,1]]*9) if False]
perms=[]
for pm in itertools.permutations(range(3)):
    for sg in itertools.product([1,-1],repeat=3):
        Q=np.zeros((3,3)); 
        for i in range(3): Q[i,pm[i]]=sg[i]
        if np.linalg.det(Q)>0: perms.append(Q)
def ext(X): return np.percentile(X,95,0)-np.percentile(X,5,0)
res=[]
for Q in perms:
    R=Q@M; X=(src-c)@R.T
    k=np.median(ext(P)/ext(X)); X=X*k; X+=np.median(P,0)-np.median(X,0)
    dd,_=tree.query(X); sc=np.mean(dd<0.1)
    res.append((sc,R,k))
res.sort(key=lambda r:-r[0]); print([round(r[0],3) for r in res[:6]])
sc,R,k=res[0]
# similarity ICP (Umeyama)
X0=src-c; T=np.median(P,0)-np.median((X0@R.T)*k,0)
for it in range(40):
    X=(X0@R.T)*k+T; dd,ii=tree.query(X); thr=max(0.05,np.percentile(dd,60)); mm=dd<thr
    A=X0[mm]; B=P[ii[mm]]
    ma,mb=A.mean(0),B.mean(0); A0=A-ma; B0=B-mb
    U,S,Vt=np.linalg.svd(B0.T@A0/len(A)); D=np.eye(3); D[2,2]=np.sign(np.linalg.det(U@Vt))
    R=U@D@Vt; k=np.trace(np.diag(S)@D)/(A0**2).sum(1).mean(); T=mb-k*R@ma
    if it%10==9: print(it, 'inl<5cm',np.mean(dd<0.05).round(3),'med',np.median(dd).round(4),'k',round(k,4))
np.savez('xf.npz',R=R,k=k,T=T,c=c)
