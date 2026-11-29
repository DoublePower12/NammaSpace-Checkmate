import numpy as np, json, sys
from scipy import ndimage
from splatio import *
def rle(g):
    f=g.ravel(); out=[]; i=0
    while i<len(f):
        j=i
        while j<len(f) and f[j]==f[i]: j+=1
        out.append(f"{int(f[i])}{j-i}"); i=j
    return ",".join(out)+","
def collision(a, hx, hz, res=0.1, band=(0.15,1.8), thr=2.5, wall=0.12):
    x0,z0=-hx-0.3,-hz-0.3; w=int(np.ceil((2*hx+0.6)/res)); h=int(np.ceil((2*hz+0.6)/res))
    p=a['p']; al=a['c'][:,3]/255.0; m=(p[:,1]>band[0])&(p[:,1]<band[1])&(al>0.15)
    j=((p[m,0]-x0)/res).astype(int); i=((p[m,2]-z0)/res).astype(int); ok=(i>=0)&(j>=0)&(i<h)&(j<w)
    acc=np.zeros((h,w)); np.add.at(acc,(i[ok],j[ok]),al[m][ok])
    occ=acc>thr
    occ=ndimage.binary_opening(occ,iterations=1)
    jj,ii=np.meshgrid(np.arange(w),np.arange(h)); xc=x0+(jj+0.5)*res; zc=z0+(ii+0.5)*res
    out=(np.abs(xc)>hx-wall)|(np.abs(zc)>hz-wall)
    g=occ|out
    return dict(res=res,x0=round(x0,4),z0=round(z0,4),w=w,h=h), g, acc
def start_pose(c,g,face_target=None):
    free=~g; lab,n=ndimage.label(free); sizes=ndimage.sum(free,lab,range(1,n+1)); big=lab==(1+int(np.argmax(sizes)))
    dist=ndimage.distance_transform_edt(big); i,j=np.unravel_index(np.argmax(dist),dist.shape)
    x=c['x0']+(j+0.5)*c['res']; z=c['z0']+(i+0.5)*c['res']
    return x,z,big
def floorplan(a, size, path, g=None, c=None, W=768):
    from PIL import Image, ImageDraw
    img,hit,top=topdown2(a,0,0,size,W,ymax=1.9,ymin=-0.4,amin=12)
    im=Image.fromarray(img)
    if g is not None:
        edge=g&~ndimage.binary_erosion(g,border_value=1)
        d=ImageDraw.Draw(im); k=W/size
        for i,j in zip(*np.nonzero(edge)):
            x=c['x0']+j*c['res']; z=c['z0']+i*c['res']; u=(x/size+.5)*W; v=(z/size+.5)*W
            d.rectangle([u,v,u+c['res']*k,v+c['res']*k],fill=(125,240,181))
    im.save(path)
