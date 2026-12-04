"""Liens réels (réseau) : redirection Google Images, page web ordinaire, fichier direct. Dossier temporaire."""
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

os.environ["QT_QPA_PLATFORM"] = "offscreen"
tmp = Path(tempfile.mkdtemp(prefix="grabbox-real-"))
os.environ["APPDATA"] = str(tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtWidgets import QApplication

from grabbox.config import Config
from grabbox.engine import Manager
from grabbox.ui.dropzone import extract_urls

app = QApplication([])
cfg = Config()
cfg.set("download_dir", str(tmp / "dl"))
mgr = Manager(cfg)

IMG = "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png"
google = f"https://www.google.com/imgres?q=test&imgurl={quote(IMG, safe='')}&imgrefurl=https%3A%2F%2Fexample.com"
m = QMimeData()
m.setUrls([QUrl(google)])
urls = extract_urls(m)
assert urls == [IMG], urls

cases = {
    "google-image (lien déposé)": urls[0],
    "page web (wikipédia)": "https://fr.wikipedia.org/wiki/Trou_noir",
    "fichier direct (pdf)": "https://www.w3.org/WAI/WCAG21/Techniques/pdf/img/table-word.jpg",
}
jobs = {name: mgr.add(u) for name, u in cases.items()}


def settled():
    for j in mgr.jobs.values():
        if j.status in ("info", "ready", "queued", "downloading", "processing"):
            return False
    return True


end = time.time() + 150
while time.time() < end and not settled():
    app.processEvents()
    time.sleep(0.1)

for name, j in jobs.items():
    kids = [k for k in mgr.jobs.values() if k.referer == j.url]
    ok = sum(k.status == "done" for k in kids)
    print(f"{name}: kind={j.kind} status={j.status} {j.error[:70]}" + (f" | enfants {ok}/{len(kids)} ok" if kids else ""))
files = [p for p in (tmp / "dl").rglob("*") if p.is_file()]
print("fichiers téléchargés:", len(files), "| taille totale:", sum(p.stat().st_size for p in files) // 1024, "Ko")
for p in files[:8]:
    print("  ", p.relative_to(tmp / "dl"))

from collections import Counter
bad = [k for k in mgr.jobs.values() if k.status == "error"]
print("erreurs:", Counter(k.error[:60] for k in bad).most_common(5))
for k in bad[:4]:
    print("  ", k.url[:110])
