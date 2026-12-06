"""Comportements de l'interface : Entrée dans la zone de saisie, doublons, retrait de carte, état vide."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="grabbox-ui-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from grabbox.config import Config, History
from grabbox.engine import Job, Manager
from grabbox.ui.theme import QSS
from grabbox.ui.window import MainWindow

app = QApplication([])
app.setStyleSheet(QSS)
cfg, hist = Config(), History()
mgr = Manager(cfg)
mgr.add = lambda url, referer=None: _fake_add(url)   # pas de réseau : on fabrique des jobs
win = MainWindow(mgr, cfg, hist)
win.show()
page = win.downloads
added = []


def _fake_add(url):
    j = Job(url, "video")
    j.status = "downloading"
    mgr.jobs[j.id] = j
    mgr.changed.emit(j)
    added.append(url)
    return j


# 1) Entrée valide les liens, Maj+Entrée passe à la ligne
page.input.setPlainText("https://a.test/1 https://a.test/2")
QTest.keyClick(page.input, Qt.Key_Return, Qt.ShiftModifier)
assert page.input.toPlainText().count("\n") == 1 and not added, "Maj+Entrée doit insérer une ligne"
page.input.setPlainText("https://a.test/1\nhttps://a.test/2")
QTest.keyClick(page.input, Qt.Key_Return)
assert added == ["https://a.test/1", "https://a.test/2"] and page.input.toPlainText() == "", added
print("Entrée / Maj+Entrée : OK")

# 2) un lien en cours n'est pas ajouté deux fois, un lien terminé peut être re-téléchargé
page.add_urls(["https://a.test/1"])
assert added.count("https://a.test/1") == 1, "doublon d'un lien en cours"
first = next(c.job for c in page.cards.values() if c.job.url == "https://a.test/1")
first.status = "done"
mgr.changed.emit(first)
page.add_urls(["https://a.test/1"])
assert added.count("https://a.test/1") == 2, "un lien terminé doit pouvoir être re-téléchargé"
print("doublons : OK")

# 3) retirer toutes les cartes réaffiche l'état vide
assert not page.empty.isVisibleTo(page)
for card in list(page.cards.values()):
    card._remove()
app.processEvents()
assert not page.cards and page.empty.isVisibleTo(page)
print("retrait / état vide : OK")

# 4) historique : paquets de 40, bouton « Afficher plus »
for i in range(95):
    j = Job("https://x.test/h", "video")
    j.title = j.filename = f"f{i}.mp4"
    j.path, j.size, j.category = f"C:/x/{i}.mp4", 1e6, "video"
    hist.add(j)
hp = win.history_page
win.go(1)
app.processEvents()
rows = hp.holder.itemAt(0).widget().box.count()
assert hp.holder.count() == 2, "bouton « Afficher plus » attendu"
hp._more()
app.processEvents()
assert hp._shown == 80
print("historique par paquets : OK")
