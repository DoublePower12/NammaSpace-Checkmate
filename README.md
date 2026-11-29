# Namma Space · Escape Grid

**Team CheckMate**: Ritwika Maitra & Mukunthan K U
Techfest IIT Bombay, Namma Space, Round 2

Four real rooms, filmed on a phone and turned into walkable 3D twins, linked into an escape-room game. Every room has tagged objects (POIs), search, A* walking directions, floor plans, a dollhouse view, a real-vs-3D check and a capture-quality report. Riddles point to real objects, and each one hides a jigsaw piece; finish the picture to open the door. Rooms can be played in any order. Each room is one difficulty level, and the levels differ only in how many pieces you must find: 4 in the Guitar room (Level 1, Easy, 2×2 puzzle), 6 in the Peacock room (Level 2, Medium, 3×2), 8 in the Hostel room (Level 3, Hard, 4×2) and 9 in Our room (Level 4, Expert, 3×3). The rules are the same everywhere: the right object glows when you get close and Guide me is unlimited. Friends can join the same game from their own browsers.

**Live site:** https://genuine-belekoy-dc4668.netlify.app

## The rooms

| Room | Size (w × d × h) | Splats | Frames placed | Capture score |
|---|---|---|---|---|
| Our room | 6.90 × 4.78 × 2.72 m | 1.47 M | 177 | B · 84 |
| Hostel room | 5.81 × 6.79 × 2.84 m | 0.92 M | 304 | A · 90 |
| Guitar room | 5.41 × 4.39 × 2.70 m | 1.82 M | – | C · 73 |
| Peacock room | 3.70 × 3.82 × 3.00 m | 2.23 M | – | A · 91 |

## Run it locally

The site is plain HTML and JavaScript with no build step and no server code.

```
cd site
python -m http.server 8000
```

Then open http://localhost:8000. (Opening the files by double-clicking won't work, because the browser blocks loading the `.splat` files from disk.)

To deploy, drag the `site` folder onto Netlify Drop (https://app.netlify.com/drop).

### Controls

| Action | Laptop | Phone |
|---|---|---|
| Walk | WASD / arrow keys | Joystick |
| Look | Drag the mouse | Drag the screen |
| Search a room | F | Find button |
| Search a clue object | G | Green button |
| Light mode | B | Light panel |

## Test with sample data

`test/` holds a small sample from the Peacock room: 50,000 splats, its walls map and its tagged objects.

```
pip install -r requirements.txt
python test/test_pipeline.py
```

It reads the splats, decodes the walls map, and runs A* from the room centre to every object, printing whether each one can be reached.

### Tag objects (POIs) in a scan

`pipeline/objects/tag_pois.py` is a standalone version of our tagging step. You pick each object by hand, and the script grows its 3D shape from the scan's own splats. No AI model is involved.

```
cd pipeline/objects
python tag_pois.py map ../../test/sample_data/peacock_sample.splat --out map.png
python tag_pois.py tag ../../site/room4.splat ../../test/sample_data/peacock_pois.csv --out objects4.json --preview check.png
```

1. `map` draws a top-down view with a 0.5 m grid, so you can read off each object's x and z.
2. You list the objects in a CSV (`name,category,x,z,y,riddle,maxR,tol`). `y`, `maxR` and `tol` are optional; `riddle` is optional, and `EXIT` marks the door. `test/sample_data/peacock_pois.csv` holds our picks for the Peacock room. A few shapes (the pillow, the bed, the Hostel laptop, the Guitar room's plush toys, dresser and chair, Our room's window seat) were then re-cut from hand-set boxes after checking the labels in the browser.
3. `tag` grows each shape over 5 cm voxels (neighbours with similar colour, within `maxR` of the pick), keeps the largest connected blob, and writes the `objects<n>.json` the site reads, plus a preview image to check every shape.

## How it was made

1. **Film.** One unbroken phone video per room (1080p, 1× lens, focus and exposure locked): three loops at chest, waist and head height, every corner, and a circle round each key object. Full rules are in our SOP.
2. **Camera poses.** COLMAP on a free Google Colab GPU (sequential + loop matching). The Hostel room was processed with nerfstudio.
3. **Gaussian splats.** Brush on a laptop, max image size 1280 px, about 2 M splats, 10k–25k steps.
4. **Clean up.** SuperSplat to delete floaters, then our scripts (`pipeline/rooms/*`) level the floor, square the walls to the axes, set real-world scale and drop splats outside the walls. They also export the `.splat` files.
5. **Walls map.** A 10 cm grid over each floor; a cell is blocked when scanned surfaces sit at body height. Walking uses an 18 cm body radius, and **Guide me** runs A* on the same grid (`pipeline/objects/paths2.py`).
6. **Objects (POIs).** Each object is picked once, then grown over 5 cm voxels of the scan to get its shape, which gives the outline glow, the search box and the floor-plan footprint (`pipeline/objects/build_all.py`; standalone version: `tag_pois.py`).
7. **Checks.** Real-vs-3D views come from the COLMAP camera poses (`pipeline/colmap/`), and the capture report scores coverage, sharpness, steadiness and length (`pipeline/media/report.py`).
8. **Build.** `pipeline/build/assemble.py`, `pages.py` and `plans.py` write everything into `site/`.

The scripts in `pipeline/` are the exact ones we ran. They use Python 3 with numpy, scipy and Pillow (see `requirements.txt`), and some file paths inside them point to our own working folders, so edit those before rerunning.

## What we changed by hand

We kept the scans honest, and listed every manual change here:

- **Peacock room:** the scan had no clean walls, so we added plain backdrop walls (the green wall matches the scan's colour; the others are white) and a white floor. These walls also set the room's walking boundary.
- **Hostel room:** the newer scan missed one corner (shelf, window, second table), so that corner is merged in from our older scan of the same room, aligned with ICP (median error about 2 cm).
- **Guitar room:** scaled to 0.9 to match measured furniture sizes. We added a wood-colour floor layer and plain white patches under the bed and the dresser. The spaces behind the two wardrobes were marked as blocked by hand, because the scan was thin there.
- **Walls map:** low beds and the Hostel desk corner barely show in the scan's height band, so in Our room and the Hostel room we also mark our measured furniture footprints (the same boxes the floor plans draw) as solid, and in the Guitar room the bed, nightstand, chest of drawers and desk chair (boxes read off the scan's top view; the chair box covers only its seat, so the walkway beside the bed stays open), together with every tagged floor-standing object (`pipeline/objects/paths2.py`). A few noisy cells were cleared so every clue can be reached; all 27 clues and all 4 exits are reachable on foot.
- **Hostel desk lamp:** its shape was separated from the desk area by hand-picked height bounds.

## Multiplayer

PeerJS (WebRTC) connects browsers directly. The host's browser keeps the game state, and others join with a short code. Only the free public PeerJS server is used, to introduce the players to each other.

## Cost

Everything is free: phones we already had, Google Colab's free tier, COLMAP, Brush, SuperSplat, Netlify's free hosting and open-source libraries. No paid APIs or services.

## Folder layout

```
site/                 the website, ready to deploy (HTML, JS, .splat scans, videos, floor plans)
pipeline/lib/         shared helpers for reading and writing splat files
pipeline/rooms/       per-room alignment, clean-up and export scripts
pipeline/objects/     object (POI) definitions, segmentation and the walls map
pipeline/colmap/      COLMAP readers and real-vs-3D view matching
pipeline/media/       filming-path tours, real-vs-3D views, capture reports
pipeline/game/        the Escape Grid game code (spliced into room.html)
pipeline/build/       scripts that assemble the final site
round1/               our Round 1 submission, kept for reference
```

See [CREDITS.md](CREDITS.md) for the tools and libraries we used and their licences.
