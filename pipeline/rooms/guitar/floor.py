import sys, numpy as np
sys.path.insert(0,'../tools'); from splatio import read_splat, write_splat, DT
a=read_splat('room3_s.splat')
sp=0.035; r=0.032; th=0.003
def plane(x0,x1,z0,z1,y,col,seed):
    xs=np.arange(x0,x1,sp); zs=np.arange(z0,z1,sp); X,Z=np.meshgrid(xs,zs); X=X.ravel(); Z=Z.ravel()
    rng=np.random.default_rng(seed); n=len(X)
    b=np.zeros(n,DT); b['p']=np.c_[X+rng.uniform(-.004,.004,n),np.full(n,y),Z+rng.uniform(-.004,.004,n)]
    b['s']=np.tile([r,th,r],(n,1)); cc=np.clip(np.array(col)*(1+rng.normal(0,0.015,(n,1))),0,1)
    b['c'][:,:3]=(cc*255).round(); b['c'][:,3]=255; b['r']=np.tile([255,128,128,128],(n,1)).astype(np.uint8)
    return b
WOOD=np.array([139,114,88])/255   # the scan's own wooden floor colour
WHITE=np.array([0.87,0.86,0.83])
floor=plane(-2.64,2.7,-2.1,2.22,-0.012,WOOD,1)
rug=plane(-1.56,0.78,-0.6,1.02,-0.006,WHITE,2)     # white rectangle under the bed
rug2=plane(-1.08,0.48,-2.1,-1.26,-0.006,WHITE,3)   # white rectangle under the dresser too
out=np.concatenate([a,floor,rug,rug2]); imp=-(out['c'][:,3].astype(float)*np.prod(out['s'],1)); out=out[np.argsort(imp)]
write_splat('room3_floor.splat',out); print(len(floor),len(rug))
