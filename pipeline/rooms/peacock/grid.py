import numpy as np, sys, json
sys.path.insert(0,'../tools'); from splatio import read_splat
from roomkit import collision, start_pose, floorplan, rle
from scipy import ndimage
a=read_splat('room4.splat'); meta=json.load(open('room4_meta.json'))
hx,hz=meta['box'][1],meta['box'][3]
for thr in (2,3,4,6):
    c,g,acc=collision(a,hx,hz,thr=thr); print(thr,'blocked',g.mean().round(3))
thr=float(sys.argv[1]) if len(sys.argv)>1 else 3
c,g,acc=collision(a,hx,hz,thr=thr)
x,z,big=start_pose(c,g)
g=g|~big   # keep only the part you can reach
size=round(max(2*hx,2*hz)+0.6,3)
floorplan(a,size,'floorplan4.png',g,c)
json.dump(dict(c=c,rle=rle(g.astype(np.uint8)),start=[x,z],size=size),open('grid4.json','w'))
np.save('grid4.npy',g); print('start',x,z,'size',size,'blocked',g.mean().round(3))
