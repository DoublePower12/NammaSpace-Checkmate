# Sample data

| File | What it is | Use it for |
| --- | --- | --- |
| `sample_room_data.zip` | 40 real frames (960×540) from one of our test captures, with the camera position of every frame (`processed/transforms.json`, COLMAP via Nerfstudio) and the sparse point cloud | Train a small 3D room in **Brush** (Load Data → this zip). This skips filming and matching. |
| `sample_room.splat` | A lighter copy (290k splats) of our finished room, already levelled, scaled and boxed | Test the website without training: copy it next to `website/room.html` as `room.splat` and serve the folder |

Full-size data (the original video, all frames and the 2-million-splat room) is too large for GitHub; it is linked from our submission folder.
