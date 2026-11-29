import numpy as np, sys, json
sys.path.insert(0,'../tools'); from splatio import read_splat, write_splat
from scipy.spatial import cKDTree
from scipy import ndimage
a=read_splat('room2_new.splat'); p=a['p']; al=a['c'][:,3]/255; s=a['s'].max(1)
g=np.load('../objs2/Hostel_room_grid.npy'); c=json.load(open('../objs2/grids12.json'))['Hostel room']['c']
# free walking cells, shrunk 25 cm away from anything solid, so walls/furniture surfaces are never touched
free=ndimage.binary_erosion(g==0,iterations=1)
j=np.floor((p[:,0]-c['x0'])/c['res']).astype(int); i=np.floor((p[:,2]-c['z0'])/c['res']).astype(int)
ok=(i>=0)&(j>=0)&(i<c['h'])&(j<c['w'])
inside=np.zeros(len(p),bool); inside[ok]=free[i[ok],j[ok]]
band=(p[:,1]>0.2)&(p[:,1]<2.6)
cand=inside&band
# keep anything that sits in a dense cluster of solid splats (real thin objects like a lamp cable)
solid=al>0.5
tree=cKDTree(p[solid]); cnt=np.array([len(x) for x in tree.query_ball_point(p[cand],0.06)])
rm=np.zeros(len(p),bool); rm[np.nonzero(cand)[0][cnt<12]]=True
print('candidates',cand.sum(),'remove',rm.sum(), 'vis weight', (al[rm]*s[rm]**2).sum()/(al*s**2).sum())
write_splat('room2_clean.splat',a[~rm]); np.save('rm.npy',rm)
