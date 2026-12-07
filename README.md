# GrabBox

Téléchargeur pour Windows, 100 % local. Colle un lien ou glisse-le dans la fenêtre : GrabBox télécharge vidéos, musique, images, archives, documents, installateurs… et les range sur ton PC.

## Fonctions

- **Tout type de lien :** fichier direct (PDF, ZIP, image…), page vidéo (YouTube, TikTok, Instagram et 1000+ sites via [yt-dlp](https://github.com/yt-dlp/yt-dlp)), ou page web ordinaire dont GrabBox lit le contenu et télécharge les images, vidéos, audio et fichiers liés.
- **Glisser-déposer :** lien, texte, image de page web ou raccourci `.url`, n'importe où dans la fenêtre. Les liens de redirection (Google Images, Bing, DuckDuckGo) sont remplacés par l'adresse réelle.
- **Progression réelle** (pourcentage, vitesse, temps restant), annulation, file d'attente de 4 téléchargements simultanés.
- **Un dossier global**, avec option de classement par type (Vidéos, Audio, Images, Archives, Documents, Autres).
- Qualité vidéo maximale réglable, MP4 ou MP3, historique local, icône dans la zone de notification, lancement avec Windows.

## Installation

Python 3.11 ou plus récent, Windows 10/11, [ffmpeg](https://ffmpeg.org/) dans le `PATH` (fusion vidéo + audio, conversion MP3), [Deno](https://deno.com/) dans le `PATH` (`winget install DenoLand.Deno`) : yt-dlp s'en sert pour résoudre le défi JavaScript de YouTube, sans quoi YouTube bride le débit.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\pythonw main.py
```

`lancer.vbs` démarre l'app sans fenêtre de console, pratique pour un raccourci sur le bureau.

## Données

Réglages et historique : `%APPDATA%\GrabBox` (`config.json`, `history.json`), hors du dépôt.

## Structure

```
main.py                  point d'entrée
grabbox/engine.py        analyse des liens, lecture de page, téléchargements, file d'attente
grabbox/config.py        réglages, historique, catégories de fichiers
grabbox/system.py        démarrage Windows, barre de titre, explorateur
grabbox/ui/              fenêtre, pages, composants, thème, glisser-déposer
assets/                  logo et icône (build_icon.py les génère)
tests/                   tests de bout en bout hors écran (smoke.py, behaviour.py)
```

## Tests

```powershell
.\.venv\Scripts\python tests\smoke.py
.\.venv\Scripts\python tests\behaviour.py
```

Les tests utilisent un dossier temporaire : ils n'écrivent rien dans tes vrais réglages ni ton historique.

## Avertissement

Pour un usage personnel. Respecte le droit d'auteur et les conditions d'utilisation des sites.
