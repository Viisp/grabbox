"""Comportements : dépôt sur le trou noir, lien invalide, annulation d'un gros téléchargement."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
tmp = Path(tempfile.mkdtemp(prefix="grabbox-test-"))
os.environ["APPDATA"] = str(tmp)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication

from grabbox.config import Config
from grabbox.engine import Manager
from grabbox.ui.dropzone import BlackHole

app = QApplication([])
cfg = Config()
cfg.set("download_dir", str(tmp / "dl"))
mgr = Manager(cfg)


def wait(cond, secs=60):
    end = time.time() + secs
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.05)
    return cond()


# 1) trou noir : un dépôt de texte contenant un lien émet bien le signal
got = []
hole = BlackHole()
hole.dropped.connect(got.extend)
m = QMimeData()
m.setText("salut https://example.com/a.zip.")
hole.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, m, Qt.LeftButton, Qt.NoModifier))
assert got == ["https://example.com/a.zip"], got
print("trou noir : OK", got)

# 2) lien invalide -> erreur claire
bad = mgr.add("pas-un-lien")
assert wait(lambda: bad.status == "error"), bad.status
print("lien invalide :", bad.status, "-", bad.error)

# 3) annulation d'un gros fichier
cfg.set("auto_start", True)
big = mgr.add("https://speed.cloudflare.com/__down?bytes=90000000")
assert wait(lambda: big.status == "downloading" and big.downloaded > 0), big.status
big.cancel = True
assert wait(lambda: big.status == "cancelled", 20), big.status
leftovers = [p.name for p in (tmp / "dl").rglob("*") if p.is_file()]
assert not leftovers, leftovers
print("annulation : OK, aucun fichier résiduel")

# 4) trou noir : l'image se charge, tourne pendant le survol et s'arrête ensuite
assert not hole._pm.isNull()
hole._set_over(True)
hole._step()
assert hole._angle != 0.0 and hole._spin.isActive()
hole._set_over(False)
assert hole._angle == 0.0 and not hole._spin.isActive()
hole.show()
app.processEvents()
hole.grab().save(str(tmp / "hole.png"))
print("trou noir image/rotation : OK", tmp / "hole.png")

# 5) liens de redirection : Google Images dépose /imgres?imgurl=..., on veut l'image réelle
from grabbox.ui.dropzone import extract_urls

g = QMimeData()
g.setUrls([QUrl("https://www.google.com/imgres?q=test&imgurl=https%3A%2F%2Fexample.com%2Fphotos%2Fchat.jpg&imgrefurl=https%3A%2F%2Fexample.com%2Fpage&tbnid=x")])
g.setHtml('<img src="https://encrypted-tbn0.gstatic.com/images?q=tbn:abc">')
assert extract_urls(g) == ["https://example.com/photos/chat.jpg"], extract_urls(g)
d = QMimeData()
d.setText("https://duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Ffile.zip&rut=abc")
assert extract_urls(d) == ["https://example.org/file.zip"], extract_urls(d)
plain = QMimeData()
plain.setUrls([QUrl("https://example.com/a.pdf")])
assert extract_urls(plain) == ["https://example.com/a.pdf"]
print("redirections : OK")

# 6) page web ordinaire : on trouve et on télécharge tout ce qu'elle contient, rangé par type
import functools
import http.server
import threading

site = tmp / "site"
site.mkdir()
(site / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 2000)
(site / "doc.pdf").write_bytes(b"%PDF-1.4\n" + b"0" * 2000)
(site / "pack.zip").write_bytes(b"PK\x03\x04" + b"0" * 2000)
(site / "clip.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 2000)
(site / "index.html").write_text(
    "<html><head><title>Ma page  test</title><meta property='og:image' content='photo.png'></head><body>"
    "<video src='clip.mp4'></video><a href='doc.pdf'>pdf</a><a href='/pack.zip'>zip</a>"
    "<img src='photo.png'><a href='autre.html'>page</a></body></html>", encoding="utf-8")
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
handler.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"

page = mgr.add(base + "/index.html")
assert wait(lambda: page.status == "done"), (page.status, page.error)
assert page.kind == "page" and len(page.children) == 4, page.children
assert page.title == "Ma page test", page.title
kids = [j for j in mgr.jobs.values() if j.referer == base + "/index.html"]
assert len(kids) == 4, len(kids)
assert wait(lambda: all(j.status == "done" for j in kids), 30), [(j.url, j.status, j.error) for j in kids]
got = sorted(str(p.relative_to(tmp / "dl")).replace(chr(92), "/") for p in (tmp / "dl").rglob("*") if p.is_file())
print("page :", got)
assert got == ["Archives/pack.zip", "Documents/doc.pdf", "Images/photo.png", "Vidéos/clip.mp4"], got

# page sans rien à télécharger -> erreur claire
(site / "vide.html").write_text("<html><body>rien</body></html>", encoding="utf-8")
vide = mgr.add(base + "/vide.html")
assert wait(lambda: vide.status == "error"), vide.status
print("page vide :", vide.error)
srv.shutdown()
print("pages web : OK")
