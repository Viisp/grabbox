"""Capture de l'historique avec des noms très longs (données temporaires)."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = "C:/Windows/Fonts"
tmp = Path(tempfile.mkdtemp(prefix="grabbox-view-"))
os.environ["APPDATA"] = str(tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from grabbox.config import Config, History
from grabbox.engine import Job, Manager
from grabbox.ui.theme import QSS
from grabbox.ui.window import MainWindow

app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(QSS)
cfg, hist = Config(), History()
long_name = "I wanna know your nameee #edm #dancemusic #electronicmusic #2000smusic #remix #viral #fyp #pourtoi.mp4"
for name, cat, size in ((long_name, "video", 3.6e6), ("testss.png", "image", 23900), ("images", "image", 25400)):
    j = Job("https://x.y/" + name, "video")
    j.title, j.filename, j.path, j.size, j.category = name, name, "C:/x/" + name, size, cat
    hist.add(j)
win = MainWindow(Manager(cfg), cfg, hist)
win.resize(760, 560)          # fenêtre étroite : cas le plus défavorable
win.show()
win.go(1)
for _ in range(10):
    app.processEvents()
win.grab().save(str(tmp / "history.png"))
print(tmp / "history.png")
