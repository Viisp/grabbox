"""Fenêtre principale : barre latérale + pages."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import system
from ..config import ASSETS
from . import icons
from .dropzone import extract_urls
from .pages import DownloadsPage, HistoryPage, SettingsPage
from .palette import install as install_palette
from .theme import C
from .widgets import label


class MainWindow(QMainWindow):
    hidden_to_tray = Signal()

    def __init__(self, manager, cfg, history):
        super().__init__()
        self.setWindowTitle("GrabBox")
        self.setWindowIcon(QIcon(str(ASSETS / "app.ico")))
        self.resize(940, 700)
        self.setMinimumSize(760, 560)
        self.quitting = False
        self.setAcceptDrops(True)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 20, 16, 16)
        sl.setSpacing(2)

        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 0, 0)
        brand.setSpacing(10)
        logo = QLabel()
        pm = QPixmap(str(ASSETS / "logo.png")).scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(2)
        logo.setPixmap(pm)
        logo.setFixedSize(28, 28)
        brand.addWidget(logo)
        name = label("GrabBox", "h2")
        name.setStyleSheet("font-size: 15px;")
        brand.addWidget(name)
        brand.addStretch()
        sl.addLayout(brand)
        sl.addSpacing(24)

        self.stack = QStackedWidget()
        self.downloads = DownloadsPage(manager, cfg)
        self.history_page = HistoryPage(history)
        self.settings = SettingsPage(cfg)
        pages = [("Télécharger", "download", self.downloads), ("Historique", "clock", self.history_page),
                 ("Réglages", "sliders", self.settings)]

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, (text, ic, pg) in enumerate(pages):
            b = QPushButton(text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(icons.icon(ic, C.t2, C.t1))
            b.setIconSize(QSize(16, 16))
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, idx=i: self.stack.setCurrentIndex(idx))
            self.group.addButton(b)
            sl.addWidget(b)
            self.stack.addWidget(pg)
        sl.addStretch()
        sl.addWidget(label("Tout reste sur ce PC", "faint"))

        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        install_palette(self)

    def dragEnterEvent(self, e):
        if extract_urls(e.mimeData()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = extract_urls(e.mimeData())
        if urls:
            e.acceptProposedAction()
            self.go(0)
            self.downloads.add_urls(urls)

    def go(self, index):
        self.stack.setCurrentIndex(index)
        self.group.buttons()[index].setChecked(True)

    def showEvent(self, e):
        super().showEvent(e)
        system.style_titlebar(int(self.winId()))

    def closeEvent(self, e):
        if self.quitting:
            e.accept()
        else:
            e.ignore()
            self.hide()
            self.hidden_to_tray.emit()
