import numpy as np, sys
sys.path.insert(0,'../tools'); from splatio import read_splat, write_splat
from scipy.spatial import cKDTree
from scipy import ndimage
old=read_splat('old2.splat'); new=read_splat('room2_clean.splat')
po=old['p']; pn=new['p']; ao=old['c'][:,3]/255; an=new['c'][:,3]/255
tn=cKDTree(pn[an>0.15])
d,_=tn.query(po, distance_upper_bound=0.12)
miss=np.isinf(d)&(ao>0.35)&(po[:,1]>0.03)&(po[:,1]<2.6)
print('old missing in new (opaque):',miss.sum())
# keep only solid clusters: voxel 6 cm, components with lots of splats (real objects, not specks)
q=po[miss]; v=np.floor(q/0.06).astype(int); v-=v.min(0)
G=np.zeros(v.max(0)+1,bool); G[tuple(v.T)]=True
lab,n=ndimage.label(G,structure=np.ones((3,3,3)))
L=lab[tuple(v.T)]; cnt=np.bincount(L)
big=[i for i in range(1,n+1) if cnt[i]>=400]
keepm=np.isin(L,big)
print('clusters',n,'big',len(big))
for i in sorted(big,key=lambda i:-cnt[i])[:15]:
    s=q[L==i]; print(i,cnt[i],'x',s[:,0].min().round(2),s[:,0].max().round(2),'y',s[:,1].min().round(2),s[:,1].max().round(2),'z',s[:,2].min().round(2),s[:,2].max().round(2))
idx=np.nonzero(miss)[0][keepm]
np.save('add_idx.npy',idx)
