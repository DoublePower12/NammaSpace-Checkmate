import numpy as np, sys
src=sys.argv[1]; f=open(src,'rb'); head=b''
while not head.endswith(b'end_header\n'): head+=f.readline()
els=[];cur=None
for l in head.decode().split('\n'):
    if l.startswith('element'): cur=[l.split()[1],int(l.split()[2]),[]]; els.append(cur)
    elif l.startswith('property'): cur[2].append((l.split()[1],l.split()[2]))
raw={}
for name,n,props in els:
    dt=[(p,{'float':'<f4','uint':'<u4','uchar':'u1'}[t]) for t,p in props]
    raw[name]=np.frombuffer(f.read(n*np.dtype(dt).itemsize),dt,count=n)
ch=raw['chunk']; v=raw['vertex']; n=len(v); ci=np.arange(n)//256
un=lambda x,b: x/(2**b-1)
C=lambda k: ch[k][ci]
def p3(val,a,b):
    x=un((val>>21)&2047,11); y=un((val>>11)&1023,10); z=un(val&2047,11)
    return np.stack([C(a+'x')+x*(C(b+'x')-C(a+'x')),C(a+'y')+y*(C(b+'y')-C(a+'y')),C(a+'z')+z*(C(b+'z')-C(a+'z'))],1)
pos=p3(v['packed_position'],'min_','max_'); sc=p3(v['packed_scale'],'min_scale_','max_scale_')
r=v['packed_rotation']; nm=1/(np.sqrt(2)*0.5)
a=(un((r>>20)&1023,10)-.5)*nm; b=(un((r>>10)&1023,10)-.5)*nm; c=(un(r&1023,10)-.5)*nm
m=np.sqrt(np.clip(1-(a*a+b*b+c*c),0,1)); L=r>>30; q=np.zeros((n,4),np.float32)
for k,o in enumerate([(m,a,b,c),(a,m,b,c),(a,b,m,c),(a,b,c,m)]):
    s=L==k; q[s]=np.stack([x[s] for x in o],1)
col=v['packed_color']
rgb=np.stack([un((col>>24)&255,8),un((col>>16)&255,8),un((col>>8)&255,8)],1)
rgb=np.stack([C('min_r')+rgb[:,0]*(C('max_r')-C('min_r')),C('min_g')+rgb[:,1]*(C('max_g')-C('min_g')),C('min_b')+rgb[:,2]*(C('max_b')-C('min_b'))],1)
np.savez(sys.argv[2],pos=pos.astype(np.float32),logs=sc.astype(np.float32),q=q,rgb=rgb.astype(np.float32),alpha=un(col&255,8).astype(np.float32))
print(n)
