"""
Multi-Page Handwritten Homework Renderer
Mendukung:
- Render banyak soal tanpa batasan baris (otomatis split ke Page 2, Page 3, dst jika melebihi kapasitas baris).
- Micro-jitter rotasi & baseline anchoring realistis agar tidak terlihat font template kaku.
- Dual export: JPG per halaman + Single Multi-page PDF (standar CamScanner).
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
_glyph_cache = {}

def _glyph_key(ch):
    if ch.isupper():
        return f"upper_{ch}.png"
    elif ch.islower():
        return f"lower_{ch}.png"
    elif ch.isdigit():
        return f"digit_{ch}.png"
    else:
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
        cand = f"sym_{ord(ch)}.png"
        if (GLYPH_DIR / cand).exists():
            return cand
        return None

def load_glyph(ch, target_h):
    key = _glyph_key(ch)
    if not key:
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

def paste_glyph(canvas, glyph, x, y, ink_rgb=INK_RGB, jitter_deg=0):
    if glyph is None:
        return 0
    # Sedikit rotasi acak (-1.5 s/d 1.5 derajat) agar tidak seragam sempurna
    if jitter_deg != 0:
        glyph_rot = glyph.rotate(jitter_deg, resample=Image.Resampling.BICUBIC, expand=True)
    else:
        glyph_rot = glyph

    r, g_ch, b, a = glyph_rot.split()
    tinted = Image.merge("RGB", (
        Image.new("L", glyph_rot.size, ink_rgb[0]),
        Image.new("L", glyph_rot.size, ink_rgb[1]),
        Image.new("L", glyph_rot.size, ink_rgb[2]),
    ))
    canvas.paste(tinted, (x, y), a)
    return glyph.width

# Teks 3 Soal Pembuktian Lengkap
SOAL_LIST = [
    # SOAL 1
    "Soal 1:",
    "m, n bilangan kuadrat sempurna.",
    "Buktikan bahwa mn juga kuadrat sempurna.",
    "",
    "Jawab:",
    "m kuadrat sempurna, artinya terdapat",
    "bilangan bulat a sehingga m = a^2.",
    "n kuadrat sempurna, artinya terdapat",
    "bilangan bulat b sehingga n = b^2.",
    "",
    "mn = a^2 . b^2 = (a.b)^2",
    "",
    "Karena a dan b bilangan bulat,",
    "maka a.b juga bilangan bulat.",
    "Dengan demikian mn = (ab)^2 terbukti",
    "merupakan bilangan kuadrat sempurna. (QED)",
    "",
    "--------------------------------------------------",
    "",
    # SOAL 2
    "Soal 2:",
    "Buktikan: Jumlah dua bilangan rasional",
    "adalah bilangan rasional pula.",
    "",
    "Jawab:",
    "Misalkan x = a/b dan y = c/d",
    "dengan a, b, c, d bilangan bulat,",
    "serta b != 0 dan d != 0.",
    "",
    "x + y = a/b + c/d",
    "      = (ad + bc) / (bd)",
    "",
    "Karena a, b, c, d bilangan bulat,",
    "maka (ad + bc) dan bd juga bulat.",
    "Karena b != 0 dan d != 0, maka bd != 0.",
    "Terbukti x + y adalah bilangan rasional. (QED)",
    "",
    "--------------------------------------------------",
    "",
    # SOAL 3
    "Soal 3:",
    "Diketahui n adalah bilangan ganjil,",
    "artinya ada bilangan bulat k sehingga n = 2k + 1.",
    "Buktikan bahwa n^2 juga merupakan bilangan ganjil.",
    "",
    "Jawab:",
    "n^2 = (2k + 1)^2",
    "    = 4k^2 + 4k + 1",
    "    = 2(2k^2 + 2k) + 1",
    "",
    "Misalkan m = 2k^2 + 2k.",
    "Karena k bilangan bulat, maka m juga bulat.",
    "Sehingga n^2 = 2m + 1.",
    "Terbukti n^2 adalah bilangan ganjil. (QED)",
]

def render_page(lines_chunk, page_num=1):
    paper = Image.open(PAPER_PATH).convert("RGB")
    w, h = paper.size
    polys = json.load(open(POLYS_PATH))

    ink_canvas = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(ink_canvas)

    # Header No. dan Date di pojok kanan atas (tepat di atas garis cetak merah No: dan Date:)
    date_str = "14 / 10 / 2026"
    page_str = f"0{page_num}"
    f_header_h = 50
    # No: posisi tepat di atas garis merah kanan
    no_x = 3450
    for ch in page_str:
        gl = load_glyph(ch, f_header_h)
        if gl:
            paste_glyph(ink_canvas, gl, no_x, 150)
            no_x += gl.width + 2
    # Date: posisi tepat di atas garis merah kanan
    date_x = 3280
    for ch in date_str:
        if ch == " ":
            date_x += 16
            continue
        gl = load_glyph(ch, f_header_h - 10)
        if gl:
            paste_glyph(ink_canvas, gl, date_x, 260)
            date_x += gl.width + 2

    LEFT_MARGIN = 380
    UPPER_H = 100
    LOWER_H = 62
    SPACE_W = 28

    line_idx = 2  # Mulai baris ke-3 setelah header

    for text_line in lines_chunk:
        if line_idx >= len(polys) - 1:
            break

        if not text_line.strip():
            line_idx += 1
            continue

        if text_line.startswith("-----"):
            m, b = polys[line_idx]
            y_mid = int(m * (LEFT_MARGIN + 200) + b) - 20
            draw.line([(LEFT_MARGIN, y_mid), (w - 400, y_mid)], fill=(18, 28, 54, 160), width=2)
            line_idx += 1
            continue

        m, b = polys[line_idx]
        cur_x = LEFT_MARGIN

        i = 0
        while i < len(text_line):
            ch = text_line[i]

            # Superscript handling (^2)
            if ch == "^" and i + 1 < len(text_line):
                i += 1
                sup_chars = ""
                while i < len(text_line) and text_line[i] not in " .,()+-=":
                    sup_chars += text_line[i]
                    i += 1
                for sc in sup_chars:
                    sup_h = 44
                    gl = load_glyph(sc, sup_h)
                    if gl:
                        y_floor = m * cur_x + b
                        y_pos = int(y_floor - UPPER_H - 12 + random.randint(-2, 2))
                        jx = cur_x + random.randint(-1, 1)
                        paste_glyph(ink_canvas, gl, jx, y_pos, jitter_deg=random.uniform(-1.5, 1.5))
                        cur_x += gl.width + random.randint(1, 3)
                continue

            if ch == " ":
                cur_x += SPACE_W
                i += 1
                continue

            gh = UPPER_H if (ch.isupper() or ch.isdigit()) else LOWER_H
            gl = load_glyph(ch, gh)

            if gl:
                y_floor = m * cur_x + b
                # Baseline anchoring: huruf duduk pas di garis biru (y_floor - gh + offset)
                descender = 28 if ch in ["g", "p", "y", "j", "q"] else 0
                y_pos = int(y_floor - gh + descender + 16 + random.randint(-2, 2))
                jx = cur_x + random.randint(-1, 1)

                col = (
                    max(0, min(255, INK_RGB[0] + random.randint(-4, 4))),
                    max(0, min(255, INK_RGB[1] + random.randint(-4, 4))),
                    max(0, min(255, INK_RGB[2] + random.randint(-4, 4))),
                )
                paste_glyph(ink_canvas, gl, jx, y_pos, col, jitter_deg=random.uniform(-1.8, 1.8))
                cur_x += gl.width + random.randint(1, 4)

                # Continental Barred 7
                if ch == "7":
                    mid_y = y_pos + int(gh * 0.46)
                    mid_x = jx + gl.width // 2
                    draw.line([(mid_x - 8, mid_y), (mid_x + 8, mid_y)], fill=col, width=3)

                # Continental Barred Z / z
                if ch in ("Z", "z"):
                    mid_y = y_pos + int(gh * 0.52)
                    mid_x = jx + gl.width // 2
                    draw.line([(mid_x - 7, mid_y), (mid_x + 7, mid_y)], fill=col, width=3)
            else:
                cur_x += 16

            i += 1

        line_idx += 1

    final = ImageChops.multiply(paper, ink_canvas)
    return final

def main():
    MAX_LINES_PER_PAGE = 22  # Kapasitas baris per lembar binder
    chunks = []
    current_chunk = []

    for l in SOAL_LIST:
        current_chunk.append(l)
        if len(current_chunk) >= MAX_LINES_PER_PAGE:
            chunks.append(current_chunk)
            current_chunk = []
    if current_chunk:
        chunks.append(current_chunk)

    print(f"Total baris: {len(SOAL_LIST)} terbagi menjadi {len(chunks)} halaman.")

    rendered_pages = []
    for idx, chunk in enumerate(chunks, 1):
        p_img = render_page(chunk, page_num=idx)
        out_jpg = OUT_DIR / f"tugas_mtk_multi_soal_p{idx}.jpg"
        p_img.save(out_jpg, quality=95)
        print(f"Halaman {idx} tersimpan: {out_jpg}")
        rendered_pages.append(p_img)

    # Gabung semua halaman jadi 1 file PDF utuh
    out_pdf = OUT_DIR / "tugas_mtk_multi_soal_lengkap.pdf"
    if rendered_pages:
        rendered_pages[0].save(
            out_pdf,
            "PDF",
            resolution=300.0,
            save_all=True,
            append_images=rendered_pages[1:]
        )
        print(f"PDF Multi-Page lengkap tersimpan: {out_pdf}")

if __name__ == "__main__":
    main()
