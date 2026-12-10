# Rust — V-Class checker dan bot Telegram

Dua program Rust, sumber saja (tanpa `target/`, tanpa `inbox/`/`outbox/`).

## vclass_check

Auto-check tugas V-Class, full Rust: login SSO Microsoft 365, enumerasi
kursus, scan aktivitas per kursus, output laporan JSON + teks. Mode cek saja,
tidak menjawab kuis, tidak submit tugas, tidak posting forum, tidak pakai
LLM API key.

```bash
cd rust/vclass_check
cargo build --release
VCLASS_USERNAME=... VCLASS_PASSWORD=... ./target/release/vclass_check
```

Kredensial hanya dari environment (`VCLASS_USERNAME`, `VCLASS_PASSWORD`,
opsional `VCLASS_BASE_URL`). Tidak disimpan di file.

## vclass_bot

Bot Telegram V-Class, full Rust: baca laporan terbaru dari
`laporan_latest.json` setiap request (jadi tidak statis), menu tombol inline
dan perintah `/start`, `/cek_tugas`, `/tugas_selesai`, `/laporan`, `/status`,
`/kerjakan`, kirim foto/file tugas ke inbox untuk dikerjakan Muse.

```bash
cd rust/vclass_bot
cargo build --release
./target/release/vclass_bot
# lalu ketik token bot di stdin sekali di awal (token TIDAK disimpan di file)
```

Catatan: beberapa path di `vclass_bot/src/main.rs` masih mengarah ke
lingkungan asal (laporan, `inbox/`, `outbox/`); sesuaikan path itu kalau
dipakai di mesin lain.

## Status verifikasi

Cek live Rust belum terverifikasi. Cek live yang terverifikasi adalah lewat
browser pada 9-10 Des 2026 (login Microsoft SSO, 9 kursus dibuka satu per
satu). Jangan klaim auto-login Rust sudah jalan live sebelum ada bukti
eksekusi dengan kredensial environment.
