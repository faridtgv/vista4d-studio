# Vista4D Studio

A local Windows GUI for the [Vista4D](https://github.com/Eyeline-Labs/Vista4D) reconstruction and video-reshooting tools, with Blender export and an optional mirror effect. This is an independent community frontend.

![Workflow](https://img.shields.io/badge/workflow-Pi3X%20%2B%20SAM3%20%2B%20Blender-0d9488)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-2563eb)
![Version](https://img.shields.io/badge/version-0.1.0%20preview-orange)

## Features

- Select an MP4 or MOV and preview it.
- Choose frame count, output dimensions, Pi3X detail, and dynamic subject prompts.
- Reconstruct an animated, colored point cloud using your local CUDA runtime.
- Open the upstream Vista4D camera editor in your browser and export a custom camera trajectory.
- Render a point-cloud guide from the new camera angle.
- Export a self-contained Blender 5 project with animated subjects, reconstructed camera, and optional mirror Geometry Nodes.
- Render the Blender animation or open ComfyUI for further processing.

## Requirements

- Windows 10/11, 64-bit, and a compatible NVIDIA GPU with current drivers.
- An existing CUDA-enabled Python environment. [ComfyUI Windows Portable](https://github.com/Comfy-Org/ComfyUI/releases) provides a convenient base environment. The reference setup uses its embedded Python 3.12 and an RTX 3090.
- [Python for Windows](https://www.python.org/downloads/windows/) with Tkinter for the desktop GUI and installer.
- [Git for Windows](https://git-scm.com/download/win).
- [FFmpeg](https://ffmpeg.org/download.html) with both ffmpeg and ffprobe accessible on PATH, or their locations configured in the app.
- [Node.js LTS](https://nodejs.org/en/download) for the camera editor.
- [Blender 5](https://www.blender.org/download/) for project export and Blender rendering.

Start with a short clip and moderate reconstruction detail. The 1280 × 720, 73-frame preset has been tested on the reference RTX 3090 setup. Longer clips and larger reconstruction limits increase VRAM usage.

## Install

1. Download the release ZIP, extract it to a writable folder, and double-click **Install.bat**.
2. Select the CUDA Python executable, usually the **python_embeded/python.exe** inside the ComfyUI Windows Portable installation.
3. The installer fetches the pinned Vista4D source, applies a Windows attention-backend compatibility patch, and installs the additional packages and camera frontend locally.
4. Review the Pi3X and SAM3 model terms. You can download the models through setup or use existing checkpoints. SAM3 requires authorized access from Hugging Face.
5. Double-click **Launch Studio.bat**. The Settings button lets you change the runtime, checkpoints, Blender, FFmpeg and output paths.

The optional camera editor runs three local services on ports 9997–9999. The GUI starts and stops them when requested. Internet access is needed for setup and model downloads; the reconstruction and rendering pipeline runs locally after installation.

### Reuse an existing installation

Run the installer from a terminal with the paths you already have. For example, replace these example paths with your own.

~~~powershell
.\Install.bat --runtime "D:\ComfyUI_windows_portable\python_embeded\python.exe" --comfy "D:\ComfyUI_windows_portable\ComfyUI" --pi3x "D:\Models\Pi3X" --sam3 "D:\Models\SAM3\sam3.pt" --skip-model-download
~~~

Pi3X requires the directory containing config.json and model.safetensors. SAM3 requires the original sam3.pt checkpoint. Use the all-dynamic option to reconstruct without SAM3.

## Use

1. Choose a clip and enter the number of source frames. The selection is centered in the original video. Start with 73 frames at 1280 × 720.
2. Click **Start reconstruction** and wait for the output directory to appear in Results.
3. Choose one of the camera workflows.

### Vista4D camera editor

- Click **Camera editor**. Paste the copied reconstruction folder path into the editor's folder field and click Load.
- Navigate around the 3D scene, capture camera keyframes, and export the camera trajectory as an NPZ file.
- Return to Studio and click **Render new point-cloud view**. Select the exported NPZ.
- The result folder contains video_pc.mp4, an RGB point-cloud guide, with the corresponding source video and masks.

### Blender workflow

- Enable **Enable mirror Geometry Nodes in export** if desired.
- Click **Create Blender project** and choose a destination.
- Open the saved file in Blender. In the Outliner, select the mirror plane Empty and move or rotate it. The shared Geometry Nodes group affects both the scene and animated subjects.
- Adjust or animate the camera, then render the animation.

### AI video generation

This release generates point-cloud guides and Blender renders. Full Vista4D/Wan 2.1 AI inference and Meridian are separate installations and are not included in this launcher. The Open ComfyUI button opens an existing local ComfyUI server.

## Duration

| Frames | Approximate duration at 24 FPS |
|---:|---:|
| 73 | 3.0 s |
| 124 | 5.2 s |
| 175 | 7.3 s |
| 243 | 10.1 s |

Available source frames cap the reconstruction length. The maximum viable frame count depends on your hardware, model, and resolution.

## Model access and credits

The Studio frontend is released under the Apache 2.0 license. It downloads the upstream Vista4D source at a pinned revision and uses its separate model ecosystem. The distribution contains no model weights, user videos, authentication tokens, personal configurations, or generated scenes.

- [Vista4D](https://github.com/Eyeline-Labs/Vista4D) by Eyeline Labs and collaborators — upstream code and camera editor.
- [Pi3X](https://huggingface.co/yyfz233/Pi3X) — depth and scene reconstruction. Model terms are CC BY-NC 4.0.
- [SAM3](https://huggingface.co/facebook/sam3) by Meta — subject segmentation. Review the publisher's model license and access conditions.
- [Blender](https://www.blender.org/) — camera editing and point-cloud rendering.
- [ComfyUI](https://github.com/Comfy-Org/ComfyUI) — shared CUDA runtime and optional downstream inference.

The upstream components are governed by their respective licenses. The frontend license does not change model terms.

## Troubleshooting

- **CUDA unavailable:** use the CUDA-enabled Python executable of a working ComfyUI portable environment.
- **Out of memory:** reduce frame count or the Pi3X pixel limit before increasing either again.
- **FFmpeg unavailable:** add FFmpeg's bin folder to PATH or set the ffmpeg and ffprobe paths in Settings.
- **SAM3 unavailable:** set a valid sam3.pt path in Settings, or choose all-dynamic reconstruction.
- **Camera editor unavailable:** rerun setup with Node.js installed, and check that ports 9997–9999 are free.
- **Blender not found:** browse to blender.exe in Settings.
- **Changes to the upstream source:** use the supported pinned Vista4D revision for this preview release.

This is an early community release. The Windows reference environment has been tested, but other GPU and Python configurations may require additional dependency adjustments.

## Project structure

- studio.py — Tkinter desktop interface
- setup_windows.py — upstream and dependency setup
- configuration.py — local configuration
- reconstruct.py — Vista4D reconstruction launcher
- vista_tools.py — camera server and native point-cloud rendering launcher
- export_points.py — Blender-compatible PLY sequence exporter
- build_blender.py — project builder and shared mirror geometry
- windows_sam3.py — Windows SAM3 compatibility adapters
- download_models.py — model download helper

See [LICENSE](LICENSE) and [NOTICE](NOTICE).
