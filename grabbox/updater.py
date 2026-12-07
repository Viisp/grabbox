"""Mise à jour automatique de yt-dlp (et de yt-dlp-ejs, sa version jumelle) sans réinstaller GrabBox.

YouTube change régulièrement : un yt-dlp figé dans l'installeur finit par ne plus marcher.
Une fois par jour, en arrière-plan, GrabBox regarde sur PyPI si une version plus récente existe ;
si oui il la télécharge (vérifiée par son empreinte SHA-256) dans %APPDATA%\\GrabBox\\yt-dlp.
Elle sert au lancement suivant : les deux paquets sont de simples archives que Python sait lire directement.
Si la version téléchargée refuse de se charger, elle est écartée et la version livrée reprend la main."""
import hashlib
import importlib
import json
import os
import re
import sys
import threading
import time
import urllib.request
from importlib import metadata

from .config import DATA

DIR = DATA / "yt-dlp"
STATE = DIR / "state.json"
CHECK_EVERY = 24 * 3600
PYPI = "https://pypi.org/pypi/{name}/{version}json"
UA = "GrabBox (mise a jour de yt-dlp)"
_active = {"version": None, "paths": []}


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])


def bundled_version(name="yt-dlp"):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return ""


def _state():
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(data):
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, STATE)


def activate():
    """À appeler au démarrage, AVANT tout import de yt_dlp : place la version téléchargée devant la version livrée
    si elle est plus récente. Renvoie la version utilisée (téléchargée), ou None (version livrée)."""
    st = _state()
    version, files = st.get("version"), [DIR / f for f in st.get("files", [])]
    if not version or version in st.get("bad", []) or not files or not all(f.is_file() for f in files):
        return None
    if vtuple(version) <= vtuple(bundled_version()):
        return None                     # l'installeur livre déjà aussi récent
    paths = [str(f) for f in files]
    sys.path[:0] = paths
    _active.update(version=version, paths=paths)
    return version


def verify():
    """Charge yt-dlp ; si la version téléchargée échoue, elle est écartée (notée « mauvaise ») et la version
    livrée est rechargée. Appelé dans le thread de préchargement."""
    try:
        from yt_dlp.extractor import gen_extractor_classes
        from yt_dlp.version import __version__ as loaded

        gen_extractor_classes()
        if not _active["version"] or vtuple(loaded) == vtuple(_active["version"]):
            return True
        # archive illisible : Python a pris la version livrée à la place, on la note comme écartée
    except Exception:
        if not _active["version"]:
            return False
    st = _state()
    st["bad"] = sorted(set(st.get("bad", [])) | {_active["version"]})
    _save_state(st)
    for p in _active["paths"]:
        if p in sys.path:
            sys.path.remove(p)
    for mod in [m for m in sys.modules if m == "yt_dlp" or m.startswith(("yt_dlp.", "yt_dlp_ejs"))]:
        del sys.modules[mod]
    importlib.invalidate_caches()
    _active.update(version=None, paths=[])
    try:
        import yt_dlp  # noqa: F401,F811
        return True
    except Exception:
        return False


def _get_json(name, version=""):
    req = urllib.request.Request(PYPI.format(name=name, version=f"{version}/" if version else ""),
                                 headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def _wheel(info):
    """Archive « py3-none-any » (pur Python) d'une réponse PyPI, avec son empreinte."""
    for u in info["urls"]:
        if u["packagetype"] == "bdist_wheel" and u["filename"].endswith("-py3-none-any.whl"):
            return u["filename"], u["url"], u["digests"]["sha256"]
    raise ValueError("aucune archive pur Python")


def _download(url, sha256, dest):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError("empreinte différente : fichier refusé")
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)


def check(force=False):
    """Télécharge la dernière version de yt-dlp et la version de yt-dlp-ejs qu'elle demande, si besoin.
    Renvoie la version téléchargée, ou None s'il n'y avait rien à faire."""
    st = _state()
    if not force and time.time() - st.get("checked", 0) < CHECK_EVERY:
        return None
    st["checked"] = time.time()
    _save_state(st)
    info = _get_json("yt-dlp")
    latest = info["info"]["version"]
    current = max([bundled_version(), st.get("version") or ""], key=vtuple)
    if vtuple(latest) <= vtuple(current) or latest in st.get("bad", []):
        return None
    ejs_pin = next((m.group(1) for r in info["info"].get("requires_dist") or []
                    if (m := re.match(r"yt-dlp-ejs\s*==\s*([\w.]+)", r))), None)
    wanted = [_wheel(info)]
    if ejs_pin:
        wanted.append(_wheel(_get_json("yt-dlp-ejs", ejs_pin)))
    DIR.mkdir(parents=True, exist_ok=True)
    for name, url, sha in wanted:
        if not (DIR / name).is_file():
            _download(url, sha, DIR / name)
    keep = {name for name, _, _ in wanted}
    st.update(version=latest, files=sorted(keep))
    _save_state(st)
    for f in DIR.glob("*.whl"):          # anciennes versions : plus utilisées au prochain lancement
        if f.name not in keep and str(f) not in _active["paths"]:
            try:
                f.unlink()
            except OSError:
                pass
    return latest


def check_later(delay=20):
    """Vérifie en arrière-plan, sans gêner le démarrage ni le premier téléchargement."""
    def run():
        time.sleep(delay)
        try:
            check()
        except Exception:
            pass             # hors ligne, PyPI indisponible : on réessaiera au prochain lancement

    threading.Thread(target=run, daemon=True).start()


def active_version():
    """Version de yt-dlp réellement utilisée."""
    return _active["version"] or bundled_version()
