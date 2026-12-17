import numpy as np, sys
sys.path.insert(0,'../tools'); from splatio import read_splat
from scipy.spatial import cKDTree
from scipy.signal import fftconvolve
d=np.load('dec.npz'); p=d['p']; a=d['op']
M=np.array([[-0.998,-0.07,0.001],[0.07,-0.994,0.084],[-0.005,0.084,0.996]])
c=np.median(p[a>0.4],0)
o=read_splat('../site/room2.splat'); P=o['p'][o['c'][:,3]>60]
src=p[(a>0.1)&(np.linalg.norm(p-c,axis=1)<15)]; src=src[np.random.default_rng(0).choice(len(src),min(150000,len(src)),replace=False)]
G=0.05; NG=200
def img(X):  # top view occupancy over x,z, using points between 0.2 and 2.2 m
    H,_,_=np.histogram2d(X[:,0],X[:,2],bins=NG,range=[[-5,5],[-5,5]]); return np.log1p(H)
def vh(X): h,_=np.histogram(X[:,1],bins=120,range=[-3,3]); return h
Pm=P[(P[:,1]>0.3)&(P[:,1]<2.0)]
IT=img(Pm); IT-=IT.mean()
allb=[]
UPS=[]
for ax in range(3):
    for sg in (1,-1):
        Q=np.zeros((3,3)); o=[i for i in range(3) if i!=ax]
        Q[1,ax]=sg; Q[0,o[0]]=1; Q[2,o[1]]=1
        if np.linalg.det(Q)<0: Q[2,o[1]]=-1
        UPS.append(Q)
for up,Q in enumerate(UPS):
    best=None
    F=Q@M   # flipping y and z keeps a proper rotation
    X=(src-c)@F.T
    for k in np.arange(0.15,0.5,0.025):
        Y=X*k
        # vertical: match floor (densest low layer) — find shift so y-histograms correlate
        hT=vh(P); hS=vh(Y); cc=np.correlate(hT-hT.mean(),hS-hS.mean(),'full'); dy=(np.argmax(cc)-(len(hS)-1))*0.05
        Y=Y+[0,dy,0]; Ym=Y[(Y[:,1]>0.3)&(Y[:,1]<2.0)]
        for yaw in np.deg2rad(np.arange(0,360,5)):
            cy,sy=np.cos(yaw),np.sin(yaw); Z=Ym@np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]]).T
            Z=Z-np.median(Z,0)+np.median(Pm,0)
            IS=img(Z); IS-=IS.mean()
            cc=fftconvolve(IT,IS[::-1,::-1],mode='same'); i=np.unravel_index(np.argmax(cc),cc.shape)
            sc=cc[i]/(np.linalg.norm(IT)*np.linalg.norm(IS))
            if best is None or sc>best[0]: best=(sc,up,k,dy,yaw,i)
    print(up, best); allb.append(best)
best=max(allb,key=lambda b:b[0])
print(best); np.save('UP.npy',UPS[best[1]]); np.save('best.npy',np.array([best[0],best[1],best[2],best[3],best[4],best[5][0],best[5][1]],dtype=float))
