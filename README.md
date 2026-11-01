# Namma Space: Phone Video to Walkable 3D Room

**Team CheckMate**: Ritwika Maitra & Mukunthan K U
Techfest IIT Bombay 2026 · Namma Space · Round 1: 3D Reconstruction & Roaming

**Live website:** https://namma-space-checkmate.netlify.app

Film any room on an ordinary phone in about four minutes, and walk through it in 3D in a web browser, at real size, on a laptop or a phone. No depth sensor, no paid app, no cloud GPU.

---

## The website

| Page | What it does |
| --- | --- |
| **Home** (`index.html`) | Start: film a room, upload a video, or explore our room |
| **Capture** (`capture.html`) | **Capture Coach**: films in landscape 1080p with live see-through guides (tilt up / down, slow down, too dark, blurry, current resolution and fps) through 5 stages: chest loop, high loop tilted down, low loop tilted up, corners, slow turn. Also checks an uploaded video in the browser, shows the recommended walking path and the SOP checklist |
| **Processing** (`process.html`) | The six pipeline steps with the real results for our room |
| **Floor plan** (`plan.html`) | Top-down plan made from the scan: width, depth, ceiling height, floor area, the phone's walking path, coverage map, labels, scan report card |
| **3D room** (`room.html`) | Walk with a joystick (phone) or WASD (laptop). Flashlight by default (bright beam, dark room), dim-room and lights-on modes, solid walls (no walking through walls), minimap, find + labels, Real-vs-3D slider, tour of the filming path, dollhouse view, report card |

## Pipeline

```
Phone video ──► 1 Capture Check ──► 2 Sharpest frames + matching ──► 3 Brush training ──► 4 Auto-clean ──► 5 Level, scale, box ──► 6 Website
 (Capture Coach)   (Colab, no GPU)      (Colab, COLMAP, no GPU)        (laptop GPU)          (Colab)          (Colab)              (Netlify)
```

1. **Capture Check** scores the video for blur, darkness, fast motion and resolution and gives the frame rate to use (about 220 frames).
2. **Sharpest frames + matching**: the video is sampled 4 times a second and only the sharpest frame in each window is kept; COLMAP (via Nerfstudio, sequential matching) finds the phone's position for every frame; the **largest connected piece** is kept.
3. **Brush** trains a 3D Gaussian Splat on an ordinary laptop with integrated graphics (25,000 steps).
4. **Auto-clean** removes see-through haze, far-away junk, giant streaks and lonely floaters.
5. **Level, scale and close the room**: fits the floor plane and levels it, aligns the walls with the axes, sets real-world scale from the phone height, removes the mirror copy of the room under shiny floors, adds a solid floor, ceiling (white where the scan is unclear) and four walls, builds the walls map (collision), the floor plan, the coverage map (how many frames saw each part), the filming path, the Real-vs-3D views and a rule-based scan report card.
6. **Website**: everything is packed into `site.zip` and dropped onto Netlify.

## Repository

```
.
├── notebooks/                         # Run in Google Colab, in order (no GPU needed)
│   ├── NammaSpace_1_Capture_Check.ipynb
│   ├── NammaSpace_2_Frames_and_Matching.ipynb   -> room5_data.zip for Brush
│   └── NammaSpace_3_Clean_to_Site.ipynb          -> site.zip for Netlify
├── scripts/                           # The same code as plain Python
│   ├── capture_check.py   frames_and_match.py   auto_clean.py
│   └── fix_room.py        build_room_box.py
├── website/                           # The website pages (+ namma_web.zip used by notebook 3)
├── test/                              # Sample data (see test/README.md)
└── docs/                              # SOP and Technical Abstract
```

## How to run

**Quick test (5 minutes, no training):** `test/sample_room.splat` is a lighter copy of our room. Put it next to `website/room.html`, rename it `room.splat`, serve the folder (`python -m http.server 8000`) and open `http://localhost:8000/room.html`.

**Full reconstruction of your own room:**

| Step | Where | What you do |
| --- | --- | --- |
| 1. Film | Phone | Use the Capture page of the website (or follow `docs/SOP.pdf`). Landscape, 1080p, slow, 3 heights, corners, slow turn. Send the **original** file (Drive or cable, never a normal WhatsApp video). |
| 2. Check | Colab | `NammaSpace_1_Capture_Check.ipynb` → aim for 1920×1080, score 85%+, note the FPS. |
| 3. Match | Colab | `NammaSpace_2_Frames_and_Matching.ipynb` → `room5_data.zip`. (To try it without filming, train Brush directly on `test/sample_room_data.zip`.) |
| 4. Train | Laptop | [Brush](https://github.com/ArthurBrussee/brush): Load Data → `room5_data.zip`, export every 2,000 steps, 25,000 steps. |
| 5. Build | Colab | `NammaSpace_3_Clean_to_Site.ipynb`: upload the Brush `.ply`, `room5_data.zip` and `website/namma_web.zip`, run Steps 1-3 → `site.zip`. |
| 6. Publish | Netlify | Drag `site.zip` onto the project's Deploys page. |

### Controls in the 3D room

| Action | Phone | Laptop |
| --- | --- | --- |
| Walk | Joystick | W A S D / arrows (Shift = run) |
| Look | Drag | Drag with the mouse |
| Lighting | LIGHT panel: Flashlight / Dim room / Lights on | Same, or **B** |
| Find, Real vs 3D, Tour, Dollhouse | Buttons | **F**, **C**, **T**, **O** |
| Map, reset, help | Buttons | **M**, **R**, **H** |
| Add labels | Open `room.html?edit=1` → Find → Add label where I look → Download labels.json, put it next to `room.html` | |

## Results (our room)

| Metric | Value |
| --- | --- |
| Room (after scaling) | about 5.8 m × 6.8 m, ceiling 2.8 m (39 m²) |
| Camera positions placed by COLMAP | 304 |
| Scan report card | A (90/100) |
| Training hardware | Intel Iris Xe (integrated graphics), Brush |
| Website | about 64 MB in total, runs in Chrome on phone and laptop |

## What we learned

| Problem | What we saw | Fix |
| --- | --- | --- |
| Compressed video | WhatsApp shrank video to 480p; only 2 of 258 frames matched | Send originals; Capture Check flags low resolution |
| Blurry frames | Motion blur made soft, smeared splats | Keep only the sharpest frame in each window; Capture Coach warns while filming |
| Fragmented reconstruction | A 5-frame fragment was used while a 156-frame model existed | Keep the largest COLMAP piece |
| Cloud GPU instability | Colab training stalled 30+ min compiling GPU code | Train with Brush on the laptop; Colab only for matching and cleaning |
| Shiny floor | Reflections created a mirror copy of the room under the floor | Remove everything below the fitted floor plane |
| Holes in floor and ceiling | Plain surfaces have few features | Solid backing layers: white floor and ceiling, wall colours from the scan |
| Walking out of the room | Splats have no physical walls | Walls map from the scan + staying near the filming path |

## Tools and credits

[COLMAP](https://colmap.github.io) · [Nerfstudio](https://docs.nerf.studio) · [Brush](https://github.com/ArthurBrussee/brush) · [SuperSplat](https://superspl.at/editor) · [Three.js](https://threejs.org) · [GaussianSplats3D](https://github.com/mkkellogg/GaussianSplats3D) · [OpenCV](https://opencv.org) · [FFmpeg](https://ffmpeg.org) · [Tabler Icons](https://tabler.io/icons) · Netlify

## Next steps (Round 2)

- Spatial search and collision-free path planning between labelled objects
- AR navigation over the live camera view
- On-device processing so the Capture page can go straight to a 3D room
