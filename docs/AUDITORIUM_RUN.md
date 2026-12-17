# The auditorium run

The notebook in this repository does **not** contain the training changes used for the final auditorium model. They were patched into the modules during the Colab session. The finished model is in `site/venue/auditorium.splat`.

## What was changed

| File | Settings added | Purpose |
|---|---|---|
| `train_gs.py` | `GS_START`, `GS_EVERY`, `GS_STOP`, `GS_OPAC_OFF`, `GS_FW` | Starting splats, recycling interval and stop point, opacity fading, frame weights |
| `autoroom.py` | `ALPHA_MIN`, `ISLAND_FRAC`, floor percentile, top crop, 4M web cap, margin 0.9 | Clean-up thresholds |
| `scale_marker.py` | `MARKER_K` | Scale correction from the measured width |

## The recipe, as recorded

- 30,000 steps at 1600 px, coarse to fine
- Start with 2M splats and recycle dead ones, up to 3M
- Stop recycling at 65% of training, then turn opacity fading off
- Scale: 1.1249 m per model unit
- Afterwards, the scan was aligned to the website's coordinate frame, and floor heights were set per seat row

The exact patched code is not included here.
