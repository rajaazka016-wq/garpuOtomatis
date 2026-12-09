"""
Pengerjaan ACT 1 - Organisasi Sistem Komputer (Register Mikroprosesor)
Mahasiswa: RAJA AZKA OKTABRIANO (51425061) / 2IA14
Dirender menggunakan Master Handwriting Engine V3 + Quality Gate Validator
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from handwriting_engine_v3 import render_homework_pages

pages_plan = [
    # ==========================================
    # HALAMAN 1 (Identitas Mahasiswa + Soal 1 & 2)
    # ==========================================
    [
        (1, 340, "Nama : RAJA AZKA OKTABRIANO"),
        (2, 340, "NPM  : 51425061"),
        (3, 340, "Kelas : 2IA14"),
        (4, 340, "Mata Kuliah: Organisasi Sistem Komputer (ACT 1)"),
        (6, 340, "Soal 1:"),
        (7, 380, "Definisi register dalam mikroprosesor dan 5 klasifikasinya:"),
        (8, 380, "Register adalah memori mikroprosesor berkecepatan sangat tinggi untuk"),
        (9, 380, "tempat penampungan data sementara dalam pemrosesan berbagai operasi."),
        (10, 380, "Register terbagi atas 5 klasifikasi dengan tugas berbeda, yaitu:"),
        (11, 380, "General Purpose Register, Segment Register, Pointer dan Index Register,"),
        (12, 380, "Index Pointer Register, serta Flags Register."),
        (14, 340, "Soal 2:"),
        (15, 380, "Karakteristik kapasitas bit General Purpose Register serta arti H dan L:"),
        (16, 380, "General Purpose Register (AX, BX, CX, DX) masing-masing berukuran 16 bit."),
        (17, 380, "Ciri khas utamanya dapat dipisah menjadi 2 bagian masing-masing 8 bit."),
        (18, 380, "Akhiran H menunjukkan High dan akhiran L menunjukkan Low."),
        (19, 380, "Contohnya Register AX terbagi menjadi 8 bit AH dan 8 bit AL."),
    ],
    # ==========================================
    # HALAMAN 2 (Soal 3, 4, 5 - TANPA IDENTITAS)
    # ==========================================
    [
        (1, 340, "Soal 3:"),
        (2, 380, "Register yang termasuk Segment Register beserta fungsinya:"),
        (3, 380, "Segment Register terdiri atas 4 register 16 bit penunjuk alamat segmen:"),
        (4, 380, "CS (Code Segment) menunjukkan alamat dari segmen yang sedang aktif."),
        (5, 380, "DS (Data Segment) menunjukkan letak segmen penyimpanan data program."),
        (6, 380, "ES (Extra Segment) merupakan register bonus tanpa tugas khusus."),
        (7, 380, "SS (Stack Segment) menunjukkan letak segmen yang digunakan oleh stack."),
        (9, 340, "Soal 4:"),
        (10, 380, "Fungsi utama Register SI dan DI pada Pointer dan Index Register:"),
        (11, 380, "Register SI dan DI berukuran 16 bit, berfungsi pada operasi string"),
        (12, 380, "dengan mengakses langsung alamat di memori yang ditunjukkan kedua register."),
        (13, 380, "SI (Source Index) menunjuk indeks asal dan DI (Destination Index) indeks tujuan."),
        (15, 340, "Soal 5:"),
        (16, 380, "Konsep dasar Flag Register dan alasan mampu mencatat 16 keadaan:"),
        (17, 380, "Flag Register menunjukkan status atau kondisi hasil operasi komputer."),
        (18, 380, "Setiap kondisi dicatat oleh 1 bit bendera (bernilai 0 atau 1)."),
        (19, 380, "Maka kapasitas total 16 bit mampu mencatat hingga 16 keadaan berbeda."),
        (21, 380, "Seluruh tugas ACT 1 telah diselesaikan secara lengkap dan runtut."),
    ]
]

if __name__ == "__main__":
    print("Mengeksekusi render ACT 1 via Master Handwriting Engine V3 + Quality Gate Validator...")
    pdf_path, rendered_pages = render_homework_pages(
        pages_plan,
        output_prefix="51425061_ACT1",
        date_str="17 / 10 / 2026"
    )
    print("Eksekusi selesai!")
    print(f"Total Halaman : {len(rendered_pages)}")
    print(f"Path PDF      : {pdf_path}")
    print(f"Ukuran PDF    : {pdf_path.stat().st_size / 1024:.2f} KB")
