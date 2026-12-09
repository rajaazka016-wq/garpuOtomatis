import os
import json
import random
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

PROJECT = Path(r"C:\Users\Hp\Documents\hermesDir\vclass-automation")
CLEANED_DIR = PROJECT / "user_glyphs_clean"
BG_PATH = Path(r"C:\Users\Hp\Downloads\IMG20261013211619.jpg")
POLYS_PATH = PROJECT / "line_polys.json"
OUT_DIR = PROJECT / "outputs"
OUT_DIR.mkdir(exist_ok=True)

with open(POLYS_PATH, "r", encoding="utf-8") as f:
    POLYS = json.load(f)

CHAR_MAP = {}
for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ": CHAR_MAP[c] = f"upper_{c}.png"
for c in "abcdefghijklmnopqrstuvwxyz": CHAR_MAP[c] = f"lower_{c}.png"
for c in "0123456789": CHAR_MAP[c] = f"digit_{c}.png"
CHAR_MAP[":"] = "sym_colon.png"
CHAR_MAP["+"] = "sym_plus.png"
CHAR_MAP["-"] = "sym_minus.png"
CHAR_MAP["("] = "sym_paren_open.png"
CHAR_MAP[")"] = "sym_paren_close.png"
CHAR_MAP["["] = "sym_bracket_open.png"
CHAR_MAP["]"] = "sym_bracket_close.png"
CHAR_MAP[","] = "sym_comma.png"
CHAR_MAP["?"] = "sym_63.png"
CHAR_MAP["!"] = "sym_33.png"
CHAR_MAP["/"] = "sym_47.png"
CHAR_MAP[">"] = "sym_62.png"
CHAR_MAP["<"] = "sym_60.png"
CHAR_MAP["."] = "sym_46.png"

GLYPH_CACHE = {}
for ch, fname in CHAR_MAP.items():
    p = CLEANED_DIR / fname
    if p.exists():
        GLYPH_CACHE[ch] = Image.open(p).convert("RGBA")

DESCENDERS = set("gpjqy,;")
SCALE_BASE = 76.0 / 175.0

def make_variant(glyph, scale):
    shear = random.uniform(-0.025, 0.025)
    sx = scale * random.uniform(0.96, 1.04)
    sy = scale * random.uniform(0.97, 1.03)
    gw = max(2, int(glyph.width * sx))
    gh = max(2, int(glyph.height * sy))
    scaled = glyph.resize((gw, gh), Image.Resampling.LANCZOS)
    transformed = scaled.transform(
        (gw + 8, gh),
        Image.Transform.AFFINE,
        (1, -shear, 0, 0, 1, 0),
        resample=Image.Resampling.BILINEAR
    )
    arr = np.array(transformed)
    if arr[:, :, 3].sum() > 0:
        alpha_mult = random.uniform(0.92, 1.04)
        arr[:, :, 3] = np.clip(arr[:, :, 3] * alpha_mult, 0, 255).astype(np.uint8)
        tint = random.randint(-3, 3)
        for c in range(3):
            arr[:, :, c] = np.clip(arr[:, :, c].astype(int) + tint, 0, 255).astype(np.uint8)
    nz_y = np.where((arr[:, :, 3] > 15).sum(axis=1) > 0)[0]
    nz_x = np.where((arr[:, :, 3] > 15).sum(axis=0) > 0)[0]
    if len(nz_y) > 0 and len(nz_x) > 0:
        arr = arr[nz_y[0]:nz_y[-1]+1, nz_x[0]:nz_x[-1]+1]
    return Image.fromarray(arr, "RGBA")

def render_line(paper, line_poly, x_start, text):
    m, b = line_poly
    cur_x = x_start
    i = 0
    while i < len(text):
        ch = text[i]
        is_sup = False
        if ch == "^" and i + 1 < len(text):
            ch = text[i+1]
            is_sup = True
            i += 1
        elif ch == "²":
            ch = "2"
            is_sup = True

        if ch == " ":
            cur_x += random.randint(24, 34)
            i += 1
            continue

        if ch == "=":
            g_minus = GLYPH_CACHE.get("-")
            if g_minus:
                v1 = make_variant(g_minus, SCALE_BASE * 0.9)
                v2 = make_variant(g_minus, SCALE_BASE * 0.9)
                y_floor = m * cur_x + b
                paper.alpha_composite(v1, (cur_x, int(y_floor - 42)))
                paper.alpha_composite(v2, (cur_x, int(y_floor - 20)))
                cur_x += max(v1.width, v2.width) + random.randint(10, 16)
            i += 1
            continue

        g = GLYPH_CACHE.get(ch)
        if not g:
            cur_x += 25
            i += 1
            continue

        curr_scale = SCALE_BASE * (0.60 if is_sup else 1.0)
        v = make_variant(g, curr_scale)
        y_floor = m * cur_x + b

        if is_sup:
            y_pos = int(y_floor - 75 - random.randint(-1, 1))
        elif ch in DESCENDERS:
            y_pos = int(y_floor - 42 + random.randint(-1, 1))
        elif ch == ".":
            y_pos = int(y_floor - v.height)
        elif ch == ":":
            y_pos = int(y_floor - v.height)
        else:
            y_pos = int(y_floor - v.height + 1 + random.randint(-1, 1))

        paper.alpha_composite(v, (cur_x, y_pos))
        cur_x += v.width + random.randint(2, 6)
        i += 1

# EXACT 3 SOAL DARI FOTO LO:
# Foto 1: "Jika 3n + 2 adalah sebuah bilangan ganjil, maka n juga bilangan ganjil."
# Foto 2: "Jika n bukan bilangan ganjil, maka 3n + 2 juga bukan sebuah bilangan ganjil."
# Foto 3: "Buktikan: Jika n adalah sebuah bilangan bulat dan n² adalah bilangan ganjil, maka n adalah sebuah bilangan ganjil pula."

pages_plan = [
    # LEMBAR 1: Soal 1 dan Soal 2
    [
        (1, 340, "Nama : RAJA AZKA OKTABRIANO"),
        (2, 340, "NPM  : 51425061"),
        (3, 340, "Kelas : 1IA14"),
        (5, 340, "Soal 1:"),
        (6, 380, "Buktikan: Jika 3n + 2 adalah sebuah bilangan ganjil,"),
        (7, 380, "maka n juga bilangan ganjil."),
        (8, 340, "Jawab:"),
        (9, 380, "Gunakan pembuktian dengan kontraposisi."),
        (10, 380, "Pernyataan awal : Jika 3n + 2 ganjil, maka n ganjil."),
        (11, 380, "Kontraposisi   : Jika n bukan ganjil (genap), maka 3n + 2 bukan ganjil (genap)."),
        (12, 380, "Bukti kontraposisi:"),
        (13, 420, "1. Misalkan n adalah bilangan genap, maka n = 2k (k bulat)."),
        (14, 420, "2. 3n + 2 = 3(2k) + 2 = 6k + 2 = 2(3k + 1)."),
        (15, 420, "3. Misalkan m = 3k + 1 (m bulat). Maka 3n + 2 = 2m (genap)."),
        (16, 380, "Karena kontraposisi terbukti BENAR, maka pernyataan awal BENAR. (Q.E.D.)"),
        (18, 340, "Soal 2:"),
        (19, 380, "Buktikan: Jika n bukan bilangan ganjil,"),
        (20, 380, "maka 3n + 2 juga bukan sebuah bilangan ganjil."),
        (21, 340, "Jawab:"),
        (22, 380, "1. Diketahui n bukan ganjil, artinya n adalah bilangan genap (n = 2k)."),
        (23, 380, "2. 3n + 2 = 3(2k) + 2 = 2(3k + 1) = 2m (bilangan genap / bukan ganjil)."),
        (24, 380, "Terbukti bahwa 3n + 2 bukan bilangan ganjil. (Q.E.D.)")
    ],
    # LEMBAR 2: Soal 3 (TANPA IDENTITAS LAGI)
    [
        (1, 340, "Soal 3:"),
        (2, 380, "Buktikan: Jika n adalah sebuah bilangan bulat dan n^2 adalah"),
        (3, 380, "bilangan ganjil, maka n adalah sebuah bilangan ganjil pula."),
        (5, 340, "Jawab:"),
        (6, 380, "Gunakan pembuktian dengan kontraposisi:"),
        (7, 380, "Pernyataan awal : Jika n^2 ganjil, maka n ganjil."),
        (8, 380, "Kontraposisi   : Jika n genap, maka n^2 adalah genap."),
        (10, 340, "Bukti:"),
        (11, 380, "1. Misalkan n adalah bilangan bulat genap."),
        (12, 420, "Maka n dapat ditulis n = 2k untuk suatu bilangan bulat k."),
        (13, 380, "2. Kuadratkan kedua sisi:"),
        (14, 420, "n^2 = (2k)^2"),
        (15, 420, "n^2 = 4k^2"),
        (16, 420, "n^2 = 2(2k^2)"),
        (17, 380, "3. Misalkan p = 2k^2. Karena k bulat, maka p juga bilangan bulat."),
        (18, 420, "Diperoleh n^2 = 2p (sesuai definisi baku bilangan bulat genap)."),
        (19, 380, "4. Karena kontraposisi terbukti BENAR, maka pernyataan awal BENAR."),
        (20, 380, "Terbukti jika n^2 ganjil maka n adalah bilangan ganjil pula. (Q.E.D.)")
    ]
]

rendered = []
for p_idx, plan in enumerate(pages_plan, 1):
    paper = Image.open(BG_PATH).convert("RGBA")
    for l_idx, x_st, text in plan:
        render_line(paper, POLYS[l_idx], x_st, text)

    page_str = f"0{p_idx}"
    render_line(paper, (0.008, 142), 2260, page_str)
    render_line(paper, (0.008, 248), 2210, "14 / 10 / 2026")

    final_img = paper.convert("RGB")
    out_jpg = OUT_DIR / f"tugas_mtk_asli_foto_user_p{p_idx}.jpg"
    final_img.save(out_jpg, quality=95)
    rendered.append(final_img)
    print(f"Halaman {p_idx} tersimpan: {out_jpg}")

out_pdf = OUT_DIR / "tugas_mtk_asli_foto_user.pdf"
rendered[0].save(out_pdf, "PDF", resolution=300.0, save_all=True, append_images=rendered[1:])
print("PDF Sukses tersimpan:", out_pdf)
