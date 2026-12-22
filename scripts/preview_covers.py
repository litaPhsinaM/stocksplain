"""Render today's cover in every layout side by side: .venv/bin/python scripts/preview_covers.py [out.jpg]"""
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from digest import carousel, themes  # noqa: E402

moves = json.loads(Path("site/social/moves.json").read_text())
m = moves[int(sys.argv[2]) if len(sys.argv) > 2 else 0]
tmp = Path("/tmp") if not Path(sys.argv[1] if len(sys.argv) > 1 else "x").parent.exists() else Path(sys.argv[1]).parent
ims = []
for lay in themes.LAYOUTS:
    p = tmp / f"cover-{lay}.jpg"
    carousel.slide_move(m, "Tue, Dec 22", 5, p, layout=lay)
    ims.append(Image.open(p).resize((540, 675)))
sheet = Image.new("RGB", (540 * len(ims) + 20 * (len(ims) - 1), 675), (70, 70, 70))
for i, im in enumerate(ims):
    sheet.paste(im, (i * 560, 0))
out = sys.argv[1] if len(sys.argv) > 1 else "covers.jpg"
sheet.save(out, quality=85)
print(themes.theme_for(m)["name"], out)
