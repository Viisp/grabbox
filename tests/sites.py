"""Sites vidéo réels : analyse + téléchargement. Dossier temporaire ; affiche le résultat de chaque site."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
tmp = Path(tempfile.mkdtemp(prefix="grabbox-sites-"))
os.environ["APPDATA"] = str(tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from grabbox.config import Config
from grabbox.engine import Manager

app = QApplication([])
cfg = Config()
cfg.set("download_dir", str(tmp / "dl"))
mgr = Manager(cfg)

SITES = {
    "YouTube": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
    "Pinterest": "https://www.pinterest.com/pin/664281013778109217/",
    "Pinterest 2": "https://www.pinterest.com/pin/1084663891475263837/",
    "Instagram reel": "https://www.instagram.com/reel/Chunk8-jurw/",
    "TikTok": "https://www.tiktok.com/@cristaline016/video/7714656393625701671",
}
jobs = {n: mgr.add(u) for n, u in SITES.items()}
end = time.time() + 240
while time.time() < end and any(j.status in ("info", "ready", "queued", "downloading", "processing") for j in jobs.values()):
    app.processEvents()
    time.sleep(0.1)
for n, j in jobs.items():
    print(f"{n:15} {j.status:10} {j.category:6} {(j.filename or j.title)[:40]:40} {fmt if (fmt := j.error[:90]) else ''}")
