"""Builds the app icons from the cleaned pixel-art master.

  python make_icons.py MASTER.png OUTDIR  tadpole   -> icon.ico, icon-256.png (original colours, transparent background)
  python make_icons.py MASTER.png OUTDIR  c1        -> icon.ico, icon-256.png (gold body, transparent background)
                                                       and tray-*.png (status colours)
The master has exactly three colours: black, cyan and white.
"""
import sys
from collections import deque
from pathlib import Path

from PIL import Image

CYAN = (61, 255, 255)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
SIZES = [16, 24, 32, 48, 64, 128, 256]


def clean(path):
    """Snap a JPEG-noisy image to its three real colours."""
    im = Image.open(path).convert("RGB")
    out = Image.new("RGB", im.size)
    px, po = im.load(), out.load()
    for y in range(im.height):
        for x in range(im.width):
            p = px[x, y]
            po[x, y] = min((BLACK, CYAN, WHITE), key=lambda c: sum((a - b) ** 2 for a, b in zip(p, c)))
    # JPEG leaves a few stray specks. Merge every tiny blob into its surroundings;
    # the real shapes are all far bigger, and their pixel edges stay untouched.
    import numpy as np
    from scipy import ndimage

    arr = np.array(out)
    ids = np.zeros(arr.shape[:2], int)
    for i, c in enumerate((BLACK, CYAN, WHITE)):
        ids[(arr == c).all(2)] = i
    for cls in range(3):
        labels, n = ndimage.label(ids == cls)
        for lab in range(1, n + 1):
            blob = labels == lab
            if blob.sum() < 120:
                ring = ndimage.binary_dilation(blob, iterations=2) & ~blob
                ids[blob] = np.bincount(ids[ring], minlength=3).argmax()
    # Thin one-or-two pixel threads left by JPEG: a square "opening" removes them
    # but keeps every square corner, then each removed pixel takes the nearest
    # surviving colour.
    keep = np.zeros(ids.shape, bool)
    for cls in range(3):
        keep |= ndimage.binary_opening(ids == cls, structure=np.ones((5, 5)))
    _, (iy, ix) = ndimage.distance_transform_edt(~keep, return_indices=True)
    ids = ids[iy, ix]
    # The eyes are plain rectangles: fill any speck left inside one.
    labels, n = ndimage.label(ids == 0)
    for lab in range(1, n + 1):
        ys, xs = np.where(labels == lab)
        if ys.min() > 0 and xs.min() > 0 and ys.max() < ids.shape[0] - 1 and xs.max() < ids.shape[1] - 1:
            ids[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = 0
    palette = np.array([BLACK, CYAN, WHITE], np.uint8)
    return Image.fromarray(palette[ids])


def recolour(master, body, transparent):
    w, h = master.size
    src = master.load()
    out = Image.new("RGBA", master.size)
    po = out.load()
    for y in range(h):
        for x in range(w):
            p = src[x, y]
            po[x, y] = (*(body if p == CYAN else p), 255)
    if transparent:  # black that touches the edge is background; eyes stay black
        seen = set()
        q = deque((x, y) for x in range(w) for y in (0, h - 1))
        q.extend((x, y) for y in range(h) for x in (0, w - 1))
        while q:
            x, y = q.popleft()
            if (x, y) in seen or not (0 <= x < w and 0 <= y < h) or src[x, y] != BLACK:
                continue
            seen.add((x, y))
            po[x, y] = (0, 0, 0, 0)
            q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return out


def sized(img, s):
    big = img.resize((img.width * 4, img.height * 4), Image.NEAREST)  # keep the pixels crisp
    return big.resize((s, s), Image.LANCZOS)


def main(master_png, outdir, kind):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    master = Image.open(master_png).convert("RGB")
    if kind == "tadpole":
        img = recolour(master, CYAN, transparent=True)
    else:
        img = recolour(master, (0xE0, 0xB7, 0x55), transparent=True)
    base = sized(img, 256)
    base.save(out / "icon-256.png")
    base.save(out / "icon.ico", sizes=[(s, s) for s in SIZES])
    if kind == "c1":
        for name, hexcol in {"running": "3fb950", "busy": "d29922", "error": "f85149", "off": "8b949e"}.items():
            col = tuple(int(hexcol[i:i + 2], 16) for i in (0, 2, 4))
            sized(recolour(master, col, transparent=True), 64).save(out / f"tray-{name}.png")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "clean":
        clean(sys.argv[2]).save("master.png")
    else:
        main(*sys.argv[1:4])
