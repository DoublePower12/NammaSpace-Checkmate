# CheckMate · Namma Space

One phone video becomes a walkable 3D twin you can search, route through and follow in AR.

Final submission for **Namma Space, Techfest IIT Bombay 2026**, by **Team CheckMate**: Ritwika Maitra and Mukunthan K U.

- **Live site:** https://spiffy-begonia-2c1615.netlify.app/
- **Pitch deck:** https://flying-lemur-qc8j6w.my.canva.site/checkmate-namma-space-finale-pitch

| Auditorium | Auditorium plan | Corridor plan |
|---|---|---|
| ![Auditorium](docs/images/auditorium_thumb.jpg) | ![Auditorium floor plan](docs/images/auditorium_plan.png) | ![Corridor floor plan](docs/images/corridor_plan.png) |

## What it does

- **Walk** the scanned auditorium, corridor and staircase in the browser, with doors linking the auditorium and corridor.
- **Search** tagged places such as exits, the stage and fire extinguishers.
- **Guide me:** A* routes over a walk grid made from the scan.
- **AR:** follow a route on the real floor with a phone.
- **Escape games:** Escape Grid, the auditorium game, and Ride & Hunt, which times your walk to the exit against your cab.

## How it works

1. **Frames** (`frames()` in the notebook): pull frames from the video and keep the sharpest of each pair.
2. **Camera poses** (`sfm()` in the notebook): SIFT features, sequential matching with loop closure, GLOMAP global mapping.
3. **Splats** (`train_gs.py`): 3D Gaussian splatting with gsplat (MCMC strategy, coarse to fine, L1 + SSIM loss).
4. **Clean-up** (`autoroom.py`, `scale_marker.py`): level the floor, square the walls, scale to metres, crop, remove floaters.
5. **Walk grid** (`walls.py`, `walls3d.py`): a 10 cm map of free floor and obstacles.
6. **Mesh** (`mesh_gs.py`): TSDF fusion of depth rendered from the splats.
7. **Website files** (`deploy.py`): writes the venue files that `room.html` and `ar.html` open.

The splats are optimised only against our own video frames; the 3D reconstruction uses no generative model.

## Results

| | Auditorium | Corridor |
|---|---|---|
| Frames placed | 1,735 of 1,750 (99.1%) | 1,086 of 1,366 (79.5%) |
| Reprojection error | 0.551 px | 0.437 px |
| PSNR on held-out frames | 20.79 dB | 22.9 dB |
| Splats on the website | 1,086,176 | 179,903 |
| Size | 9.69 × 11.99 × 4.45 m | 21.08 × 14.13 × 5.51 m |

Experiments, timings, how scale was set and known limits: [docs/RESULTS.md](docs/RESULTS.md).

## Repository layout

```
site/        the website (v85): static files, no build step
pipeline/    Python modules, extracted unchanged from the notebook
notebooks/   the Colab notebook, with outputs removed
docs/        results, the auditorium run, the corridor run log
```

## Run the website

It needs a local server (opening the HTML files directly will not work) and an internet connection, because three.js and the splat viewer load from a CDN.

```bash
cd site
python -m http.server 8000
```

Open http://localhost:8000, or go straight to http://localhost:8000/room.html?venue=venue/auditorium.json

To deploy, drag the whole `site` folder onto Netlify.

**AR:** needs HTTPS. Android uses Chrome's own WebXR. iPhone needs a [Variant Launch](https://launch.variant3d.com/) key: replace both `YOUR_VARIANT_LAUNCH_KEY` entries in `site/ar.html`.

## Run the pipeline

1. Open `notebooks/NammaSpace_FINAL_SCANS.ipynb` in Google Colab with a GPU. We used an L4 with High-RAM.
2. Put your videos in Google Drive and run cell 1 (setup).
3. Set the video names, marker size and `ONLY` in cell 2.
4. Run every cell in order up to cell 4 ("run every job"), including the `%%writefile` cells.
5. Unzip the resulting `<job>_ADD_TO_SITE.zip` into `site/`.

The clean-up modules also run on their own, for example `python pipeline/autoroom.py --help`. `requirements.txt` lists the packages and the versions from our Colab run.

**The notebook reproduces the corridor run, not the final auditorium model.** The auditorium used extra training changes made during its Colab session: see [docs/AUDITORIUM_RUN.md](docs/AUDITORIUM_RUN.md).

## Not included

- Raw videos, extracted frames and training checkpoints, because of size and privacy.
- The original walkthrough videos of the four earlier rooms, so the site shows "No capture video" for them.

## Credits

Built on COLMAP, GLOMAP, gsplat, three.js, GaussianSplats3D and Variant Launch. Full list: [THIRD_PARTY.md](THIRD_PARTY.md).
