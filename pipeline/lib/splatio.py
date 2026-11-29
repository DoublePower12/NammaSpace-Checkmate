import numpy as np
DT=np.dtype([("p","<f4",3),("s","<f4",3),("c","u1",4),("r","u1",4)])
def read_splat(path):
    return np.fromfile(path,dtype=DT)
def write_splat(path,a): a.astype(DT).tofile(path)
def topdown(a, cx, cz, size, W=512, ymax=2.0, ymin=-0.1, bg=(8,38,43)):
    """orthographic top view, u=(x-cx)/size+.5, v=(z-cz)/size+.5 (same as room.html worldToMap)"""
    p=a["p"]; col=a["c"]; m=(p[:,1]<ymax)&(p[:,1]>ymin)&(col[:,3]>60)
    p=p[m]; col=col[m]; o=np.argsort(p[:,1]); p=p[o]; col=col[o]
    u=((p[:,0]-cx)/size+0.5)*W; v=((p[:,2]-cz)/size+0.5)*W
    ok=(u>=0)&(u<W)&(v>=0)&(v<W); u=u[ok].astype(int); v=v[ok].astype(int); col=col[ok]
    img=np.zeros((W,W,3),np.float32); img[:]=bg; idx=v*W+u
    flat=img.reshape(-1,3); flat[idx]=col[:,:3]      # highest splat wins (sorted by height)
    hit=np.zeros(W*W,bool); hit[idx]=True
    return img.astype(np.uint8), hit.reshape(W,W)

def topdown2(a, cx, cz, size, W=768, ymax=1.9, ymin=-0.4, bg=(8,38,43), amin=12):
    """denser top view: alpha-weighted colour of the top ~25 cm of stuff in each pixel"""
    p=a["p"]; c=a["c"].astype(np.float32); m=(p[:,1]<ymax)&(p[:,1]>ymin)&(c[:,3]>amin)
    p=p[m]; c=c[m]
    u=((p[:,0]-cx)/size+0.5)*W; v=((p[:,2]-cz)/size+0.5)*W
    ok=(u>=0)&(u<W)&(v>=0)&(v<W); p=p[ok]; c=c[ok]; idx=(v[ok].astype(int))*W+u[ok].astype(int)
    top=np.full(W*W,-9.0); np.maximum.at(top,idx,p[:,1])
    near=p[:,1]>top[idx]-0.25
    w=(c[near,3]/255.0); acc=np.zeros((W*W,3)); ws=np.zeros(W*W)
    np.add.at(acc,idx[near],c[near,:3]*w[:,None]); np.add.at(ws,idx[near],w)
    img=np.zeros((W*W,3)); img[:]=bg; hit=ws>0.15
    img[hit]=acc[hit]/ws[hit,None]
    return img.reshape(W,W,3).clip(0,255).astype(np.uint8), hit.reshape(W,W), top.reshape(W,W)
