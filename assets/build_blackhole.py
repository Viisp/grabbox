"""Transforme trou-noir-source.jpg (damier de transparence incrusté dans l'image) en PNG à vrai fond transparent.
Les spirales vermillon sont isolées par leur saturation ; le disque noir est redessiné en cercle lissé."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path(__file__).parent
rgb = np.asarray(Image.open(OUT / "trou-noir-source.jpg").convert("RGB")).astype(np.float32)
h, w = rgb.shape[:2]
mx, mn = rgb.max(axis=2), rgb.min(axis=2)
sat = (mx - mn) / np.maximum(mx, 1)

# disque noir : plus grande zone sombre (le fond est clair)
dark = (mx < 70) & (sat < 0.5)
ys, xs = np.nonzero(dark)
cx, cy, r = xs.mean(), ys.mean(), (dark.sum() / np.pi) ** 0.5

orange = np.array([242, 84, 45], dtype=np.float32)
alpha = np.clip((sat - 0.15) / 0.55, 0, 1) * (~dark)
layer = np.zeros((h, w, 4), dtype=np.float32)
layer[..., :3] = orange
layer[..., 3] = alpha * 255
im = Image.fromarray(layer.astype(np.uint8), "RGBA")

# disque lissé : dessiné à 2x puis réduit
ss = 2
mask = Image.new("L", (w * ss, h * ss), 0)
ImageDraw.Draw(mask).ellipse([(cx - r) * ss, (cy - r) * ss, (cx + r) * ss, (cy + r) * ss], fill=255)
mask = mask.resize((w, h), Image.LANCZOS)
disc = Image.new("RGBA", (w, h), (0, 0, 0, 255))
disc.putalpha(mask)
im.alpha_composite(disc)

im = im.crop(im.getbbox())
side = max(im.size)
canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
canvas.resize((256, 256), Image.LANCZOS).save(OUT / "trou-noir.png")
