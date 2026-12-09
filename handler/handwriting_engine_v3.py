import os
import json
import random
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

PROJECT = Path(__file__).resolve().parent.parent
CLEANED_DIR = PROJECT / "assets" / "user_glyphs_clean"
BG_PATH = Path(r"C:\Users\Hp\Downloads\IMG20261013211619.jpg")
POLYS_PATH = PROJECT / "assets" / "line_polys.json"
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
CHAR_MAP["*"] = "sym_42.png"
CHAR_MAP[";"] = "sym_semicolon.png"
# CATATAN: lower_pi.png dan sym_8730.png terverifkasi SOLID HITAM (alpha rusak,
# bentuk hilang) -> TIDAK boleh dipetakan. Tanda akar digambar manual di
# render_line; pi ditulis sebagai teks "pi".

GLYPH_CACHE = {}
for ch, fname in CHAR_MAP.items():
    p = CLEANED_DIR / fname
    if p.exists():
        GLYPH_CACHE[ch] = Image.open(p).convert("RGBA")

DESCENDERS = set("gpjqy,;")
SCALE_BASE = 76.0 / 175.0

# ---------------------------------------------------------------------------
# HEADER GEOMETRY — diukur dari foto asli 3072x4080 (IMG20261013211619.jpg).
# Label cetak "No."   : x 2125..2210, garis merah bawah x 2215..2695, y ~137
# Label cetak "Date:" : x 2125..2285, garis merah bawah x 2285..2710, y ~232
# Menulis di x < batas garis = menabrak huruf label cetak (bug lama).
# ---------------------------------------------------------------------------
HEADER_NO_X = 2235
HEADER_NO_BASELINE_Y = 137
HEADER_DATE_X = 2300
HEADER_DATE_BASELINE_Y = 249

# Zona label cetak — dipakai validator untuk mendeteksi tabrakan tinta.
HEADER_NO_LABEL_BOX = (2105, 100, 2212, 160)      # x0, y0, x1, y1
HEADER_DATE_LABEL_BOX = (2105, 195, 2288, 258)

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
        # 1. Pointer '>' khas user
        if text[i] == ">" and (i + 1 == len(text) or text[i+1] == " "):
            g_gt = GLYPH_CACHE.get(">")
            if g_gt:
                v = make_variant(g_gt, SCALE_BASE * 0.95)
                y_floor = m * cur_x + b
                paper.alpha_composite(v, (cur_x, int(y_floor - v.height - 4)))
                cur_x += v.width + random.randint(8, 14)
            i += 1
            continue

        # 2. Panah implikasi: '->'
        if text[i:i+2] == "->":
            y_floor = m * cur_x + b
            ay = int(y_floor - 32)
            draw = ImageDraw.Draw(paper)
            draw.line([(cur_x, ay), (cur_x + 45, ay)], fill=(18, 28, 54, 230), width=3)
            draw.line([(cur_x + 32, ay - 9), (cur_x + 45, ay)], fill=(18, 28, 54, 230), width=3)
            draw.line([(cur_x + 32, ay + 9), (cur_x + 45, ay)], fill=(18, 28, 54, 230), width=3)
            cur_x += 62
            i += 2
            continue

        # 3. Equals sign
        if text[i] == "=":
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

        # 4. Comma ',' (skala 0.54 sesuai permintaan presisi user)
        if text[i] == ",":
            g_comma = GLYPH_CACHE.get(",")
            if g_comma:
                v_comma = make_variant(g_comma, SCALE_BASE * 0.54)
                y_floor = m * cur_x + b
                # Posisikan kepala koma pas di atas garis biru
                y_pos = int(y_floor - 25 + random.randint(-1, 1))
                paper.alpha_composite(v_comma, (cur_x, y_pos))
                cur_x += v_comma.width + random.randint(2, 4)
            i += 1
            continue

        # 5. Period / Dot '.'
        if text[i] == ".":
            g_dot = GLYPH_CACHE.get(".")
            if g_dot:
                v_dot = make_variant(g_dot, SCALE_BASE * 1.35)
                y_floor = m * cur_x + b
                # Angkat 4px di atas garis biru agar berdiri pas dan proporsional
                y_pos = int(y_floor - v_dot.height - 4)
                paper.alpha_composite(v_dot, (cur_x, y_pos))
                cur_x += v_dot.width + random.randint(8, 14)
            i += 1
            continue

        # 6. Superscript grup ^(abc): seluruh isi grup dirender naik sebagai pangkat
        if text[i] == "^" and i + 1 < len(text) and text[i+1] == "(":
            close = text.find(")", i + 2)
            if close != -1:
                for gch in text[i+2:close]:
                    if gch == " ":
                        cur_x += 12
                        continue
                    g_sup = GLYPH_CACHE.get(gch)
                    if not g_sup:
                        cur_x += 15
                        continue
                    v_sup = make_variant(g_sup, SCALE_BASE * 0.60)
                    y_floor_g = m * cur_x + b
                    paper.alpha_composite(
                        v_sup, (cur_x, int(y_floor_g - 75 - random.randint(-1, 1)))
                    )
                    cur_x += v_sup.width + 2
                i = close + 1
                continue

        # 3b. Tanda akar digambar manual (glyph sym_8730 rusak solid hitam)
        if text[i] == "√":
            y_floor_r = m * cur_x + b
            draw_r = ImageDraw.Draw(paper)
            draw_r.line(
                [
                    (cur_x, int(y_floor_r - 36)),
                    (cur_x + 20, int(y_floor_r - 2)),
                    (cur_x + 46, int(y_floor_r - 72)),
                    (cur_x + 64, int(y_floor_r - 72)),
                ],
                fill=(18, 28, 54, 235),
                width=4,
                joint="curve",
            )
            cur_x += 72
            i += 1
            continue

        # 3c. Tanda perkalian: '*' atau '×' (gambar manual tanda silang matematika proporsional)
        if text[i] in ("*", "×"):
            y_floor_k = m * cur_x + b
            cy = int(y_floor_k - 32 + random.randint(-1, 1))
            cx = cur_x + 16
            arm = random.randint(12, 14)
            draw_k = ImageDraw.Draw(paper)
            w_k = random.choice([3, 4])
            ink_col = (18, 28, 54, random.randint(220, 245))
            draw_k.line([(cx - arm, cy - arm), (cx + arm, cy + arm)], fill=ink_col, width=w_k)
            draw_k.line([(cx - arm, cy + arm), (cx + arm, cy - arm)], fill=ink_col, width=w_k)
            cur_x += 36 + random.randint(8, 14)
            i += 1
            continue

        # 5. Superscript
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
            # Kompres perataan khusus koma agar kepala koma duduk pas di atas garis dan ekornya menembus ke bawah garis biru
            if ch == ",":
                y_pos = int(y_floor - v.height + 16 + random.randint(-1, 1))
            else:
                y_pos = int(y_floor - 42 + random.randint(-1, 1))
        elif ch in (".", ":"):
            y_pos = int(y_floor - v.height)
        else:
            y_pos = int(y_floor - v.height + 1 + random.randint(-1, 1))

        paper.alpha_composite(v, (cur_x, y_pos))
        cur_x += v.width + random.randint(2, 6)
        i += 1

def render_homework_pages(pages_plan, output_prefix="tugas_mtk_trial", max_retries=3, date_str=None):
    """
    Render tugas tulis tangan ke kertas binder asli.

    date_str=None  -> otomatis pakai tanggal hari ini (DD / MM / YYYY).
    Dulu default-nya hardcoded "17 / 10 / 2026" sehingga tugas baru tetap
    bertanggal 17 Oktober. Quality gate tidak memeriksa tanggal, jadi lolos.
    """
    from datetime import datetime as _dt
    if not date_str:
        date_str = _dt.now().strftime("%d / %m / %Y")

    from handler.handwriting_validator import HandwritingQualityGate
    gate = HandwritingQualityGate()

    # Parameter header yang boleh digeser oleh self-healing.
    no_x = HEADER_NO_X
    date_x = HEADER_DATE_X

    for attempt in range(1, max_retries + 1):
        print(f"[Handwriting Engine V3] Render attempt {attempt}/{max_retries}...")
        
        # 1. Self-healing sanitasi plan (buang QED, buang pointer >, buang identitas hal 2+, dll)
        sanitized_plan = gate.sanitize_plan(pages_plan)

        rendered_images = []
        for p_idx, plan in enumerate(sanitized_plan, 1):
            paper = Image.open(BG_PATH).convert("RGBA")
            for l_idx, x_st, text in plan:
                render_line(paper, POLYS[l_idx], x_st, text)

            # ----------------------------------------------------------
            # HEADER: nomor halaman & tanggal, ditulis di atas garis merah
            # cetak binder.
            #
            # Koordinat diukur dari foto asli (3072x4080). Label cetak
            # "No."  : x 2125..2210, garis bawah x 2215..2695, y ~137
            # Label cetak "Date:" : x 2125..2285, garis bawah x 2285..2710, y ~242
            #
            # Bug lama: tanggal ditulis di x=2210 -> menabrak huruf "Da"
            # pada label cetak. Sekarang x digeser ke kanan garis bawah,
            # dan validator menolak kalau tabrakan terulang.
            # ----------------------------------------------------------
            page_str = f"0{p_idx}"
            render_line(paper, (0.0, HEADER_NO_BASELINE_Y), no_x, page_str)
            render_line(paper, (0.0, HEADER_DATE_BASELINE_Y), date_x, date_str)

            final_page = paper.convert("RGB")
            out_jpg = OUT_DIR / f"{output_prefix}_p{p_idx}.jpg"
            final_page.save(out_jpg, quality=95)
            rendered_images.append(final_page)

        out_pdf = OUT_DIR / f"{output_prefix}.pdf"
        rendered_images[0].save(
            out_pdf,
            "PDF",
            resolution=300.0,
            save_all=True,
            append_images=rendered_images[1:]
        )

        # 2. Judge Validator: inspeksi hasil fisik & tensor gambar
        is_pass, errors = gate.inspect_rendered_output(rendered_images, out_pdf)
        if is_pass:
            print(f"[Handwriting Quality Gate] PASS 100% pada attempt {attempt}! File valid terverifikasi.")
            print(f"PDF Tersimpan: {out_pdf}")
            return out_pdf, rendered_images

        print(f"[Handwriting Quality Gate] REJECT pada attempt {attempt}! Ditemukan error: {errors}")

        # ---- AUTO-HEAL: ubah parameter nyata, bukan cuma ulang render ----
        healed = False
        joined = " ".join(errors)

        if "HEADER_COLLISION" in joined:
            # Loncat langsung ke posisi aman: tepi kanan zona label + margin.
            # Steping buta 25px butuh banyak iterasi dan bisa kehabisan attempt.
            safe_no_x = HEADER_NO_LABEL_BOX[2] + 28
            safe_date_x = HEADER_DATE_LABEL_BOX[2] + 28
            no_x = max(no_x, safe_no_x)
            date_x = max(date_x, safe_date_x)
            print(f"    heal: header dipindah ke posisi aman (no_x={no_x}, date_x={date_x})")
            healed = True

        if "FOOTER_VISION_MISSING" in joined or "DIMENSION_MISMATCH" in joined:
            print("    heal: masalah background/dimensi tidak bisa diheal otomatis "
                  "(cek BG_PATH & IMG20261013211619.jpg)")
            healed = False

        if "BLACK_BOX_DETECTED" in joined:
            print("    heal: kemungkinan glyph alpha rusak (sym_*.png solid). "
                  "Cek user_glyphs_clean/, bukan diheal dengan geser koordinat.")
            healed = False

        if not healed:
            print("    tidak ada aksi heal yang tersedia untuk error ini, hentikan loop.")
            break

        print(f"    mencoba render ulang (attempt {attempt + 1}/{max_retries})...")

    print(f"[Handwriting Quality Gate] GAGAL setelah {attempt} attempt. "
          f"Output terakhir dikembalikan apa adanya — JANGAN dikirim ke V-Class.")
    return out_pdf, rendered_images
