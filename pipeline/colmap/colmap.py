import struct, numpy as np
CAM_NP={0:3,1:4,2:4,3:5,4:8,5:8,6:12,7:5,8:4,9:5,10:12}
def read_cameras(f):
    d=open(f,'rb').read(); o=0; n=struct.unpack_from('<Q',d,o)[0]; o+=8; cams={}
    for _ in range(n):
        cid,mid=struct.unpack_from('<ii',d,o); o+=8; w,h=struct.unpack_from('<QQ',d,o); o+=16
        k=CAM_NP[mid]; p=struct.unpack_from('<'+'d'*k,d,o); o+=8*k; cams[cid]=dict(model=mid,w=w,h=h,params=p)
    return cams
def read_images(f):
    d=open(f,'rb').read(); o=0; n=struct.unpack_from('<Q',d,o)[0]; o+=8; ims=[]
    for _ in range(n):
        iid=struct.unpack_from('<i',d,o)[0]; o+=4; q=struct.unpack_from('<4d',d,o); o+=32; t=struct.unpack_from('<3d',d,o); o+=24
        cid=struct.unpack_from('<i',d,o)[0]; o+=4
        e=d.index(b'\0',o); name=d[o:e].decode(); o=e+1
        np2=struct.unpack_from('<Q',d,o)[0]; o+=8+24*np2
        ims.append(dict(id=iid,q=q,t=t,cam=cid,name=name))
    return ims
def read_points(f):
    d=open(f,'rb').read(); o=0; n=struct.unpack_from('<Q',d,o)[0]; o+=8; P=np.zeros((n,3))
    for i in range(n):
        o+=8; P[i]=struct.unpack_from('<3d',d,o); o+=24+3+8; L=struct.unpack_from('<Q',d,o)[0]; o+=8+8*L
    return P
def qmat(q):
    w,x,y,z=q
    return np.array([[1-2*(y*y+z*z),2*(x*y-w*z),2*(x*z+w*y)],[2*(x*y+w*z),1-2*(x*x+z*z),2*(y*z-w*x)],[2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)]])
