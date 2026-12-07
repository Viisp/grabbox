"""Auto-test sans fenêtre : télécharge un lien et écrit le résultat. Sert à vérifier l'exécutable livré."""
import json
import sys
import time

from PySide6.QtCore import QCoreApplication

from .config import Config
from .engine import FFMPEG_DIR, Manager


def run(url, folder, out, mode="video"):
    app = QCoreApplication([])
    cfg = Config()
    cfg.set("download_dir", folder)
    cfg.set("mode", mode)
    mgr = Manager(cfg)
    job = mgr.add(url)
    end = time.time() + 180
    while time.time() < end and job.status in ("info", "ready", "queued", "downloading", "processing"):
        app.processEvents()
        time.sleep(0.1)
    from . import updater

    result = {"ytdlp": updater.active_version(), "status": job.status, "error": job.error, "file": job.filename, "kind": job.kind,
              "ffmpeg_bundled": (FFMPEG_DIR / "ffmpeg.exe").exists(),
              "deno_bundled": (FFMPEG_DIR / "deno.exe").exists(), "frozen": bool(getattr(sys, "frozen", False))}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)
    sys.exit(0 if job.status == "done" else 1)
