import os
import json
import random
from pathlib import Path
from PIL import Image
import numpy as np

PROJECT = Path(r"C:\Users\Hp\Documents\hermesDir\vclass-automation")
CLEANED_DIR = PROJECT / "user_glyphs_clean"
BG_PATH = Path(r"C:\Users\Hp\Downloads\IMG20261013211619.jpg")
POLYS_PATH = PROJECT / "line_polys.json"
OUT_DIR = PROJECT / "outputs"
OUT_DIR.mkdir(exist_ok=True)

with open(POLYS_PATH) as f:
    polys = json.load(f)

# Mapping karakter
char_map = {}
for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ": char_map[c] = f"upper_{c}.png"
for c in "abcdefghijklmnopqrstuvwxyz": char_map[c] = f"lower_{c}.png"
for c in "0123456789": char_map[c] = f"digit_{c}.png"
char_map[":"] = "sym_colon.png"
char_map["+"] = "sym_plus.png"
char_map["-"] = "sym_minus.png"
char_map["("] = "sym_paren_open.png"
char_map[")"] = "sym_paren_close.png"
char_map["["] = "sym_bracket_open.png"
char_map["]"] = "sym_bracket_close.png"
char_map[","] = "sym_comma.png"
char_map["?"] = "sym_63.png"
char_map["!"] = "sym_33.png"
char_map["/"] = "sym_47.png"
char_map[">"] = "sym_62.png"
char_map["<"] = "sym_60.png"

glyph_cache = {}
for ch, fname in char_map.items():
    p = CLEANED_DIR / fname
    if p.exists():
        glyph_cache[ch] = Image.open(p).convert("RGBA")

# Titik dari bagian bawah colon
colon = glyph_cache[":"]
glyph_cache["."] = colon.crop((0, int(colon.height * 0.55), colon.width, colon.height))

descenders = set("gpjqy,;")
scale_base = 76.0 / 175.0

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
            g_minus = glyph_cache.get("-")
            if g_minus:
                v1 = make_variant(g_minus, scale_base * 0.9)
                v2 = make_variant(g_minus, scale_base * 0.9)
                y_floor = m * cur_x + b
                paper.alpha_composite(v1, (cur_x, int(y_floor - 42)))
                paper.alpha_composite(v2, (cur_x, int(y_floor - 20)))
                cur_x += max(v1.width, v2.width) + random.randint(10, 16)
            i += 1
            continue
            
        g = glyph_cache.get(ch)
        if not g:
            cur_x += 25
            i += 1
            continue
            
        curr_scale = scale_base * (0.60 if is_sup else 1.0)
        v = make_variant(g, curr_scale)
        y_floor = m * cur_x + b
        
        if is_sup:
            y_pos = int(y_floor - 75 - random.randint(-1, 1))
        elif ch in descenders:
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

def generate_multi_homework():
    pages_plan = [
        # HALAMAN 1 (Soal 1 & Soal 2)
        [
            (1, 340, "Nama : RAJA AZKA OKTABRIANO"),
            (2, 340, "NPM  : 51425061"),
            (3, 340, "Kelas : 1IA14"),
            (5, 340, "Soal 1: m, n bilangan kuadrat sempurna."),
            (6, 420, "Buktikan bahwa mn juga bilangan kuadrat sempurna!"),
            (7, 340, "Jawab:"),
            (8, 420, "m kuadrat sempurna -> ada bilangan bulat a sehingga m = a^2."),
            (9, 420, "n kuadrat sempurna -> ada bilangan bulat b sehingga n = b^2."),
            (10, 420, "mn = a^2 . b^2 = (a.b)^2."),
            (11, 420, "Karena a, b bulat maka ab bulat. Terbukti mn kuadrat sempurna (QED)."),
            (13, 340, "Soal 2: Buktikan jumlah 2 bilangan rasional adalah rasional pula!"),
            (14, 340, "Jawab:"),
            (15, 420, "Misal x = a/b dan y = c/d (a,b,c,d bulat, b != 0 dan d != 0)."),
            (16, 420, "x + y = a/b + c/d = (ad + bc) / (bd)."),
            (17, 420, "Karena ad+bc dan bd bilangan bulat serta bd != 0,"),
            (18, 420, "maka x + y adalah bilangan rasional (QED).")
        ],
        # HALAMAN 2 (Soal 3)
        [
            (1, 340, "Nama : RAJA AZKA OKTABRIANO"),
            (2, 340, "NPM  : 51425061"),
            (3, 340, "Kelas : 1IA14"),
            (5, 340, "Soal 3: Diketahui n adalah bilangan ganjil (n = 2k + 1)."),
            (6, 420, "Buktikan bahwa n^2 juga bilangan ganjil!"),
            (7, 340, "Jawab:"),
            (8, 420, "n^2 = (2k + 1)^2"),
            (9, 420, "n^2 = 4k^2 + 4k + 1"),
            (10, 420, "n^2 = 2(2k^2 + 2k) + 1"),
            (11, 420, "Misalkan m = 2k^2 + 2k. Karena k bulat, maka m juga bulat."),
            (12, 420, "Diperoleh n^2 = 2m + 1 (sesuai bentuk baku bilangan ganjil)."),
            (13, 420, "Maka terbukti bahwa n^2 adalah bilangan ganjil (QED).")
        ]
    ]

    rendered_images = []
    for p_idx, plan in enumerate(pages_plan, 1):
        paper = Image.open(BG_PATH).convert("RGBA")
        for l_idx, x_st, text in plan:
            render_line(paper, polys[l_idx], x_st, text)
            
        # Header tanggal & no page
        page_str = f"0{p_idx}"
        render_line(paper, (0.008, 142), 2260, page_str)
        render_line(paper, (0.008, 248), 2210, "14 / 10 / 2026")

        final_page = paper.convert("RGB")
        out_jpg = OUT_DIR / f"tugas_mtk_real_v3_p{p_idx}.jpg"
        final_page.save(out_jpg, quality=95)
        rendered_images.append(final_page)
        print(f"Halaman {p_idx} tersimpan: {out_jpg}")

    out_pdf = OUT_DIR / "tugas_mtk_real_v3_lengkap.pdf"
    rendered_images[0].save(
        out_pdf,
        "PDF",
        resolution=300.0,
        save_all=True,
        append_images=rendered_images[1:]
    )
    print(f"PDF Lengkap tersimpan: {out_pdf}")

if __name__ == "__main__":
    generate_multi_homework()
