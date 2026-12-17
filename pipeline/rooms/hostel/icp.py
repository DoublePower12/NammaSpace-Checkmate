import numpy as np, sys
sys.path.insert(0,'../tools'); from splatio import read_splat
from scipy.spatial import cKDTree
from PIL import Image
d=np.load('dec.npz'); p=d['p']; a=d['op']
M=np.array([[-0.998,-0.07,0.001],[0.07,-0.994,0.084],[-0.005,0.084,0.996]])
c=np.median(p[a>0.4],0)
b=np.load('best.npy'); sc,up,k,dy,yaw,i0,i1=b; UPQ=np.load('UP.npy')
o=read_splat('../site/room2.splat'); P=o['p'][o['c'][:,3]>60]
Pm=P[(P[:,1]>0.3)&(P[:,1]<2.0)]
src=p[(a>0.1)&(np.linalg.norm(p-c,axis=1)<15)]
cy,sy=np.cos(yaw),np.sin(yaw); Ry=np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]])
R=Ry@UPQ@M
X=((src-c)@R.T)*k+[0,dy,0]
Xm=X[(X[:,1]>0.3)&(X[:,1]<2.0)]
T=np.median(Pm,0)-np.median(Xm,0)+[(i0-100)*0.05,0,(i1-100)*0.05]; T[1]=dy
def save(R,k,T,name):
    X=((src-c)@R.T)*k+T
    W=500; im=np.zeros((W,W,3),np.uint8)
    for Y,ch in ((P,1),(X,0)):
        Y=Y[(Y[:,1]>0.2)&(Y[:,1]<2.2)]
        u=((Y[:,0]+5)/10*W).astype(int); v=((Y[:,2]+5)/10*W).astype(int); kk=(u>=0)&(u<W)&(v>=0)&(v<W)
        np.add.at(im[:,:,ch],(v[kk],u[kk]),40)
    Image.fromarray(im).save(name)
save(R,k,T,'ov0.png')
# ICP similarity on full 3D, starting here
tree=cKDTree(P[np.random.default_rng(1).choice(len(P),min(200000,len(P)),replace=False)]); PP=tree.data
S0=src[np.random.default_rng(2).choice(len(src),min(80000,len(src)),replace=False)]-c
for it in range(60):
    Xs=(S0@R.T)*k+T; dd,ii=tree.query(Xs); thr=max(0.04,np.percentile(dd,50)*1.0); mm=dd<thr
    A=S0[mm]; B=PP[ii[mm]]; ma,mb=A.mean(0),B.mean(0); A0=A-ma; B0=B-mb
    U,Sv,Vt=np.linalg.svd(B0.T@A0/len(A)); D=np.eye(3); D[2,2]=np.sign(np.linalg.det(U@Vt))
    R=U@D@Vt; k=np.trace(np.diag(Sv)@D)/(A0**2).sum(1).mean(); T=mb-k*R@ma
    if it%10==9: print(it,'<5cm',np.mean(dd<0.05).round(3),'<10cm',np.mean(dd<0.1).round(3),'med',np.median(dd).round(3),'k',round(k,4))
save(R,k,T,'ov1.png'); np.savez('xf.npz',R=R,k=k,T=T,c=c)
