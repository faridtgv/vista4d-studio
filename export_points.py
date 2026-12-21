"""Export Vista4D RGB, depth, camera and mask data as coloured binary PLY frames."""
from pathlib import Path
import json
import numpy as np
import cv2
from plyfile import PlyData, PlyElement


def save_ply(path, xyz, rgb):
    vertices = np.empty(len(xyz), dtype=[("x", "<f4"), ("y", "<f4"), ("z", "<f4"),
        ("red", "u1"), ("green", "u1"), ("blue", "u1")])
    for i, field in enumerate(("x", "y", "z")):
        vertices[field] = xyz[:, i]
    for i, field in enumerate(("red", "green", "blue")):
        vertices[field] = rgb[:, i]
    PlyData([PlyElement.describe(vertices, "vertex")], text=False).write(path)


def export_reconstruction(folder, output, stride=2, static_every=4):
    from utils.media import load_recon_and_seg
    data = load_recon_and_seg(str(folder))
    # The Vista4D loader returns the video, depth, pose, intrinsics, and masks in a dictionary.
    video, depths, cameras, intrinsics, dynamic, sky = (data[key] for key in (
        "video", "depths", "cam_c2w", "intrinsics", "dynamic_mask", "sky_mask"))
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    dynamic_dir = output / "dynamic"
    dynamic_dir.mkdir(exist_ok=True)
    h, w = depths.shape[1:]
    v, u = np.mgrid[0:h:stride, 0:w:stride]
    pixels = np.stack([u + 0.5, v + 0.5, np.ones_like(u)], axis=-1).reshape(-1, 3)
    static_xyz, static_rgb = [], []
    for i, (frame, depth, c2w, intr) in enumerate(zip(video, depths, cameras, intrinsics)):
        fx, fy, cx, cy = intr
        k = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]], dtype=np.float32)
        z = depth[::stride, ::stride].reshape(-1).astype(np.float32)
        local = (pixels @ np.linalg.inv(k).T) * z[:, None]
        world = local @ c2w[:3, :3].T + c2w[:3, 3]
        xyz = world[:, [0, 2, 1]].copy()
        xyz[:, 2] *= -1
        rgb = frame[::stride, ::stride].reshape(-1, 3)
        valid = np.isfinite(xyz).all(axis=1) & np.isfinite(z) & (z > 0) & ~sky[i, ::stride, ::stride].reshape(-1)
        moving = dynamic[i, ::stride, ::stride].reshape(-1)
        save_ply(dynamic_dir / f"frame_{i:05d}.ply", xyz[valid & moving], rgb[valid & moving])
        if i % static_every == 0:
            static_xyz.append(xyz[valid & ~moving])
            static_rgb.append(rgb[valid & ~moving])
    save_ply(output / "static.ply", np.concatenate(static_xyz), np.concatenate(static_rgb))
    # Camera calibration stays in the reconstruction directory for further Blender camera import.
    (output / "sequence.json").write_text(json.dumps({"frames": len(video), "fps": float(data["fps"]), "width": w, "height": h,
        "static": "static.ply", "dynamic_pattern": "dynamic/frame_%05d.ply", "coordinates": "Blender X right, Y forward, Z up"}, indent=2), encoding="utf-8")
    print(f"Exported {len(video)} animated point-cloud frames to {output}", flush=True)

