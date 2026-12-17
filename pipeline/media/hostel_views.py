import json, numpy as np
from PIL import Image
t=json.load(open('hostel/processed/transforms.json'))
x=np.load('../r2new/xf.npz'); R,k,T,c=x['R'],float(x['k']),x['T'],x['c']
fr=sorted(t['frames'],key=lambda f:f['colmap_im_id'])
fov=2*np.degrees(np.arctan(t['h']/2/t['fl_y']))
pick=np.linspace(4,len(fr)-5,12).astype(int)
out=[]
for n,i in enumerate(pick):
    f=fr[i]; M=np.array(f['transform_matrix']); pos=M[:3,3]; fwd=-M[:3,2]
    P=((pos-c)@R.T)*k+T; F=R@fwd; F/=np.linalg.norm(F)
    yaw=float(np.arctan2(-F[0],-F[2])); pitch=float(np.arcsin(np.clip(F[1],-1,1)))
    im=Image.open('hostel/processed/'+f['file_path']).convert('RGB').resize((1280,720),Image.LANCZOS)
    name=f'views2/h{n+1:02d}.jpg'; im.save(name,quality=82)
    out.append(dict(img='views2/'+name.split('/')[1],p=[round(float(v),3) for v in P],yaw=round(yaw,4),pitch=round(pitch,4),fov=round(float(fov),3),aspect=1.7778))
json.dump(out,open('hostel_views.json','w')); print(out[:2])
