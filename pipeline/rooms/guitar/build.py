import numpy as np, sys
sys.path.insert(0,'/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/tools')
from splatio import *
from scipy.spatial.transform import Rotation as Ro
d=np.load('dec.npz'); L=np.load('lev_tmp.npz'); c=np.load('c0.npy'); a=d['alpha']; rgb=d['rgb']
th=np.radians(18.5); C,S=np.cos(th),np.sin(th); Ry=np.array([[C,0,S],[0,1,0],[-S,0,C]])
Mf=Ry@L['M2']; P=(d['pos']-c)@Mf.T; P[:,1]-=float(L['off'])
# ceiling: horizontal opaque surfaces high up
op=(a>0.3)&(np.linalg.norm(P,axis=1)<12)
h,e=np.histogram(P[op,1],bins=60,range=(0,15)); 
np.save('Mf.npy',Mf)
inr=op&(P[:,1]>0.2)
print('opaque xz pct 1/99',np.percentile(P[inr][:,[0,2]],[1,99],axis=0).round(2).tolist())
print('height pct 50/90/98/99.5',np.percentile(P[op,1],[50,90,98,99.5]).round(2))
np.save('P_lev.npy',P.astype(np.float32))
