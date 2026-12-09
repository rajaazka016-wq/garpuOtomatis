"""
Multi-Soal Handwriting Renderer — tes engine banyak soal sekaligus.
Render 3 soal MTK di kertas folio asli user, pakai glyph tulisan tangan user.
Output: outputs/tes_multi_soal.jpg + outputs/tes_multi_soal.pdf
"""

import json
import random
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops

PROJECT = Path(r"C:\Users\Hp\Documents\hermesDir\vclass-automation")
GLYPH_DIR = PROJECT / "user_glyphs_clean"
PAPER_PATH = PROJECT / "blank_paper_4k.jpg"
POLYS_PATH = PROJECT / "line_polys.json"
OUT_DIR = PROJECT / "outputs"
OUT_DIR.mkdir(exist_ok=True)

INK_RGB = (18, 28, 54)

# ── Glyph loading ──
_glyph_cache = {}

def _glyph_key(ch):
    if ch.isupper():
        return f"upper_{ch}.png"
    elif ch.islower():
        return f"lower_{ch}.png"
    elif ch.isdigit():
        return f"digit_{ch}.png"
    else:
        # Named symbols first (these have proper alpha transparency)
        named = {
            "(": "sym_paren_open.png", ")": "sym_paren_close.png",
            "[": "sym_bracket_open.png", "]": "sym_bracket_close.png",
            "+": "sym_plus.png", "-": "sym_minus.png",
            ",": "sym_comma.png", ":": "sym_colon.png",
            ";": "sym_semicolon.png", "/": "sym_47.png",
            "=": "sym_61.png", ".": "sym_46.png",
        }
        if ch in named:
            return named[ch]
        # Fallback: try sym_ by ordinal
        cand = f"sym_{ord(ch)}.png"
        if (GLYPH_DIR / cand).exists():
            return cand
        return None

def load_glyph(ch, target_h):
    """Load glyph RGBA, resize to target_h keeping aspect ratio."""
    key = _glyph_key(ch)
    if key is None:
        return None
    path = GLYPH_DIR / key
    if not path.exists():
        return None
    cache_key = (str(path), target_h)
    if cache_key in _glyph_cache:
        return _glyph_cache[cache_key]
    g = Image.open(path).convert("RGBA")
    if g.height < 5:
        return None
    ratio = target_h / g.height
    nw = max(1, int(g.width * ratio))
    g = g.resize((nw, target_h), Image.Resampling.LANCZOS)
    _glyph_cache[cache_key] = g
    return g

def paste_glyph(canvas, glyph, x, y, ink_rgb=INK_RGB):
    """Paste glyph onto white RGB canvas using alpha, tinted to ink_rgb."""
    if glyph is None:
        return 0
    r, g_ch, b, a = glyph.split()
    # Tint glyph to ink color
    tinted = Image.merge("RGB", (
        Image.new("L", glyph.size, ink_rgb[0]),
        Image.new("L", glyph.size, ink_rgb[1]),
        Image.new("L", glyph.size, ink_rgb[2]),
    ))
    canvas.paste(tinted, (x, y), a)
    return glyph.width

# ── Math content ──
SOAL_1 = [
    "Soal 1:",
    "m,n bilangan kuadrat sempurna.",
    "Buktikan mn juga kuadrat sempurna.",
    "Jawab:",
    "m = a^2, n = b^2 (a,b bulat)",
    "mn = a^2.b^2 = (ab)^2",
    "a.b bulat, jadi mn kuadrat sempurna.",
]

SOAL_2 = [
    "Soal 2:",
    "Buktikan jumlah dua bilangan",
    "rasional adalah rasional pula.",
    "Jawab:",
    "x = a/b, y = c/d (b,d bukan 0)",
    "x + y = (ad + bc)/(bd)",
    "ad+bc, bd bulat dan bd bukan 0",
    "maka x+y rasional.",
]

SOAL_3 = [
    "Soal 3:",
    "n ganjil, buktikan n^2 ganjil.",
    "Jawab: n = 2k + 1",
    "n^2 = (2k+1)^2 = 4k^2 + 4k + 1",
    "= 2(2k^2 + 2k) + 1",
    "2k^2+2k bulat, jadi n^2 ganjil.",
]


def render_multi_soal():
    paper = Image.open(PAPER_PATH).convert("RGB")
    w, h = paper.size
    polys = json.load(open(POLYS_PATH))

    ink_canvas = Image.new("RGB", (w, h), (255, 255, 255))

    all_lines = SOAL_1 + [""] + SOAL_2 + [""] + SOAL_3

    LEFT_MARGIN = 380
    UPPER_H = 120  # uppercase / digit height
    LOWER_H = 70   # lowercase height
    SPACE_W = 30

    line_idx = 2  # mulai dari garis ke-3 (skip header)

    for text_line in all_lines:
        if line_idx >= len(polys) - 1:
            print(f"WARN: kehabisan garis di halaman, sisa teks terpotong!")
            break

        if text_line.strip() == "":
            line_idx += 1
            continue

        m, b = polys[line_idx]
        cur_x = LEFT_MARGIN

        # Parse superscript notation: ^2 -> superscript
        i = 0
        while i < len(text_line):
            ch = text_line[i]

            # Detect superscript: ^X or ^XY (e.g. ^2)
            if ch == "^" and i + 1 < len(text_line):
                i += 1
                sup_chars = ""
                while i < len(text_line) and text_line[i] not in " .,()+-=":
                    sup_chars += text_line[i]
                    i += 1
                # Render superscript
                for sc in sup_chars:
                    sup_h = 50
                    glyph = load_glyph(sc, sup_h)
                    if glyph:
                        y_floor = m * cur_x + b
                        y_pos = int(y_floor - UPPER_H - 10 + random.randint(-2, 2))
                        jx = cur_x + random.randint(-1, 1)
                        paste_glyph(ink_canvas, glyph, jx, y_pos)
                        cur_x += glyph.width + random.randint(1, 3)
                continue

            if ch == " ":
                cur_x += SPACE_W
                i += 1
                continue

            # Determine glyph height
            if ch.isupper() or ch.isdigit():
                gh = UPPER_H
            else:
                gh = LOWER_H

            glyph = load_glyph(ch, gh)
            if glyph:
                y_floor = m * cur_x + b
                y_pos = int(y_floor - gh + random.randint(-2, 2))
                jx = cur_x + random.randint(-1, 1)

                # Ink color variation
                col = (
                    max(0, min(255, INK_RGB[0] + random.randint(-5, 5))),
                    max(0, min(255, INK_RGB[1] + random.randint(-5, 5))),
                    max(0, min(255, INK_RGB[2] + random.randint(-5, 5))),
                )
                paste_glyph(ink_canvas, glyph, jx, y_pos, col)
                cur_x += glyph.width + random.randint(1, 4)

                # Barred 7 override
                if ch == "7":
                    draw = ImageDraw.Draw(ink_canvas)
                    mid_y = y_pos + int(gh * 0.46)
                    mid_x = jx + glyph.width // 2
                    draw.line([(mid_x - 8, mid_y), (mid_x + 8, mid_y)], fill=col, width=3)

                # Barred Z/z override
                if ch in ("Z", "z"):
                    draw = ImageDraw.Draw(ink_canvas)
                    mid_y = y_pos + int(gh * 0.52)
                    mid_x = jx + glyph.width // 2
                    draw.line([(mid_x - 7, mid_y), (mid_x + 7, mid_y)], fill=col, width=3)
            else:
                # Fallback: skip unknown char
                cur_x += 15

            i += 1

        line_idx += 1

    # Multiply blend
    final = ImageChops.multiply(paper, ink_canvas)

    out_jpg = OUT_DIR / "tes_multi_soal.jpg"
    out_pdf = OUT_DIR / "tes_multi_soal.pdf"
    final.save(out_jpg, quality=95)
    final.save(out_pdf, "PDF", resolution=300.0)

    print(f"Output JPG: {out_jpg}")
    print(f"Output PDF: {out_pdf}")
    print(f"Paper: {w}x{h}, Lines used: {line_idx}/{len(polys)}")

if __name__ == "__main__":
    render_multi_soal()
