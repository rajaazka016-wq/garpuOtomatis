# SPEC: Quiz Engine (Full Blind + Retry Correction)

STATUS: **BELUM DIIMPLEMENTASI** — catatan desain.

---

## BAGIAN 1 — TEMUAN GROUNDING (inspeksi nyata, 5 Okt 2026)

### 1a. Soal & attempt
| Item | Nilai |
|---|---|
| Kuis M01 (id=58) | 20 soal PG, 60 menit, 3x attempt, nilai tertinggi dipakai |
| Kuis M02 (id=348) | 20 soal PG, 60 menit, 3x attempt, **belum pernah dikerjakan** |
| Tombol attempt pertama | `Kerjakan kuis` |
| Tombol attempt ulang | `Mengerjakan kuis kembali` |
| Sinyal andal bisa-attempt | ada form/link ke `mod/quiz/startattempt.php` |

### 1b. **KENDALA BESAR: kunci jawaban TIDAK BISA DIBACA**

Ini hasil cek langsung di kuis yang SUDAH dikerjakan (M01, id=58):

| Yang dicek | Hasil |
|---|---|
| Link `review.php` di halaman kuis | **0 hit — TIDAK ADA** |
| Teks "Tinjau" / "Review" | **0 hit** |
| `attempt=NNN` di HTML | **0 hit** |
| Baris review di tabel `quizreviewsummary` | **TIDAK ADA** |
| Isi tabel ringkasan | cuma: Status, Dimulai, Selesai, Durasi |

Tabel ringkasan percobaan di Moodle standar punya baris "Review" bila opsi
review diaktifkan dosen. **Baris itu tidak ada.** Artinya student tidak bisa
melihat mana jawaban yang salah, apalagi kunci jawabannya (opsi "Review
options" dosen sedang memblokir, minimal selama kuis masih terbuka).

> **Konsekuensi:** rencana awal "suruh AI baca kunci jawaban di Moodle setelah
> salah" **TIDAK BISA DILAKUKAN SEKARANG.** Bukan karena kode, tapi karena
> Moodle-nya sendiri tidak mengirim data itu.

### 1c. Nilai / skor
`/grade/report/user/index.php?id=8` **bisa diakses** (tidak diredirect ke login).
Tabel gradebook terbaca:
- Kuis M01 -> bobot 100,00 %, kolom Nilai = "-", ada link "Analisis nilai"
- Kuis M02 -> bobot 0,00 % "(Kosong)", belum ada nilai
- Nilai akhir -> "-"

Status: halaman nilai **bisa dibuka**, tapi nilai angkanya belum muncul ("-").
Perlu dicek lagi setelah dosen merilis nilai. **Belum bisa diandalkan** sebagai
sumber skor untuk loop koreksi.

---

## BAGIAN 2 — ALUR FULL BLIND AUTOMATIC

```
Auth (Microsoft SSO)
    |
Scan semua course -> kumpulkan aktivitas terbuka
    |
Router berdasarkan jenis (li.modtype_*):
    |-- assign -> download soal + materi -> LLM -> DOCX/PDF -> upload -> submit
    |-- quiz   -> state machine kuis (lihat bagian 4)
    |-- forum  -> lihat FORUM_HANDLER.md (masih stub)
    |-- lainnya-> SKIP + lapor "butuh manual"
    |
Verifikasi: baca ulang halaman, pastikan status berubah jadi Submitted
    |
Rekap hasil ke Telegram
```

Aturan penting: **router berbasis jenis**, jangan hardcode. Tipe baru = tambah
handler baru, alur utama tidak diubah.

---

## BAGIAN 3 — MASALAH RETRY: KENAPA RENCANA AWAL GAGAL

Rencana awal user:
> "setelah salah sekali dan masih ada attempt, suruh AI baca kunci jawaban di
> Moodle atau cari jawaban lain — 'Woi no 6 salah tuh, coba make sure lagi'"

Masalahnya ada 2, dan keduanya harus dijawab jujur:

1. **Kita tidak tahu nomor berapa yang salah.** Tanpa halaman review, tidak ada
   info per-soal. Jadi perintah terarah "no 6 salah" mustahil dibikin.
2. **Kita (mungkin) tidak tahu skornya.** Gradebook masih "-".

Jadi loop koreksi berbasis "baca kunci lalu perbaiki nomor X" **tidak bisa
dibangun sekarang**. Perlu strategi lain.

---

## BAGIAN 4 — RENCANA LOOP KOREKSI (versi yang BISA dibangun)

Rancangan ini tidak butuh kunci jawaban sama sekali.

### 4a. FASE PRA-SUBMIT: Audit sebelum attempt dihabiskan
Ini inti pertahanannya. Jangan langsung submit hasil satu pass.

```
Pass 1: LLM jawab semua soal (temperature rendah)
Pass 2: LLM jawab LAGI secara independen (tanpa lihat pass 1)
Pass 3: LLM jawab LAGI secara independen
    |
Bandingkan jawaban per nomor:
    - 3 pass sepakat      -> kunci jawaban itu (yakin tinggi)
    - 2 dari 3 sama       -> pakai mayoritas (tandai "ragu")
    - 3 pass beda semua   -> tandai "KONFLIK" -> kirim 1 pass audit khusus
    |
Baru submit
```
Nama tekniknya self-consistency. Ini menekan halu TANPA membakar attempt.
Biaya: 3x panggilan LLM per kuis (murah, model flash).

### 4b. FASE PASCA-SUBMIT: Audit agresif pakai prompt "halu"
Kalau attempt masih ada sisa DAN skor terdeteksi kurang:

```
Prompt audit per soal (yang user minta, versi generik):

  "Jawaban yang kamu kasih untuk soal ini: <JAWABAN_KAMU>.
   Salah. Coba periksa ulang dari nol. Baca pertanyaannya sekali lagi
   pelan-pelan, cek apakah kamu HALU, lalu tentukan jawaban final.
   Kalau ternyata jawaban lamamu benar, jelaskan kenapa."

Terapkan ke SEMUA nomor (bukan cuma satu), karena kita tidak tahu yang mana
yang salah.
```

Karena kita tidak bisa lihat jawaban orang lain / kunci, satu-satunya sinyal
"kamu salah" yang jujur adalah: **skor turun/naik dibanding attempt sebelumnya**.
Kalau skor tidak bisa dibaca, loop ini tidak punya umpan balik → **jangan
jalankan buta-buta.**

### 4c. Jalur "baca kunci" — simpan sebagai opsi masa depan
Kalau nanti terbukti halaman `review.php` terbuka (mis. setelah kuis DITUTUP,
karena opsi review Moodle sering diset "after the quiz is closed"), maka:
```
GET /mod/quiz/review.php?attempt=NNN&cmid=CMID
-> parse per soal: benar/salah + jawaban benar
-> kirim daftar koreksi ke attempt berikutnya
```
Belum bisa dipakai sekarang. Cek dulu setelah tanggal tutup kuis.

---

## BAGIAN 5 — STATE MACHINE KUIS (Moodle standar)

```
1. GET  /mod/quiz/view.php?id=CMID
   -> ambil cmid, sesskey, cek tombol attempt
2. POST /mod/quiz/startattempt.php   (fields: cmid, sesskey)
3. GET  /mod/quiz/attempt.php?attempt=NNN&cmid=CMID
   -> parse soal: teks soal + daftar opsi + nama input radio/checkbox
   CATATAN: soal & opsi bisa di-SHUFFLE acak per mahasiswa.
   Jangan pernah mengandalkan urutan A/B/C/D tetap.
4. POST /mod/quiz/processattempt.php (jawaban halaman ini)
   -> lanjut halaman berikutnya sampai habis
5. GET  /mod/quiz/summary.php
6. POST /mod/quiz/processattempt.php (action=finish)
7. GET  /mod/quiz/view.php?id=CMID -> cek status jadi "Selesai mengerjakan"
```

Field wajib di-capture dari form apa adanya per halaman: `sesskey`, `attempt`,
`slot` (nomor urut soal), `seqcheck`, dan hidden field lainnya. Jangan hardcode.

---

## BAGIAN 6 — RISIKO (harus disetujui user)

1. Timer 60 menit jalan begitu `startattempt` dipanggil. Kalau bot nyangkut,
   attempt bisa hangus karena waktu, bukan karena salah jawab.
2. Metode penilaian "Nilai tertinggi" itu menguntungkan: attempt 2/3 tidak
   merusak nilai attempt 1. Jadi retry relatif aman dari sisi nilai.
3. Tapi kalau attempt HABIS dan nilai masih jelek, tidak ada jalan lain.
   Karena itu self-consistency di 4a wajib, bukan opsional.
4. Kuis bisa punya batas waktu buka/tutup. Kuis M02 jendelanya
   "Senin - Minggu / 5 - 11 Oktober 2025" jam 11.30-23.59.
   Bot harus cek jendela ini sebelum mulai.

## BAGIAN 7 — YANG HARUS DIPUTUSKAN USER

1. Blind total, atau ada jeda konfirmasi sebelum `finish attempt`?
2. Self-consistency 3 pass: boleh? (menambah waktu pengerjaan, tapi jauh
   lebih aman)
3. Kalau skor tidak terbaca setelah attempt, retry dijalankan buta atau
   berhenti?
4. Target nilai minimal sebelum berhenti retry (mis. 80)?

## TITIK INTEGRASI
- Dipanggil dari router `Kerjain Tugas` -> mode Full Blind.
- Log tag `[QUIZ_*]` ke `run_log.txt`.
- Notif hasil + ringkasan per nomor (jawaban terpilih + tingkat keyakinan).