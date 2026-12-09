# V-CLASS AUTOMATION — STATE & REKAP KESIAPAN SESI BARU
Tanggal Update: 14 Oktober 2026
Revisi terakhir: 21 Oktober 2026 (lihat blok UPDATE 21 OKT di bawah — beberapa klaim di body dokumen ini sudah tidak berlaku)
Lokasi Project: C:\Users\Hp\Documents\hermesDir\vclass-automation

================================================================================
0. UPDATE 21 OKT 2026 — BACA INI DULU
================================================================================
- Kuis baru SUDAH dites live: Kuis ID 712 (M04 Data Preprocessing), 19 Okt 12:41-12:47,
  10 soal, 0 unanswered, submit ke view.php?id=712, laporan harian 2026-10-19 terbentuk.
  Jadi item "Live test kuis baru" di AGENTS.md sudah SELESAI.
- CRON TIDAK JALAN: job c5123dadd090 masih [active], tapi Last run 10 Okt 22:24 dan
  gateway Hermes mati ("Gateway is not running"). Klaim "Cron Full Blind aktif" di bawah
  TIDAK berlaku. Perbaikan: `hermes gateway install` lalu buktikan dengan run_log.txt baru.
- FAILOVER BELUM AKTIF: .env hanya FALLBACK_LLM_PROVIDER terisi; BASE_URL/API_KEY/MODEL kosong.
  Klaim "Failover Provider terintegrasi 100%" di bawah = kode ada, runtime belum.
- Sisa tugas terbuka (cache 19 Okt 21:33): Pre-Test (M4) dan Post-Test (M4).

================================================================================
1. ATURAN BARU OPERASIONAL (PERMINTAAN USER)
================================================================================
A. MEKANISME CRONJOB (09:00 & 21:00 WIB)
   - BUKAN cuma pantau/notif lagi.
   - Begitu jam 09:00 atau 21:00 WIB ke-trigger, sistem LANGSUNG EKSEKUSI
     mode "FULL BLIND" (Scan -> Ketemu Tugas/Kuis -> Selesaikan via AI -> Submit Final).

B. MEKANISME HYBRID & REPORTING (MANUAL VIA TELEGRAM)
   - Tombol manual di Telegram Bot (@vclassAnswerAutomaticlyBot) difokuskan
     untuk mode "HYBRID" dan akses laporan:
     [ Eksekusi Tugas ]   -> Scan tugas terbuka & attach tombol aksi eksekusi:
                            • Kuis: [ Kerjakan Kuis Ini Sekarang ] -> AI kerjakan & laporkan hasil
                            • Assignment: [ Approve & Submit ke V-Class ] -> Submit berkas draft
                            • Forum: [ Posting ke Forum ] -> Submit tanggapan
     [ Laporan Hari Ini ] -> Baca & unduh file outputs/laporan_pengerjaan_YYYY-MM-DD.txt langsung di chat
     [ Tugas Selesai ]    -> Rincian live seluruh tugas yang sudah selesai dikerjakan beserta nilainya
   - Format Dashboard /start: 'Vclass Answer Automaticly Panel' yang langsung auto-check V-Class live & membeberkan daftar tugas yang tersedia di bagian 'Tugas:'.
   - UI/UX Telegram 100% Zero Emoji (bersih, minimalis, teks terminal/CLI to the point).

C. FORMAT LAPORAN .TXT SETIAP SELESAI EKSEKUSI (FULL BLIND MAUPUN HYBRID)
   - Setiap pengerjaan selesai, buat laporan berformat .txt.
   - Format wajib:
     1. Tanggal pengerjaan
     2. Tugas dari materi apa (Nama Matkul & Section/Pertemuan)
     3. Soal dan Jawaban lengkap
   - ATURAN KHUSUS MULTI-TASK 1 HARI:
     Jika dalam 1 hari yang sama ada 2 atau lebih tugas yang dikerjakan,
     seluruh laporannya DIGABUNG MENJADI SATU FILE .TXT (di-append / dikonsolidasi),
     jangan dipisah-pisah per tugas!
     Format file harian: outputs/laporan_pengerjaan_YYYY-MM-DD.txt

================================================================================
2. STATUS TEKNIS KOMPONEN TERKINI
================================================================================
- Autentikasi: Headless Microsoft 365 Entra ID SSO (moodle.py) 100% jalan.
- Semester Aktif: PTA 2026/2027 (Course Teori ID: 8, Course Praktikum ID: 24).
- Export Colab Engine (Ide 2 + Quality Gate Validator): colab_exporter.py & colab_validator.py 100% TERKUNCI MATI.
  - Quality Gate Bot aktif: Memvalidasi otomatis setiap hasil print laporan praktikum.
  - Self-Healing Auto-Regenerate: Jika page count != 10 halaman (misal 9 atau 11), sistem OTOMATIS menyesuaikan faktor skala print (0.78 - 0.82) dan re-generate ulang sampai 100% PASS (maks 3 iterasi).
  - Anti-Clipping Guard: Menjamin teks kesimpulan sel 38 ('Tolak H0' dan pengantar) ada utuh di Halaman 10 tanpa teks terbelah.
  - Header & Footer Google Drive asli: URL Drive nyata, no file:/// leak, metadata Skia/HeadlessChrome m155 asli.
  - Format Letter, tabel & markdown 100% left-aligned borderless th 1.5px solid.
- Handwriting MTK (V3 Master + Automated Quality Gate): handwriting_engine_v3.py & handwriting_validator.py TERKUNCI MATI.
  - Quality Gate Bot aktif: Memvalidasi otomatis setiap halaman sebelum disubmit.
  - Self-Healing Auto-Regenerate: Jika terdeteksi identitas nyasar di hal 2+, pointer kaku '>', atau label 'QED', sistem OTOMATIS membersihkan & me-regenerate ulang sampai 100% PASS (maks 3 iterasi).
  - Skala koma (,) terkunci mutlak di scale 0.54.
  - Titik (.) pekat terangkat 4px di atas garis biru (tidak tenggelam).
  - Background wajib IMG20261013211619.jpg (Binder VISION asli), punch hole kiri & footer utuh.
  - Multi-page PDF 300 DPI siap kumpul.
- Deteksi Tugas Otomatis: runner.py otomatis routing ke Handwriting Engine V3 jika
  soal mendeteksi kata kunci tulis tangan / folio / pembuktian / binder.
- AI Provider: Primary 9Router (ag/gemini-3.8-flash-high), Fallback generik via .env/Tele.
- Quiz Engine: quiz_solver.py 100% ENHANCED (Dynamic Section RAG, 3-Pass Voting, Deadline Budgeting 10m/60m, Emergency Flush <60s, Auto Fallback).
- Forum Handler: forum_handler.py 100% IMPLEMENTED (Filter Cerdas, Section RAG, Marker Wajib, Auto Post & Verify).
- Cron Job ID: c5123dadd090 (0 9,21 * * *). Status: SCHEDULED (Full Blind).

================================================================================
3. CHECKLIST EKSEKUSI DI SESI BARU
================================================================================
[x] Ubah script cron runner (vclass_watchdog.py / cron_full_blind.py) agar mengeksekusi
    Full Blind secara otomatis saat trigger jam 09:00 & 21:00 WIB.
[x] Pasang logger consolidator harian: outputs/laporan_pengerjaan_YYYY-MM-DD.txt
    (Tanggal, Tugas dari materi apa, Soal dan Jawaban gabung 1 hari 1 file).
[x] Di bot Telegram, mapping tombol [ Kerjain Tugas (Hybrid) ] -> Mode Hybrid (Review & Approve).
[x] Resume cron job c5123dadd090 setelah logic Full Blind cron terpasang.
