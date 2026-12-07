#!/usr/bin/env python3
"""CustomTkinter desktop client for the distributed GPU offload system.   python client/app.py"""
import json
import queue
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import customtkinter as ctk                                    # noqa: E402
from tkinter import filedialog                                 # noqa: E402

from local_render import render_local                          # noqa: E402
from media import BITRATE_RE, CODECS, PRESETS, RESOLUTIONS     # noqa: E402
from net_client import Cancelled, OffloadClient, OffloadError  # noqa: E402
from protocol import DEFAULT_PORT, human_size                  # noqa: E402

CONFIG = Path.home() / ".offload_client.json"
CODEC_BY_LABEL = {v: k for k, v in CODECS.items()}
GREEN, RED, AMBER, GREY = "#2fa572", "#e5534b", "#d9a441", "#8a8f98"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("GPU Offload Client  |  CSC-334 Parallel & Distributed Computing")
        self.geometry("1120x760")
        self.minsize(1000, 680)
        self.q = queue.Queue()                  # worker threads -> UI thread
        self.client = None
        self.local_cancel = threading.Event()
        self.busy = False
        self.src = None
        self.out_dir = str(Path.home() / "offload_output")
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self._load_config()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(100, self._pump)
        self._log("Ready. Enter the worker IP, press 'Test Connection', pick a file and render.")

    # ------------------------------------------------------------------ layout
    def _section(self, parent, text):
        ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=13, weight="bold"), text_color=GREY,
                     anchor="w").pack(fill="x", padx=16, pady=(14, 4))

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=340, corner_radius=0)
        sb.grid(row=0, column=0, sticky="nsw")
        sb.grid_propagate(False)
        ctk.CTkLabel(sb, text="GPU Offload", font=ctk.CTkFont(size=24, weight="bold")).pack(anchor="w", padx=16, pady=(18, 0))
        ctk.CTkLabel(sb, text="Remote NVENC rendering over LAN", text_color=GREY).pack(anchor="w", padx=16)

        self._section(sb, "WORKER NODE")
        row = ctk.CTkFrame(sb, fg_color="transparent")
        row.pack(fill="x", padx=16)
        self.ip = ctk.CTkEntry(row, placeholder_text="Server IP", width=170)
        self.ip.insert(0, "192.168.1.1")
        self.ip.pack(side="left")
        self.port = ctk.CTkEntry(row, width=80)
        self.port.insert(0, str(DEFAULT_PORT))
        self.port.pack(side="left", padx=(8, 0))
        self.token = ctk.CTkEntry(sb, placeholder_text="Access token (optional)", show="*")
        self.token.pack(fill="x", padx=16, pady=(8, 0))
        self.btn_test = ctk.CTkButton(sb, text="Test Connection", command=self.test_connection)
        self.btn_test.pack(fill="x", padx=16, pady=(8, 0))
        self.status = ctk.CTkLabel(sb, text="\u25cf Not checked", text_color=GREY, anchor="w", justify="left", wraplength=300)
        self.status.pack(fill="x", padx=16, pady=(6, 0))

        self._section(sb, "INPUT FILE")
        ctk.CTkButton(sb, text="Browse\u2026", command=self.pick_file, fg_color="#3b4252", hover_color="#4c566a").pack(fill="x", padx=16)
        self.file_lbl = ctk.CTkLabel(sb, text="No file selected", text_color=GREY, anchor="w", wraplength=300, justify="left")
        self.file_lbl.pack(fill="x", padx=16, pady=(4, 0))

        self._section(sb, "RENDER SETTINGS")
        self.res = ctk.CTkOptionMenu(sb, values=list(RESOLUTIONS))
        self.res.set("1080p")
        self._labeled(sb, "Resolution", self.res)
        self.bitrate = ctk.CTkEntry(sb)
        self.bitrate.insert(0, "8M")
        self._labeled(sb, "Bitrate (e.g. 8M, 4500k)", self.bitrate)
        self.preset = ctk.CTkSegmentedButton(sb, values=list(PRESETS))
        self.preset.set("Balanced")
        self._labeled(sb, "Preset", self.preset)
        self.codec = ctk.CTkOptionMenu(sb, values=list(CODEC_BY_LABEL))
        self.codec.set(CODECS["h264_nvenc"])
        self._labeled(sb, "Encoder", self.codec)

        self._section(sb, "OUTPUT FOLDER")
        ctk.CTkButton(sb, text="Choose\u2026", command=self.pick_out, fg_color="#3b4252", hover_color="#4c566a").pack(fill="x", padx=16)
        self.out_lbl = ctk.CTkLabel(sb, text=self.out_dir, text_color=GREY, anchor="w", wraplength=300, justify="left")
        self.out_lbl.pack(fill="x", padx=16, pady=(4, 0))

    def _labeled(self, parent, label, widget):
        ctk.CTkLabel(parent, text=label, anchor="w", font=ctk.CTkFont(size=12)).pack(fill="x", padx=16, pady=(6, 0))
        widget.pack(fill="x", padx=16)

    def _build_main(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew", padx=16, pady=16)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(2, weight=1)

        bar = ctk.CTkFrame(main, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew")
        self.btn_remote = ctk.CTkButton(bar, text="\u25b6  Render on Remote GPU", height=40, fg_color=GREEN,
                                        hover_color="#278a60", command=self.start_remote)
        self.btn_remote.pack(side="left")
        self.btn_local = ctk.CTkButton(bar, text="Render Locally (baseline)", height=40, fg_color="#3b4252",
                                       hover_color="#4c566a", command=self.start_local)
        self.btn_local.pack(side="left", padx=8)
        self.btn_cancel = ctk.CTkButton(bar, text="Cancel", height=40, fg_color=RED, hover_color="#b8443d",
                                        command=self.cancel, state="disabled")
        self.btn_cancel.pack(side="right")

        card = ctk.CTkFrame(main)
        card.grid(row=1, column=0, sticky="ew", pady=12)
        self.stage = ctk.CTkLabel(card, text="IDLE", font=ctk.CTkFont(size=15, weight="bold"), anchor="w")
        self.stage.pack(fill="x", padx=16, pady=(12, 4))
        self.bar = ctk.CTkProgressBar(card, height=16)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=16)
        self.detail = ctk.CTkLabel(card, text="\u2014", text_color=GREY, anchor="w")
        self.detail.pack(fill="x", padx=16, pady=(4, 12))

        self.log_box = ctk.CTkTextbox(main, font=ctk.CTkFont(family="Consolas", size=12), wrap="word")
        self.log_box.grid(row=2, column=0, sticky="nsew")
        self.log_box.configure(state="disabled")
        for tag, color in (("err", RED), ("ok", GREEN), ("warn", AMBER), ("dim", GREY)):
            self.log_box.tag_config(tag, foreground=color)

    # ------------------------------------------------------------------ helpers
    def _log(self, text, tag=""):
        self.q.put(("log", (text, tag)))

    def _progress(self, stage, frac, text):
        self.q.put(("progress", (stage, frac, text)))

    def _pump(self):
        try:
            while True:
                kind, a = self.q.get_nowait()
                if kind == "log":
                    text, tag = a
                    self.log_box.configure(state="normal")
                    self.log_box.insert("end", f"[{time.strftime('%H:%M:%S')}] {text}\n", tag or None)
                    self.log_box.see("end")
                    self.log_box.configure(state="disabled")
                elif kind == "progress":
                    stage, frac, text = a
                    self.bar.set(0 if frac is None else max(0.0, min(1.0, frac)))
                    self.stage.configure(text=f"{stage.upper()}" + ("" if frac is None else f"   {frac * 100:5.1f}%"))
                    self.detail.configure(text=text)
                elif kind == "status":
                    self.status.configure(text=a[0], text_color=a[1])
                elif kind == "idle":
                    self._set_busy(False)
        except queue.Empty:
            pass
        self.after(100, self._pump)

    def _set_busy(self, busy):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_remote, self.btn_local, self.btn_test):
            b.configure(state=state)
        self.btn_cancel.configure(state="normal" if busy else "disabled")
        if not busy:
            self.stage.configure(text="IDLE")

    def _conn(self):
        try:
            return self.ip.get().strip(), int(self.port.get()), self.token.get()
        except ValueError:
            self._log("Port must be a number", "err")
            return None

    def _settings(self):
        br = self.bitrate.get().strip()
        if not BITRATE_RE.match(br):
            self._log("Bitrate must look like 8M or 4500k", "err")
            return None
        return {"resolution": self.res.get(), "bitrate": br, "preset": self.preset.get(),
                "codec": CODEC_BY_LABEL[self.codec.get()]}

    # ------------------------------------------------------------------ actions
    def pick_file(self):
        path = filedialog.askopenfilename(title="Select input media",
                                          filetypes=[("Video", "*.mp4 *.mkv *.mov *.avi *.webm *.m4v"), ("All files", "*.*")])
        if path:
            self.src = path
            self.file_lbl.configure(text=f"{Path(path).name}\n{human_size(Path(path).stat().st_size)}", text_color="white")
            self._log(f"Selected {path}")

    def pick_out(self):
        d = filedialog.askdirectory(title="Output folder")
        if d:
            self.out_dir = d
            self.out_lbl.configure(text=d)

    def test_connection(self):
        conn = self._conn()
        if not conn:
            return
        self._set_busy(True)
        self.q.put(("status", ("\u25cf Connecting\u2026", AMBER)))
        threading.Thread(target=self._test_job, args=conn, daemon=True).start()

    def _test_job(self, host, port, token):
        try:
            info = OffloadClient(host, port, token).check_worker()
            gpu = info["gpu"]
            gpu_txt = f"{gpu['name']} ({gpu['vram_total_mb']} MB)" if gpu else "no GPU detected"
            nv = "NVENC OK" if info["nvenc"] else "NVENC unavailable (CPU fallback only)"
            self.q.put(("status", (f"\u25cf Online - {gpu_txt}\n{nv} | RTT {info['rtt_avg_ms']:.2f} ms | "
                                   f"loss {info['loss_pct']:.0f}% | queue {info['queue_depth']}",
                                   GREEN if info["nvenc"] else AMBER)))
            self._log(f"Worker '{info['worker']}' reachable: handshake {info['handshake_ms']:.1f} ms, "
                      f"RTT min/avg/max {info['rtt_min_ms']:.2f}/{info['rtt_avg_ms']:.2f}/{info['rtt_max_ms']:.2f} ms, "
                      f"GPU: {gpu_txt}, {nv}", "ok")
        except OffloadError as exc:
            self.q.put(("status", (f"\u25cf Offline - {exc}", RED)))
            self._log(f"Worker check failed: {exc}", "err")
        finally:
            self.q.put(("idle", ()))

    def start_remote(self):
        conn, settings = self._conn(), self._settings()
        if not conn or not settings:
            return
        if not self.src:
            self._log("Choose an input file first", "warn")
            return
        self._set_busy(True)
        self.bar.set(0)
        threading.Thread(target=self._remote_job, args=(*conn, self.src, self.out_dir, settings), daemon=True).start()

    def _remote_job(self, host, port, token, src, out_dir, settings):
        self.client = client = OffloadClient(host, port, token, log=self._log)
        try:
            r = client.render(src, out_dir, settings, self._progress)
            self._progress("done", 1.0, f"Saved {r['output']}")
            self._log("\u2501\u2501 Offload complete \u2501\u2501", "ok")
            self._log(f"Output : {r['output']} ({human_size(r['output_bytes'])})", "ok")
            self._log(f"Upload : {r['upload_s']:.1f}s @ {r['upload_MBps']:.1f} MB/s   "
                      f"Download: {r['download_s']:.1f}s @ {r['download_MBps']:.1f} MB/s", "ok")
            self._log(f"Render : {r['server_render_s']}s on worker ({r['encoder']})   Total: {r['total_s']:.1f}s   "
                      f"Retries: {r['retries']}", "ok")
            if r.get("gpu_util_avg") is not None:
                self._log(f"GPU    : avg {r['gpu_util_avg']}% / max {r['gpu_util_max']}% util, peak VRAM {r['vram_max_mb']} MB", "ok")
        except Cancelled:
            self._log("Job cancelled", "warn")
        except OffloadError as exc:
            self._log(f"ERROR: {exc}", "err")
        except Exception as exc:                      # noqa: BLE001
            self._log(f"Unexpected error: {exc!r}", "err")
        finally:
            self.q.put(("idle", ()))

    def start_local(self):
        settings = self._settings()
        if not settings:
            return
        if not self.src:
            self._log("Choose an input file first", "warn")
            return
        self._set_busy(True)
        self.local_cancel.clear()
        self.client = None
        threading.Thread(target=self._local_job, args=(self.src, self.out_dir, settings), daemon=True).start()

    def _local_job(self, src, out_dir, settings):
        dst = Path(out_dir) / f"{Path(src).stem}_{settings['resolution']}_local.mp4"
        self._log(f"Local render (libx264 on this machine) -> {dst}")
        try:
            r = render_local(src, dst, settings, "libx264", self._progress, None, self.local_cancel)
            self._progress("done", 1.0, f"Saved {dst}")
            self._log(f"Local render finished in {r['seconds']:.1f}s (avg CPU {r.get('cpu_avg', '?')}%)", "ok")
        except InterruptedError:
            self._log("Local render cancelled", "warn")
        except Exception as exc:                      # noqa: BLE001
            self._log(f"Local render failed: {exc}", "err")
        finally:
            self.q.put(("idle", ()))

    def cancel(self):
        self.local_cancel.set()
        if self.client:
            self._log("Cancelling\u2026", "warn")
            threading.Thread(target=self.client.cancel, daemon=True).start()

    # ------------------------------------------------------------------ config
    def _load_config(self):
        try:
            cfg = json.loads(CONFIG.read_text())
            for entry, key in ((self.ip, "host"), (self.port, "port")):
                if key in cfg:
                    entry.delete(0, "end")
                    entry.insert(0, str(cfg[key]))
        except (OSError, ValueError):
            pass

    def _close(self):
        try:
            CONFIG.write_text(json.dumps({"host": self.ip.get().strip(), "port": self.port.get().strip()}))
        except OSError:
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
