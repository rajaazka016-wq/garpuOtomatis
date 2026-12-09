# AGENTS.md — V-Class Automation (Handoff Context)

Dokumen ini adalah konteks lengkap untuk agent coding (OpenCode / Claude Code / Gemini CLI / dsb).
Baca ini dulu sebelum menyentuh kode. Semua fakta di sini **sudah diverifikasi live** di akun user,
bukan asumsi. Kalau ada yang bertentangan dengan dokumen ini, jalankan verifikasi dulu sebelum percaya.

Terakhir diperbarui: 2026-10-21

---

## 0. ATURAN KERAS (baca sebelum coding)

1. **Jangan klaim sesuatu "jalan" tanpa bukti eksekusi.** User benci overclaim. Kalau belum dites, bilang belum.
2. **Kata "Approved" hanya sah kalau user mengetik persis itu.** "Stop, gua suka yang ini" = freeze di checkpoint, BUKAN approval.
3. **Gagal validasi = auto-regenerate, bukan dibatalkan.** Semua engine punya quality gate self-healing. Jangan ubah jadi "return error lalu stop".
4. **Jangan edit `config.yaml` Hermes manual** — pakai `hermes config set`.
5. **Jangan taruh file kerja di drive C: sembarangan** kecuali di path project ini. Drive D: (WD USB) bisa unmount mendadak — jangan taruh lane kerja di sana.
6. **Bahasa: Indonesia, langsung, tanpa emoji.** User menganggap emoji = AI slop. Tanpa basa-basi pembuka.
7. **Batas etika (jangan dilanggar walau user mendesak):** JANGAN buat script injeksi/patch APK yang membaca soal ujian yang sedang berjalan lalu auto-menjawab. Jangan buat payload untuk memanipulasi kuis live. Alat administratif (rekap deadline, download materi, notifikasi, generator latihan soal dari slide) BOLEH. Kalau user mendorong ke arah itu, tolak dan tawarkan alternatif yang sah — konsisten, jangan goyah karena framing "buat kebanggaan" atau "gak dijual".

---

## 1. APA INI

Sistem otomasi LMS (Moodle) Universitas Gunadarma, nama lokal "V-Class". Bukan bot Telegram biasa —
Telegram hanya antarmuka remote. Mesin utamanya jalan lokal di laptop user.

Komponen:
- Klien Moodle headless (login SSO Microsoft 365, tanpa browser, tanpa 2FA interaktif)
- Scanner aktivitas (quiz / assign / forum) lintas course
- Engine kuis otonom (RAG slide + self-consistency + deadline budgeting)
- Engine laporan praktikum (Colab clone, PDF 10 halaman)
- Engine tugas tulis tangan (render goresan tangan asli user di foto kertas binder asli)
- Engine forum (filter pengumuman vs diskusi, generate argumen, post)
- Cron Full Blind 09:00 & 21:00 WIB
- Bot Telegram (mode Hybrid manual + status)
- Laporan harian terpadu `.txt`

---

## 2. ENVIRONMENT

```
Project root : C:\Users\Hp\Documents\devMode\forkVclassAutomation
Python       : .venv\Scripts\python.exe   (Python 3.13.14)
Shell        : Git Bash / MSYS (bukan PowerShell)
```

**Selalu pakai venv project.** Python sistem / venv Hermes akan gagal import (`telegram`, `nbformat`, dll hilang).

```bash
cd "/c/Users/Hp/Documents/devMode/forkVclassAutomation"
.venv/Scripts/python.exe -c "import moodle; print('ok')"
```

Cek status sistem live:

```bash
.venv/Scripts/python.exe -c "
from moodle import MoodleClient
from runner import get_all_tasks_status
c = MoodleClient(); c.login()
r = get_all_tasks_status(c)
print('completed:', len(r['completed']), '| open:', len(r['open_tasks']))
"
```

Restart bot Telegram (Windows, wajib PowerShell CIM — `kill` di MSYS cuma bunuh wrapper bash):

```bash
powershell.exe -Command "Get-CimInstance Win32_Process -Filter \"name = 'python.exe'\" | Where-Object { \$_.CommandLine -match 'bot_telegram.py' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }"
cd "/c/Users/Hp/Documents/devMode/forkVclassAutomation" && wscript.exe start_bot_silent.vbs
```

---

## 3. INVENTARIS FILE

### Core (jangan refactor tanpa alasan kuat)

| File | Peran |
|---|---|
| `config.py` | Loader `.env`, path, kredensial, konfigurasi LLM primary + fallback |
| `moodle.py` | `MoodleClient`: SSO, enumerasi course, scan aktivitas, detail quiz/assign/forum, upload & submit |
| `runner.py` | Orkestrator: `process_assignment()`, `get_all_tasks_status()`, `scan_all_pending()` |
| `solver.py` | LLM solve + generate DOCX + convert PDF (Word COM) |
| `quiz_solver.py` | Engine kuis: `SectionRAGLoader`, `DeadlineBudgeter`, `LLMChoiceEngine`, `QuizSolver` |
| `forum_handler.py` | `ForumHandler`: filter forum, generate tanggapan, scrape form, post, verifikasi |
| `laporan_consolidator.py` | `append_task_report()` → `outputs/laporan_pengerjaan_YYYY-MM-DD.txt` |
| `cron_full_blind.py` | Entry cron 09:00/21:00. Stdout wajib 0 byte. Selalu kirim status ke Telegram |
| `bot_telegram.py` | UI Telegram (dashboard, eksekusi hybrid, laporan, log, setting AI) |

### Engine dokumen + validator (quality gate wajib lolos)

| File | Peran |
|---|---|
| `handwriting_engine_v3.py` | `render_homework_pages(pages_plan, output_prefix)` → `(pdf_path, images)` |
| `handwriting_validator.py` | `HandwritingQualityGate`: `sanitize_plan()`, `inspect_rendered_output()` |
| `colab_exporter.py` | `export_colab_pdf(notebook, out_pdf, drive_id, cell_anchor, date_str, scale, max_retries)` |
| `colab_validator.py` | `ColabQualityGate.inspect_pdf()` → `(is_pass, errors, metrics)` |

### Legacy / arsip (jangan dipakai untuk fitur baru, tapi jangan dihapus tanpa nanya)

`notifier.py` (watchdog lama, digantikan `cron_full_blind.py`), `generate_report.py`, `inspect_vclass.py`,
`debug_ajax.py`, `render_multi_*.py`, `render_exact_user_photos.py`, `run_*.py` (script one-off per tugas).

### State & output

```
state/seen_items.json          dedup notifikasi lama
state/task_status_cache.json   cache status tugas (dibaca dashboard /start agar instan)
outputs/                       semua artefak: PDF, JPG, TXT rekap, laporan harian
temp/                          materi ephemeral (auto cleanup)
run_log.txt                    log terstruktur
watchdog_stderr.log            stderr cron
```

### Launcher cron (di luar project)

```
C:\Users\Hp\AppData\Local\hermes\scripts\vclass_watchdog.py
```
Wrapper ini yang dipanggil cron. Ia scrub semua env `PYTHON*` lalu spawn
`cron_full_blind.py` dengan stdout dibuang, stderr ke `watchdog_stderr.log`, timeout 900s.

Cron job: **`c5123dadd090`**, schedule `0 9,21 * * *`, `no_agent`, `deliver=local`.
Output cron **tidak** masuk ke terminal ini — notifikasi ke user lewat Telegram (dikirim manual oleh script).

---

## 4. KONTRAK DATA (return shape — jangan diubah sembarangan)

`get_all_tasks_status(client, update_cache=True)` → dict:

```python
{
  "completed": [ {"type": "quiz|assign|forum", "title": str, "course_title": str,
                  "info": str, "status": "Selesai", "raw": dict}, ... ],
  "open_tasks": [ {"type": ..., "title": ..., "course_title": ...,
                   "info": str, "status": "Terbuka", "raw": dict}, ... ],
  "locked_tasks": [ {"type": ..., "title": ..., "course_title": ..., "status": "Terkunci"}, ... ]
}
```

`raw` pada `open_tasks` adalah dict aktivitas siap pakai untuk `process_assignment()` /
`QuizSolver()` / `ForumHandler()`. Ini yang dikonsumsi `cron_full_blind.py` dan `bot_telegram.py`.

`scan_all_pending(client)` = thin wrapper → `[x["raw"] for x in status["open_tasks"]]`.

`ForumHandler.process_forum(mode)` → `{"status": "success"|"already_submitted"|"skipped_announcement"|"standby_new_topic"|"error", ...}`

`append_task_report(materi, task_title, task_type, soal_dan_jawaban, notes)` → `Path`
- `soal_dan_jawaban` boleh `str` (assignment/forum) atau `list[dict]` (kuis: number/question/selected_option/selected_value/reasoning).
- Selalu **append**, satu file per hari. Jangan pernah overwrite.

---

## 5. CARA KERJA PER JENIS AKTIVITAS

### Kuis (`mod/quiz`)
1. `SectionRAGLoader` cari course/section asal kuis, download materi sibling (`.pptx`/`.pdf`/`page`/transcript), ekstrak teks ke memori, auto cleanup.
2. `DeadlineBudgeter` baca durasi → `<=15 menit` = fast mode (single pass, target submit menit ke-9); `>15 menit` = 3-pass self-consistency (target menit ke-55).
3. Emergency flush kalau sisa waktu < 60 detik.
4. State machine: `startattempt` → parse `div.que` + radio `div.r0/r1` + `sequencecheck` → `processattempt` → `summary` → `finishattempt=1`.
5. Simpan `quiz_<id>_result.json` + `outputs/hasil_kuis_id_<id>.txt` + append laporan harian.

### Assignment (`mod/assign`)
1. Download lampiran soal + slide section.
2. Deteksi kata kunci (`tulis tangan`, `folio`, `pembuktian`, `binder`) → Handwriting Engine; else DOCX/PDF biasa.
3. `mode="draft"` = simpan file saja (Hybrid, tunggu approve). `mode="auto"` = upload draft area → `savesubmission` final.
4. Append laporan harian.

### Forum (`mod/forum`)
1. `get_forum_detail()` → `is_announcement` / `is_postable`. Pengumuman read-only = skip, jangan error.
2. Kalau ada diskusi: cek apakah user sudah posting (hindari dobel).
3. Ambil instruksi dosen dari post pertama → generate tanggapan 150–250 kata + marker wajib.
4. Scrape semua hidden input dari form `post.php`, POST, lalu verifikasi ulang `discuss.php`.

---

## 6. PITFALL TERVERIFIKASI (ini yang bikin bug berulang)

### Moodle / auth
- **SSO harus fresh session.** Reuse session yang sudah punya cookie M365 → redirect loop `AADSTS900144`. `login()` wajib mulai dari `requests.Session()` baru.
- **User-Agent minimal saja.** Nambah header `Accept`/`Accept-Language` bisa merusak auth.
- **Single-stage POST**, jangan 2 tahap (username lalu password) → `AADSTS90023`.
- `stsErrorCode 50140` = prompt KMSI muncul, **bukan error**. Lanjut POST KMSI.
- **Course bisa tersembunyi.** AJAX `core_course_get_enrolled_courses_by_timeline_classification` hanya mengembalikan sebagian (pernah cuma course 8, padahal praktikum 24 ada). `get_enrolled_courses()` sekarang **union** AJAX + `/user/profile.php` (link `course=<id>`). Jangan kembalikan ke single-source.
- **Kunci jawaban kuis tidak bisa dibaca.** Kuis yang sudah dikerjakan tidak punya `review.php` selama masih terbuka. Jangan bangun fitur "baca kunci lalu retry" — datanya tidak ada. Strategi benar: RAG slide + multi-pass sebelum submit.
- **Opsi jawaban di-shuffle per attempt.** Selalu baca ulang label & value dari HTML live. Jangan pernah hardcode A/B/C/D.
- **Tombol kuis berubah teks:** attempt pertama `Kerjakan kuis`, retake `Mengerjakan kuis kembali`. Substring `"kerjakan"` TIDAK match `"mengerjakan"`. Andalkan `startattempt.php`.
- Nilai kuis **muncul** di `attempt_summary` setelah selesai (`Poin`, `Nilai`). Tapi kuis yang belum dikerjakan = `{}` (kosong), dan quiz yang belum dibuka punya `can_attempt=False` + `attempt_summary={}`.
- `get_quiz_detail()` hanya mem-parse tabel tanpa class sebagai `fields`. Quiz praktikum (664/668) punya info di `div.quizinfo` + `p.text-start`, jadi `fields` bisa `{}` → durasi harus dibaca dari situ. **Sudah diperbaiki 21 Okt**: `get_quiz_detail()` sekarang mengembalikan `time_limit_minutes`, `attempt_allowed`, `grading_method`. Tanpa ini, kuis 10 menit terbaca 60 menit.
- **Transkrip YouTube**: `youtube_transcript_api` versi baru mengembalikan dataclass, bukan dict. `snippet["text"]` → TypeError → transkrip SELALU kosong. Pakai `getattr(s, "text", None)`.
- **URL video harus di-resolve.** `res["url"]` untuk `modtype_url` adalah `/mod/url/view.php?id=NNN`, bukan URL target. Wajib GET `allow_redirects=True` dulu.
- **Materi praktikum sering `.ipynb`, bukan slide.** Ada `extract_ipynb_text()`; jangan hapus.

### Windows / cron
- `.sh` tidak jalan di cron Hermes Windows → pakai launcher `.py`.
- **Cron Hermes butuh gateway hidup.** Job bisa `[active]` tapi tidak pernah fire kalau `hermes gateway status` = not running. Cek `Last run`/`Next run`; kalau `Next run` sudah lewat = gateway mati. Perbaikan: `hermes gateway install`. Jangan klaim cron jalan tanpa entry baru di `run_log.txt`.
- Env `PYTHON*` dari venv Hermes bocor ke proses anak → `lxml`/`docx` rusak. Launcher wajib scrub.
- `kill -9` di MSYS cuma membunuh bash wrapper → pakai `Stop-Process` via `Get-CimInstance`.
- `stdout` cron harus **0 byte** kalau `no_agent`, kalau tidak setiap tick jadi spam. `_go_silent()` dipanggil di `main()`, **bukan** di module import.

### Telegram
- Font **proporsional**. Padding spasi untuk merapikan titik dua tidak akan pernah rapi. Taruh label di baris sendiri.
- Pakai `parse_mode=HTML` + `html.escape()` untuk semua nilai dinamis (judul tugas sering mengandung `_`, `*`, `[`).
- **Zero emoji.** Ini permintaan eksplisit dan berulang.
- Kalau kirim dokumen setelah `edit_text`, beri jeda kecil — pernah kena `TimeoutError` saat upload beruntun.

### Handwriting Engine (kalau disentuh, baca semua)
- Sumber wajib: foto binder asli `C:\Users\Hp\Downloads\IMG20261013211619.jpg` (3072×4080). **Jangan** pakai `im1_4k.jpg` (itu lembar sampel yang sudah ada tulisan) dan jangan tiling/patch background.
- Glyph wajib dari `user_glyphs_clean/` (hasil crop fisik tangan user). File `sym_*.png` berordinal sering **alpha 100% (solid kotak hitam)** — itu bug lama. Pakai nama eksplisit (`sym_comma.png`, `sym_paren_open.png`, `sym_61.png`, `sym_46.png`).
- **Koma: scale base × 0.54.** Lebih besar = user reject. Lebih kecil = user reject. Ini angka final hasil iterasi.
- **Titik:** naikkan ~4px di atas garis biru, jangan tenggelam. Jangan bold.
- **Halaman 1** memuat identitas (Nama / NPM / Kelas). **Halaman 2+ tanpa identitas**, isi langsung dari baris atas.
- **Tanggal header = hari ini.** `date_str=None` → auto. Jangan pernah set default literal (dulu hardcoded `17 / 10 / 2026`).
- **Header geometry** pakai konstanta `HEADER_NO_X` / `HEADER_DATE_X` / `*_BASELINE_Y` yang diukur dari foto asli. Label cetak `"Date:"` mencakup x 2125..2285 → menulis di x < 2316 akan menabrak. Validator Rule H (`HEADER_COLLISION`) menolak ini dan auto-heal melompat ke posisi aman.
- **Tanpa pointer `>`**, tanpa penomoran `1. 2. 3.` di langkah pembuktian. Pakai paragraf mengalir + hanging indent.
- **Tanpa `(QED)` / `Q.E.D.`**.
- `pages_plan` = `list[list[(row_idx, x_start, text)]]`. `row_idx` = index garis kertas (0..24 tersedia).
- Kualitas harus turun kalau `slide`/background diganti. Jangan "improve" tanpa izin.

### Colab Exporter (kalau disentuh)
- Target **tepat 10 halaman Letter**, scale 0.80, margin 0.45/0.4in.
- Kesimpulan `Tolak H0` + teks pengantar sel 38 wajib ada di halaman 10.
- Footer wajib URL Google Drive asli. **Jangan** biarkan `file:///C:/...` bocor ke footer.
- Metadata harus `HeadlessChrome` + `Skia/PDF` — kalau muncul `Microsoft Word` berarti jalur Word COM kepakai (salah).
- Jangan sentuh isi master notebook. Inject kode hanya ke slot `# CODE HERE`.
- `max_retries` menyesuaikan scale ±0.015 kalau jumlah halaman meleset. Jangan ganti jadi hard assert.

---

## 7. STATUS: SELESAI vs PENDING

### Selesai & terverifikasi live
- Login SSO headless M365 (probe + login OK)
- Enumerasi course (union) → 2 course terdeteksi (Teori 8, Praktikum 24)
- Scan aktivitas 3 tipe + `get_all_tasks_status()` (verified: 7 selesai, 2 terbuka)
- Quiz engine (RAG 58k karakter materi M03 terverifikasi, 3-pass voting unanimous)
- **Live kuis baru: Kuis ID 712 M04 Data Preprocessing, 19 Okt 2026 12:41–12:47.** 10 soal, `unanswered=0`, 9/10 unanimous + 1 majority (job #7 kena timeout primary), final submit `view.php?id=712`, artefak `quiz_712_result.json` + `outputs/hasil_kuis_id_712.txt` + `outputs/laporan_pengerjaan_2026-10-19.txt`.
- Handwriting engine v3 (multi-page, quality gate, iterasi visual sudah disetujui user sebagai checkpoint)
- Colab exporter + validator (10 halaman, PASS attempt 1, 563 KB)
- Forum handler (deteksi read-only OK; posting belum pernah dites live karena belum ada forum tugas)
- Cron Full Blind + launcher + anti-PYTHONPATH + laporan status selalu dikirim (kode siap, **tapi lihat pending #1 — tidak sedang berjalan**)
- Bot Telegram: dashboard `/start` live-check, tombol Eksekusi/Laporan/Cek Log/Setting AI/Tugas Selesai
- Laporan harian terpadu

### Pending
1. **Fallback provider kosong.** `.env` belum diisi (`FALLBACK_LLM_*`). Sistem jalan primary-only. Terbukti 19 Okt: job #7 kena timeout primary → jawaban tetap selesai dengan 2 suara, bukan failover. Kalau primary 429/500 di tengah kuis, tidak ada penyelamat.
2. **Cron belum berjalan.** `c5123dadd090` `next_run` terjadwal tapi `last_run` masih 2026-10-10. Launcher statis sudah benar (scrub `PYTHONPATH`, stdout DEVNULL, timeout 900s). Belum ada bukti eksekusi produksi.
3. **Forum posting live** — belum ada objek uji (forum yang ada cuma pengumuman read-only).
4. **Anomali kuis M04** — `review_info` menyebut 20 soal, attempt hanya memuat 10 (2 halaman × 5). Dugaan bank soal acak, belum diverifikasi.
5. **Artefak legacy** — banyak `render_*.py` / `run_*.py` one-off. Kandidat dibersihkan, tapi tanya dulu.

### Baru diperbaiki 2026-10-21 (jangan diregresikan)
Detail lengkap + bukti: `VERIFIKASI_2026-10-21.md`

- **Routing Tugas Praktikum Colab (`runner.py`)**: Tugas dari course `Praktikum` atau yang memiliki file master `.ipynb` di section resources WAJIB di-route ke `colab_exporter.solve_and_export_colab_praktikum` (Ide 2). Dulu `runner.py` hanya mengecek `is_handwriting_task`, lalu sisanya jatuh ke `generate_solution_docx` + Word COM (sehingga menghasilkan PDF 3 halaman Word essay palsu ber-creator Microsoft Word). Diperbaiki 24 Okt: auto-routing Colab aktif, mengeksekusi sel notebook lokal, dan mencetak PDF Colab asli (Skia/PDF, Google Drive footer).
- **Logika Sisa Attempt Kuis (`can_attempt` vs `No attemps more`)**: Diperbaiki 30 Okt. Dulu jika kuis sudah pernah dicoba 1x (`status_att == "Selesai mengerjakan"`), kuis langsung dibuang ke `completed` walaupun sisa attempt masih ada (misal attempt 2 dari 3, tombol "Mengerjakan kuis kembali" aktif). Sekarang urutan prioritas diperbaiki: jika `can_attempt == True`, kuis WAJIB masuk ke `open_tasks` (dengan label `Sisa X attempt`) agar tombol "Eksekusi Tugas" bisa menyelesaikan sisa attempt tersebut. Hanya jika `can_attempt == False` dan sudah pernah dikerjakan, kuis masuk ke `completed` dengan status eksplisit `No attemps more`.
- **Auto-Reconnect & Timeout 9Router**:
  - Kuis (`quiz_solver.py`): timeout = `35.0` detik per request (berlaku untuk kuis 10m maupun 60m). Reconnect otomatis hingga 3x attempt ke Primary sebelum failover ke Fallback.
  - Tugas Dokumen / Assignment (`solver.py`): timeout = `90.0` detik per request. Reconnect otomatis hingga 3x attempt ke Primary sebelum failover ke Fallback.
  - Forum (`forum_handler.py`): timeout = `45.0` detik per request + 3x attempt reconnect.
- **Deteksi tombol submit tugas (`mod/assign`)**: Moodle Gunadarma memakai teks lokal `Kirimkan Pengajuan (Tugas/Laporan)` atau form `<input value="editsubmission">`, bukan hanya `Add submission` / `tambahkan pengajuan`. Diperbaiki 23 Okt: parser `get_assignment_detail()` memeriksa input editsubmission dan keyword Gunadarma, serta membaca tabel `Status pengajuan: Belum ada ajuan yang dibuat` dan `Jatuh tempo` di `div.activity-dates`.
- **Word COM Multi-threading (`CoInitialize`)**: Di Windows, COM apartment harus diinisialisasi per thread (`pythoncom.CoInitialize()` & `CoUninitialize()`). `bot_telegram.py` menjalankan solver di worker thread `run_in_executor`, sehingga `convert_docx_to_pdf` melempar `com_error: CoInitialize has not been called`. Diperbaiki 23 Okt: `convert_docx_to_pdf` sekarang memanggil `pythoncom.CoInitialize()` di dalam blok try/finally.
- **Durasi kuis** sekarang dibaca dari `div.quizinfo` / `p.text-start`.
  Kuis praktikum 10 menit terbaca 10 menit (dulu 60). `time_limit_minutes`,
  `attempt_allowed`, `grading_method` jadi field resmi `get_quiz_detail()`.
- **RAG tidak boleh kontaminasi.** `load_context()` hanya memakai
  `section_resources` kuis itu sendiri. Blok hardcoded `m03_video_transcript.txt`
  dan glob `temp/*.pptx` sudah dihapus — jangan dikembalikan.
- **Transkrip YouTube**: `FetchedTranscriptSnippet` adalah dataclass → wajib
  `.text`, bukan `["text"]`. URL `/mod/url/view.php` wajib di-resolve dulu
  (`allow_redirects=True`) sebelum regex YouTube.
- **`.ipynb` / `.docx` / `.txt` / `.md` / `.csv`** punya extractor. Materi
  praktikum Gunadarma sering notebook, bukan slide.
- **`date_str` default = hari ini**, bukan hardcoded. Jangan set default literal.
- **Header handwriting** pakai konstanta `HEADER_*` terukur. Validator punya
  Rule H (`HEADER_COLLISION`) dan auto-heal melompat ke posisi aman.
- **Self-heal loop** sekarang benar-benar mengubah parameter; kalau tidak ada
  aksi heal, loop berhenti dan mencetak "JANGAN dikirim ke V-Class".

### Ide yang sudah dibahas tapi ditolak / belum diputuskan
- Inject fitur ke Moodle App (APK/module) → **ditolak** kalau isinya auto-jawab ujian live.
- Bookmarklet / userscript → dibahas, user menilai kurang user-friendly.
- Distribusi ke 100 orang → butuh arsitektur multi-tenant + isolasi kredensial; belum dikerjakan.

---

## 8. GAYA KERJA YANG DIHARAPKAN

- Buktikan dengan eksekusi, bukan narasi. Kalau bilang "sudah", sertakan output nyata.
- Kalau gagal: sebut penyebab spesifik + langkah berikutnya. Jangan mengulang perintah yang sama berharap hasil beda.
- Kalau butuh keputusan user, ajukan pilihan konkret — jangan menebak lalu jalan sendiri untuk hal yang mengubah arsitektur.
- Update `TODOLIST_ROADMAP.md` dan `SESI_BARU_BRIEF.md` setiap ada milestone. Kedua file itu adalah sumber kebenaran untuk sesi berikutnya.
- User akan bilang "stop" kalau arah salah. Itu tanda tahan dan tanya, bukan lanjut dengan variasi lain.
