import subprocess, numpy as np, json, sys
sys.path.insert(0,'../tools'); from splatio import read_splat
from scipy import ndimage
def frames(paths, fps=2, w=320):
    for p in paths:
        h=int(w*9/16)
        cmd=['ffmpeg','-v','error','-i',p,'-vf',f'fps={fps},scale={w}:{h}','-f','rawvideo','-pix_fmt','gray','-']
        pr=subprocess.Popen(cmd,stdout=subprocess.PIPE); n=w*h
        while True:
            b=pr.stdout.read(n)
            if len(b)<n: break
            yield np.frombuffer(b,np.uint8).reshape(h,w).astype(np.float32)
def report(paths, splat, box, frames_used=None):
    sh=[]; br=[]; df=[]; prev=None
    for f in frames(paths):
        sh.append(ndimage.laplace(f).var()); br.append(f.mean())
        if prev is not None: df.append(np.abs(f-prev).mean())
        prev=f
    sh=np.array(sh); br=np.array(br); df=np.array(df)
    thr=max(25.0, np.percentile(sh,50)*0.35)
    sharp=(sh>thr).mean(); dark=(br<45).mean(); bright=(br>215).mean(); smooth=(df<28).mean()
    dur=len(sh)/2
    a=read_splat(splat); p=a['p']; al=a['c'][:,3]
    x0,x1,z0,z1=box; m=(al>15)&(p[:,1]>-0.1)&(p[:,1]<2.3)
    H,_,_=np.histogram2d(p[m,0],p[m,2],bins=[int((x1-x0)/0.1),int((z1-z0)/0.1)],range=[[x0,x1],[z0,z1]])
    cov=(H>2).mean()
    items=[dict(name='Room coverage',value=f'{cov*100:.0f}% of the floor area has scanned surfaces above it',ok=bool(cov>0.8),tip='Great coverage.' if cov>0.8 else 'Walk a slower second loop to fill the gaps.'),
           dict(name='Sharp frames',value=f'{sharp*100:.0f}% of frames sharp',ok=bool(sharp>0.8),tip='Steady hands.' if sharp>0.8 else 'Move slower and lock focus; blurry frames were removed before 3D.'),
           dict(name='Lighting',value=f'{dark*100:.0f}% too dark, {bright*100:.0f}% blown out',ok=bool(dark+bright<0.1),tip='Even lighting.' if dark+bright<0.1 else 'Turn on all lights and avoid pointing at windows.'),
           dict(name='Smooth movement',value=f'{smooth*100:.0f}% of steps were smooth',ok=bool(smooth>0.85),tip='Nice and steady.' if smooth>0.85 else 'Turn more slowly (about 30° per second).'),
           dict(name='Length',value=f'{dur/60:.1f} min of video',ok=bool(90<dur<600),tip='Good length for one room.' if 90<dur<600 else 'Aim for 2 to 4 minutes per room.')]
    if frames_used: items.append(dict(name='Frames used',value=f'{frames_used} frames placed in 3D',ok=frames_used>120,tip='Plenty of frames.'))
    score=int(round(100*np.mean([1 if i['ok'] else 0.55 for i in items])))
    grade='A' if score>=88 else 'B' if score>=75 else 'C' if score>=60 else 'D'
    return dict(score=score,grade=grade,items=items,note='Measured from the capture video and the finished scan')
out={}
out['Guitar room']=report(['/mnt/user-data/uploads/VID_20261116_200519-compressed_1.mp4','/mnt/user-data/uploads/VID_20261116_201354-compressed.mp4'],'../r3b/room3.splat',(-3.0,3.0,-2.43,2.45))
print(out['Guitar room'])
out['Peacock room']=report(['/mnt/user-data/uploads/IMG_5738__1_.mov'],'../r4/room4_real.splat',(-1.85,1.85,-1.92,1.9))
print(out['Peacock room'])
json.dump(out,open('reports34.json','w'))
