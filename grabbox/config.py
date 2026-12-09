"""Réglages et historique, stockés dans %APPDATA%\\GrabBox (hors du dépôt)."""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))  # _MEIPASS : version installée
ASSETS = ROOT / "assets"
DATA = Path(os.environ.get("APPDATA", Path.home())) / "GrabBox"
BASE = Path.home() / "Downloads" / "GrabBox"

# (clé, libellé, extensions)
CATEGORIES = [
    ("video", "Vidéos", {"mp4", "mkv", "webm", "mov", "avi", "wmv", "flv", "m4v", "mpg", "mpeg", "ts", "3gp"}),
    ("audio", "Audio", {"mp3", "m4a", "wav", "flac", "ogg", "opus", "aac", "wma", "aiff"}),
    ("image", "Images", {"jpg", "jpeg", "png", "gif", "webp", "bmp", "svg", "tif", "tiff", "heic", "avif", "ico", "raw"}),
    ("archive", "Archives", {"zip", "rar", "7z", "tar", "gz", "bz2", "xz", "tgz", "iso", "cab"}),
    ("document", "Documents", {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "epub", "odt", "ods", "rtf", "md", "json", "xml"}),
    ("other", "Autres", set()),
]
LABELS = {k: label for k, label, _ in CATEGORIES}

DEFAULTS = {
    "folds": {},
    "tabs": {},                 # onglet ouvert de chaque page de réglages                # sections des réglages ouvertes / fermées
    "download_dir": str(BASE),
    "sort_by_type": True,   # sous-dossiers Vidéos, Images, Archives…
    "mode": "video",        # video | audio (pour les pages média)
    "max_height": 0,        # 0 = meilleure qualité
    "auto_start": True,
    "notify": True,
    "tray_hint_shown": False,
    "auto_update": False,   # mise à jour de GrabBox : False = demander « Mettre à jour ? », True = toute seule
}


def category_of(filename, content_type=""):
    ext = os.path.splitext(filename)[1].lstrip(".").lower()
    for key, _, exts in CATEGORIES:
        if ext in exts:
            return key
    prefix = content_type.split("/")[0]
    return prefix if prefix in ("video", "audio", "image") else "other"


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(path, data):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


class Config:
    def __init__(self):
        self.path = DATA / "config.json"
        saved = _load(self.path, {})
        self.data = {**DEFAULTS, **saved}
        self.data.pop("folders", None)  # ancien réglage : un dossier par type

    def __getitem__(self, key):
        return self.data[key]

    def set(self, key, value):
        self.data[key] = value
        _save(self.path, self.data)

    def folder(self, category):
        """Dossier de destination : le dossier global, avec un sous-dossier par type si l'option est active."""
        base = Path(self.data["download_dir"])
        return str(base / LABELS[category]) if self.data["sort_by_type"] else str(base)


class History:
    def __init__(self):
        self.path = DATA / "history.json"
        self.items = _load(self.path, [])

    def add(self, job):
        self.items.insert(0, {
            "title": job.title, "filename": job.filename, "path": job.path, "url": job.url,
            "size": job.size, "category": job.category, "date": time.strftime("%d/%m/%Y %H:%M"),
        })
        del self.items[500:]
        _save(self.path, self.items)

    def remove(self, index):
        if 0 <= index < len(self.items):
            del self.items[index]
            _save(self.path, self.items)

    def clear(self):
        self.items = []
        _save(self.path, self.items)
