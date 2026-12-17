# Results

Sources: the corridor figures are in [logs/corridor_run.txt](logs/corridor_run.txt). Auditorium and experiment figures are as recorded by the team and shown in the pitch deck; their raw logs are not in this repository.

## Auditorium

| Measure | Value |
|---|---|
| Frames placed | 1,735 of 1,750 (99.1%) |
| Mean reprojection error | 0.551 px |
| PSNR, 200 held-out frames | 20.79 dB |
| Splats | 3M trained, 1,086,176 on the website |
| Mesh, median distance from COLMAP points | 4.34 cm (54.2% within 5 cm) |
| Camera poses / training / clean-up | 53 / 57 / 1.5 min on one L4 GPU |

PSNR was measured on frames the model never trained on. The mesh figures come from `site/venue/auditorium.json`.

### Scale

The printed marker alone gave 0.8103 m per model unit, from 46 sightings with a 1.6% spread. That made the room too small. We corrected it to 1.1249 m per unit (×1.39) using the room's width measured with an iPhone, 9.69 m. The width therefore sets the scale and is not an independent check of it. After the correction the filming height comes out at 1.21 m, which is plausible for a hand-held phone.

## Corridor

| Measure | Value |
|---|---|
| Frames placed | 1,086 of 1,366 (79.5%) |
| Mean reprojection error | 0.437 px |
| PSNR, 124 held-out frames | 22.9 dB |
| Splats | 1,000,000 trained, 179,903 on the website |
| Mesh, median distance from COLMAP points | 3.96 cm (57.9% within 5 cm) |
| Scale | printed marker, 69 frames, 0.2% spread |
| Total processing | 29.2 min |

## Staircase

| Scan | Frames placed | PSNR, held-out |
|---|---|---|
| Staircase | 384 of 430 (89.3%) | 29.03 dB |
| Stair flight | 554 of 625 (88.6%) | 31.3 dB |

## Auditorium training recipes

Same poses and frames; only the training recipe changes.

| Recipe | PSNR (dB) | Visible splats |
|---|---|---|
| Standard growth while training | collapsed | – |
| Later, slower growth | collapsed | – |
| Start at 4M, no growth | 20.83 | 573k |
| Hybrid: start at 2M, recycle up to 3M, stop at 80% | 20.53 | 1.07M |
| Hybrid, stop at 50% | 21.06 | 624k |
| **Hybrid, stop at 65%, then no fading (used)** | **20.79** | **1.09M** |
| Fine-tune on seat frames (×3) | 20.78 | 0.99M |

Stopping at 50% scored 0.27 dB higher, but left far fewer visible splats. We chose the denser scene.

## Other things we tried

| Idea | Outcome |
|---|---|
| Coarse-to-fine training | Adopted: 14.6 min instead of 21.2 at the same quality |
| Geometry-first training | Rejected: +0.01 dB for twice the time |
| Pose refinement | Rejected: PSNR fell to 23.99 dB and the mesh failed |
| Dropping blurry frames | Rejected: 25.81 dB against 26.0 dB with every frame |
| Places from video timestamps | Replaced by click-to-tag: positions were off by up to 2.3 m |

## Known limits

- **Plain dark walls** leave holes in the auditorium. A coded backdrop fills them; press K to see the raw scan.
- **Coverage:** the seats and walls need more filming passes. Extra training did not help.
- **Corridor:** a sideways clip limited the result to 79.5% placed. Re-running with COLMAP's AUTO camera mode placed 98.5% but created 1,346 camera models and warped the room (18.1 dB), so it was not used. The next step is two cameras, one per orientation.
- **AR** starts from a known point and is not yet anchored to the scan.
