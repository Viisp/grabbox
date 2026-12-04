"""Génère logo.png et grabbox.ico à partir de logo-source.jpg (logo Higgsfield : cadre de capture + flèche)."""
from pathlib import Path

from PIL import Image

OUT = Path(__file__).parent
src = Image.open(OUT / "logo-source.jpg").convert("RGBA")
w, h = src.size
crop = int(w * 0.78)  # resserre les marges pour que le symbole reste lisible en 16 px
left, top = (w - crop) // 2, (h - crop) // 2
im = src.crop((left, top, left + crop, top + crop)).resize((512, 512), Image.LANCZOS)
im.resize((256, 256), Image.LANCZOS).save(OUT / "logo.png")
im.save(OUT / "grabbox.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
