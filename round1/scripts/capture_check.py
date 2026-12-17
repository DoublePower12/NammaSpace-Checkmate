#@title Quick Capture Check (all in one)
VIDEO_LINK = ""  #@param {type:"string"}
#@markdown Paste a Google Drive link (Anyone with the link), or leave empty to upload the video.
TARGET_FRAMES = 220  #@param {type:"integer"}

import os, glob, json, math, shutil, subprocess
import cv2, numpy as np, matplotlib.pyplot as plt

# ---- 1. get the video ----
os.makedirs('videos', exist_ok=True)
if VIDEO_LINK.strip():
    subprocess.call('pip -q install -U gdown', shell=True)
    subprocess.call('gdown --fuzzy "' + VIDEO_LINK.strip() + '" -O videos/video.mov', shell=True)
elif not glob.glob('videos/*'):
    from google.colab import files
    for name in files.upload():
        os.replace(name, 'videos/' + name)
vids = [v for v in glob.glob('videos/*') if os.path.getsize(v) > 1_000_000]
if not vids:
    raise SystemExit('ERROR: no video. Make the Drive link "Anyone with the link", or upload the file.')
V = max(vids, key=os.path.getsize)

# ---- 2. basic info ----
s = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
    'stream=width,height,duration:format=duration', '-of', 'json', V], capture_output=True, text=True).stdout)
w, h = s['streams'][0]['width'], s['streams'][0]['height']
secs = float(s['streams'][0].get('duration') or s['format']['duration'])
print('VIDEO: %s  %.0f MB  %dx%d  %.1f min' % (os.path.basename(V), os.path.getsize(V) / 1e6, w, h, secs / 60))
print('Resolution OK' if max(w, h) >= 1900 else 'LOW RESOLUTION: use the original file, not a WhatsApp copy')

# ---- 3. sample 3 frames per second (fast) and score them ----
shutil.rmtree('qc', ignore_errors=True); os.makedirs('qc')
subprocess.call('ffmpeg -loglevel error -threads 0 -i "%s" -vf "fps=3,scale=640:-2" -q:v 5 qc/%%05d.jpg' % V, shell=True)
fr = sorted(glob.glob('qc/*.jpg'))
sharp, bright, jump = [], [], []; prev = None
for f in fr:
    g = cv2.imread(f, cv2.IMREAD_GRAYSCALE)
    sharp.append(cv2.Laplacian(g, cv2.CV_64F).var()); bright.append(g.mean())
    jump.append(0 if prev is None else np.mean(cv2.absdiff(g, prev))); prev = g
sharp, bright, jump = map(np.array, (sharp, bright, jump))
t = np.arange(len(fr)) / 3.0
blurry = sharp < 0.5 * np.median(sharp); dark = bright < 60
fast = jump > 2.5 * np.median(jump[1:]); bad = blurry | dark | fast
score = 100 * (1 - bad.mean())
print('\nQUALITY SCORE: %.0f%%  %s' % (score, '(good to go)' if score >= 85 else '(usable)' if score >= 70 else '(not worth processing)'))
print('Blurry %.0f%% | Too dark %.0f%% | Too fast %.0f%%' % (blurry.mean() * 100, dark.mean() * 100, fast.mean() * 100))
worst = ['%d:%02d' % (s0 // 60, s0 % 60) for s0 in range(0, int(t[-1]) + 1, 30)
         if ((t >= s0) & (t < s0 + 30)).any() and bad[(t >= s0) & (t < s0 + 30)].mean() > 0.25]
print('Worst 30-second sections start at: ' + (', '.join(worst) if worst else 'none'))

# ---- 4. FPS to use ----
fps_use = round(TARGET_FRAMES / secs, 2)
print('\nUSE FPS = %.2f in the matching notebook  (about %d frames)' % (fps_use, int(secs * fps_use)))
for f_ in [1.0, 0.8, 0.6, 0.5]:
    print('   FPS %.1f -> %d frames' % (f_, int(secs * f_)))

# ---- 5. charts + preview of the frames that will be used ----
fig, ax = plt.subplots(3, 1, figsize=(10, 4.5), sharex=True)
for a, d, lab, m in [(ax[0], sharp, 'Sharpness', blurry), (ax[1], bright, 'Brightness', dark), (ax[2], jump, 'Movement', fast)]:
    a.plot(t, d); a.fill_between(t, d.min(), d.max(), where=m, color='red', alpha=0.2); a.set_ylabel(lab)
ax[0].set_title('red = problem'); ax[2].set_xlabel('seconds'); plt.tight_layout(); plt.show()

idx = np.arange(0, len(fr), max(1, int(round(3 / fps_use))))[:96]
cols = 12; rows = math.ceil(len(idx) / cols)
fig, axes = plt.subplots(rows, cols, figsize=(cols * 1.6, rows * 1.1))
for k, a in enumerate(np.array(axes).reshape(-1)):
    a.axis('off')
    if k < len(idx):
        i = idx[k]; a.imshow(cv2.cvtColor(cv2.imread(fr[i]), cv2.COLOR_BGR2RGB))
        a.set_title('%d:%02d' % (t[i] // 60, t[i] % 60), fontsize=6, color='red' if bad[i] else 'black')
plt.suptitle('Frames that will be used (red time = blurry/dark/fast)'); plt.tight_layout(); plt.show()
