# STATUS PROYEK V-CLASS AUTOMATION

**Frozen sejak: 5 Oktober 2026**
**Alasan: menunggu data pola pengerjaan tugas (± 4 pekan) sebelum bangun handler baru.**

---

## 0. KONDISI SAAT DIBEKUKAN (penting, jangan lupa)

| Komponen | Kondisi |
|---|---|
| Cron Watchdog | **PAUSED** sejak 5 Okt 2026, 22:03 WIB |
| Cron job ID | `c5123dadd090` |
| Bot Telegram (`bot_telegram.py`) | **MATI** (tidak running) |
| Notif tugas baru | **BERHENTI** selama pause |

**Cara resume nanti (sekitar 2 November 2026):**
```
cronjob action=resume  job_id=c5123dadd090
```
Lalu nyalakan bot lagi:
```
cd C:\Users\Hp\Documents\hermesDir\vclass-automation
.venv\Scripts\python.exe bot_telegram.py
```

State dedup di `state/seen_items.json` **sengaja dipertahankan** supaya saat
resume tidak muncul ledakan notif untuk tugas-tugas lama. Yang sudah pernah
dinotif (quiz_58, quiz_348) tidak akan dinotif ulang.

---

## 1. KENAPA DITUNDA (ringkas)

Kita sudah bangun fondasinya. Tapi 2 fitur terakhir (quiz engine penuh + forum
handler) **tidak bisa dibangun dengan benar** karena datanya belum ada:

1. **Kunci jawaban kuis tidak bisa dibaca.** Sudah dicek langsung: kuis yang
   sudah dikerjakan (M01) tidak punya link `review.php`, tidak ada baris
   "Review" di tabel ringkasan attempt. Opsi review dosen sedang memblokir.
   Jadi loop koreksi "baca kunci -> perbaiki nomor X" mustahil dibikin.
2. **Forum tugas belum ada.** Course sekarang cuma punya 1 forum, dan itu
   forum PENGUMUMAN (read-only, 0 diskusi, tidak ada tombol reply).
   Handler forum tidak punya objek uji.

**Keputusan user:** tunggu ± 4 pekan untuk lihat pola tugas dulu, baru lanjut.

---

## 2. YANG SUDAH JALAN & TERVERIFIKASI

| Fitur | Status | Bukti |
|---|---|---|
| Login Microsoft 365 SSO | JALAN | Headless, 1 POST + KMSI, dapat sesi Moodle |
| Enumerasi course (AJAX Moodle) | JALAN | `core_course_get_enrolled_courses_by_timeline_classification` |
| Scan aktivitas (assign + quiz) | JALAN | Deteksi `li.modtype_*`, parse detail + status |
| Deteksi bisa-attempt kuis | JALAN | Sinyal `startattempt.php` + keyword |
| Watchdog notif tugas baru | JALAN | Cron 09:00 & 21:00, state dedup, stdout 0 byte |
| Notif Telegram format rapi | JALAN | HTML mode, label bold, escape aman |
| Diagnostik & error alert | JALAN | `run_log.txt` + alert Telegram kalau crash |
| Engine tugas dokumen (assign) | JALAN (kode) | DOCX/PDF + upload + submit (belum ada objek uji baru) |
| Render tulis tangan di kertas | JALAN (uji) | `outputs/trial_tulis_tangan.jpg` |
| Bot Telegram UI | JALAN | Tombol menu + setting AI (9router) |

---

## 3. YANG BELUM SELESAI

| Fitur | Kondisi |
|---|---|
| Quiz Engine penuh (blind + retry) | Dihentikan. Spec: `specs/QUIZ_ENGINE.md`. Sudah ada draft `quiz_solver.py` (BELUM pernah jalan sampai selesai). |
| Forum handler | Belum dibangun. Spec: `specs/FORUM_HANDLER.md`. Wajib ada marker `* Forum function still in development`. |
| Rombak tombol Telegram | Belum. Rencana ada di bagian 6. |
| Router Full Blind / Hybrid | Belum dibangun. |

---

## 4. TEMUAN PENTING (jangan lupa)

1. **Moodle Gunadarma migrasi ke Microsoft 365 SSO.** Login form biasa sudah
   tidak dipakai. Detail lengkap + pitfall ada di skill `moodle-automation`.
2. **Kunci jawaban kuis TIDAK tersedia** (dicek di M01 id=58). Kalau nanti
   kuis sudah DITUTUP, coba cek lagi `review.php` — Moodle kadang membuka
   review "after the quiz is closed". Itu jalur satu-satunya buat baca kunci.
3. **Nilai/skor belum tampil** di gradebook (kolom Nilai masih "-").
   `grade/report/user/index.php?id=8` bisa dibuka, tapi angkanya belum keluar.
   Tanpa skor, loop retry tidak punya umpan balik -> jangan retry buta.
4. **PENTING — jawaban kuis diambil dari slide PPT, bukan hafalan umum.**
   Lihat `outputs/hasil_kuis_m01.txt`: 20/20 jawaban M01 bisa dilacak ke
   "Slide M01a / M01b / M01c". Artinya strategi RAG dari slide materi
   **sangat efektif**. Ini lebih kuat daripada cari kunci jawaban.
   -> Saat bangun quiz engine nanti, prioritas #1 adalah download + ekstrak
   slide materi di section yang sama, jangan andalkan pengetahuan umum LLM.
5. **Tombol kuis berubah teks:** attempt pertama `Kerjakan kuis`, attempt ulang
   `Mengerjakan kuis kembali`. Keyword `"kerjakan"` doang TIDAK match yang
   kedua (bug yang sudah diperbaiki).
6. **Soal & opsi kuis bisa di-shuffle acak per mahasiswa.** Jangan hardcode
   urutan A/B/C/D. Selalu baca opsi dari HTML per attempt.
7. **Windows cron 2 jebakan:** `.sh` tidak jalan (dipaksa lewat WSL bash) ->
   pakai `.py`; dan `PYTHONPATH` dari venv Hermes bocor ke proses anak ->
   harus di-scrub. Detail di skill `moodle-automation`.
8. **Telegram pakai font PROPORSIONAL.** Padding spasi untuk meratakan titik
   dua tidak akan pernah rapi. Solusi final: label di baris sendiri.

---

## 5. CAKUPAN AKTIVITAS MOODLE (masih bisa nambah)

Semester ini (course id=8) terdeteksi: `resource` x6, `url` x2, `quiz` x2,
`forum` x1. Yang benar-benar DINILAI cuma `quiz` dan `forum`.
Semester lalu (1IA14) ada juga `assign` dan `folder`.

Moodle bisa sampai ~14 tipe aktivitas (`h5pactivity`, `choice`, `feedback`,
`lesson`, `wiki`, `workshop`, dll). **Jangan hardcode** — router harus
berbasis deteksi `modtype_*`, tipe tak dikenal -> SKIP + lapor "butuh manual".

---

## 6. RENCANA UI/UX (belum dikerjakan)

Menu utama setelah /start:
```
[ Kerjain Tugas ]  [ Cek Log Terakhir ]
[ Setting AI ]     [ Status Sistem ]
```
BUANG: `Scan Tugas Aktif` dan `Auto Submit`.

CATATAN: tombolnya yang dibuang, BUKAN fungsinya. Logika scan tetap dipakai
oleh Watchdog dan oleh `Kerjain Tugas`.

Alur `Kerjain Tugas`:
```
tekan -> "Mau yang mana?"
   [ Full Blind Automatic ]   [ Hybrid ]
   [ Kembali ]
```
Tanpa emoji sama sekali.

---

## 7. INVENTARIS FILE

Core (jalan):
```
config.py            konfigurasi + loader .env
moodle.py            MoodleClient: SSO login, course, aktivitas, detail quiz/assign
solver.py            LLM solve + DOCX + konversi PDF
runner.py            orkestrator: scan_all_pending, process_assignment
notifier.py          watchdog notif tugas baru (dipakai cron)
bot_telegram.py      bot Telegram (UI + setting AI)
```

Launcher cron (di luar project):
```
C:\Users\Hp\AppData\Local\hermes\scripts\vclass_watchdog.py
```

Data & log:
```
state/seen_items.json     daftar item yang sudah pernah dinotif (dedup)
run_log.txt               log aktivitas (dibaca tombol "Cek Log")
watchdog_stderr.log       stderr watchdog (debug)
outputs/hasil_kuis_m01.txt    REKAP 20 soal + jawaban + referensi slide
outputs/trial_tulis_tangan.jpg  uji render handwriting
```

Spec (rencana, belum jadi kode):
```
specs/QUIZ_ENGINE.md      full blind + loop koreksi + state machine
specs/FORUM_HANDLER.md    desain forum + marker
```

File warisan / mungkin sudah tidak perlu:
```
inspect_vclass.py, generate_report.py   -> alat inspeksi awal
sample_submission.docx                  -> contoh submission semester lalu
laporan_scan_vclass.txt                 -> laporan semester lalu
AGENDA_DISKUSI_BESOK.txt                -> agenda lama (sudah lewat)
quiz_solver.py                          -> draft quiz engine (belum pernah tuntas)
```

---

## 8. SAAT MAU LANJUT (checklist 4 pekan lagi)

1. Baca ulang `specs/QUIZ_ENGINE.md` dan `specs/FORUM_HANDLER.md`.
2. Cek apakah forum tugas sudah muncul. Kalau ya -> bangun forum handler.
3. Cek apakah kunci jawaban kuis sudah bisa dibaca (untuk kuis yang sudah
   ditutup, coba `/mod/quiz/review.php?attempt=<id>&cmid=<cmid>`).
4. Cek apakah nilai kuis sudah tampil di `grade/report/user/index.php?id=8`.
5. Kumpulkan daftar tipe aktivitas yang muncul selama 4 pekan (dari
   `run_log.txt` + notif Telegram) -> itu bahan buat router.
6. Baru tentukan: Full Blind seperti apa, Hybrid seperti apa.

Pertanyaan yang masih menggantung (dari diskusi terakhir):
- Self-consistency 3 pass untuk kuis: setuju atau tidak?
- Kalau skor tidak terbaca setelah attempt: berhenti, atau retry buta?
- Blind total, atau ada jeda konfirmasi 1x sebelum finish attempt?
- Forum: bangun sekarang atau tunggu ada objek uji?