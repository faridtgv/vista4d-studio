import base64
import datetime as dt
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import urllib.request
import webbrowser

from configuration import ROOT, load_config, save_config, tool, detect_blender
SOURCE = ROOT / "source"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BG, CARD, ENTRY, TEXT, MUTED, ACCENT = "#11151c", "#1a202b", "#252e3d", "#e7edf5", "#9aa9bd", "#54d2c0"

def probe_video(path):
    command = [tool("ffprobe"),"-v","error","-select_streams","v:0","-show_entries","stream=width,height,r_frame_rate,nb_frames,duration","-of","json",str(path)]
    result = subprocess.run(command, capture_output=True, text=True, check=True, creationflags=CREATE_NO_WINDOW)
    stream = json.loads(result.stdout)["streams"][0]
    a,b=stream["r_frame_rate"].split("/")
    fps=float(a)/float(b)
    count=int(stream["nb_frames"]) if stream.get("nb_frames","N/A").isdigit() else round(float(stream.get("duration",0))*fps)
    return int(stream["width"]),int(stream["height"]),fps,count

def locate_clouds(path):
    path=Path(path)
    for candidate in (path,path/"blender_points"):
        if (candidate/"sequence.json").is_file() and (candidate/"static.ply").is_file():
            return candidate
    raise ValueError("Select a finished Vista4D result or its blender_points folder.")

def locate_reconstruction(path):
    path=Path(path)
    for candidate in (path,path/"reconstruction",path.parent/"reconstruction"):
        if all((candidate/name).exists() for name in ("video.mp4","depths","cameras.npz")):
            return candidate
    raise ValueError("The camera editor requires Vista4D's reconstruction folder (video, depths and cameras).")

def get_url(url, timeout=1):
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=timeout)

class Studio(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Vista4D Studio")
        self.geometry("1240x850")
        self.minsize(1060,790)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.events=queue.Queue()
        self.job=None
        self.camera_processes=[]
        self.camera_starting=False
        self.settings=load_config()
        self.video_meta=None
        self.preview=None
        self.cancelled=False
        self.video=tk.StringVar()
        self.frames=tk.StringVar(value="73")
        self.width=tk.StringVar(value="1280")
        self.height=tk.StringVar(value="720")
        self.pixels=tk.StringVar(value="160000")
        self.objects=tk.StringVar(value="person")
        self.all_dynamic=tk.BooleanVar(value=False)
        self.mirror=tk.BooleanVar(value=False)
        self.destination=tk.StringVar(value=self.settings["results"])
        self.result=tk.StringVar()
        self.blender=tk.StringVar(value=self.settings["blender"])
        self.seconds=tk.StringVar(value="~3.0 seconds at 24 fps")
        self.media_info=tk.StringVar(value="Select a video to begin")
        self.status=tk.StringVar(value="Ready")
        self.configure_styles()
        self.build()
        self.frames.trace_add("write",self.update_duration)
        self.after(100,self.poll)
        results=Path(self.settings["results"])
        if results.is_dir():
            candidates=sorted((p for p in results.iterdir() if (p/"blender_points/sequence.json").is_file()),key=lambda p:p.stat().st_mtime,reverse=True)
            if candidates:self.result.set(str(candidates[0]))

    def configure_styles(self):
        style=ttk.Style(self)
        style.theme_use("clam")
        style.configure(".",background=CARD,foreground=TEXT,font=("Segoe UI",10))
        style.configure("TFrame",background=CARD)
        style.configure("TLabel",background=CARD,foreground=TEXT)
        style.configure("Muted.TLabel",foreground=MUTED,font=("Segoe UI",9))
        style.configure("TButton",background=ENTRY,foreground=TEXT,borderwidth=0,padding=(11,8))
        style.map("TButton",background=[("active","#344359"),("disabled","#202632")],foreground=[("disabled","#637389")])
        style.configure("Accent.TButton",background=ACCENT,foreground="#102623",font=("Segoe UI Semibold",11),padding=(14,11))
        style.map("Accent.TButton",background=[("active","#82e9dc"),("disabled","#365b59")])
        style.configure("TEntry",fieldbackground=ENTRY,foreground=TEXT,insertcolor=TEXT,bordercolor="#354357",padding=7)
        style.configure("TCombobox",fieldbackground=ENTRY,background=ENTRY,foreground=TEXT,arrowcolor=TEXT,padding=6)
        style.map("TCombobox",fieldbackground=[("readonly",ENTRY)],foreground=[("readonly",TEXT)])
        style.configure("TCheckbutton",background=CARD,foreground=TEXT,indicatorbackground=ENTRY)
        style.map("TCheckbutton",background=[("active",CARD)])
        style.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=ENTRY,borderwidth=0)

    def label(self,parent,text,size=10,color=TEXT,bold=False):
        return tk.Label(parent,text=text,fg=color,bg=parent.cget("background"),font=("Segoe UI Semibold" if bold else "Segoe UI",size),anchor="w")

    def build(self):
        header=tk.Frame(self,bg=BG,padx=22,pady=14)
        header.pack(fill="x")
        ttk.Button(header,text="Settings",command=self.edit_settings).pack(side="right",anchor="n")
        self.label(header,"Vista4D Studio",23,bold=True).pack(anchor="w")
        self.label(header,"Reconstruct videos, design cameras and export point clouds.",10,MUTED).pack(anchor="w")
        body=tk.Frame(self,bg=BG,padx=20);body.pack(fill="both",expand=True)
        body.columnconfigure(0,weight=4,minsize=470);body.columnconfigure(1,weight=5,minsize=520);body.rowconfigure(0,weight=1)
        left=tk.Frame(body,bg=CARD,padx=18,pady=16);left.grid(row=0,column=0,sticky="nsew",padx=(0,8))
        right=tk.Frame(body,bg=CARD,padx=18,pady=16);right.grid(row=0,column=1,sticky="nsew",padx=(8,0))
        left.columnconfigure(0,weight=1)
        self.label(left,"Reconstruction",16,bold=True).grid(row=0,column=0,sticky="w")
        self.label(left,"Source video",10,MUTED).grid(row=1,column=0,sticky="w",pady=(14,4))
        self.path_row(left,2,self.video,self.pick_video,"Browse")
        preview=tk.Frame(left,bg="#0b1017",height=132);preview.grid(row=3,column=0,sticky="ew",pady=(10,3));preview.pack_propagate(False)
        self.preview_label=tk.Label(preview,bg="#0b1017",text="Video preview",fg=MUTED,font=("Segoe UI",11))
        self.preview_label.pack(fill="both",expand=True)
        ttk.Label(left,textvariable=self.media_info,style="Muted.TLabel",wraplength=400).grid(row=4,column=0,sticky="w",pady=(2,10))
        inputs=tk.Frame(left,bg=CARD);inputs.grid(row=5,column=0,sticky="ew")
        for i in range(3):inputs.columnconfigure(i,weight=1)
        for i,(label,var) in enumerate([("Frames",self.frames),("Width",self.width),("Height",self.height)]):
            self.label(inputs,label,10,MUTED).grid(row=0,column=i,sticky="w",padx=(0,6))
            ttk.Entry(inputs,textvariable=var,width=9).grid(row=1,column=i,sticky="ew",padx=(0,6),pady=(4,0))
        ttk.Label(left,textvariable=self.seconds,style="Muted.TLabel").grid(row=6,column=0,sticky="w",pady=(4,8))
        options=tk.Frame(left,bg=CARD);options.grid(row=7,column=0,sticky="ew",pady=(4,8))
        options.columnconfigure(0,weight=1);options.columnconfigure(1,weight=1)
        self.label(options,"Pi3X pixel limit",10,MUTED).grid(row=0,column=0,sticky="w")
        self.label(options,"Moving subjects",10,MUTED).grid(row=0,column=1,sticky="w")
        ttk.Combobox(options,textvariable=self.pixels,values=("100000","160000","200000","250000"),width=11).grid(row=1,column=0,sticky="ew",padx=(0,8),pady=4)
        ttk.Entry(options,textvariable=self.objects).grid(row=1,column=1,sticky="ew",pady=4)
        ttk.Checkbutton(left,variable=self.all_dynamic,text="Keep every point animated (skip SAM3)").grid(row=8,column=0,sticky="w",pady=2)
        self.label(left,"Save results in",10,MUTED).grid(row=9,column=0,sticky="w",pady=(10,4))
        self.path_row(left,10,self.destination,lambda:self.choose_dir(self.destination),"Folder")
        self.run_button=ttk.Button(left,text="Start reconstruction",style="Accent.TButton",command=self.reconstruct)
        self.run_button.grid(row=11,column=0,sticky="ew",pady=(14,3))
        self.label(right,"Results & camera",16,bold=True).pack(anchor="w")
        self.label(right,"Select a completed result folder",10,MUTED).pack(anchor="w",pady=(12,4))
        row=tk.Frame(right,bg=CARD);row.pack(fill="x")
        ttk.Entry(row,textvariable=self.result).pack(side="left",expand=True,fill="x",padx=(0,6))
        ttk.Button(row,text="Browse",command=lambda:self.choose_dir(self.result)).pack(side="left")
        actions=tk.Frame(right,bg=CARD);actions.pack(fill="x",pady=(9,3))
        for i in range(2):actions.columnconfigure(i,weight=1)
        ttk.Button(actions,text="Open result folder",command=self.open_result).grid(row=0,column=0,sticky="ew",padx=(0,4))
        ttk.Button(actions,text="Play source clip",command=self.play_source).grid(row=0,column=1,sticky="ew",padx=(4,0))
        ttk.Button(actions,text="Camera editor",command=self.open_camera).grid(row=1,column=0,sticky="ew",padx=(0,4),pady=(7,0))
        ttk.Button(actions,text="Render new point-cloud view",command=self.render_camera).grid(row=1,column=1,sticky="ew",padx=(4,0),pady=(7,0))
        ttk.Button(actions,text="Stop camera editor",command=self.stop_camera).grid(row=2,column=0,sticky="ew",padx=(0,4),pady=(7,0))
        self.label(right,"Blender",12,bold=True).pack(anchor="w",pady=(12,4))
        path=tk.Frame(right,bg=CARD);path.pack(fill="x")
        ttk.Entry(path,textvariable=self.blender).pack(side="left",expand=True,fill="x",padx=(0,6))
        ttk.Button(path,text="Browse",command=self.pick_blender).pack(side="left")
        ttk.Checkbutton(right,variable=self.mirror,text="Enable mirror Geometry Nodes in export").pack(anchor="w",pady=(4,4))
        tools=tk.Frame(right,bg=CARD);tools.pack(fill="x")
        for i in range(2):tools.columnconfigure(i,weight=1)
        ttk.Button(tools,text="Create Blender project",command=self.export_blender).grid(row=0,column=0,sticky="ew",padx=(0,4))
        ttk.Button(tools,text="Open Blender project",command=self.open_blender).grid(row=0,column=1,sticky="ew",padx=(4,0))
        ttk.Button(tools,text="Render Blender video",command=self.render_blender).grid(row=1,column=0,sticky="ew",padx=(0,4),pady=(7,0))
        ttk.Button(tools,text="Open ComfyUI",command=lambda:webbrowser.open("http://127.0.0.1:8188")).grid(row=1,column=1,sticky="ew",padx=(4,0),pady=(7,0))
        self.label(right,"Activity",12,bold=True).pack(anchor="w",pady=(13,5))
        log_frame=tk.Frame(right,bg="#10151d");log_frame.pack(fill="both",expand=True)
        self.log=tk.Text(log_frame,bg="#10151d",fg="#bcd1dd",font=("Consolas",9),width=42,height=7,wrap="word",relief="flat",padx=9,pady=8,state="disabled")
        scroll=ttk.Scrollbar(log_frame,orient="vertical",command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set);self.log.pack(side="left",fill="both",expand=True);scroll.pack(side="right",fill="y")
        footer=tk.Frame(self,bg=BG,padx=20,pady=12);footer.pack(fill="x")
        ttk.Label(footer,textvariable=self.status,background=BG).pack(side="left")
        self.stop_button=ttk.Button(footer,text="Stop task",command=self.stop_job,state="disabled");self.stop_button.pack(side="right")
        self.progress=ttk.Progressbar(footer,mode="indeterminate",length=240);self.progress.pack(side="right",padx=12)
        self.append("Ready. Use Settings to configure your local installation.")

    def path_row(self,parent,row,var,command,label):
        frame=tk.Frame(parent,bg=CARD);frame.grid(row=row,column=0,sticky="ew")
        ttk.Entry(frame,textvariable=var).pack(side="left",fill="x",expand=True,padx=(0,6))
        ttk.Button(frame,text=label,command=command).pack(side="left")

    def append(self,line):
        self.log.configure(state="normal");self.log.insert("end",line.rstrip()+"\n");self.log.see("end");self.log.configure(state="disabled")

    def choose_dir(self,var):
        path=filedialog.askdirectory(initialdir=str(Path(var.get()).parent) if var.get() else str(ROOT))
        if path:var.set(path)

    def cuda_python(self):
        path=Path(self.settings.get("runtime_python",""))
        if not path.is_file():
            raise ValueError("Configure a CUDA-enabled Python executable in Settings or run Install.bat.")
        return path

    def edit_settings(self):
        dialog=tk.Toplevel(self)
        dialog.title("Vista4D Studio settings")
        dialog.configure(bg=CARD)
        dialog.transient(self)
        dialog.grab_set()
        dialog.columnconfigure(1,weight=1)
        fields=[
            ("Runtime Python","runtime_python",False),
            ("ComfyUI directory","comfyui",True),
            ("Pi3X model folder","pi3x",True),
            ("SAM3 checkpoint","sam3",False),
            ("Blender executable","blender",False),
            ("FFmpeg executable","ffmpeg",False),
            ("FFprobe executable","ffprobe",False),
            ("Default results folder","results",True),
        ]
        variables={}
        for i,(label,key,is_dir) in enumerate(fields):
            var=tk.StringVar(value=self.settings.get(key,""))
            variables[key]=var
            self.label(dialog,label,10,MUTED).grid(row=i,column=0,sticky="w",padx=12,pady=7)
            ttk.Entry(dialog,textvariable=var,width=53).grid(row=i,column=1,sticky="ew",pady=7)
            def browse(v=var,d=is_dir):
                p=filedialog.askdirectory(parent=dialog) if d else filedialog.askopenfilename(parent=dialog)
                if p:v.set(p)
            ttk.Button(dialog,text="Browse",command=browse).grid(row=i,column=2,padx=12,pady=7)
        def save():
            self.settings.update({k:v.get().strip() for k,v in variables.items()})
            if not self.settings["results"]:self.settings["results"]=str(ROOT/"results")
            if not self.settings["pi3x"]:self.settings["pi3x"]=str(ROOT/"checkpoints/Pi3X")
            if not self.settings["sam3"]:self.settings["sam3"]=str(ROOT/"checkpoints/sam3/sam3.pt")
            save_config(self.settings)
            self.destination.set(self.settings["results"])
            self.blender.set(self.settings["blender"])
            dialog.destroy()
        ttk.Button(dialog,text="Save settings",style="Accent.TButton",command=save).grid(row=len(fields),column=1,sticky="ew",pady=12)

    def pick_video(self):
        path=filedialog.askopenfilename(filetypes=[("Video files","*.mp4 *.mov *.mkv *.webm *.avi"),("All files","*.*")])
        if path:self.load_video(path)

    def load_video(self,path):
        self.video.set(path)
        try:
            self.video_meta=probe_video(path)
            w,h,fps,n=self.video_meta
            self.media_info.set(f"{w} × {h}  •  {fps:.2f} fps  •  {n} frames / {n/fps:.1f}s")
            t=subprocess.run([tool("ffmpeg"),"-v","error","-ss","0.1","-i",path,"-vf","scale=340:140:force_original_aspect_ratio=decrease","-frames:v","1","-f","image2pipe","-vcodec","png","-"],capture_output=True,creationflags=CREATE_NO_WINDOW,check=True)
            self.preview=tk.PhotoImage(data=base64.b64encode(t.stdout).decode("ascii"))
            self.preview_label.configure(image=self.preview,text="")
            self.update_duration()
        except Exception as exc:
            self.media_info.set(f"Preview unavailable: {exc}")

    def update_duration(self,*_):
        try:
            frames=int(self.frames.get())
            fps=self.video_meta[2] if self.video_meta else 24
            self.seconds.set(f"{frames/fps:.2f} seconds at {fps:.2f} fps" + (" · center of source" if self.video_meta else ""))
        except (ValueError,ZeroDivisionError):self.seconds.set("Enter a positive frame count.")

    def pick_blender(self):
        path=filedialog.askopenfilename(filetypes=[("Blender application","blender.exe"),("Executable","*.exe")])
        if path:
            self.blender.set(path)
            self.settings["blender"]=path
            save_config(self.settings)

    def run(self, command, name, done=None):
        if self.job is not None:
            messagebox.showinfo("Task running","Wait for the current task or stop it first.");return False
        self.cancelled=False
        self.status.set(name);self.progress.start(12);self.stop_button.configure(state="normal");self.run_button.configure(state="disabled")
        self.append(name)
        try:
            self.job=subprocess.Popen([str(x) for x in command],cwd=str(ROOT),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding="utf-8",errors="replace",bufsize=1,creationflags=CREATE_NO_WINDOW)
        except Exception as exc:
            self.job=None;self.finish(1,None);messagebox.showerror("Could not start",str(exc));return False
        proc=self.job
        def reader():
            for line in proc.stdout:self.events.put(("log",line))
            self.events.put(("finish",proc.wait(),done))
        threading.Thread(target=reader,daemon=True).start()
        return True

    def finish(self,code,done):
        self.job=None;self.progress.stop();self.stop_button.configure(state="disabled");self.run_button.configure(state="normal")
        if self.cancelled:
            self.status.set("Stopped");self.append("Task stopped.")
        elif code==0:
            self.status.set("Completed");self.append("Completed successfully.")
            if done:done()
        else:
            self.status.set(f"Failed (exit {code})");self.append(f"Task failed with exit code {code}. See activity above.")

    def poll(self):
        while True:
            try: event=self.events.get_nowait()
            except queue.Empty:break
            if event[0]=="log":self.append(event[1])
            elif event[0]=="finish":self.finish(event[1],event[2])
            elif event[0]=="camera_ready":
                self.camera_starting=False
                webbrowser.open("http://127.0.0.1:9999");self.append("Camera editor opened. Use the folder field to load or reload a scene.")
            elif event[0]=="camera_error":
                self.camera_starting=False;self.stop_camera();self.append(event[1]);messagebox.showerror("Camera editor",event[1])
        self.after(100,self.poll)

    def stop_process(self,proc):
        if proc and proc.poll() is None:
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],creationflags=CREATE_NO_WINDOW,capture_output=True)

    def stop_job(self):
        if self.job:
            self.cancelled=True
            self.stop_process(self.job)

    def reconstruct(self):
        try:
            video=Path(self.video.get())
            if not video.is_file():raise ValueError("Select an original video.")
            w,h,fps,n=probe_video(video)
            frames,width,height,pixels=map(int,(self.frames.get(),self.width.get(),self.height.get(),self.pixels.get()))
            if min(frames,width,height,pixels)<1 or pixels<196:raise ValueError("Enter positive dimensions and frame count, and a pixel limit of at least 196.")
            if n:frames=min(frames,n)
            if width%2 or height%2:raise ValueError("Use even width and height for MP4.")
            keywords=[x.strip() for x in self.objects.get().replace(","," ").split() if x.strip()]
            if not keywords and not self.all_dynamic.get():raise ValueError("Enter a moving-subject prompt or enable all-dynamic.")
            parent=Path(self.destination.get())
            parent.mkdir(parents=True,exist_ok=True)
            result=parent/(video.stem+"_"+dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:20])
            command=[self.cuda_python(),"-u","-I","-B",ROOT/"reconstruct.py",video,"--output",result,"--frames",frames,"--width",width,"--height",height,"--pixel-limit",pixels]
            command += ["--all-dynamic"] if self.all_dynamic.get() else ["--objects",*keywords]
            self.run(command,f"Reconstructing {frames} frames",lambda:self.result.set(str(result)))
        except Exception as exc:messagebox.showerror("Reconstruction settings",str(exc))

    def open_result(self):
        p=Path(self.result.get())
        if self.result.get() and p.is_dir():os.startfile(p)
        else:messagebox.showinfo("Result folder","Select a completed reconstruction folder.")

    def play_source(self):
        try:os.startfile(locate_reconstruction(self.result.get())/"video.mp4")
        except Exception as exc:messagebox.showerror("Video",str(exc))

    def blender_exe(self):
        p=Path(self.blender.get())
        if not p.is_file():raise ValueError("Select your Blender executable.")
        return p

    def export_blender(self):
        try:
            exe=self.blender_exe();clouds=locate_clouds(self.result.get())
            parent=clouds.parent if clouds.name=="blender_points" else clouds
            destination=filedialog.asksaveasfilename(initialdir=str(parent),initialfile="Vista4D_scene.blend",defaultextension=".blend",filetypes=[("Blender project","*.blend")])
            if not destination:return
            cmd=[exe,"-b","--factory-startup","--python-exit-code","1","--python",ROOT/"build_blender.py","--",clouds,destination]
            if self.mirror.get():cmd.append("--mirror")
            self.run(cmd,"Creating animated Blender project",lambda:self.append(f"Project: {destination}"))
        except Exception as exc:messagebox.showerror("Blender export",str(exc))

    def select_blend(self):
        return filedialog.askopenfilename(initialdir=self.result.get() or str(ROOT),filetypes=[("Blender project","*.blend")])

    def open_blender(self):
        try:
            exe=self.blender_exe();p=self.select_blend()
            if p:subprocess.Popen([str(exe),p])
        except Exception as exc:messagebox.showerror("Blender",str(exc))

    def render_blender(self):
        try:
            exe=self.blender_exe();p=self.select_blend()
            if p:self.run([exe,"-b",p,"-a"],"Rendering the Blender animation")
        except Exception as exc:messagebox.showerror("Blender",str(exc))

    def start_camera_process(self,command,cwd=None,env=None):
        proc=subprocess.Popen([str(x) for x in command],cwd=str(cwd or ROOT),env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding="utf-8",errors="replace",creationflags=CREATE_NO_WINDOW)
        self.camera_processes.append(proc)
        def reader():
            for line in proc.stdout:self.events.put(("log",line))
        threading.Thread(target=reader,daemon=True).start()
        return proc

    def wait_port(self,url,process,seconds=75):
        for _ in range(seconds*2):
            if process.poll() is not None:raise RuntimeError(f"Camera service exited with code {process.returncode}.")
            try:
                with get_url(url):return
            except Exception:time.sleep(.5)
        raise RuntimeError(f"Camera service did not start: {url}")

    def open_camera(self):
        if self.camera_starting:return
        try:
            runtime=self.cuda_python()
            recon=locate_reconstruction(self.result.get())
        except Exception as exc:messagebox.showerror("Camera editor",str(exc));return
        if self.camera_processes and all(p.poll() is None for p in self.camera_processes):
            self.clipboard_clear();self.clipboard_append(str(recon));webbrowser.open("http://127.0.0.1:9999");self.append("Scene folder copied. Paste it into the camera editor and click Load.");return
        self.stop_camera()
        npm=shutil.which("npm.cmd")
        if not npm:messagebox.showerror("Camera editor","Node.js/npm is missing.");return
        self.camera_starting=True
        self.clipboard_clear();self.clipboard_append(str(recon))
        self.append(f"Starting camera editor. Scene folder copied: {recon}")
        def worker():
            try:
                server=self.start_camera_process([runtime,"-u","-I","-B",ROOT/"vista_tools.py","camera","--viser-port","9997","--fastapi-port","9998"])
                self.wait_port("http://127.0.0.1:9998/api/health",server)
                env=dict(os.environ,VISER_PORT="9997",FASTAPI_PORT="9998",REACT_PORT="9999")
                node=shutil.which("node")
                ui=self.start_camera_process([node,"--dns-result-order=ipv4first",SOURCE/"cam_ui/react_app/node_modules/vite/bin/vite.js","preview","--host","127.0.0.1","--port","9999","--strictPort"],SOURCE/"cam_ui/react_app",env)
                self.wait_port("http://127.0.0.1:9999",ui)
                self.events.put(("camera_ready",))
            except Exception as exc:self.events.put(("camera_error",str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def stop_camera(self):
        running = bool(self.camera_processes)
        for process in reversed(self.camera_processes):
            self.stop_process(process)
        self.camera_processes.clear()
        if running:
            self.append("Camera editor stopped.")

    def render_camera(self):
        try:
            recon=locate_reconstruction(self.result.get())
            w,h,fps,n=probe_video(recon/"video.mp4")
            camera=filedialog.askopenfilename(initialdir=str(SOURCE/"cam_ui/exported_cameras"),title="Select the camera trajectory exported from the camera editor",filetypes=[("Camera trajectory","*.npz")])
            if not camera:return
            destination=recon.parent/("camera_render_"+dt.datetime.now().strftime("%Y%m%d_%H%M%S"))
            self.run([self.cuda_python(),"-u","-I","-B",ROOT/"vista_tools.py","render","--recon_and_seg_folder",recon,"--cam_path",camera,"--output_folder",destination,"--num_frames",n,"--height",h,"--width",w,"--render_only_necessary"],"Rendering the new camera view",lambda:self.append(f"New camera render: {destination}"))
        except Exception as exc:messagebox.showerror("Camera render",str(exc))

    def close(self):
        if self.job and not messagebox.askyesno("Exit Vista4D Studio","A task is running. Stop it and close the application?"):return
        self.stop_job();self.stop_camera();self.destroy()

if __name__=="__main__":
    app=Studio()
    if "--self-test" in sys.argv:
        app.update_idletasks()
        print("GUI_READY",app.winfo_width(),app.winfo_height(),app.blender.get(),flush=True)
        app.destroy()
    else:
        if len(sys.argv)>1 and Path(sys.argv[1]).is_file():app.after(100,lambda:app.load_video(sys.argv[1]))
        app.mainloop()

