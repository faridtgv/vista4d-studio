"""Local machine configuration; config.json is intentionally excluded from releases."""
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
CONFIG_FILE = Path(os.environ.get("VISTA_STUDIO_CONFIG", str(ROOT / "config.json")))

def detect_blender():
    candidates = sorted(Path(os.environ.get("ProgramFiles", "C:/Program Files")).glob("Blender Foundation/Blender 5*/blender.exe"), reverse=True)
    return str(candidates[0]) if candidates else shutil.which("blender") or ""

def defaults():
    comfy = ROOT.parent / "ComfyUI_windows_portable"
    runtime = comfy / "python_embeded/python.exe"
    return {
        "runtime_python": str(runtime) if runtime.is_file() else "",
        "comfyui": str(comfy/"ComfyUI") if (comfy/"ComfyUI").is_dir() else "",
        "pi3x": str(ROOT/"checkpoints/Pi3X"),
        "sam3": str(ROOT/"checkpoints/sam3/sam3.pt"),
        "blender": detect_blender(),
        "ffmpeg": shutil.which("ffmpeg") or "",
        "ffprobe": shutil.which("ffprobe") or "",
        "results": str(ROOT/"results"),
    }

def load_config():
    values = defaults()
    if CONFIG_FILE.exists():
        values.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")))
    return values

def save_config(values):
    CONFIG_FILE.parent.mkdir(parents=True,exist_ok=True)
    temp = CONFIG_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(values,indent=2),encoding="utf-8")
    temp.replace(CONFIG_FILE)

def tool(name):
    value = load_config().get(name)
    return value if value and Path(value).is_file() else shutil.which(name) or name
