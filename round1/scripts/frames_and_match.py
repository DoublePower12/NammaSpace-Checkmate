#@title Step 1: install the tools (5-10 min)
import subprocess, shutil
subprocess.call('apt-get -qq update && apt-get -qq install -y colmap ffmpeg zip > /dev/null', shell=True)
if not shutil.which('ns-process-data'):
    subprocess.call('pip -q install nerfstudio', shell=True)
print('READY' if shutil.which('ns-process-data') and shutil.which('colmap') else 'INSTALL PROBLEM')


#@title Step 2: sharpest frames -> matching -> room5_data.zip for Brush
VIDEO = ""  #@param {type:"string"}
#@markdown A Google Drive link (Anyone with the link), a path like /content/drive/MyDrive/room.mp4, or empty = newest video uploaded to Colab.
FPS = 0.8   #@param {type:"number"}
#@markdown Use the FPS printed by the Capture Check (about 220 frames).
WIDTH = 1280  #@param {type:"integer"}
import os, glob, json, re, subprocess, time, shutil, cv2, numpy as np
from pathlib import Path
from google.colab import drive, files
import subprocess as _sp
V = VIDEO.strip()
if V.startswith('http'):
    _sp.call('pip -q install -U gdown', shell=True); _sp.call('gdown --fuzzy "' + V + '" -O room_video.mp4', shell=True); V = 'room_video.mp4'
elif V.startswith('/content/drive') and not os.path.exists('/content/drive/MyDrive'):
    drive.mount('/content/drive')
elif not V:
    vids = [f for f in glob.glob('/content/*') + glob.glob('/*') if os.path.isfile(f) and os.path.getsize(f) > 20_000_000 and os.path.splitext(f)[1].lower() in ('', '.mp4', '.mov', '.m4v')]
    if not vids:
        raise SystemExit('ERROR: no video. Paste a link/path or upload the video in the Files panel.')
    V = max(vids, key=os.path.getmtime)
print('VIDEO:', V)

def run(cmd):
    print('\n>>> ' + cmd); t = time.time()
    subprocess.call(cmd, shell=True)
    print('--- took %.1f min' % ((time.time() - t) / 60))

# 1. take 4 frames per second, keep only the sharpest one in each group
shutil.rmtree('cand', ignore_errors=True); os.makedirs('cand')
shutil.rmtree('raw_frames', ignore_errors=True); os.makedirs('raw_frames')
run(f'ffmpeg -loglevel error -i "{V}" -vf fps=4,scale={WIDTH}:-2 -q:v 2 cand/%05d.jpg')
cand = sorted(glob.glob('cand/*.jpg'))
sh = []
for f in cand:
    g = cv2.resize(cv2.imread(f, 0), (640, 360))
    sh.append(cv2.Laplacian(g, cv2.CV_64F).var())
G = max(1, round(4 / FPS))
for k in range(0, len(cand), G):
    best = k + int(np.argmax(sh[k:k + G]))
    shutil.copy(cand[best], 'raw_frames/f_%05d.jpg' % (k // G))
print('SHARPEST FRAMES KEPT: %d (from %d)' % (len(os.listdir('raw_frames')), len(cand)))

# 2. match (sequential = fast for one continuous video)
OUT = 'room_c'
run('rm -rf ' + OUT)
run('ns-process-data images --data raw_frames --output-dir ' + OUT + ' --matching-method sequential --no-gpu')

# 3. keep the biggest connected piece
best, best_n = None, 0
for d in sorted(glob.glob(OUT + '/colmap/sparse/*')):
    r = subprocess.run('colmap model_analyzer --path ' + d, shell=True, capture_output=True, text=True)
    m = re.search(r'Registered images:\s*(\d+)', r.stdout + r.stderr)
    n = int(m.group(1)) if m else 0
    print('PIECE %s: %d photos' % (d, n))
    if n > best_n:
        best, best_n = d, n
if not best:
    raise SystemExit('ERROR: matching failed. Screenshot this and send it to Claude.')
from nerfstudio.process_data.colmap_utils import colmap_to_json
colmap_to_json(recon_dir=Path(best), output_dir=Path(OUT))
t = json.load(open(OUT + '/transforms.json'))
print('\nPHOTOS PLACED: %d of %d' % (len(t['frames']), len(os.listdir('raw_frames'))))

# 4. zip for Brush, save to Drive AND download
shutil.rmtree('clean', ignore_errors=True); os.makedirs('clean/processed/images')
for fr in t['frames']:
    shutil.copy(os.path.join(OUT, fr['file_path']), os.path.join('clean/processed', fr['file_path']))
shutil.copy(OUT + '/transforms.json', 'clean/processed/transforms.json')
if os.path.exists(OUT + '/sparse_pc.ply'):
    shutil.copy(OUT + '/sparse_pc.ply', 'clean/processed/sparse_pc.ply')
run('rm -f room5_data.zip && cd clean && zip -qr ../room5_data.zip processed')
if os.path.exists('/content/drive/MyDrive'):
    shutil.copy('room5_data.zip', '/content/drive/MyDrive/room5_data.zip')
print('DONE: room5_data.zip (%.0f MB)' % (os.path.getsize('room5_data.zip') / 1e6))
files.download('room5_data.zip')
