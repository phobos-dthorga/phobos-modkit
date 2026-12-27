import sys, unittest, json, io
from pathlib import Path
sys.path.insert(0, "tests")
import test_screen_preview as t
from PIL import Image, ImageChops
D = t.DrawingTests
D.setUpClass()
keep = Path("try-out"); keep.mkdir()
had = {k: (D.out / f"{k}.png").read_bytes() for k in ("boat", "muddle", "harbour")}
def tell(name, a, b):
    x, y = (Image.open(io.BytesIO(v)).convert("RGBA") for v in (a, b))
    d = ImageChops.difference(x, y); px = [p for p in d.get_flattened_data() if any(p)]
    print(name, "bytes same", a == b, "sizes", x.size, y.size, "pixels", len(px), "most", max((max(p) for p in px), default=0), "box", d.convert("RGB").getbbox(), flush=True)
for i in range(4):
    D.draw(*(["--scene", "boat"] if i < 2 else []))
    for k in had:
        now = (D.out / f"{k}.png").read_bytes(); tell(f"{i} {k}", had[k], now); (keep / f"{k}-{i}.png").write_bytes(now)
for k, v in had.items(): (keep / f"{k}-first.png").write_bytes(v)
D.doClassCleanups()
