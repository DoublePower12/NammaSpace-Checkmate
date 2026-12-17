import numpy as np, sys
sys.path.insert(0,'../tools'); from splatio import read_splat, write_splat, DT
from scipy.spatial.transform import Rotation as Ro
d=np.load('dec.npz'); x=np.load('xf.npz'); R,k,T,c=x['R'],float(x['k']),x['T'],x['c']
p=d['p']; X=((p-c)@R.T)*k+T
o=read_splat('../site/room2.splat'); P=o['p']
lo=np.percentile(P,0.5,0)-0.3; hi=np.percentile(P,99.5,0)+0.3
keep=np.all((X>lo)&(X<hi),1)&(d['op']>0.02)
print('keep',keep.sum(),'of',len(X), lo.round(2), hi.round(2))
q=d['q'][keep]  # w,x,y,z
qr=Ro.from_matrix(R)*Ro.from_quat(q[:,[1,2,3,0]]); qq=qr.as_quat()  # x,y,z,w
a=np.zeros(keep.sum(),DT)
a['p']=X[keep]; a['s']=d['sc'][keep]*k
a['c'][:,:3]=(d['rgb'][keep]*255).round(); a['c'][:,3]=(d['op'][keep]*255).round()
wxyz=qq[:,[3,0,1,2]]; a['r']=np.clip(wxyz*128+128,0,255).astype(np.uint8)
# order by importance like antimatter splat (opacity*volume) so big ones come first
imp=-(a['c'][:,3].astype(float)*np.prod(a['s'],1))
a=a[np.argsort(imp)]
write_splat('room2_new.splat',a); np.save('keepidx.npy',np.nonzero(keep)[0])
