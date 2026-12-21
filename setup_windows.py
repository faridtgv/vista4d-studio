"""Install the upstream source and optional model files for Vista4D Studio on Windows."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog

from configuration import ROOT, load_config, save_config, detect_blender

REVISION="0aebdee6384af74868c1ce392719bbe619a405ef"
UPSTREAM="https://github.com/Eyeline-Labs/Vista4D.git"
SOURCE=ROOT/"source"

def run(args,cwd=ROOT,env=None):
    print(">",subprocess.list2cmdline([str(x) for x in args]),flush=True)
    subprocess.run([str(x) for x in args],cwd=str(cwd),env=env,check=True)

def ask_path(title,directory=False):
    window=tk.Tk();window.withdraw()
    try:
        return filedialog.askdirectory(title=title) if directory else filedialog.askopenfilename(title=title)
    finally:
        window.destroy()

def yes(prompt):
    return input(prompt+" [y/N]: ").strip().lower() in ("y","yes")

def install_source():
    if not SOURCE.exists():
        SOURCE.mkdir()
        run(["git","init",SOURCE])
        run(["git","-C",SOURCE,"remote","add","origin",UPSTREAM])
    if not (SOURCE/"pi3/models/layers/attention.py").is_file():
        if not (SOURCE/".git").exists():
            raise RuntimeError(f"Expected a Vista4D checkout at {SOURCE}. Move the unrelated folder and retry.")
        run(["git","-C",SOURCE,"fetch","--depth","1","origin",REVISION])
        run(["git","-C",SOURCE,"checkout","--detach","FETCH_HEAD"])
    path=SOURCE/"pi3/models/layers/attention.py"
    source=path.read_text(encoding="utf-8")
    before="with nn.attention.sdpa_kernel(SDPBackend.FLASH_ATTENTION):"
    after="with nn.attention.sdpa_kernel([SDPBackend.FLASH_ATTENTION, SDPBackend.EFFICIENT_ATTENTION, SDPBackend.CUDNN_ATTENTION, SDPBackend.MATH]):"
    if before in source:
        path.write_text(source.replace(before,after),encoding="utf-8")
        print("Patched Pi3X attention for Windows CUDA compatibility.")

def check_runtime(runtime):
    code="""import importlib.util as u,json
modules=['torch','torchvision','numpy','cv2','scipy','PIL','tqdm','einops','huggingface_hub','safetensors','transformers','timm','iopath','pycocotools','decord','imageio','yaml','fastapi','uvicorn','trimesh','OpenEXR','plyfile','matplotlib','pandas','ftfy','accelerate','sentencepiece','peft','modelscope','omegaconf']
print(json.dumps([n for n in modules if u.find_spec(n) is None]))"""
    result=subprocess.check_output([str(runtime),"-I","-B","-c",code],text=True)
    missing=json.loads(result.strip().splitlines()[-1])
    if "torch" in missing or "torchvision" in missing:
        raise RuntimeError("The selected Python must already have CUDA-enabled PyTorch and torchvision. Use a ComfyUI portable Python or a compatible CUDA environment.")
    return missing

def install_packages(runtime,missing,skip_camera):
    names={"cv2":"opencv-python-headless","PIL":"Pillow","yaml":"PyYAML","OpenEXR":"openexr","transformers":"transformers==4.57.6"}
    extras=[names.get(n,n) for n in missing if n not in ("OpenEXR","plyfile")]
    env=dict(os.environ,TEMP=str(ROOT/"temp"),TMP=str(ROOT/"temp"),PIP_CACHE_DIR=str(ROOT/"temp/pip-cache"))
    target=ROOT/"packages"
    target.mkdir(exist_ok=True)
    if extras:run([runtime,"-I","-B","-m","pip","install","--target",target,*extras],env=env)
    # These are the two additional binary/file-format packages needed by the tested ComfyUI runtime.
    run([runtime,"-I","-B","-m","pip","install","--target",target,"--no-deps","openexr==3.5.5","plyfile==1.1.5"],env=env)
    if not skip_camera:
        if not shutil.which("node") or not shutil.which("npm.cmd"):
            raise RuntimeError("Install Node.js LTS (node and npm on PATH), then rerun setup or use --skip-camera.")
        run([runtime,"-I","-B","-m","pip","install","--target",ROOT/"camera-ui-deps","viser==1.1.1"],env=env)
        web=SOURCE/"cam_ui/react_app"
        web_env=dict(os.environ,VISER_PORT="9997",FASTAPI_PORT="9998",REACT_PORT="9999",npm_config_cache=str(ROOT/"temp/npm-cache"))
        # Invoke npm.cmd directly through cmd.exe only for this known program.
        run(["npm.cmd","ci","--no-audit","--no-fund"],cwd=web,env=web_env)
        run(["npm.cmd","run","build"],cwd=web,env=web_env)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--runtime",type=Path,help="Existing CUDA Python executable")
    parser.add_argument("--comfy",type=Path,help="Existing ComfyUI directory")
    parser.add_argument("--pi3x",type=Path,help="Existing Pi3X directory")
    parser.add_argument("--sam3",type=Path,help="Existing SAM3 checkpoint")
    parser.add_argument("--blender",type=Path,help="Blender executable")
    parser.add_argument("--skip-camera",action="store_true")
    parser.add_argument("--skip-model-download",action="store_true")
    parser.add_argument("--non-interactive",action="store_true")
    parser.add_argument("--source-only",action="store_true",help="Fetch and patch upstream source, without installing packages")
    args=parser.parse_args()
    if not shutil.which("git"):raise RuntimeError("Install Git for Windows and restart your terminal.")
    (ROOT/"temp").mkdir(exist_ok=True)
    install_source()
    if args.source_only:return
    settings=load_config()
    for key,value in (("runtime_python",args.runtime),("comfyui",args.comfy),("pi3x",args.pi3x),("sam3",args.sam3),("blender",args.blender)):
        if value:settings[key]=str(value.resolve())
    if not Path(settings["runtime_python"]).is_file():
        if args.non_interactive:raise RuntimeError("Provide --runtime.")
        print("Select python.exe from ComfyUI's python_embeded folder, or another CUDA Python.")
        settings["runtime_python"]=ask_path("Select CUDA-enabled Python executable")
    runtime=Path(settings["runtime_python"])
    if not runtime.is_file():raise RuntimeError("No CUDA Python was selected.")
    if not settings["comfyui"]:
        adjacent=runtime.parent.parent/"ComfyUI"
        if adjacent.is_dir():settings["comfyui"]=str(adjacent)
    if not Path(settings["sam3"]).is_file() and settings["comfyui"]:
        candidate=Path(settings["comfyui"])/"models/sam3/sam3.pt"
        if candidate.is_file():settings["sam3"]=str(candidate)
    if not settings["blender"]:settings["blender"]=detect_blender()
    if not settings["ffmpeg"] or not settings["ffprobe"]:
        print("FFmpeg/FFprobe not detected. Install FFmpeg and add its bin directory to PATH or set both paths in Settings.")
    save_config(settings)
    missing=check_runtime(runtime)
    print("Missing packages:",missing,flush=True)
    run([runtime,"-I","-B","-c","import torch; assert torch.cuda.is_available(), 'CUDA is unavailable'; print(torch.cuda.get_device_name(0))"])
    install_packages(runtime,missing,args.skip_camera)
    if not args.skip_model_download and not args.non_interactive:
        if not (Path(settings["pi3x"])/"model.safetensors").exists():
            print("Pi3X model terms (CC BY-NC 4.0): https://huggingface.co/yyfz233/Pi3X")
            if yes("Download Pi3X after reviewing and accepting its terms?"):
                run([runtime,"-u","-I","-B",ROOT/"download_models.py","pi3x"])
        if not Path(settings["sam3"]).is_file():
            print("SAM3 model access and license: https://huggingface.co/facebook/sam3")
            print("Accept the model's conditions and request access on Hugging Face before downloading.")
            if yes("Download SAM3 using your Hugging Face account?"):
                run([runtime,"-u","-I","-B",ROOT/"download_models.py","sam3","--login"])
    print("\nSetup finished. Double-click Launch Studio.bat to start. Settings can be changed inside the app.")

if __name__=="__main__":
    try:main()
    except Exception as exc:
        print(f"Setup failed: {exc}",file=sys.stderr)
        raise SystemExit(1)
