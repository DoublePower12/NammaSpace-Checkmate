import numpy as np, sys
sys.path.insert(0,'../tools'); from splatio import read_splat, write_splat
from scipy.spatial import cKDTree
old=read_splat('old2.splat'); new=read_splat('room2_clean.splat')
po=old['p']; ao=old['c'][:,3]/255; so=old['s'].max(1)
pn=new['p']; an=new['c'][:,3]/255
reg=(po[:,0]<-0.6)&(po[:,2]<-1.1)&(po[:,1]>0.02)&(po[:,1]<2.65)&(po[:,0]>-3.2)&(po[:,2]>-3.75)
cand=reg&(ao>0.12)&(so<0.12)
# not already covered by the new scan
tn=cKDTree(pn[an>0.08]); d,_=tn.query(po[cand],distance_upper_bound=0.08); idx=np.nonzero(cand)[0][np.isinf(d)]
# solid stuff only: lots of neighbours close by (floaters are isolated puffs)
to=cKDTree(po[idx]); nb=np.array([len(x) for x in to.query_ball_point(po[idx],0.05)])
idx=idx[nb>=10]
print('adding',len(idx))
out=np.concatenate([new,old[idx]])
imp=-(out['c'][:,3].astype(float)*np.prod(out['s'],1)); out=out[np.argsort(imp)]
write_splat('room2_merged.splat',out)
