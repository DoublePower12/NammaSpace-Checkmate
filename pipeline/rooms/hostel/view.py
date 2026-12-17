import numpy as np, sys
sys.path.insert(0,'../tools'); from splatio import read_splat
from PIL import Image
d=np.load('dec.npz'); p=d['p']; a=d['op']; rgb=d['rgb']
M=np.array([[-0.998,-0.07,0.001],[0.07,-0.994,0.084],[-0.005,0.084,0.996]])
c=np.median(p[a>0.4],0)
X=(p-c)@M.T; m=a>0.3
def top(X,col,r,ylo,yhi,W=500):
    s=(X[:,1]>ylo)&(X[:,1]<yhi); X=X[s]; col=col[s]; o=np.argsort(X[:,1]); X=X[o]; col=col[o]
    u=((X[:,0]+r)/(2*r)*W).astype(int); v=((X[:,2]+r)/(2*r)*W).astype(int); k=(u>=0)&(u<W)&(v>=0)&(v<W)
    im=np.zeros((W,W,3),np.uint8); im[v[k],u[k]]=(col[k]*255).astype(np.uint8); return Image.fromarray(im)
print('new y pct',np.percentile(X[m][:,1],[1,5,25,50,75,95,99]))
h,e=np.histogram(X[m][:,1],bins=60,range=(-15,15)); print(list(zip(e[:-1].round(1),h)))
top(X[m],rgb[m],10,-20,20).save('new_top.png')
o=read_splat('../site/room2.splat'); P=o['p']; mo=o['c'][:,3]>60
top(P[mo],o['c'][mo,:3]/255,5,-1,3).save('old_top.png')
