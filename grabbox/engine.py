"""Moteur de téléchargement : fichiers directs (urllib) et pages média (yt-dlp en bibliothèque)."""
import itertools
import os
import re
import threading
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlparse

from PySide6.QtCore import QObject, Signal

from .config import CATEGORIES, ROOT, category_of

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
_ids = itertools.count(1)
FFMPEG_DIR = ROOT / "bin"   # ffmpeg.exe et deno.exe livrés avec l'installeur ; sinon ceux du PATH
FRAGMENTS = 4           # fragments HLS/DASH téléchargés en parallèle par yt-dlp
MAX_PARALLEL = 4        # téléchargements simultanés ; les autres attendent
MAX_PAGE_FILES = 80     # ressources prises sur une même page
MAX_PROBES = 6          # analyses de liens simultanées
HOST_LIMIT = 2          # connexions simultanées vers un même site : au-delà, beaucoup de sites répondent 429
FILE_EXTS = set().union(*(exts for key, _, exts in CATEGORIES if key != "other"))


def safe_name(name, fallback="fichier"):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    return name[:150] or fallback


def unique_path(path):
    root, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(path):
        path = f"{root} ({n}){ext}"
        n += 1
    return path


def valid_url(url):
    p = urlparse(url)
    return p.scheme in ("http", "https") and bool(p.netloc)


def name_from_response(resp, url):
    cd = resp.headers.get("Content-Disposition", "")
    m = re.search(r"filename\*=(?:UTF-8'')?([^;]+)", cd, re.I) or re.search(r'filename="?([^";]+)"?', cd, re.I)
    if m:
        return safe_name(unquote(m.group(1).strip('"')))
    return safe_name(unquote(os.path.basename(urlparse(url).path)))


def known_site(url):
    """Vrai si yt-dlp a un extracteur dédié à ce site (hors extracteur générique)."""
    from yt_dlp.extractor import gen_extractor_classes

    return any(ie.ie_key() != "Generic" and ie.suitable(url) for ie in gen_extractor_classes())


def prewarm():
    """Charge yt-dlp et ses extracteurs en arrière-plan au démarrage : le premier lien ne paie plus ce délai."""
    def load():
        try:
            from yt_dlp.extractor import gen_extractor_classes

            gen_extractor_classes()
        except Exception:
            pass

    threading.Thread(target=load, daemon=True).start()


def clean_error(e):
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e))
    msg = re.sub(r"^ERROR:\s*", "", msg).strip()
    if isinstance(e, urllib.error.HTTPError):
        msg = f"HTTP {e.code} {e.reason}"
    return msg.splitlines()[0][:300] if msg else "Échec du téléchargement"


class _PageResources(HTMLParser):
    """Repère ce qu'une page web permet de télécharger : médias principaux, vidéos, audio, fichiers liés, images."""

    MAIN_META = {"og:video", "og:video:url", "og:video:secure_url", "og:audio", "og:image",
                 "og:image:secure_url", "twitter:image", "twitter:player:stream"}

    def __init__(self, base):
        super().__init__()
        self.base = base
        self.title = ""
        self._in_title = False
        self.main, self.media, self.files, self.images = [], [], [], []

    def _abs(self, url):
        url = urljoin(self.base, (url or "").strip())
        return url if url.lower().startswith(("http://", "https://")) else None

    @staticmethod
    def _largest(srcset):
        best, best_w = None, -1
        for part in srcset.split(","):
            bits = part.strip().split()
            if not bits:
                continue
            w = int(bits[1][:-1]) if len(bits) > 1 and bits[1][:-1].isdigit() else 0
            if w > best_w:
                best, best_w = bits[0], w
        return best

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and (a.get("property") or a.get("name") or "").lower() in self.MAIN_META:
            self.main.append(self._abs(a.get("content")))
        elif tag == "link" and (a.get("rel") or "").lower() == "image_src":
            self.main.append(self._abs(a.get("href")))
        elif tag in ("video", "audio", "source", "embed"):
            self.media.append(self._abs(a.get("src")))
        elif tag == "a":
            href = self._abs(a.get("href"))
            if href and os.path.splitext(urlparse(href).path)[1].lstrip(".").lower() in FILE_EXTS:
                self.files.append(href)
        elif tag == "img":
            src = self._largest(a.get("srcset") or a.get("data-srcset") or "") or a.get("data-src") or a.get("src")
            self.images.append(self._abs(src))

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data

    def result(self):
        ordered = self.main + self.media + self.files + self.images
        return list(dict.fromkeys(u for u in ordered if u))[:MAX_PAGE_FILES]


class _Silent:
    """Logger muet pour yt-dlp : l'app tourne sans console (pythonw)."""

    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def _js_runtimes():
    """Moteur JS pour le défi « n » de YouTube : sans lui, YouTube bride le débit à quelques dizaines de Ko/s.
    Deno livré dans bin/ en priorité ; sinon Deno ou Node trouvés dans le PATH."""
    deno = FFMPEG_DIR / "deno.exe"
    return {"deno": {"path": str(deno)} if deno.exists() else {}, "node": {}}


def _ytdlp_opts(**extra):
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 20,
            "logger": _Silent(), "js_runtimes": _js_runtimes()}
    opts.update(extra)
    return opts


class Job:
    def __init__(self, url, mode):
        self.id = next(_ids)
        self.url, self.mode = url, mode
        self.kind = None            # "file" | "media" | "page"
        self.category = "other"
        self.status = "info"        # info | ready | queued | downloading | processing | done | error | cancelled
        self.title = url
        self.uploader = ""
        self.content_type = ""
        self.duration = None
        self.thumb = None           # octets de la miniature
        self.progress = None        # 0..100 ou None si inconnu
        self.downloaded = 0
        self.size = None
        self.speed = None
        self.eta = None
        self.filename = None
        self.path = None
        self.error = ""
        self.cancel = False
        self.referer = None         # page d'origine : certains sites refusent les images sans elle
        self.children = []          # pour kind == "page" : adresses des fichiers trouvés
        self.is_html = False        # le lien répond par une page web, pas un fichier
        self.probe_error = ""


class Manager(QObject):
    changed = Signal(object)

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.jobs = {}
        self._slots = threading.Semaphore(MAX_PARALLEL)
        self._probes = threading.Semaphore(MAX_PROBES)
        self._hosts, self._hosts_lock = {}, threading.Lock()

    # -- API publique --
    def add(self, url, referer=None):
        job = Job(url, self.cfg["mode"])
        job.referer = referer
        self.jobs[job.id] = job
        self.changed.emit(job)
        threading.Thread(target=self._resolve, args=(job,), daemon=True).start()
        return job

    def start(self, job):
        job.cancel, job.error, job.progress, job.downloaded = False, "", None, 0
        job.status = "queued"
        self.changed.emit(job)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()

    def retry(self, job):
        if job.kind in ("file", "media"):
            self.start(job)
        else:
            job.kind, job.status, job.error, job.cancel = None, "info", "", False
            self.changed.emit(job)
            threading.Thread(target=self._resolve, args=(job,), daemon=True).start()

    def remove(self, job):
        job.cancel = True
        self.jobs.pop(job.id, None)
        self.changed.emit(job)

    def shutdown(self):
        """À la fermeture : demande l'arrêt de tous les téléchargements pour ne pas laisser de fichiers .part."""
        for job in list(self.jobs.values()):
            job.cancel = True
        time.sleep(0.5)

    def _discard(self, job):
        """Retire un lien sans intérêt (ex. sous-page trouvée sur une page) et prévient l'interface."""
        self.jobs.pop(job.id, None)
        self.changed.emit(job)

    # -- analyse --
    def _resolve(self, job):
        try:
            if not valid_url(job.url):
                raise ValueError("Lien invalide (http ou https attendu)")
            with self._probes:
                if not self._probe_file(job):
                    if job.referer:     # trouvé sur une page : on ne suit pas les sous-pages
                        if job.is_html:
                            return self._discard(job)
                        raise ValueError(job.probe_error or "Fichier inaccessible")
                    # site connu de yt-dlp -> yt-dlp ; sinon on lit la page, et yt-dlp reste le dernier recours
                    if known_site(job.url) or not self._probe_page(job):
                        self._probe_media(job)
            job.status = "done" if job.kind == "page" else "ready"
        except Exception as e:
            job.status, job.error = "error", clean_error(e)
        self.changed.emit(job)
        if job.kind == "page" and job.status == "done":
            for url in job.children:
                self.add(url, referer=job.url)
        elif job.status == "ready" and self.cfg["auto_start"] and not job.cancel:
            self.start(job)

    def _host_slot(self, url):
        host = urlparse(url).netloc.lower()
        with self._hosts_lock:
            return self._hosts.setdefault(host, threading.Semaphore(HOST_LIMIT))

    def _request(self, job, accept="*/*"):
        headers = {"User-Agent": UA, "Accept": accept}
        if job.referer:
            headers["Referer"] = job.referer
        return urllib.request.Request(job.url, headers=headers)

    def _open(self, job, timeout):
        """Ouvre l'adresse ; si le site limite le débit (429/503), attend et réessaie quelques fois."""
        for attempt in range(4):
            try:
                return urllib.request.urlopen(self._request(job), timeout=timeout)
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503) or attempt == 3 or job.cancel:
                    raise
                retry_after = e.headers.get("Retry-After", "")
                time.sleep(min(int(retry_after), 20) if retry_after.isdigit() else 3 * (attempt + 1))

    def _probe_page(self, job):
        """Page web ordinaire : on cherche ce qu'elle contient. Renvoie False si rien n'est téléchargeable."""
        try:
            with urllib.request.urlopen(self._request(job, "text/html,*/*"), timeout=20) as resp:
                raw = resp.read(4_000_000)
                charset = resp.headers.get_content_charset() or "utf-8"
                base = resp.geturl()
        except Exception:
            return False
        parser = _PageResources(base)
        parser.feed(raw.decode(charset, errors="replace"))
        found = [u for u in parser.result() if u != job.url]
        if not found:
            return False
        job.kind, job.category, job.children = "page", "other", found
        job.title = " ".join(parser.title.split()) or job.url
        return True

    def _probe_file(self, job):
        try:
            with self._host_slot(job.url), self._open(job, 15) as resp:
                ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if not ctype or ctype.startswith("text/html"):
                    job.is_html = True
                    return False
                size = resp.headers.get("Content-Length")
                job.kind, job.content_type = "file", ctype
                job.title = name_from_response(resp, resp.geturl())
                job.size = int(size) if size and size.isdigit() else None
                job.category = category_of(job.title, ctype)
                return True
        except Exception as e:
            job.probe_error = clean_error(e)
            return False

    def _probe_media(self, job):
        import yt_dlp

        with yt_dlp.YoutubeDL(_ytdlp_opts(skip_download=True)) as ydl:
            info = ydl.extract_info(job.url, download=False)
        job.kind = "media"
        job.category = "audio" if job.mode == "audio" else "video"
        job.title = info.get("title") or job.url
        job.uploader = info.get("uploader") or info.get("channel") or ""
        job.duration = info.get("duration")
        thumb = info.get("thumbnail")
        if thumb:
            try:
                req = urllib.request.Request(thumb, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=8) as r:
                    job.thumb = r.read(3_000_000)
            except Exception:
                pass

    # -- téléchargement --
    def _run(self, job):
        while not self._slots.acquire(timeout=0.3):     # file d'attente : MAX_PARALLEL à la fois
            if job.cancel:
                job.status = "cancelled"
                self.changed.emit(job)
                return
        try:
            if job.cancel:
                job.status = "cancelled"
            else:
                job.status = "downloading"
                self.changed.emit(job)
                os.makedirs(self.cfg.folder(job.category), exist_ok=True)
                (self._download_file if job.kind == "file" else self._download_media)(job)
                job.status = "cancelled" if job.cancel else "done"
                if job.status == "done":
                    job.progress, job.speed, job.eta = 100, None, None
        except Exception as e:
            job.status = "cancelled" if job.cancel else "error"
            job.error = clean_error(e)
        finally:
            self._slots.release()
        self.changed.emit(job)

    def _download_file(self, job):
        part = None
        try:
            with self._host_slot(job.url), self._open(job, 30) as resp:
                folder = self.cfg.folder(job.category)
                target = unique_path(os.path.join(folder, name_from_response(resp, resp.geturl())))
                part = target + ".part"
                total = resp.headers.get("Content-Length")
                job.size = int(total) if total and total.isdigit() else job.size
                done, t0, last = 0, time.time(), 0.0
                with open(part, "wb") as f:
                    while True:
                        if job.cancel:
                            return
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        now = time.time()
                        if now - last > 0.25:
                            last = now
                            speed = done / max(now - t0, 1e-6)
                            job.downloaded, job.speed = done, speed
                            job.progress = done / job.size * 100 if job.size else None
                            job.eta = (job.size - done) / speed if job.size and speed else None
                            self.changed.emit(job)
            os.replace(part, target)
            part = None
            job.path, job.filename, job.downloaded = target, os.path.basename(target), done
        finally:
            if part and os.path.exists(part):
                os.remove(part)

    def _download_media(self, job):
        import yt_dlp
        from yt_dlp.utils import DownloadCancelled

        last = [0.0]

        def hook(d):
            if job.cancel:
                raise DownloadCancelled()
            if d["status"] != "downloading":
                return
            now = time.time()
            if now - last[0] < 0.25:
                return
            last[0] = now
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            frac = (d.get("downloaded_bytes") or 0) / total if total else None
            parts = d.get("info_dict", {}).get("requested_formats") or [None]
            idx = next((i for i, f in enumerate(parts)
                        if f and f".f{f.get('format_id')}." in d.get("filename", "")), 0)
            job.progress = (idx + frac) / len(parts) * 100 if frac is not None else None
            job.downloaded, job.speed, job.eta = d.get("downloaded_bytes") or 0, d.get("speed"), d.get("eta")
            self.changed.emit(job)

        def post(d):
            if d["status"] == "started":
                job.status, job.progress, job.speed, job.eta = "processing", None, None, None
                self.changed.emit(job)

        opts = _ytdlp_opts(
            windows_filenames=True, noprogress=True, concurrent_fragment_downloads=FRAGMENTS,
            paths={"home": self.cfg.folder(job.category)}, outtmpl="%(title).100B.%(ext)s",
            progress_hooks=[hook], postprocessor_hooks=[post],
        )
        if (FFMPEG_DIR / "ffmpeg.exe").exists():
            opts["ffmpeg_location"] = str(FFMPEG_DIR)
        if job.mode == "audio":
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
        else:
            h = self.cfg["max_height"]
            cap = f"[height<={h}]" if h else ""
            opts["format"] = f"bestvideo*{cap}+bestaudio/best{cap}/best"
            opts["merge_output_format"] = "mp4"
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(job.url, download=True)
        done = info.get("requested_downloads") or []
        path = done[0]["filepath"] if done else ydl.prepare_filename(info)
        job.path, job.filename = path, os.path.basename(path)
        job.size = os.path.getsize(path)
        job.category = category_of(job.filename)
