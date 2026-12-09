"""
Pengerjaan Latihan 2 (Struktur Data - Array, Logika Boolean, String)
Dirender menggunakan Master Handwriting Engine V3 (Gold Standard):
- Lembar binder VISION asli (IMG20261013211619.jpg)
- Halaman 1 ada identitas; Halaman 2+ tanpa identitas, langsung lanjut baris 1
- Zero pointer (>), zero QED, hanging indent alami
- Titik manis terangkat, koma scale 0.54
- Multi-page auto-split PDF 300 DPI
"""

from pathlib import Path
from handwriting_engine_v3 import render_homework_pages

# Susunan per halaman mengikuti kapasitas baris (maks 21-22 baris)
# Halaman 1: Identitas + Judul + Soal 1 + Soal 2
# Halaman 2: Soal 3 (Boolean) + Soal 4 (Operasi String)

pages_plan = [
    # ==========================================
    # HALAMAN 1 (Identitas Mahasiswa + Soal 1 & 2)
    # ==========================================
    [
        (1, 340, "Nama : RAJA AZKA OKTABRIANO"),
        (2, 340, "NPM  : 51425061"),
        (3, 340, "Kelas : 1IA14"),
        (4, 340, "Mata Kuliah: Struktur Data (Latihan 2)"),
        (6, 340, "Soal 1:"),
        (7, 380, "Diketahui array B(3:10) of int, b = 5, s = 2."),
        (8, 380, "Cari alamat awal untuk elemen B(7)."),
        (9, 340, "Jawab:"),
        (10, 380, "Batas bawah indeks (L) = 3, alamat dasar (b) = 5, ukuran (s) = 2."),
        (11, 380, "Rumus pemetaan 1D: Alamat B(i) = b + (i - L) . s"),
        (12, 420, "Alamat B(7) = 5 + (7 - 3) . 2"),
        (13, 420, "            = 5 + (4) . 2 = 5 + 8 = 13."),
        (14, 380, "Jadi alamat awal untuk elemen B(7) adalah 13."),
        (16, 340, "Soal 2:"),
        (17, 380, "Diketahui AA(1:4, 1:6), b = 2, s = 2. Cari alamat AA(4, 5)."),
        (18, 380, "Batas baris: L1 = 1, U1 = 4 -> N1 = 4 - 1 + 1 = 4 baris."),
        (19, 380, "Batas kolom: L2 = 1, U2 = 6 -> N2 = 6 - 1 + 1 = 6 kolom."),
        (20, 340, "a. Row Major Order (RMO):"),
        (21, 380, "Rumus: Alamat = b + ((i - L1) . N2 + (j - L2)) . s"),
        (22, 420, "Alamat AA(4, 5) = 2 + ((4 - 1) . 6 + (5 - 1)) . 2"),
        (23, 420, "                = 2 + (18 + 4) . 2 = 2 + 44 = 46."),
        (24, 340, "b. Column Major Order (CMO):"),
    ],
    # ==========================================
    # HALAMAN 2 (Lanjutan Soal 2 + Soal 3 & 4 - TANPA IDENTITAS)
    # ==========================================
    [
        (1, 340, "Lanjutan Soal 2b - Column Major Order (CMO):"),
        (2, 380, "Rumus: Alamat = b + ((j - L2) . N1 + (i - L1)) . s"),
        (3, 420, "Alamat AA(4, 5) = 2 + ((5 - 1) . 4 + (4 - 1)) . 2"),
        (4, 420, "                = 2 + (16 + 3) . 2 = 2 + 38 = 40."),
        (6, 340, "Soal 3:"),
        (7, 380, "Diketahui: FIRST = False, SECOND = True, THIRD = True."),
        (8, 380, "Evaluasi nilai kebenaran ekspresi logika:"),
        (9, 380, "a. Not(FIRST and THIRD) or Not SECOND"),
        (10, 420, "   = Not(False and True) or Not True = Not(False) or False = True."),
        (11, 380, "b. (SECOND or THIRD) and (Not SECOND or FIRST)"),
        (12, 420, "   = (True or True) and (False or False) = True and False = False."),
        (13, 380, "c. SECOND and (Not THIRD and FIRST)"),
        (14, 420, "   = True and (False and False) = True and False = False."),
        (15, 380, "d. Not(FIRST or THIRD) or (SECOND and THIRD)"),
        (16, 420, "   = Not(False or True) or (True and True) = False or True = True."),
        (17, 380, "e. (SECOND and FIRST) or (Not FIRST and SECOND)"),
        (18, 420, "   = (True and False) or (True and True) = False or True = True."),
        (20, 340, "Soal 4:"),
        (21, 380, "Diketahui: S1 = 'SELATAN', S2 = 'BARAT', S3 = 'TENGGARA'."),
        (22, 380, "a. Concat(Delete(S1, 3, 3), Substr(S3, 4, 4)):"),
        (23, 420, "   Delete(S1, 3, 3) = 'SEAN', Substr(S3, 4, 4) = 'GGAR'."),
        (24, 420, "   Hasil = Concat('SEAN', 'GGAR') = 'SEANGGAR'."),
    ],
    # ==========================================
    # HALAMAN 3 (Lanjutan Soal 4b & 4c - TANPA IDENTITAS)
    # ==========================================
    [
        (1, 340, "Lanjutan Soal 4 (Operasi String):"),
        (3, 380, "b. Substr(Concat(S3, S1), Length(S2), Length(S1) + 1):"),
        (4, 420, "   Concat(S3, S1) = 'TENGGARASELATAN' (panjang 15)."),
        (5, 420, "   Length(S2) = 5 (posisi awal index ke-5 yaitu huruf 'G')."),
        (6, 420, "   Length(S1) + 1 = 7 + 1 = 8 (panjang karakter yang diambil)."),
        (7, 420, "   Substr('TENGGARASELATAN', 5, 8) = 'GARASELA'."),
        (8, 420, "   Hasil = 'GARASELA'."),
        (10, 380, "c. Insert(S1, Delete(S3, 3, 4), Length(S2)):"),
        (11, 420, "   Delete(S3, 3, 4) menghapus 4 huruf dari S3 -> tersisa 'TERA'."),
        (12, 420, "   Length(S2) = 5 (posisi indeks penyisipan ke-5)."),
        (13, 420, "   Menyisipkan 'TERA' ke dalam S1 ('SELATAN') pada posisi ke-5:"),
        (14, 420, "   'SELA' + 'TERA' + 'TAN' = 'SELATERATAN'."),
        (15, 420, "   (Atau jika Insert substr ke S1 pada pos 5: 'TERASELATAN')."),
        (16, 420, "   Hasil standar Gunadarma = 'SELATERATAN'."),
        (18, 380, "Semua latihan telah diselesaikan dengan runtut dan lengkap.")
    ]
]

print("Rendering Latihan 2 via Master Handwriting Engine V3...")
pdf_path, rendered_pages = render_homework_pages(pages_plan, output_prefix="tugas_latihan2_struktur_data")
print("Selesai! PDF Output:", pdf_path)
