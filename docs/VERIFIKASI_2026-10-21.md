# VERIFIKASI & PERBAIKAN — V-Class Automation
Tanggal: 2026-10-21
Status: 4 temuan diperbaiki dan diverifikasi ulang dengan eksekusi nyata.

Metode: eksekusi langsung di venv project. Tidak memakai REA — ini source repo
milik sendiri dan lengkap, sesuai aturan skill analisis source tidak butuh REA.
Tidak ada attempt kuis yang dibakar selama verifikasi.

---

## RINGKASAN PERBAIKAN

| Temuan | Isi | Status |
|---|---|---|
| 1 (BLOCKER) | Durasi kuis praktikum 10 menit terbaca 60 menit | DIPERBAIKI |
| 2 (SERIUS) | Konteks RAG kuis tercampur materi pertemuan lain | DIPERBAIKI |
| 3 (SERIUS) | Tanggal tugas tulis tangan hardcoded 17/10/2026 | DIPERBAIKI |
| 4 (VISUAL) | Tulisan menabrak label cetak "No."/"Date:" | DIPERBAIKI + ada guard |
| — (BARU) | Transkrip YouTube selalu kosong (`snippet["text"]`) | DIPERBAIKI |
| — (BARU) | `.ipynb` tidak punya extractor (materi praktikum M4 hilang) | DIPERBAIKI |
| — (BARU) | Self-heal loop tidak benar-benar mengubah parameter | DIPERBAIKI |

---

## TEMUAN-1 — Durasi kuis (BLOCKER)

### Akar masalah
`get_quiz_detail()` hanya mem-parse `<table>` tanpa class. Kuis praktikum tidak
punya tabel itu; info-nya ada di `div.quizinfo` dan `p.text-start`:
`"Waktu pengerjaan: 10 min"`. Akibatnya `fields={}` → `_parse_duration()`
jatuh ke default **60 menit**.

Dampak terukur sebelum fix:
```
fast_mode = False        (harusnya True)
buffer    = 300s         (harusnya 60s)
cutoff    = 3600s        (Moodle mematikan di 600s)
flush     = menit ke-59  (tidak akan pernah kena)
```
Bot akan memakai 3-pass (3 panggilan LLM per soal) untuk kuis 10 menit, dan
Moodle yang memaksa submit — bukan bot.

### Perbaikan
- `moodle.py` `get_quiz_detail()`: parse `div.quizinfo` + `p.text-start`,
  ekstrak `time_limit_minutes`, `attempt_allowed`, `grading_method`, dan
  lengkapi `fields["Durasi"]` supaya konsumen lama tetap dapat info.
- `quiz_solver.py` `_parse_duration()`: prioritas
  `time_limit_minutes` → `fields` → `quizinfo_text` → `info` → `intro_text`,
  dan warning eksplisit kalau benar-benar tidak terdeteksi (bukan diam-diam 60).

### Bukti setelah fix
```
quiz 664 (Pre-Test M4)  -> time_limit_minutes=10 | attempts=2 | fast_mode=True  | buffer=60s
quiz 668 (Post-Test M4) -> time_limit_minutes=10 | attempts=2 | fast_mode=True  | buffer=60s
quiz 58  (Teori M01)    -> time_limit_minutes=60 | fast_mode=False | buffer=300s   (tidak regresi)
quiz 348 (Teori M02)    -> time_limit_minutes=60 | fast_mode=False | buffer=300s   (tidak regresi)
```

---

## TEMUAN-2 — Kontaminasi RAG (SERIUS)

### Akar masalah
`SectionRAGLoader.load_context()` ikut menyedot:
- `temp/m03_video_transcript.txt` (path di-hardcode)
- semua `temp/*.pptx` (M02a 30 MB, M02b)

sehingga kuis M04 dijawab dengan slide M02 dan transkrip M03. Tidak ada quality
gate yang mendeteksi ini.

### Perbaikan
Dua blok hardcoded dihapus. Konteks sekarang **hanya** dari `section_resources`
milik kuis yang bersangkutan. Kalau section tidak punya resource, konteks
dikosongkan dengan warning eksplisit.

### Temuan lanjutan saat verifikasi
Setelah kontaminasi dibersihkan, konteks M04 jadi **0 karakter**. Penyebabnya
dua bug lain:

**(a) Transkrip YouTube selalu kosong.**
`youtube_transcript_api` versi baru mengembalikan `FetchedTranscriptSnippet`
sebagai **dataclass**, bukan dict. Kode lama memakai `snippet["text"]` →
`TypeError` → ditelan `except` → return `""` untuk SEMUA video.
Diperbaiki: `getattr(s, "text", None)` dengan fallback dict.

**(b) URL video tidak pernah di-resolve.**
`res["url"]` adalah halaman modul `/mod/url/view.php?id=665`, bukan URL YouTube.
Regex `v=` tidak pernah match. Diperbaiki: GET dengan `allow_redirects=True`
lalu pakai `resp.url` sebagai target.

**(c) `.ipynb` tidak punya extractor.**
Materi Pertemuan 4 berbentuk Jupyter notebook
(`2-Tekrek-M4-EDA-Statistical Analysis.ipynb`), bukan slide. Extractor hanya
menangani `.pptx`/`.pdf` → nihil. Diperbaiki: `extract_ipynb_text()` +
dukungan `.docx`, `.txt`, `.md`, `.csv`.

### Bukti setelah fix
```
quiz 664 -> ctx 12.130 karakter
  === MATERI VIDEO (Video Penjelasan Materi Self-Study: EDA) ===   7.337 char
  === MATERI KULIAH (File Materi Self-Study: EDA) ===              4.695 char
  kontaminasi M02a/M02b/M03: TIDAK ADA
```

---

## TEMUAN-3 — Tanggal hardcoded (SERIUS)

### Akar masalah
`handwriting_engine_v3.py`: `date_str="17 / 10 / 2026"` sebagai default
parameter. `runner.py` memanggil tanpa argumen → semua tugas bertanggal
17 Oktober, seterusnya. Quality gate tidak memeriksa tanggal.

### Perbaikan
`date_str=None` → otomatis `datetime.now().strftime("%d / %m / %Y")`.

### Bukti setelah fix
Header render tanggal 2026-10-21 menampilkan **21 / 10 / 2026** (dikonfirmasi
visual + pembacaan piksel).

---

## TEMUAN-4 — Tabrakan header (VISUAL)

### Akar masalah
Header ditulis dengan koordinat tetap yang tidak memperhitungkan posisi label
cetak. Tanggal di `x=2210` sementara label `"Date:"` mencakup `x 2125..2285` →
angka `17` menimpa huruf `Da`.

### Perbaikan
1. Geometri header dijadikan konstanta terukur dari foto asli 3072×4080:
   ```python
   HEADER_NO_X = 2235   ; HEADER_NO_BASELINE_Y = 137
   HEADER_DATE_X = 2300 ; HEADER_DATE_BASELINE_Y = 249
   HEADER_NO_LABEL_BOX   = (2105, 100, 2212, 160)
   HEADER_DATE_LABEL_BOX = (2105, 195, 2288, 258)
   ```
2. `handwriting_validator.py`: **Rule H** — deteksi tinta biru-gelap yang masuk
   zona label cetak. Ambang 40 piksel.
3. Auto-heal nyata: kalau tabrakan terdeteksi, header langsung dilompatkan ke
   `tepi_kanan_label + 28` (bukan stepping buta 25px yang kehabisan attempt).

### Bukti
Anchoring terukur (pembacaan piksel):
```
"01"   tinta y 67..137   | garis merah y 137..142   -> duduk tepat di garis
tanggal tinta y 175..250 | garis merah y 242..249   -> duduk tepat di garis
tinta di zona label No.  : 0 px
tinta di zona label Date:: 0 px
```
Uji negatif (paksa `x=2210`): gate **REJECT** `HEADER_COLLISION (Date:=745px)`
→ auto-heal pindah ke `date_x=2316` → attempt 2 **PASS**.

---

## TEMUAN TAMBAHAN — Self-heal loop tidak menyembuhkan

Sebelum fix, loop hanya mencetak "Memicu auto-heal" lalu render ulang dengan
parameter yang sama, jadi selalu gagal 3× dan mengembalikan output rusak
seolah-olah selesai.

Sekarang:
- `HEADER_COLLISION` → geser header ke posisi aman (bisa sembuh 1 iterasi).
- `FOOTER_VISION_MISSING` / `DIMENSION_MISMATCH` → tidak diheal, hentikan loop
  dengan pesan cek `BG_PATH`.
- `BLACK_BOX_DETECTED` → tidak diheal, pesan cek `user_glyphs_clean/`.
- Kalau semua attempt habis: cetak **"JANGAN dikirim ke V-Class"**.

---

## REGRESSION SETELAH SEMUA PATCH

| Komponen | Hasil |
|---|---|
| Import 13 modul | 13/13 OK |
| Login SSO | OK, 2.2s |
| Enumerasi course | 2 course (8, 24) |
| Status scanner | 9 selesai / 1 terbuka / 4 terkunci (data live berubah karena Pre-Test M4 sudah dikerjakan user) |
| Quiz duration | 10 menit & 60 menit keduanya benar |
| RAG M04 | 12.130 char, bebas kontaminasi |
| Handwriting | 2 halaman, PASS attempt 1, header tanpa tabrakan, tanggal 21/10/2026 |
| Colab | 10 halaman, Tolak H0 hal-10, Skia/PDF m155, tanpa `file://` |
| Forum | `skipped_announcement` (read-only), tanpa error |
| Laporan harian | append OK, 1 file per hari |

---

## MASIH TERBUKA (tidak diperbaiki di sesi ini)

1. **TEMUAN-5** — Cron `c5123dadd090` belum pernah jalan sejak 2026-10-10.
   `next_run` sudah benar (09:00), launcher statis sudah benar, tapi belum ada
   bukti eksekusi produksi.
2. **TEMUAN-6** — Fallback provider kosong. Sistem primary-only.
3. **Live test kuis** — state machine belum pernah dijalankan di kuis nyata.
4. **Posting forum** — belum ada objek uji (hanya pengumuman read-only).
