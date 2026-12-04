"""Génère logo.png et app.ico à partir de logo-source.jpg (tuile vermillon + cadre de capture + flèche).
Le fond clair de l'image est retiré : la tuile est recadrée et ses coins redessinés sur fond transparent.
Le vermillon de l'image est remappé sur celui de l'app (#f2542d) pour que l'icône ait exactement la même couleur."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path(__file__).parent
ACCENT = np.array([242, 84, 45], dtype=np.float32)

src = Image.open(OUT / "logo-source.jpg").convert("RGB")
a = np.asarray(src).astype(np.int16)
solid = (a[..., 0] > 200) & (a[..., 1] < 130) & (a[..., 2] < 100)         # vermillon franc
cols = np.nonzero(solid.sum(axis=0) > 0.5 * solid.sum(axis=0).max())[0]
rows = np.nonzero(solid.sum(axis=1) > 0.5 * solid.sum(axis=1).max())[0]
inset = 6                                                                   # écarte les bords flous
left, right = cols.min() + inset, cols.max() - inset
top, bottom = rows.min() + inset, rows.max() - inset
side = min(right - left, bottom - top)

N = 1024
tile = src.crop((left, top, left + side, top + side)).resize((N, N), Image.LANCZOS)

# remappage : t = part de blanc du pixel (0 = vermillon pur, 1 = blanc), lue sur le canal bleu
px = np.asarray(tile).astype(np.float32)
base_blue = float(np.median(px[N // 16: N // 8, N // 16: N // 8, 2]))     # bleu du vermillon d'origine
t = np.clip((px[..., 2] - base_blue) / (255.0 - base_blue), 0, 1)[..., None]
tile = Image.fromarray((ACCENT + (255.0 - ACCENT) * t).astype(np.uint8), "RGB").convert("RGBA")

ss = 4                                                                      # masque arrondi lissé
mask = Image.new("L", (N * ss, N * ss), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, N * ss - 1, N * ss - 1], radius=int(0.2 * N * ss), fill=255)
tile.putalpha(mask.resize((N, N), Image.LANCZOS))

tile.resize((256, 256), Image.LANCZOS).save(OUT / "logo.png")
tile.save(OUT / "app.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("tuile", (left, top, side), "bleu d'origine", base_blue)
