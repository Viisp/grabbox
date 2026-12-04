"""Composants maison : carte, ligne de réglage, interrupteur, contrôle segmenté, sélecteur, progression."""
from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from . import icons
from .theme import C


def label(text, name="", wrap=False):
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def button(text, kind="secondary", compact=False, icon=None):
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if compact:
        b.setProperty("compact", True)
    if icon:
        b.setIcon(icons.icon(icon, C.t2 if kind in ("ghost", "secondary") else C.on_accent))
    return b


class Elided(QLabel):
    """Étiquette sur une seule ligne, tronquée avec … quand la place manque."""

    def __init__(self, text="", name=""):
        super().__init__(text)
        if name:
            self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._full = text

    def setText(self, text):
        self._full = text
        super().setText(text)
        self.setToolTip(text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        p.setFont(self.font())
        fm = QFontMetrics(self.font())
        p.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(self._full, Qt.ElideRight, self.width()))

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())


class Card(QFrame):
    """Carte : lignes séparées par des filets, ou contenu libre."""

    def __init__(self, padding=0):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(padding, padding, padding, padding)
        self.box.setSpacing(0)

    def add_row(self, row):
        if self.box.count():
            div = QFrame()
            div.setObjectName("divider")
            div.setFixedHeight(1)
            self.box.addWidget(div)
        self.box.addWidget(row)


class Row(QWidget):
    """Titre + description à gauche, contrôle à droite."""

    def __init__(self, title, desc="", control=None, icon=None):
        super().__init__()
        self.setMinimumHeight(64)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(12)
        if icon:
            ic = QLabel()
            ic.setPixmap(icons.pixmap(icon, C.t2, 18))
            ic.setFixedSize(18, 18)
            lay.addWidget(ic, 0, Qt.AlignVCenter)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "h2"))
        if desc:
            d = Elided(desc, "faint")
            texts.addWidget(d)
            self.desc = d
        lay.addLayout(texts, 1)
        if control is not None:
            lay.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)


class Toggle(QAbstractButton):
    def __init__(self, checked=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 24)
        self._x = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._slide)

    def _slide(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._x)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def _get(self):
        return self._x

    def _set(self, v):
        self._x = v
        self.update()

    knob = Property(float, _get, _set)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, off = QColor(C.t1), QColor(C.raised)
        mix = QColor(*(int(off.getRgb()[i] + (on.getRgb()[i] - off.getRgb()[i]) * self._x) for i in range(3)))
        p.setBrush(mix)
        p.setPen(QPen(QColor(C.t2) if self.hasFocus() else QColor(C.line2), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 12, 12)
        d = 16
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C.on_accent) if self._x > 0.5 else QColor(C.t2))
        p.drawEllipse(QRectF(4 + (self.width() - d - 8) * self._x, (self.height() - d) / 2, d, d))


class Segmented(QFrame):
    changed = Signal(str)

    def __init__(self, options, value):
        super().__init__()
        self.setObjectName("seg")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        for key, text in options:
            b = QPushButton(text)
            b.setObjectName("segbtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(key == value)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[key] = b


class Select(QComboBox):
    def __init__(self, items, value=None, width=200):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedWidth(width)
        for text, data in items:
            self.addItem(text, data)
        if value is not None:
            self.set_data(value)
        self._chev = icons.pixmap("chevron", C.t2, 16)

    def set_data(self, data):
        i = self.findData(data)
        self.setCurrentIndex(i if i >= 0 else 0)

    def paintEvent(self, e):
        super().paintEvent(e)
        QPainter(self).drawPixmap(self.width() - 28, (self.height() - 16) // 2, self._chev)

    def wheelEvent(self, e):
        e.ignore()


class Progress(QWidget):
    """Barre fine ; segment qui défile quand la valeur est inconnue."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(4)
        self.value = None   # None = indéterminé
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)

    def set_value(self, v, indeterminate=False):
        self.value = None if indeterminate or v is None else max(0.0, min(100.0, v))
        if self.value is None and not self._timer.isActive():
            self._timer.start()
        elif self.value is not None:
            self._timer.stop()
        self.update()

    def _tick(self):
        self._t = (self._t + 0.025) % 1.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w, h = self.width(), self.height()
        p.setBrush(QColor(C.line2))
        p.drawRoundedRect(QRectF(0, 0, w, h), 2, 2)
        p.setBrush(QColor(C.accent))
        if self.value is not None:
            p.drawRoundedRect(QRectF(0, 0, w * self.value / 100, h), 2, 2)
        else:
            seg = w * 0.3
            x = -seg + (w + seg) * self._t
            p.setClipRect(QRectF(0, 0, w, h))
            p.drawRoundedRect(QRectF(x, 0, seg, h), 2, 2)
