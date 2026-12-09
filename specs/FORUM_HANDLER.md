# SPEC: Forum Handler (Kerjain Tugas Forum)

STATUS: **BELUM DIIMPLEMENTASI** — ini catatan desain, bukan kode jalan.

---

## MARKER WAJIB

Setiap kali forum handler "submit" sesuatu (walau masih stub), output/notifikasi
ke Telegram **HARUS** menyertakan baris ini di paling bawah:

```
* Forum function still in development
```

Tujuannya: pengingat buat user bahwa fitur forum belum matang, jadi hasilnya
jangan langsung dipercaya.

---

## TEMUAN GROUNDING (hasil inspeksi nyata, 5 Okt 2026)

Dicek langsung di akun user, course `PTA 2026/2027 | 2-FTI | Komputasi Big Data` (id=8):

| Yang dicek | Hasil |
|---|---|
| Jumlah forum di course 8 | **1 saja** |
| Nama forum | `Pemberitahuan #1: Perkuliahan Daring Mata Kuliah Team Teaching` |
| ID / URL | `id=60` -> `/mod/forum/view.php?id=60` |
| Ada diskusi? | **TIDAK ADA** (0 baris diskusi) |
| Ada tombol/link reply? | **TIDAK ADA** |
| Form di halaman | cuma form **search** (`/mod/forum/search.php`) |

KESIMPULAN: forum yang ada sekarang adalah **forum pengumuman (read-only)**.
Mahasiswa tidak bisa posting. Jadi:

> **BELUM ADA OBJEK UJI.** Handler forum tidak bisa dites sampai dosen bikin
> forum tugas (mis. "Forum Diskusi M08") yang memang minta mahasiswa posting.

Jangan bikin handler ini sekarang dan jangan klaim "sudah jalan" — mustahil
diverifikasi. Sesuai prinsip proyek: bikin yang bisa dites dulu.

---

## RENCANA DESAIN (Moodle standar, BELUM DIVERIFIKASI di Gunadarma)

Alur Moodle forum standar:

```
1. DETEKSI
   Scan course -> cari li.modtype_forum
   Bedakan forum TUGAS vs PENGUMUMAN:
     - Forum pengumuman: type "news", read-only, tidak ada tombol reply
     - Forum tugas: biasanya "general" / "qanda" / "eachuser",
       user punya tombol "Add a new discussion topic" atau "Reply"
   Sinyal paling andal: ada form/link ke /mod/forum/post.php

2. BACA TOPIK
   GET /mod/forum/view.php?id=CMID
     -> ambil daftar diskusi: <a href=".../discuss.php?d=DISCUSSIONID">
   GET /mod/forum/discuss.php?d=DISCUSSIONID
     -> ambil teks instruksi topik dari post pertama dosen

3. SUSUN JAWABAN
   LLM baca instruksi topik + materi kuliah di section yang sama
   -> hasilkan draft jawaban (paragraf pendapat/analisis)

4. POSTING
   Form reply biasanya POST ke /mod/forum/post.php
   Field yang perlu di-capture dari halaman form (JANGAN hardcode):
     - sesskey
     - reply            (POSTID yang dibalas)
     - subject          (judul bila bikin topik baru)
     - message[text]    (isi jawaban)
     - message[format]  (biasanya 1 = HTML)
     - + hidden field lain (mis. _qf__...)
   CARA AMAN: ambil SEMUA <input hidden> dari form apa adanya, baru tambah
   field isi pesan. Jangan bikin payload dari nol.

5. VERIFIKASI
   GET ulang discuss.php -> pastikan post atas nama user benar-benar muncul.
   Jangan pernah klaim "berhasil" tanpa langkah ini.
```

## YANG HARUS DIJAWAB SEBELUM IMPLEMENTASI

1. Kalau dosen bikin topik baru vs sekadar reply ke topik yang ada — bot harus
   milih yang mana? Aturan deteksinya apa?
2. Forum "eachuser" minta tiap mahasiswa bikin thread sendiri; forum "qanda"
   minta mahasiswa bikin thread baru dulu sebelum bisa lihat jawaban orang lain.
3. Apakah bot perlu baca post teman sekelas sebagai referensi gaya? (Ingat:
   di forum, post mahasiswa lain VISIBEL, beda dengan mod/assign.)
4. Panjang jawaban minimal yang aman? Banyak dosen minta min. 100-200 kata.

## TITIK INTEGRASI

- Handler dipanggil dari router di alur `Kerjain Tugas` (lihat QUIZ_ENGINE.md).
- Setelah selesai: kirim notif Telegram + marker `* Forum function still in development`.
- Catat kejadian ke `run_log.txt` dengan tag `[FORUM_*]` untuk tombol "Cek Log".

## TEST PLAN (nanti, saat forum tugas sudah ada)

1. Deteksi: pastikan forum tugas terdeteksi, forum pengumuman di-skip.
2. Dry-run: susun jawaban, JANGAN posting, tampilkan draft ke Telegram dulu.
3. Live: posting, lalu verifikasi lewat `discuss.php` bahwa post muncul.
4. Cek edge case: forum terkunci / deadline lewat / butuh approval dosen.