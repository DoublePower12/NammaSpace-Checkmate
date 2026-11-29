import json, numpy as np, sys, heapq
sys.path.insert(0,'../lib'); from roomkit import rle
from scipy import ndimage
S='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/'
def unrle(s,w,h):
    g=np.zeros(w*h,np.uint8); i=0
    for t in s.split(','):
        if t: n=int(t[1:]); g[i:i+n]=int(t[0]); i+=n
    return g.reshape(h,w).astype(bool)
g12=json.load(open(S+'objs2/grids12.json')); e3=json.load(open(S+'r3b/room3_entry.json')); g4=json.load(open(S+'r4/grid4.json'))
# starts (x,z) from the room list
starts={1:(3.202,-1.687),2:(-0.089,-1.103),3:tuple(e3['start'][::2]) if len(e3['start'])==3 else tuple(e3['start']),4:tuple(g4['start'])}
rooms={1:(g12['Our room']['c'],g12['Our room']['rle']),2:(g12['Hostel room']['c'],g12['Hostel room']['rle']),3:(e3['c'],e3['rle']),4:(g4['c'],g4['rle'])}
disk=np.array([[1 if a*a+b*b<=4 else 0 for b in range(-2,3)] for a in range(-2,3)],bool)
out={}
for n,(c,r) in rooms.items():
    g=unrle(r,c['w'],c['h']); h,w=g.shape
    objs=json.load(open(S+f'objs2/objects{n}.json'))
    ii,jj=np.mgrid[0:h,0:w]; xc=c['x0']+(jj+.5)*c['res']; zc=c['z0']+(ii+.5)*c['res']
    border=(ii<3)|(jj<3)|(ii>=h-3)|(jj>=w-3)
    # furniture standing on the floor is always solid, even where the scan is thin
    solid=np.zeros_like(g)
    for o in objs:
        if o.get('cat') in ('Window','Door','Wall') or o.get('door'): continue
        p=np.array(o.get('pts') or []).reshape(-1,3)
        if len(p)<30 or p[:,1].min()>0.45: continue
        cnt=np.zeros(g.shape,int)
        pi=((p[:,2]-c['z0'])/c['res']).astype(int); pj=((p[:,0]-c['x0'])/c['res']).astype(int)
        ok=(pi>=0)&(pi<h)&(pj>=0)&(pj<w); np.add.at(cnt,(pi[ok],pj[ok]),1)
        m=cnt>=3
        m=ndimage.binary_closing(m,iterations=1); m=ndimage.binary_fill_holes(m)
        solid|=m
    # measured furniture from our floor plans (same boxes the floor-plan page draws): low beds and the
    # hostel desk corner hardly show up in the scan's height band, so they are made solid here
    MEASURED={1:[('Bed',1.75,0.42,2.93,2.63),('Desk',-1.06,1.91,1.79,0.98),('Window seat',-3.17,0.03,0.95,4.68)],
              2:[('Bed',1.575,1.725,2.75,3.45),('Table',2.125,-1.575,1.65,1.95),('Table',-1.525,-2.3,1.05,1.8),('Storage',-2.4,1.125,1.2,4.65),('Shelf',-2.75,-2.35,0.5,1.3)],
              # Guitar room, read off the scan's top view (bed frame + mattress, nightstand, chest of drawers, desk chair).
              # The chair box is its seat only, so the 0.5 m walkway between the bed and the chair stays open.
              3:[('Bed',-0.195,0.75,1.71,2.7),('Nightstand',-1.35,1.8,0.6,0.7),('Dresser',-0.31,-1.66,1.22,0.62),('Office chair',1.39,0.075,0.44,0.6)]}
    for nm,bx,bz,bw,bd in MEASURED.get(n,[]):
        solid|=(np.abs(xc-bx)<bw/2-0.03)&(np.abs(zc-bz)<bd/2-0.03)
    sx0,sz0=starts[n]; s_i,s_j=int((sz0-c['z0'])/c['res']),int((sx0-c['x0'])/c['res'])
    solid[max(s_i-2,0):s_i+3,max(s_j-2,0):s_j+3]=False      # never wall in the start spot
    g=g.astype(bool)|solid
    sx,sz=starts[n]; si,sj=int((sz-c['z0'])/c['res']),int((sx-c['x0'])/c['res'])
    carved=0
    for o in objs:
        if not (o.get('riddle') or o.get('door')): continue
        p=np.array(o['pts']).reshape(-1,3)
        bb=(p[:,0].min(),p[:,0].max(),p[:,2].min(),p[:,2].max()) if len(p) else (o['x'],o['x'],o['z'],o['z'])
        dx=np.maximum(np.maximum(bb[0]-xc,0),xc-bb[1]); dz=np.maximum(np.maximum(bb[2]-zc,0),zc-bb[3]); bd=np.hypot(dx,dz)
        target=(bd<(1.2 if not o.get('door') else 1.2))&~solid
        for it in range(3):
            nav=ndimage.binary_dilation(g,structure=disk)            # same 0.2 m clearance the app's A* uses
            lab,_=ndimage.label(~nav); L=lab[si,sj]
            reach=(lab==L)&(L>0)
            if (reach&target).any(): break
            # cheapest way in: walking through free space costs 1, through something that blocks costs 25
            cost=np.where(nav,25.0,1.0); cost[border]=1e9; cost[ndimage.binary_dilation(solid,structure=disk)&~ndimage.binary_dilation(g&~solid,structure=disk)]=1e9; cost[solid]=1e9
            dist=np.full(g.shape,np.inf); prev={}; pq=[]
            for a,b in zip(*np.nonzero(reach)): dist[a,b]=0; heapq.heappush(pq,(0,a,b))
            end=None
            while pq:
                d,a,b=heapq.heappop(pq)
                if d>dist[a,b]: continue
                if target[a,b]: end=(a,b); break
                for da,db in ((1,0),(-1,0),(0,1),(0,-1)):
                    q,r_=a+da,b+db
                    if 0<=q<h and 0<=r_<w and d+cost[q,r_]<dist[q,r_]: dist[q,r_]=d+cost[q,r_]; prev[(q,r_)]=(a,b); heapq.heappush(pq,(dist[q,r_],q,r_))
            if end is None: break
            path=[end]
            while path[-1] in prev: path.append(prev[path[-1]])
            m=np.zeros_like(g); 
            for a,b in path: m[a,b]=True
            m=ndimage.binary_dilation(m,iterations=3)&~border&~solid    # a 0.7 m wide lane, never through furniture
            carved+=int((g&m).sum()); g[m]=False
            print(f'room {n}: opened a lane to {o["name"]}')
        else: pass
        if not (reach&target).any(): print(f'room {n}: STILL unreachable {o["name"]}')
    out[n]=dict(c=c,rle=rle(g.astype(np.uint8)))
    print('room',n,'cells opened',carved,'furniture cells',int(solid.sum()))
json.dump(out,open(S+'objs2/grids_final.json','w'))
