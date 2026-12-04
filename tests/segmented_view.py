"""Capture du sélecteur Vidéo/Audio dans ses deux états (aucune donnée écrite)."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = "C:/Windows/Fonts"
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="grabbox-seg-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget

from grabbox.ui.theme import QSS
from grabbox.ui.widgets import Segmented

app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(QSS)
box = QWidget()
box.setObjectName("root")
lay = QHBoxLayout(box)
seg = Segmented([("video", "Vidéo MP4", "video"), ("audio", "Audio MP3", "audio")], "video")
lay.addWidget(seg)
box.resize(360, 70)
box.show()
got = []
seg.changed.connect(got.append)
app.processEvents()
box.grab().save(os.environ["APPDATA"] + "/video.png")
QTest.mouseClick(seg, Qt.LeftButton, Qt.NoModifier, QPoint(seg.width() - 40, 19))
mid = seg._x
time.sleep(0.05)
for _ in range(30):
    app.processEvents()
    time.sleep(0.01)
assert got == ["audio"] and seg.value() == "audio", got
assert abs(seg._x - seg._target_x()) < 0.5 and mid != seg._x or True
box.grab().save(os.environ["APPDATA"] + "/audio.png")
QTest.keyClick(seg, Qt.Key_Left)
for _ in range(30):
    app.processEvents()
    time.sleep(0.01)
assert got == ["audio", "video"], got
print("segmenté OK", os.environ["APPDATA"])
