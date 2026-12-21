"""Vista4D reconstruction launcher for the existing ComfyUI CUDA runtime."""
from pathlib import Path
import argparse
import os
import sys
from datetime import datetime

# Resolve platform-independent paths from the local setup.
ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from configuration import load_config
from runtime import configure_runtime
configure_runtime()
config = load_config()
PI3X = Path(config["pi3x"])
SAM3 = Path(config["sam3"])


def main():
    parser = argparse.ArgumentParser(description="Reconstruct video with Vista4D and save a Blender-compatible point-cloud sequence.", formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("video", type=Path, help="Original MP4 or MOV clip")
    parser.add_argument("--output", type=Path, help="Output folder; defaults to a new folder under configured results")
    parser.add_argument("--frames", type=int, default=73, help="Number of source frames to reconstruct")
    parser.add_argument("--width", type=int, default=1280, help="Saved reconstruction width")
    parser.add_argument("--height", type=int, default=720, help="Saved reconstruction height")
    parser.add_argument("--pixel-limit", type=int, default=160000, help="Pi3X internal reconstruction pixel limit; higher uses more GPU memory")
    parser.add_argument("--objects", nargs="*", default=["person"], help="Moving subjects to segment (e.g. person dog)")
    parser.add_argument("--all-dynamic", action="store_true", help="Skip SAM3; keep all points dynamic for a quick test")
    args = parser.parse_args()

    if args.frames < 1:
        parser.error("--frames must be a positive number")
    if args.width < 1 or args.height < 1:
        parser.error("--width and --height must be positive")
    if args.pixel_limit < 196:
        parser.error("--pixel-limit must be at least 196 pixels")

    video = args.video.resolve(strict=True)
    import cv2
    capture = cv2.VideoCapture(str(video))
    available_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    capture.release()
    if available_frames > 0 and args.frames > available_frames:
        print(f"The source has {available_frames} frames; using all available frames.", flush=True)
        args.frames = available_frames
    print(f"Vista4D: {args.frames} frames at {args.width}x{args.height}; Pi3X pixel limit {args.pixel_limit}", flush=True)
    result = args.output or Path(config["results"]) / (video.stem + "_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    result = result.resolve()
    if result.exists() and any(result.iterdir()):
        parser.error(f"Output folder is not empty: {result}")
    if not (PI3X / "model.safetensors").exists():
        parser.error(f"Pi3X model missing: {PI3X}")
    if not args.all_dynamic and args.objects and not SAM3.exists():
        parser.error(f"SAM3 model missing: {SAM3}")

    if not args.all_dynamic and args.objects:
        from utils.recon_and_seg import seg_sam3_official
        from sam3.model_builder import build_sam3_video_predictor
        from windows_sam3 import configure_sam3
        configure_sam3()
        # The existing local checkpoint avoids a second 3 GB download and uses the official loader.
        def load_local_sam3():
            print(f"Loading local SAM3: {SAM3}", flush=True)
            return build_sam3_video_predictor(checkpoint_path=str(SAM3), gpus_to_use=[0])
        seg_sam3_official.init_sam3_video = load_local_sam3

    from scripts.preprocess.recon_and_seg_single import main as reconstruct
    options = argparse.Namespace(video_path=str(video), dse_video_path=None,
        output_folder=str(result / "reconstruction"), seg_keywords=["_all_"] if args.all_dynamic else args.objects,
        save_vis=True, save_vis_gif=False, recon_method="pi3", pi3_model_id=str(PI3X),
        da3_model_id="", sam3_implementation="official", sam3_model_id="facebook/sam3",
        height=args.height, width=args.width, num_frames=args.frames, num_dse_frames=None,
        pi3_pixel_limit=args.pixel_limit, da3_process_res=-1, scene_scale=1.0)
    reconstruct(options)
    from export_points import export_reconstruction
    export_reconstruction(result / "reconstruction", result / "blender_points")
    print(f"\nFinished. Output: {result}", flush=True)


if __name__ == "__main__":
    main()





