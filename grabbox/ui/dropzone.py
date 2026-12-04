"""Glisser-déposer : extrait des liens de n'importe quoi (lien, texte, page web, raccourci .url) et trou noir flottant."""
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from ..config import ASSETS
from .theme import C

URL_RE = re.compile(r"https?://[^\s<>\"'\]\)]+", re.I)


def _clean(urls):
    return [u.rstrip(".,;:!?") for u in urls]


# paramètres qui contiennent l'adresse réelle quand le navigateur dépose un lien de redirection
TARGET_PARAMS = ("imgurl", "mediaurl", "uddg", "url", "q", "u", "r")


def unwrap(url):
    """Lien de redirection (Google Images, Bing, DuckDuckGo, google.com/url...) -> adresse réelle, sinon None."""
    parts = urlsplit(url)
    host, path = parts.netloc.lower(), parts.path.lower()
    redirect = (("google." in host and path in ("/imgres", "/url")) or
                ("bing." in host and path.startswith("/images")) or
                ("duckduckgo." in host and path.startswith("/l")))
    if not redirect:
        return None
    query = parse_qs(parts.query)
    for key in TARGET_PARAMS:
        for value in query.get(key, []):
            if value.lower().startswith(("http://", "https://")):
                return value
    return None


def extract_urls(mime):
    """Tous les liens http(s) d'un QMimeData, sans doublon, dans l'ordre.
    Les liens de redirection sont remplacés par leur cible ; dans ce cas la vignette de la page est ignorée."""
    found = []
    if mime.hasUrls():
        for u in mime.urls():
            if u.isLocalFile():
                found += _urls_from_file(u.toLocalFile())
            elif u.scheme() in ("http", "https"):
                found.append(u.toString())
    if mime.hasText():
        found += _clean(URL_RE.findall(mime.text()))
    unwrapped = [unwrap(u) for u in found]
    if any(unwrapped):
        found = [t or u for t, u in zip(unwrapped, found)]
    elif mime.hasHtml():
        found += re.findall(r"""(?:src|href)=["'](https?://[^"']+)""", mime.html(), re.I)
    return list(dict.fromkeys(found))


def _urls_from_file(path):
    """Raccourci Internet (.url) ou fichier texte déposé : on lit les liens qu'il contient."""
    p = Path(path)
    if p.suffix.lower() not in (".url", ".txt", ".webloc", ".html", ".htm") or p.stat().st_size > 1_000_000:
        return []
    try:
        return _clean(URL_RE.findall(p.read_text(encoding="utf-8", errors="ignore")))
    except OSError:
        return []


class BlackHole(QWidget):
    """Petit trou noir flottant, toujours au premier plan : on y lâche un lien, il l'avale.
    Immobile au repos ; il tourne seulement pendant qu'un objet le survole."""

    dropped = Signal(list)
    open_requested = Signal()
    hide_requested = Signal()

    SIZE = 96

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setToolTip("Glisse un lien ici. Double-clic pour ouvrir GrabBox.")
        self.setCursor(Qt.OpenHandCursor)
        self._pm = QPixmap(str(ASSETS / "trou-noir.png")).scaled(
            self.SIZE * 2, self.SIZE * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._pm.setDevicePixelRatio(2)
        self._over = False
        self._angle = 0.0
        self._drag = None
        self._spin = QTimer(self)
        self._spin.setInterval(16)
        self._spin.timeout.connect(self._step)

    def place_default(self):
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.SIZE - 24, geo.bottom() - self.SIZE - 24)

    def _step(self):
        self._angle = (self._angle - 4.0) % 360
        self.update()

    def _set_over(self, on):
        self._over = on
        if on:
            self._spin.start()
        else:
            self._spin.stop()
            self._angle = 0.0
        self.update()

    # -- dépôt --
    def dragEnterEvent(self, e):
        if extract_urls(e.mimeData()):
            e.acceptProposedAction()
            self._set_over(True)

    def dragLeaveEvent(self, e):
        self._set_over(False)

    def dropEvent(self, e):
        self._set_over(False)
        urls = extract_urls(e.mimeData())
        if urls:
            e.acceptProposedAction()
            self.dropped.emit(urls)

    # -- déplacement à la souris --
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.setCursor(Qt.OpenHandCursor)

    def contextMenuEvent(self, e):
        menu = QMenu(self)
        menu.addAction("Ouvrir GrabBox", self.open_requested.emit)
        menu.addAction("Masquer le trou noir", self.hide_requested.emit)
        menu.exec(e.globalPos())

    def mouseDoubleClickEvent(self, e):
        self.open_requested.emit()

    # -- dessin --
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        c = QPointF(self.width() / 2, self.height() / 2)
        p.translate(c)
        p.rotate(self._angle)
        p.translate(-c)
        p.drawPixmap(0, 0, self._pm)
        p.resetTransform()
        if self._over:  # flèche blanche au centre : « lâche ici »
            p.setPen(QPen(QColor(C.t1), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(c.x(), c.y() - 11), QPointF(c.x(), c.y() + 10))
            p.drawLine(QPointF(c.x() - 8, c.y() + 2), QPointF(c.x(), c.y() + 10))
            p.drawLine(QPointF(c.x() + 8, c.y() + 2), QPointF(c.x(), c.y() + 10))
