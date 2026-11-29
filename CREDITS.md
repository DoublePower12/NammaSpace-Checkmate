# Credits and licences

## What we built ourselves

- All four room captures (filmed by us on our own phones).
- The website, viewer controls, walls map, A* directions, object tagging and search, floor plans, dollhouse view, real-vs-3D and capture-report pages.
- The Escape Grid game: riddles, jigsaw pieces, room unlocking, levels and the multiplayer lobby.
- The processing scripts in `pipeline/` (alignment, scaling, clean-up, object segmentation, walls map, reports).

## Libraries used by the website (loaded from jsDelivr)

| Library | Version | Used for | Licence |
|---|---|---|---|
| [three.js](https://github.com/mrdoob/three.js) | 0.160.0 | 3D scene, camera, minimap | MIT |
| [GaussianSplats3D](https://github.com/mkkellogg/GaussianSplats3D) by Mark Kellogg | 0.4.7 | Rendering the `.splat` scans | MIT |
| [PeerJS](https://github.com/peers/peerjs) | 1.5.4 | Browser-to-browser multiplayer (free public PeerJS server for connecting players) | MIT |
| [Tabler Icons](https://github.com/tabler/tabler-icons) | 3.19.0 | Icons | MIT |
| Google Fonts: Anton, Creepster, Special Elite, Inter | – | Typography | SIL Open Font License |

## Tools used to make the scans

| Tool | Used for | Licence |
|---|---|---|
| [COLMAP](https://github.com/colmap/colmap) | Camera poses from video frames | BSD |
| [nerfstudio](https://github.com/nerfstudio-project/nerfstudio) | Processing the Hostel room capture | Apache 2.0 |
| [Brush](https://github.com/ArthurBrussee/brush) | Training the Gaussian splats | Apache 2.0 |
| [SuperSplat](https://github.com/playcanvas/supersplat) | Deleting floaters | MIT |
| Google Colab (free tier) | Running COLMAP on a GPU | – |
| Python: numpy, scipy, Pillow | Our processing scripts | BSD / HPND |
| Netlify (free tier) | Hosting | – |

No paid APIs or paid services are used.
