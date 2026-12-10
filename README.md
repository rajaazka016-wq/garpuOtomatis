# KhususAbri
musa kunyuk

## Versi fork ini (tlemuxk89/garpuOtomatis)

Fork dari rajaazka016-wq/garpuOtomatis. Otomasi V-Class (Moodle) Universitas
Gunadarma: klien Moodle headless dengan login SSO Microsoft 365, scanner
aktivitas (quiz / assignment / forum), engine kuis, engine forum, dan bot
Telegram sebagai antarmuka remote. Detail arsitektur dan aturan kerja ada di
`AGENTS.md`.

### Mode Muse tanpa LLM (default versi ini)

Tidak ada API key LLM dan tidak ada LLM eksternal yang dipanggil. Jawaban
datang langsung dari Muse lewat antrean file:

```env
LLM_PROVIDER=muse
```

Cara pakai antrean jawaban Muse:

1. Kode menulis prompt ke `muse_queue/<id>.json` (id = timestamp + uuid pendek,
   isi prompt, context, dan waktu).
2. Operator (Muse) membaca antrean itu dan menulis jawaban ke
   `muse_answers/<id>.json`.
3. Kode membaca jawaban itu. Kalau jawaban belum ada dalam timeout singkat,
   `MuseAnswerPending` dilempar dengan `queue_id` — jawaban TIDAK dikarang.
4. Fungsi `read_answer(queue_id)` dan `list_pending()` ada di
   `handler/muse_llm.py`.

Provider lama tetap jalan tanpa perubahan jalur: `LLM_PROVIDER=openai_compatible`
(9router/OpenRouter/dll, butuh `LLM_API_KEY`) atau `LLM_PROVIDER=gemini`
(butuh API key). Mode `muse` tidak butuh `LLM_API_KEY`.

### Rust: checker + bot

Sumber Rust ada di `rust/` (tanpa `target/`):

- `rust/vclass_check/` — auto-check V-Class full Rust, mode cek saja.
  Kredensial hanya dari environment (`VCLASS_USERNAME`, `VCLASS_PASSWORD`).
- `rust/vclass_bot/` — bot Telegram full Rust. Token bot dibaca dari stdin
  sekali di awal, tidak disimpan di file.

```bash
cd rust/vclass_check && cargo build --release
cd rust/vclass_bot && cargo build --release
```

Cek live Rust belum terverifikasi; cek live terverifikasi lewat browser
pada 9-10 Des 2026.

### Batas etika

Jangan buat script injeksi/patch APK yang membaca soal ujian yang sedang
berjalan lalu auto-menjawab, dan jangan buat payload untuk memanipulasi kuis
live. Alat administratif (rekap deadline, download materi, notifikasi,
generator latihan soal dari slide) boleh. Lihat `AGENTS.md` bagian 0.
