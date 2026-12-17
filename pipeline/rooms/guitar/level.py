import numpy as np, sys
sys.path.insert(0,'.')
d=np.load('dec.npz'); M=np.load('M.npy'); c=np.load('c0.npy'); a=d['alpha']; rgb=d['rgb']; s=np.exp(d['logs'])
q=d['q']/np.linalg.norm(d['q'],axis=1,keepdims=True)
f=np.load('floor.npy'); nrm,mu=f[:3],f[3:]
y=np.array([0,1.,0]); v=np.cross(nrm,y); sn=np.linalg.norm(v); cs=nrm@y
Kx=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]]); R1=np.eye(3)+Kx+Kx@Kx*((1-cs)/sn**2)
M2=R1@M; P=(d['pos']-c)@M2.T; P[:,1]-=(R1@mu)[1]
w,x,yy,z=q.T
R=np.stack([np.stack([1-2*(yy*yy+z*z),2*(x*yy-w*z),2*(x*z+w*yy)],-1),np.stack([2*(x*yy+w*z),1-2*(x*x+z*z),2*(yy*z-w*x)],-1),np.stack([2*(x*z-w*yy),2*(yy*z+w*x),1-2*(x*x+yy*yy)],-1)],1)
k=s.argmin(1); n=R[np.arange(len(k)),:,k]@M2.T
ss=np.sort(s,1); flat=(ss[:,0]<0.35*ss[:,1])&(a>0.15)&(np.linalg.norm(P,axis=1)<10)
vt=flat&(np.abs(n[:,1])<0.15)
ang=np.arctan2(n[vt,2],n[vt,0])%(np.pi/2); wt=a[vt]*ss[vt,1]*ss[vt,2]
h,e=np.histogram(ang,bins=180,range=(0,np.pi/2),weights=wt); print("peaks",[(round(np.degrees(e[j]),1),round(h[j],3)) for j in np.argsort(h)[-8:][::-1]])
sm=np.convolve(np.concatenate([h[-5:],h,h[:5]]),np.ones(11)/11,'valid'); th=e[np.argmax(sm)]+np.pi/360
print('wall angle',np.degrees(th),'peak/mean',(sm.max()/sm.mean()).round(2))
np.savez('lev_tmp.npz',M2=M2,off=(R1@mu)[1],th=th)
