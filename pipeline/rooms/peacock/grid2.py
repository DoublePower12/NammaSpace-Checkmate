import numpy as np, sys, json
sys.path.insert(0,'../tools'); from splatio import read_splat
from roomkit import start_pose, floorplan, rle
from scipy import ndimage
from PIL import Image
p=np.load('real_p.npy'); c4=np.load('real_c.npy'); meta=json.load(open('room4_meta.json'))
hx,hz=meta['box'][1],meta['box'][3]; res=0.1
x0,z0=-hx-0.3,-hz-0.3; w=int(np.ceil((2*hx+0.6)/res)); h=int(np.ceil((2*hz+0.6)/res))
al=c4[:,3]
def occ(amin,thr,band=(0.2,1.6)):
    m=(p[:,1]>band[0])&(p[:,1]<band[1])&(al>amin)
    j=((p[m,0]-x0)/res).astype(int); i=((p[m,2]-z0)/res).astype(int); ok=(i>=0)&(j>=0)&(i<h)&(j<w)
    acc=np.zeros((h,w)); np.add.at(acc,(i[ok],j[ok]),1); return acc
ims=[]
for amin in (0.5,0.7,0.85):
    acc=occ(amin,0); print(amin,[ (t,(acc>t).mean().round(3)) for t in (5,10,20,40,80)])
    ims.append(np.clip(acc/40*255,0,255).astype(np.uint8))
Image.fromarray(np.hstack(ims)).resize((w*3*6,h*6),Image.NEAREST).save('occ.png')
acc=occ(0.7,0)
o=acc>20
o=ndimage.binary_opening(o,iterations=1)
jj,ii=np.meshgrid(np.arange(w),np.arange(h)); xc=x0+(jj+0.5)*res; zc=z0+(ii+0.5)*res
g=o|(np.abs(xc)>hx-0.12)|(np.abs(zc)>hz-0.12)
c=dict(res=res,x0=round(x0,4),z0=round(z0,4),w=w,h=h)
x,z,big=start_pose(c,g); g=g|~big
from splatio import DT
a=np.zeros(len(p),DT); a['p']=p; a['c'][:,:3]=np.clip(c4[:,:3]*255,0,255); a['c'][:,3]=np.clip(al*255,0,255); a['s']=0.01
size=round(max(2*hx,2*hz)+0.6,3)
floorplan(a,size,'floorplan4.png',g,c)
# solid map (objects only, no outer walls) for line of sight / aiming
solid=o&~((np.abs(xc)>hx-0.12)|(np.abs(zc)>hz-0.12))
json.dump(dict(c=c,rle=rle(g.astype(np.uint8)),solid=rle(solid.astype(np.uint8)),start=[round(x,3),round(z,3)],size=size),open('grid4.json','w'))
np.save('grid4.npy',g); print('start',x,z,'size',size,'blocked',g.mean().round(3),'free cells',(~g).sum())
