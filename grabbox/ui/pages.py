"""Pages : Télécharger, Historique, Réglages."""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from .. import system
from ..config import LABELS
from . import icons
from .theme import C
from .widgets import Card, Elided, Progress, Row, Segmented, Select, Toggle, button, label, make_folds, make_tabs
from ..version import VERSION


def fmt_size(n):
    if not n:
        return ""
    for unit, div in (("Go", 1e9), ("Mo", 1e6), ("Ko", 1e3)):
        if n >= div:
            v = n / div
            return (f"{v:.2f}" if unit == "Go" else f"{v:.1f}" if v < 100 else f"{v:.0f}").replace(".", ",") + " " + unit
    return f"{int(n)} o"


def fmt_duration(s):
    if not s:
        return ""
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def fmt_eta(s):
    if s is None:
        return ""
    s = int(s)
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def page(title, desc):
    """Squelette de page : titre, description, zone défilante. Renvoie (widget, layout du contenu)."""
    w = QWidget()
    outer = QVBoxLayout(w)
    outer.setContentsMargins(40, 36, 40, 0)
    outer.setSpacing(4)
    outer.addWidget(label(title, "h1"))
    outer.addWidget(label(desc, "muted", wrap=True))
    outer.addSpacing(20)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 10, 32)
    lay.setSpacing(12)
    scroll.setWidget(inner)
    outer.addWidget(scroll, 1)
    return w, lay


class Thumb(QLabel):
    """Miniature aux coins arrondis, ou icône de la catégorie."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(96, 60)
        self.pm = None
        self.cat = "other"

    def set_job(self, job):
        self.cat = job.category
        if job.thumb and self.pm is None:
            pm = QPixmap()
            if pm.loadFromData(job.thumb):
                self.pm = pm.scaled(96 * 2, 60 * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 4, 4)
        p.setClipPath(path)
        p.fillRect(self.rect(), Qt.GlobalColor.black if self.pm else self._color(C.raised))
        if self.pm:
            x = (self.pm.width() / 2 - self.width()) / 2
            y = (self.pm.height() / 2 - self.height()) / 2
            p.drawPixmap(-int(x), -int(y), self.pm.width() // 2, self.pm.height() // 2, self.pm)
        else:
            p.drawPixmap((self.width() - 22) // 2, (self.height() - 22) // 2, icons.pixmap(self.cat, C.t3, 22))

    @staticmethod
    def _color(c):
        from PySide6.QtGui import QColor
        return QColor(c)


class ItemCard(QFrame):
    """Une ligne de la liste : état, progression et actions d'un téléchargement."""

    def __init__(self, job, manager):
        super().__init__()
        self.job, self.manager = job, manager
        self.setObjectName("card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 12, 14, 12)
        lay.setSpacing(14)
        self.thumb = Thumb()
        lay.addWidget(self.thumb)

        col = QVBoxLayout()
        col.setSpacing(3)
        self.title = Elided("", "h2")
        self.meta = Elided("", "faint")
        self.bar = Progress()
        col.addStretch()
        col.addWidget(self.title)
        col.addWidget(self.meta)
        col.addSpacing(3)
        col.addWidget(self.bar)
        col.addStretch()
        lay.addLayout(col, 1)

        self.actions = QHBoxLayout()
        self.actions.setSpacing(6)
        lay.addLayout(self.actions)
        self.refresh()

    def _clear_actions(self):
        while self.actions.count():
            w = self.actions.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _act(self, text, kind, fn, icon=None, tip=None):
        b = button(text, kind, compact=True, icon=icon)
        if tip:
            b.setToolTip(tip)
        b.clicked.connect(fn)
        self.actions.addWidget(b)

    def refresh(self):
        j, m = self.job, self.manager
        self.thumb.set_job(j)
        self.title.setText(j.title)
        indeterminate = j.status in ("info", "processing") or (j.status == "downloading" and j.progress is None)
        self.bar.setVisible(j.status in ("info", "downloading", "processing"))
        self.bar.set_value(j.progress, indeterminate)

        sig = (j.status, j.error)
        if getattr(self, "_sig", None) != sig:
            self._sig = sig
            self._clear_actions()
            if j.status in ("info", "ready"):
                if j.status == "ready":
                    self._act("Télécharger", "primary", lambda: m.start(j))
                self._act("", "ghost", self._remove, "x", "Retirer")
            elif j.status in ("queued", "downloading", "processing"):
                self._act("Annuler", "ghost", self._cancel)
            elif j.status == "done":
                if j.path:
                    self._act("Afficher", "secondary", lambda: system.reveal(j.path), "folder")
                self._act("", "ghost", self._remove, "x", "Retirer de la liste")
            else:
                self._act("Réessayer", "secondary", lambda: m.retry(j), "retry")
                self._act("", "ghost", self._remove, "x", "Retirer")

        style = "err" if j.status == "error" else "faint"
        if self.meta.objectName() != style:          # repolir le style coûte cher : seulement quand il change
            self.meta.setObjectName(style)
            self.meta.style().unpolish(self.meta)
            self.meta.style().polish(self.meta)
        self.meta.setText(self._meta_text())

    def _meta_text(self):
        j = self.job
        cat = LABELS.get(j.category, "")
        if j.status == "info":
            return "Analyse du lien…"
        if j.status == "queued":
            return "En attente…"
        if j.status == "ready":
            bits = [cat, j.uploader, fmt_duration(j.duration), fmt_size(j.size)]
            return "  ·  ".join(b for b in bits if b)
        if j.status == "downloading":
            bits = []
            if j.progress is not None:
                bits.append(f"{j.progress:.0f} %")
            bits.append(fmt_size(j.downloaded) + (f" / {fmt_size(j.size)}" if j.size else ""))
            if j.speed:
                bits.append(fmt_size(j.speed) + "/s")
            if j.eta is not None:
                bits.append(fmt_eta(j.eta))
            return "  ·  ".join(b for b in bits if b)
        if j.status == "processing":
            return "Finalisation…"
        if j.status == "done" and j.kind == "page":
            return f"{len(j.children)} fichiers trouvés sur cette page, ajoutés à la liste"
        if j.status == "done":
            return "  ·  ".join(b for b in ("Terminé", cat, fmt_size(j.size)) if b)
        if j.status == "cancelled":
            return "Annulé"
        return j.error

    def _cancel(self):
        self.job.cancel = True

    def _remove(self):
        self.manager.remove(self.job)       # la page retire la carte et réaffiche l'état vide


class LinkInput(QPlainTextEdit):
    """Zone de saisie des liens : Entrée valide, Maj+Entrée passe à la ligne."""

    submitted = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() & Qt.ShiftModifier:
            self.submitted.emit()
        else:
            super().keyPressEvent(e)


class DownloadsPage(QWidget):
    def __init__(self, manager, cfg):
        super().__init__()
        self.manager, self.cfg = manager, cfg
        self.cards = {}
        w, self.lay = page("Télécharger", "Colle un lien : vidéo, musique, image, ZIP, PDF, installateur… tout est enregistré sur ce PC.")
        QVBoxLayout(self).addWidget(w)
        self.layout().setContentsMargins(0, 0, 0, 0)

        box = Card(padding=16)
        self.input = LinkInput()
        self.input.submitted.connect(self.add_links)
        self.input.setPlaceholderText("Colle un ou plusieurs liens puis Entrée, ou glisse-les n'importe où dans la fenêtre")
        self.input.setFixedHeight(84)
        self.input.setAcceptDrops(False)  # le dépôt est géré par la fenêtre, pas inséré comme texte
        box.box.addWidget(self.input)
        box.box.addSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.mode = Segmented([("video", "Vidéo MP4", "video"), ("audio", "Audio MP3", "audio")], cfg["mode"])
        self.mode.changed.connect(self._set_mode)
        row.addWidget(self.mode)
        hint = Elided("Pour les pages vidéo. Les fichiers directs gardent leur format.", "faint")
        row.addWidget(hint, 1)
        add = button("Ajouter", "primary", icon="download")
        add.clicked.connect(self.add_links)
        row.addWidget(add)
        box.box.addLayout(row)
        self.lay.addWidget(box)

        self.empty = label("Aucun téléchargement pour l'instant.", "faint")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setContentsMargins(0, 28, 0, 0)
        self.lay.addWidget(self.empty)
        self.lay.addStretch()
        manager.changed.connect(self.on_change)

    def _set_mode(self, key):
        self.cfg.set("mode", key)

    def add_links(self):
        text = self.input.toPlainText()
        self.input.clear()
        self.add_urls(text.split())

    def add_urls(self, urls):
        """Ajoute des liens (saisis, collés ou déposés) sans doublon avec les téléchargements en cours."""
        busy = ("info", "ready", "queued", "downloading", "processing")
        active = {c.job.url for c in self.cards.values() if c.job.status in busy}     # un lien terminé peut être re-téléchargé
        for url in dict.fromkeys(urls):
            if url not in active:
                self.manager.add(url)

    def on_change(self, job):
        card = self.cards.get(job.id)
        alive = job.id in self.manager.jobs
        if card is None:
            if not alive:
                return
            card = ItemCard(job, self.manager)
            self.cards[job.id] = card
            self.lay.insertWidget(1, card)
        elif not alive:
            del self.cards[job.id]
            card.setParent(None)
            card.deleteLater()
        else:
            card.refresh()
        self.empty.setVisible(not self.cards)


class HistoryPage(QWidget):
    def __init__(self, history):
        super().__init__()
        self.history = history
        w, self.lay = page("Historique", "Les fichiers téléchargés, du plus récent au plus ancien.")
        QVBoxLayout(self).addWidget(w)
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.holder = QVBoxLayout()
        self.lay.addLayout(self.holder)
        self.clear_btn = button("Vider l'historique", "danger", compact=True)
        self.clear_btn.clicked.connect(self._clear)
        self._shown = self.PAGE
        self.lay.addWidget(self.clear_btn, 0, Qt.AlignLeft)
        self.lay.addStretch()

    PAGE = 40   # lignes construites par paquet : ouvrir l'historique reste instantané même avec des centaines d'entrées

    def showEvent(self, e):
        super().showEvent(e)
        self._shown = self.PAGE
        self.refresh()

    def _more(self):
        self._shown += self.PAGE
        self.refresh()

    def _clear(self):
        self.history.clear()
        self.refresh()

    def refresh(self):
        self.setUpdatesEnabled(False)
        while self.holder.count():
            w = self.holder.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        items = self.history.items
        self.clear_btn.setVisible(bool(items))
        if not items:
            self.holder.addWidget(label("Rien pour l'instant.", "faint"))
            self.setUpdatesEnabled(True)
            return
        card = Card()
        for i, it in enumerate(items[:self._shown]):
            bits = [LABELS.get(it.get("category"), ""), fmt_size(it.get("size")), it.get("date", "")]
            row = Row(it.get("filename") or it["title"], "  ·  ".join(b for b in bits if b), icon=it.get("category", "other"))
            box = QHBoxLayout()
            box.setSpacing(6)
            exists = bool(it.get("path")) and os.path.exists(it["path"])
            show = button("Afficher", "secondary", compact=True, icon="folder")
            show.setEnabled(exists)
            show.clicked.connect(lambda _=False, p=it.get("path"): system.reveal(p))
            rm = button("", "ghost", compact=True, icon="x")
            rm.setToolTip("Retirer de l'historique")
            rm.clicked.connect(lambda _=False, n=i: (self.history.remove(n), self.refresh()))
            box.addWidget(show)
            box.addWidget(rm)
            row.layout().addLayout(box)
            card.add_row(row)
        self.holder.addWidget(card)
        if len(items) > self._shown:
            more = button(f"Afficher plus ({len(items) - self._shown} restants)", "secondary", compact=True)
            more.clicked.connect(self._more)
            self.holder.addWidget(more, 0, Qt.AlignLeft)
        self.setUpdatesEnabled(True)


class SettingsPage(QWidget):
    autostart_changed = Signal(bool)

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        w, self.lay = page("Réglages", "Où enregistrer les fichiers, et comment télécharger.")
        QVBoxLayout(self).addWidget(w)
        self.layout().setContentsMargins(0, 0, 0, 0)

        self.lay.addWidget(label("Destination", "h2"))
        folders = Card()
        btn = button("Changer…", "secondary", compact=True)
        btn.clicked.connect(self.pick)
        open_btn = button("", "ghost", compact=True, icon="folder")
        open_btn.setToolTip("Ouvrir ce dossier")
        open_btn.clicked.connect(self._open)
        holder = QWidget()
        h = QHBoxLayout(holder)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(open_btn)
        h.addWidget(btn)
        self.dir_row = Row("Dossier de téléchargement", cfg["download_dir"], holder, icon="folder")
        self.dir_row.desc.show()                         # le chemin reste visible
        folders.add_row(self.dir_row)
        sort = Toggle(cfg["sort_by_type"])
        sort.toggled.connect(lambda v: cfg.set("sort_by_type", v))
        folders.add_row(Row("Classer par type", "Sous-dossiers Vidéos, Audio, Images, Archives, Documents, Autres", sort))
        self.lay.addWidget(folders)
        self.lay.addSpacing(8)

        self.lay.addWidget(label("Téléchargement", "h2"))
        opts = Card()
        quality = Select([("Meilleure", 0), ("2160p (4K)", 2160), ("1440p", 1440), ("1080p", 1080),
                          ("720p", 720), ("480p", 480)], cfg["max_height"], 160)
        quality.currentIndexChanged.connect(lambda _: cfg.set("max_height", quality.currentData()))
        opts.add_row(Row("Qualité vidéo maximale", "Pour YouTube, TikTok, Instagram et les autres pages vidéo", quality))
        auto = Toggle(cfg["auto_start"])
        auto.toggled.connect(lambda v: cfg.set("auto_start", v))
        opts.add_row(Row("Démarrer dès l'ajout", "Sinon, un bouton Télécharger apparaît sur chaque lien", auto))
        notify = Toggle(cfg["notify"])
        notify.toggled.connect(lambda v: cfg.set("notify", v))
        opts.add_row(Row("Notification en fin de téléchargement", "Quand la fenêtre est réduite dans la zone de notification", notify))
        self.lay.addWidget(opts)
        self.lay.addSpacing(8)

        self.lay.addWidget(label("Windows", "h2"))
        sys_card = Card()
        self.boot = Toggle(system.autostart_enabled())
        self.boot.toggled.connect(self.autostart_changed.emit)
        sys_card.add_row(Row("Lancer avec Windows", "GrabBox démarre réduit près de l'horloge", self.boot))
        upd = Toggle(cfg["auto_update"])
        upd.toggled.connect(lambda v: cfg.set("auto_update", v))
        sys_card.add_row(Row("Mettre à jour automatiquement",
                             f"Activé : s'installe tout seul. Désactivé : GrabBox demande d'abord. Version {VERSION}", upd))
        self.lay.addWidget(sys_card)
        self.lay.addStretch()
        make_tabs(self.lay, cfg, "settings", side=True)

    def pick(self):
        start = self.cfg["download_dir"]
        path = QFileDialog.getExistingDirectory(self, "Dossier de téléchargement", start if os.path.isdir(start) else "")
        if path:
            path = os.path.normpath(path)
            self.cfg.set("download_dir", path)
            self.dir_row.desc.setText(path)

    def _open(self):
        folder = self.cfg["download_dir"]
        os.makedirs(folder, exist_ok=True)
        system.open_path(folder)
