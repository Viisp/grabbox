"""Génère logo.png et app.ico à partir de logo-source.jpg (tuile vermillon + cadre de capture + flèche).
Le fond clair de l'image est retiré : la tuile est recadrée et ses coins redessinés sur fond transparent."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path(__file__).parent
src = Image.open(OUT / "logo-source.jpg").convert("RGB")
a = np.asarray(src).astype(np.int16)
solid = (a[..., 0] > 200) & (a[..., 1] < 130) & (a[..., 2] < 100)         # vermillon franc
cols = np.nonzero(solid.sum(axis=0) > 0.5 * solid.sum(axis=0).max())[0]
rows = np.nonzero(solid.sum(axis=1) > 0.5 * solid.sum(axis=1).max())[0]
inset = 6                                                                   # écarte les bords flous
left, right = cols.min() + inset, cols.max() - inset
top, bottom = rows.min() + inset, rows.max() - inset
side = min(right - left, bottom - top)
tile = src.crop((left, top, left + side, top + side)).convert("RGBA")

N = 1024
tile = tile.resize((N, N), Image.LANCZOS)
ss = 4                                                                      # masque arrondi lissé
mask = Image.new("L", (N * ss, N * ss), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, N * ss - 1, N * ss - 1], radius=int(0.2 * N * ss), fill=255)
tile.putalpha(mask.resize((N, N), Image.LANCZOS))

tile.resize((256, 256), Image.LANCZOS).save(OUT / "logo.png")
tile.save(OUT / "app.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("tuile", (left, top, side))
