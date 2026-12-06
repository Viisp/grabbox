"""Banc d'essai de l'interface (hors écran, données temporaires) : création de 80 cartes, mises à jour de progression,
animations actives, ouverture de l'historique, rendu. Affiche des temps en millisecondes."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = "C:/Windows/Fonts"
tmp = Path(tempfile.mkdtemp(prefix="grabbox-perf-"))
os.environ["APPDATA"] = str(tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from grabbox.config import Config, History
from grabbox.engine import Job, Manager
from grabbox.ui import icons
from grabbox.ui.theme import QSS
from grabbox.ui.widgets import Progress
from grabbox.ui.window import MainWindow

app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(QSS)
cfg = Config()
cfg.set("download_dir", str(tmp / "dl"))
hist = History()
mgr = Manager(cfg)

# --- compteur de vrais rendus SVG (un rendu en cache ne passe pas par ici) ---
svg_calls = [0]
_Real = icons.QSvgRenderer


class CountingRenderer(_Real):
    def __init__(self, *a, **k):
        svg_calls[0] += 1
        super().__init__(*a, **k)


icons.QSvgRenderer = CountingRenderer

win = MainWindow(mgr, cfg, hist)
win.resize(940, 700)
win.show()
app.processEvents()


def ms(t0):
    return (time.perf_counter() - t0) * 1000


def active_timers():
    return sum(1 for p in win.findChildren(Progress) if p._timer.isActive())


# 1) 80 cartes d'un coup (page web avec 80 fichiers)
jobs = []
t0 = time.perf_counter()
for i in range(80):
    j = Job(f"https://x.test/{i}.png", "video")
    j.kind, j.category, j.status, j.title = "file", "image", "queued" if i >= 4 else "downloading", f"image-{i}.png"
    mgr.jobs[j.id] = j
    jobs.append(j)
    mgr.changed.emit(j)
app.processEvents()
print(f"1. création de 80 cartes            : {ms(t0):7.0f} ms")
print(f"   animations actives (timers)       : {active_timers()}  (attendu : seulement les barres visibles et indéterminées)")

# 2) 4 téléchargements qui progressent, 8 mises à jour par seconde chacun, pendant 5 s simulées
t0 = time.perf_counter()
n = 0
for step in range(40):
    for j in jobs[:4]:
        j.status, j.progress, j.downloaded, j.size, j.speed, j.eta = "downloading", step * 2.5, step * 1_000_000, 40_000_000, 3e6, 12
        mgr.changed.emit(j)
        n += 1
    app.processEvents()
dt = ms(t0)
print(f"2. {n} mises à jour de progression   : {dt:7.0f} ms au total, {dt / n:5.2f} ms chacune")

# 3) rendu de la fenêtre avec les 80 cartes
t0 = time.perf_counter()
for _ in range(10):
    win.grab()
print(f"3. rendu complet de la fenêtre       : {ms(t0) / 10:7.1f} ms par image")

# 4) pastille du sélecteur Vidéo/Audio : appels SVG pendant une animation de 200 ms
svg_calls[0] = 0
seg = win.downloads.mode
seg.set_value("audio")
end = time.time() + 0.3
while time.time() < end:
    app.processEvents()
    seg.repaint()
print(f"4. rendus SVG pendant le sélecteur   : {svg_calls[0]:7d} (avant le cache : 560)")

# 5) ouverture de l'historique avec 100 entrées
for i in range(100):
    j = Job("https://x.test/h", "video")
    j.title, j.filename, j.path, j.size, j.category = f"fichier-{i}.mp4", f"fichier-{i}.mp4", f"C:/x/{i}.mp4", 5e6, "video"
    hist.add(j)
t0 = time.perf_counter()
win.go(1)
app.processEvents()
print(f"5. ouverture de l'historique (100)   : {ms(t0):7.0f} ms")

# 6) retrait de toutes les cartes : l'état vide doit réapparaître
win.go(0)
for j in list(mgr.jobs.values()):
    card = win.downloads.cards.get(j.id)
    if card:
        card._remove()
app.processEvents()
print(f"6. message « aucun téléchargement » réaffiché après retrait : {win.downloads.empty.isVisibleTo(win.downloads)}")
