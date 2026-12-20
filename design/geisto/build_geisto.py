"""Erzeugt aus geisto-factory.json die Geisto-Factory-Symbole.

Aufruf (aus dem Entwicklungsordner):  uv run python design/geisto/build_geisto.py
Ergebnis in design/geisto/out/: geisto-<n>.png (16 … 256), geisto.ico (alle Größen),
kontaktbogen.png (hell/dunkel, 1:1 und vergrößert), geisto-32.svg.

Regeln: 32er Raster bleibt Pixel für Pixel das KOMBA-Original (Körper, Augen, Silhouette); Helm und Hammer
liegen darüber, das Gesicht bleibt frei. 64/128/256 sind ganzzahlige Vergrößerungen der 32er Fassung,
48 ist die 24er Fassung ×2. 16, 20, 24 sind eigene, vereinfachte Zeichnungen.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"


def rgba(hexcol: str) -> tuple[int, int, int, int]:
    h = hexcol.lstrip("#")
    a = int(h[6:8], 16) if len(h) == 8 else 255
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a


def overlay(grid: list[list[str]], rows: list[str], at: tuple[int, int]) -> None:
    ox, oy = at
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == ".":
                continue
            X, Y = ox + x, oy + y
            if 0 <= Y < len(grid) and 0 <= X < len(grid[0]):
                grid[Y][X] = ch


def compose(body: list[str], face: list, helmet: dict, hammer: dict) -> list[str]:
    grid = [list(r) for r in body]
    for x, y, ch in face:
        grid[y][x] = ch
    overlay(grid, helmet["rows"], tuple(helmet["at"]))
    overlay(grid, hammer["rows"], tuple(hammer["at"]))
    for x, y, ch in face:  # Gesicht frei halten: Helm und Hammer dürfen nichts davon überdecken
        if grid[y][x] != ch:
            raise SystemExit(f"Gesichtspixel {x},{y} verdeckt")
    return ["".join(r) for r in grid]


def compose32(src: dict) -> list[str]:
    return compose(src["body32"], src["face32"], src["helmet32"], src["hammer32"])


def compose_small(src: dict, n: int) -> list[str]:
    s = src["small"][str(n)]
    return compose(s["body"], s["face"], s["helmet"], s["hammer"])


def render(rows: list[str], palette: dict, scale: int) -> Image.Image:
    h, w = len(rows), len(rows[0])
    img = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    px = img.load()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == ".":
                continue
            col = rgba(palette[ch])
            for yy in range(scale):
                for xx in range(scale):
                    px[x * scale + xx, y * scale + yy] = col
    return img


def svg(rows: list[str], palette: dict) -> str:
    h, w = len(rows), len(rows[0])
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" shape-rendering="crispEdges">']
    for y, row in enumerate(rows):
        x = 0
        while x < w:
            ch = row[x]
            if ch == ".":
                x += 1
                continue
            x2 = x
            while x2 < w and row[x2] == ch:
                x2 += 1
            parts.append(f'<rect x="{x}" y="{y}" width="{x2 - x}" height="1" fill="{palette[ch]}"/>')
            x = x2
    parts.append("</svg>")
    return "".join(parts)


def sizes(src: dict) -> dict[int, Image.Image]:
    pal = src["palette"]
    m32 = compose32(src)
    small = src.get("small", {})
    imgs: dict[int, Image.Image] = {32: render(m32, pal, 1)}
    for n in (64, 128, 256):
        imgs[n] = render(m32, pal, n // 32)
    for n in (16, 20, 24):
        rows = compose_small(src, n)
        if len(rows) != n or any(len(r) != n for r in rows):
            raise SystemExit(f"Fassung {n}: Raster muss {n}×{n} sein")
        imgs[n] = render(rows, pal, 1)
    imgs[48] = render(compose_small(src, 24), pal, 2)
    return dict(sorted(imgs.items()))


def contact_sheet(imgs: dict[int, Image.Image]) -> Image.Image:
    bgs = [("hell", (255, 255, 255, 255), (29, 29, 31, 255)), ("dunkel", (28, 28, 30, 255), (245, 245, 247, 255))]
    pad = 24
    col_w = [max(n, 64) + pad for n in imgs]
    width = sum(col_w) + pad
    row_h = 256 + 64
    sheet = Image.new("RGBA", (width, (row_h + 40) * 4 + pad), (240, 240, 240, 255))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("segoeui.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
    y = pad
    for name, bg, fg in bgs:
        for mode in ("1:1", "×4 (Pixel geprüft)"):
            draw.rectangle([0, y - 8, width, y + row_h + 24], fill=bg)
            draw.text((pad, y - 4), f"{name} · {mode}", fill=fg, font=font)
            x = pad
            for (n, im), cw in zip(imgs.items(), col_w):
                show = im if mode == "1:1" else im.resize((im.width * 4, im.height * 4), Image.NEAREST) if n <= 64 else im
                if show.width > 256:
                    show = show.resize((256, 256), Image.NEAREST)
                sheet.alpha_composite(show, (x, y + 20))
                draw.text((x, y + 20 + show.height + 4), f"{n} px", fill=fg, font=font)
                x += max(cw, show.width + pad)
            y += row_h + 40
    return sheet


def main() -> None:
    src = json.loads((HERE / "geisto-factory.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    imgs = sizes(src)
    for n, im in imgs.items():
        im.save(OUT / f"geisto-{n}.png")
    ico_sizes = [(n, n) for n in imgs]
    imgs[256].save(OUT / "geisto.ico", sizes=ico_sizes, append_images=[imgs[n] for n in imgs if n != 256])
    (OUT / "geisto-32.svg").write_text(svg(compose32(src), src["palette"]), encoding="utf-8")
    contact_sheet(imgs).save(OUT / "kontaktbogen.png")
    print("Größen:", ", ".join(str(n) for n in imgs))


if __name__ == "__main__":
    main()
