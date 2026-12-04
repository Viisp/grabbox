"""Glisser-déposer : extrait des liens de n'importe quoi (lien, texte, page web, raccourci .url)."""
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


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
