"""Run Vista4D tools inside the existing local CUDA runtime."""
from pathlib import Path
import os
import runpy
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from runtime import configure_runtime, SOURCE
configure_runtime(camera=True)
os.chdir(SOURCE)
mode = sys.argv.pop(1)
if mode == "camera":
    import viser
    import uvicorn
    original_viser = viser.ViserServer
    original_uvicorn = uvicorn.run
    def local_viser(*a, **kw):
        kw["host"] = "127.0.0.1"
        return original_viser(*a, **kw)
    def local_uvicorn(*a, **kw):
        kw["host"] = "127.0.0.1"
        return original_uvicorn(*a, **kw)
    viser.ViserServer = local_viser
    uvicorn.run = local_uvicorn
    sys.path.insert(0, str(SOURCE / "cam_ui/python_server"))
    import edits
    edits.EDITS_LOG_PATH = str(ROOT / "temp/vista4d_edits.log")
    script = SOURCE / "cam_ui/python_server/main.py"
elif mode == "render":
    script = SOURCE / "scripts/preprocess/render_single.py"
else:
    raise SystemExit(f"Unknown tool: {mode}")
sys.argv[0] = str(script)
runpy.run_path(str(script), run_name="__main__")
