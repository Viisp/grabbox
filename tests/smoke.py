"""Test de bout en bout hors écran : analyse, téléchargement réel, dépôt de liens, captures d'écran."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = r"C:\Windows\Fonts"
tmp = Path(tempfile.mkdtemp(prefix="grabbox-test-"))
os.environ["APPDATA"] = str(tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication

from grabbox.config import Config, History
from grabbox.engine import Manager
from grabbox.ui.dropzone import BlackHole, extract_urls
from grabbox.ui.theme import QSS
from grabbox.ui.window import MainWindow

app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(QSS)
cfg = Config()
cfg.set("download_dir", str(tmp / "dl"))
mgr, hist = Manager(cfg), History()
win = MainWindow(mgr, cfg, hist)
win.show()

# 1) extraction de liens depuis différents types de dépôt
m = QMimeData()
m.setText("regarde https://a.com/x.zip et https://b.org/y.png!")
m.setHtml('<a href="https://c.net/p.pdf">pdf</a><img src="https://d.io/i.jpg">')
m.setUrls([QUrl("https://e.com/v")])
urls = extract_urls(m)
print("extract:", urls)
assert len(urls) == 5 and not any(u.endswith('!') for u in urls), urls

# 2) dépôt sur la fenêtre -> ajoute un téléchargement
drop_mime = QMimeData()
drop_mime.setUrls([QUrl("https://proof.ovh.net/files/10Mb.dat")])
win.dropEvent(QDropEvent(QPointF(100, 100), Qt.CopyAction, drop_mime, Qt.LeftButton, Qt.NoModifier))

# 3) texte brut contenant un lien média
win.downloads.add_urls(["https://www.youtube.com/watch?v=jNQXAC9IVRw"])

deadline = time.time() + 120
while time.time() < deadline:
    app.processEvents()
    jobs = list(mgr.jobs.values())
    if jobs and all(j.status in ("done", "error", "cancelled") for j in jobs):
        break
    time.sleep(0.05)

for j in mgr.jobs.values():
    print(j.kind, j.category, j.status, j.filename, j.error)
for _ in range(20):
    app.processEvents()
    time.sleep(0.02)
win.grab().save(str(tmp / "downloads.png"))
win.go(2)
app.processEvents()
win.grab().save(str(tmp / "settings.png"))
hole = BlackHole()
hole.show()
app.processEvents()
hole.grab().save(str(tmp / "hole.png"))
print("files:", sorted(str(p.relative_to(tmp)) for p in (tmp / "dl").rglob("*") if p.is_file()))
print("out:", tmp)
