#!/usr/bin/env python3
"""Make a printable A4 PDF of song cards from songs.csv.

Odd pages hold the QR fronts and even pages the answer backs (artist,
year, title). Each back page is mirrored, so printing double-sided with
"flip on long edge" puts every answer behind its own QR code.

Usage:
  python make_cards.py songs.csv --base-url https://you.github.io/cards/ -o cards.pdf
"""

import argparse
import colorsys
import csv
import os
import sys

import segno
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

PAGE_W, PAGE_H = A4
MIN_MARGIN = 7 * mm

FONT_CANDIDATES = [
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
]


def register_fonts(regular_path=None, bold_path=None):
    pairs = [(regular_path, bold_path or regular_path)] if regular_path else FONT_CANDIDATES
    for regular, bold in pairs:
        if os.path.exists(regular) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("CardRegular", regular))
            pdfmetrics.registerFont(TTFont("CardBold", bold))
            return "CardRegular", "CardBold"
    if regular_path:
        sys.exit(f"Font not found: {regular_path}")
    print("Warning: no TrueType font found, using Helvetica (Latin characters only).")
    return "Helvetica", "Helvetica-Bold"


def card_url(base_url, row):
    params = []
    if row.get("spotify_id"):
        params.append("s=" + row["spotify_id"].strip())
    if row.get("deezer_id"):
        params.append("d=" + row["deezer_id"].strip())
    return base_url + "#" + "&".join(params)


def wrap(text, font, size, max_width):
    lines, current = [], ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if pdfmetrics.stringWidth(candidate, font, size) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def fit_text(text, font, max_width, max_height, max_lines, start_size, min_size):
    """Largest font size at which text wraps into a box of max_width x max_height."""
    size = start_size
    while size >= min_size:
        lines = wrap(text, font, size, max_width)
        fits_box = len(lines) <= max_lines and len(lines) * size * 1.15 <= max_height
        if fits_box and all(pdfmetrics.stringWidth(l, font, size) <= max_width for l in lines):
            return lines, size
        size -= 0.5
    lines = wrap(text, font, min_size, max_width)[:max_lines]
    last = lines[-1]
    while last and pdfmetrics.stringWidth(last + "…", font, min_size) > max_width:
        last = last[:-1]
    lines[-1] = last.rstrip() + "…"
    return lines, min_size


def draw_lines_centered(c, lines, font, size, cx, center_y):
    leading = size * 1.15
    top = center_y + (len(lines) - 1) * leading / 2
    c.setFont(font, size)
    for i, line in enumerate(lines):
        c.drawCentredString(cx, top - i * leading - size * 0.35, line)


def draw_qr(c, url, x, y, size):
    qr = segno.make_qr(url, error="m")
    matrix = qr.matrix
    n = len(matrix)
    module = size / n
    c.setFillColorRGB(0, 0, 0)
    for r, row in enumerate(matrix):
        col = 0
        while col < n:
            if row[col]:
                start = col
                while col < n and row[col]:
                    col += 1
                c.rect(x + start * module, y + size - (r + 1) * module,
                       (col - start) * module + 0.01, module + 0.01, stroke=0, fill=1)
            else:
                col += 1


def back_color(index):
    hue = (index * 0.618033988749895) % 1.0
    return colorsys.hls_to_rgb(hue, 0.82, 0.75)


def draw_front(c, row, index, x, y, s, fonts):
    c.setFillColor(row["_front_color"])
    c.rect(x, y, s, s, stroke=0, fill=1)
    margin = s * 0.12
    draw_qr(c, card_url(row["_base"], row), x + margin, y + margin, s - 2 * margin)
    c.setFillColorRGB(0.6, 0.6, 0.6)
    c.setFont(fonts[0], 5.5)
    c.drawRightString(x + s - 2.5 * mm, y + 2.2 * mm, str(index + 1))


def draw_back(c, row, index, x, y, s, fonts):
    regular, bold = fonts
    c.setFillColorRGB(*back_color(index))
    c.rect(x, y, s, s, stroke=0, fill=1)
    c.setFillColorRGB(0.1, 0.1, 0.1)

    pad = s * 0.08
    width = s - 2 * pad
    artist_lines, artist_size = fit_text(row["artist"], bold, width, s * 0.26, 3, s * 0.12, 6)
    draw_lines_centered(c, artist_lines, bold, artist_size, x + s / 2, y + s * 0.80)

    year = str(row["year"]).strip()
    c.setFont(bold, s * 0.28)
    c.drawCentredString(x + s / 2, y + s * 0.43, year)

    title_lines, title_size = fit_text(row["title"], regular, width, s * 0.28, 3, s * 0.11, 6)
    draw_lines_centered(c, title_lines, regular, title_size, x + s / 2, y + s * 0.21)

    c.setFillColorRGB(0.35, 0.35, 0.35)
    c.setFont(regular, 5.5)
    c.drawString(x + 2.5 * mm, y + 2.2 * mm, str(index + 1))


def draw_cut_lines(c, x0, y0, cols, rows, s):
    c.setStrokeColorRGB(0.75, 0.75, 0.75)
    c.setLineWidth(0.3)
    for i in range(cols + 1):
        x = x0 + i * s
        c.line(x, 0, x, PAGE_H)
    for j in range(rows + 1):
        y = y0 + j * s
        c.line(0, y, PAGE_W, y)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("songs", help="songs.csv from prepare_songs.py")
    parser.add_argument("--base-url", required=True, help="address of the player page, e.g. https://you.github.io/cards/")
    parser.add_argument("-o", "--output", default="cards.pdf")
    parser.add_argument("--size", type=float, default=65, help="card side in mm (default 65)")
    parser.add_argument("--front-color", default="#F3F8FD",
                        help="background of the QR sides as hex (default #F3F8FD); keep it light so the QR scans")
    parser.add_argument("--font", help="TrueType font for the backs (e.g. for Japanese/Chinese titles)")
    parser.add_argument("--bold-font", help="bold TrueType font (defaults to --font)")
    args = parser.parse_args()

    with open(args.songs, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r.get("title", "").strip()]
    try:
        front_color = HexColor(args.front_color)
    except ValueError:
        sys.exit(f"Invalid --front-color: {args.front_color}")
    for r in rows:
        r["_base"] = args.base_url
        r["_front_color"] = front_color
        if not (r.get("spotify_id") or r.get("deezer_id")):
            print(f"Warning: no Spotify or Deezer ID for {r['artist']} - {r['title']}; its QR code won't play anything.")
        year = str(r.get("year", "")).strip()
        if not (year.isdigit() and len(year) == 4):
            print(f"Warning: year is '{year}' for {r['artist']} - {r['title']} (broken CSV row?)")

    fonts = register_fonts(args.font, args.bold_font)
    s = args.size * mm
    cols = int((PAGE_W - 2 * MIN_MARGIN) // s)
    rows_per_page = int((PAGE_H - 2 * MIN_MARGIN) // s)
    if cols < 1 or rows_per_page < 1:
        sys.exit("Cards are too big for A4.")
    x0 = (PAGE_W - cols * s) / 2
    y0 = (PAGE_H - rows_per_page * s) / 2
    per_page = cols * rows_per_page

    c = canvas.Canvas(args.output, pagesize=A4)
    c.setTitle("Song cards")
    for start in range(0, len(rows), per_page):
        chunk = rows[start:start + per_page]
        for side in ("front", "back"):
            for k, row in enumerate(chunk):
                col, r = k % cols, k // cols
                if side == "back":
                    col = cols - 1 - col
                x = x0 + col * s
                y = y0 + (rows_per_page - 1 - r) * s
                (draw_front if side == "front" else draw_back)(c, row, start + k, x, y, s, fonts)
            draw_cut_lines(c, x0, y0, cols, rows_per_page, s)
            if side == "front":
                c.setFillColorRGB(0.5, 0.5, 0.5)
                c.setFont(fonts[0], 7)
                c.drawCentredString(PAGE_W / 2, y0 / 2 - 2,
                                    "Print double-sided, flip on long edge, at 100% scale (no 'fit to page').")
            c.showPage()
    c.save()

    pages = -(-len(rows) // per_page)
    print(f"Wrote {len(rows)} cards ({cols}x{rows_per_page} per sheet, {pages} sheets) to {args.output}")


if __name__ == "__main__":
    main()
