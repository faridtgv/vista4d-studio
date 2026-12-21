"""Download model files from their original publishers using the user's own credentials."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from configuration import load_config
from runtime import configure_runtime
configure_runtime()
from huggingface_hub import snapshot_download, hf_hub_download, login

def main():
    parser=argparse.ArgumentParser(description="Review model licenses before downloading.")
    parser.add_argument("model",choices=["pi3x","sam3"])
    parser.add_argument("--login",action="store_true",help="Authenticate to Hugging Face interactively")
    args=parser.parse_args()
    settings=load_config()
    if args.login:login(add_to_git_credential=False)
    if args.model=="pi3x":
        snapshot_download("yyfz233/Pi3X",allow_patterns=["config.json","model.safetensors"],local_dir=settings["pi3x"])
    else:
        dst=Path(settings["sam3"])
        dst.parent.mkdir(parents=True,exist_ok=True)
        result=Path(hf_hub_download("facebook/sam3","sam3.pt",local_dir=dst.parent))
        if result.name!=dst.name:result.replace(dst)

if __name__=="__main__":main()
