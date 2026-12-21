"""Use the configured CUDA runtime without modifying its shared site packages."""
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/"source"

def configure_runtime(camera=False):
    sys.path[:] = [p for p in sys.path if Path(p).name.lower() != "comfyui"]
    sys.path[:0] = [str(ROOT),str(ROOT/"packages"),str(SOURCE)]
    if camera:
        sys.path.append(str(ROOT/"camera-ui-deps"))
    (ROOT/"temp").mkdir(exist_ok=True)
    for var in ("TEMP","TMP","TMPDIR"):
        os.environ[var]=str(ROOT/"temp")
    for var,folder in (("HF_HOME","hf-cache"),("TORCH_HOME","torch-cache"),("TRITON_CACHE_DIR","triton-cache"),("TORCHINDUCTOR_CACHE_DIR","inductor-cache")):
        os.environ.setdefault(var,str(ROOT/folder))
