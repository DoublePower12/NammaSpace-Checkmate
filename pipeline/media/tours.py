import json, numpy as np, heapq
from scipy import ndimage
S='/tmp/claude-0/-home-claude/8f21bfa2-c22f-5b36-b50b-8321c89eaf70/scratchpad/'
def unrle(s,w,h):
    g=np.zeros(w*h,np.uint8); i=0
    for t in s.split(','):
        if t: n=int(t[1:]); g[i:i+n]=int(t[0]); i+=n
    return g.reshape(h,w).astype(bool)
gf=json.load(open(S+'objs2/grids_final.json'))
e3=json.load(open(S+'r3b/room3_entry.json'))
starts={3:(e3['start'][0],e3['start'][2]),4:tuple(json.load(open(S+'r4/grid4.json'))['start'])}
disk=np.array([[1 if a*a+b*b<=9 else 0 for b in range(-3,4)] for a in range(-3,4)],bool)
out={}
for n in (3,4):
    c=gf[str(n)]['c']; g=unrle(gf[str(n)]['rle'],c['w'],c['h'])
    nav=~ndimage.binary_dilation(g,structure=disk)   # stay 0.3 m off walls and furniture
    lab,_=ndimage.label(nav); si,sj=int((starts[n][1]-c['z0'])/c['res']),int((starts[n][0]-c['x0'])/c['res'])
    L=lab[si,sj] or np.bincount(lab.ravel())[1:].argmax()+1; nav=lab==L
    objs=[o for o in json.load(open(S+f'objs2/objects{n}.json')) if not o.get('door')]
    cx,cz=np.mean([o['x'] for o in objs]),np.mean([o['z'] for o in objs])
    objs.sort(key=lambda o: np.arctan2(o['z']-cz,o['x']-cx))
    ii,jj=np.nonzero(nav); X=c['x0']+(jj+.5)*c['res']; Z=c['z0']+(ii+.5)*c['res']
    stops=[]
    for o in objs:
        d=np.hypot(X-o['x'],Z-o['z']); k=np.argmin(np.abs(d-1.2)+(d<0.6)*9)
        stops.append((ii[k],jj[k],o))
    def astar(a,b):
        h,w=nav.shape; dist={a:0}; prev={}; pq=[(0,a)]
        while pq:
            _,u=heapq.heappop(pq)
            if u==b: break
            for di in (-1,0,1):
                for dj in (-1,0,1):
                    if not di and not dj: continue
                    v=(u[0]+di,u[1]+dj)
                    if not(0<=v[0]<h and 0<=v[1]<w) or not nav[v]: continue
                    nd=dist[u]+np.hypot(di,dj)
                    if nd<dist.get(v,1e9): dist[v]=nd; prev[v]=u; heapq.heappush(pq,(nd+np.hypot(v[0]-b[0],v[1]-b[1]),v))
        p=[b]
        while p[-1]!=a and p[-1] in prev: p.append(prev[p[-1]])
        return p[::-1]
    pts=[]; cur=(si,sj) if nav[si,sj] else (stops[0][0],stops[0][1])
    for (a,b,o) in stops:
        seg=astar(cur,(a,b)); cur=(a,b)
        for q in seg[::3]: pts.append([c['x0']+(q[1]+.5)*c['res'],c['z0']+(q[0]+.5)*c['res'],None])
        pts.append([c['x0']+(b+.5)*c['res'],c['z0']+(a+.5)*c['res'],float(np.arctan2(-(o['x']-(c['x0']+(b+.5)*c['res'])),-(o['z']-(c['z0']+(a+.5)*c['res']))))])
    # heading along the walk, except at stops where it faces the object
    for i,p in enumerate(pts):
        if p[2] is None:
            q=pts[min(i+1,len(pts)-1)]; p[2]=float(np.arctan2(-(q[0]-p[0]),-(q[1]-p[1]))) if (q[0],q[1])!=(p[0],p[1]) else 0.0
    out[n]=[[round(a,2),round(b,2),round(y,3)] for a,b,y in pts]
    print(n,len(out[n]))
json.dump(out,open(S+'vids/tours.json','w'))
