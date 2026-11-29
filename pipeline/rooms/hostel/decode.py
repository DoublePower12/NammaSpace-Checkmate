import numpy as np, re
f='/mnt/user-data/uploads/export_10000.ply'
raw=open(f,'rb').read()
hl=raw.index(b'end_header\n')+len(b'end_header\n')
hdr=raw[:hl].decode()
names=re.findall(r'property float (\w+)',hdr); n=int(re.search(r'element vertex (\d+)',hdr).group(1))
a=np.frombuffer(raw,dtype=np.float32,offset=hl,count=n*len(names)).reshape(n,len(names))
g=lambda k:a[:,names.index(k)]
p=np.stack([g('x'),g('y'),g('z')],1)
dc=np.stack([g('f_dc_0'),g('f_dc_1'),g('f_dc_2')],1)
rgb=np.clip(0.5+0.28209479*dc,0,1)
op=1/(1+np.exp(-g('opacity')))
sc=np.exp(np.stack([g('scale_0'),g('scale_1'),g('scale_2')],1))
q=np.stack([g('rot_0'),g('rot_1'),g('rot_2'),g('rot_3')],1); q/=np.linalg.norm(q,axis=1,keepdims=True)
np.savez('dec.npz',p=p,rgb=rgb,op=op,sc=sc,q=q)
print(n, p.min(0),p.max(0), np.percentile(p,[2,50,98],axis=0), 'op med',np.median(op))
