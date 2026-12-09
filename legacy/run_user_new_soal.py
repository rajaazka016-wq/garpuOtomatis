from handwriting_engine_v3 import render_homework_pages

homework_plan = [
    # HALAMAN 1 (Ada Identitas Mahasiswa)
    [
        (1, 340, "Nama : RAJA AZKA OKTABRIANO"),
        (2, 340, "NPM  : 51425061"),
        (3, 340, "Kelas : 1IA14"),
        (5, 340, "Soal 1: Jika 3n + 2 adalah bilangan ganjil, maka n juga ganjil"),
        (6, 340, "Metode: Pembuktian dengan Kontraposisi"),
        (7, 340, "Bentuk Kontraposisi:"),
        (8, 420, "Jika n bukan bilangan ganjil (genap),"),
        (9, 420, "maka 3n + 2 juga bukan bilangan ganjil (genap)."),
        (11, 340, "Bukti:"),
        (12, 380, "1. Misalkan n adalah bilangan genap."),
        (13, 420, "Maka n = 2k untuk suatu bilangan bulat k."),
        (14, 380, "2. Substitusikan n ke dalam bentuk 3n + 2:"),
        (15, 420, "3n + 2 = 3(2k) + 2"),
        (16, 420, "       = 6k + 2"),
        (17, 420, "       = 2(3k + 1)"),
        (18, 380, "3. Misalkan m = 3k + 1. Karena k bulat, maka m juga bulat."),
        (19, 420, "Diperoleh 3n + 2 = 2m (definisi bilangan genap)."),
        (20, 380, "4. Karena kontraposisi BENAR, maka terbukti bahwa:"),
        (21, 420, "Jika 3n + 2 ganjil, maka n pasti ganjil. (QED)")
    ],
    # HALAMAN 2 (Lanjutan: TANPA Identitas, Langsung Jawaban dari Baris 1)
    [
        (1, 340, "Soal 2: Buktikan jika n bulat dan n^2 ganjil, maka n ganjil pula"),
        (2, 340, "Metode: Pembuktian dengan Kontraposisi"),
        (3, 340, "Pernyataan Kontraposisi:"),
        (4, 420, "Jika n genap, maka n^2 adalah bilangan genap."),
        (6, 340, "Bukti:"),
        (7, 380, "1. Misalkan n adalah bilangan bulat genap."),
        (8, 420, "Maka n = 2k untuk suatu k bilangan bulat."),
        (9, 380, "2. Kuadratkan kedua sisi:"),
        (10, 420, "n^2 = (2k)^2"),
        (11, 420, "n^2 = 4k^2"),
        (12, 420, "n^2 = 2(2k^2)"),
        (13, 380, "3. Misalkan p = 2k^2. Karena k bulat, maka p juga bulat."),
        (14, 420, "Diperoleh n^2 = 2p (bentuk baku bilangan genap)."),
        (15, 380, "4. Kontraposisi terbukti BENAR."),
        (16, 420, "Maka pernyataan awal terbukti BENAR:"),
        (17, 420, "Jika n^2 ganjil, maka n adalah bilangan ganjil. (QED)")
    ]
]

print("Rendering with polished Engine V3...")
pdf_path = render_homework_pages(homework_plan, output_prefix="tugas_mtk_real_soal_baru_v3_polished")
print("Selesai! Output PDF:", pdf_path)
