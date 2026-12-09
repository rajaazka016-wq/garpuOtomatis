# REKAP LENGKAP FITUR SISTEM V-CLASS AUTONOMOUS
Lokasi Project: C:\Users\Hp\Documents\hermesDir\vclass-automation
Environment: Windows 11 (HP Victus), Python 3.13.14 (.venv)
Terakhir Diperbarui: 5 November 2026

Dokumen ini merangkum seluruh fitur, modul eksekusi, mekanisme safeguard, dan antarmuka kontrol yang aktif di sistem otomasi V-Class Gunadarma.

================================================================================
1. CORE ARCHITECTURE & AUTHENTICATION (KLIEN MOODLE HEADLESS)
================================================================================
- Microsoft 365 Entra ID SSO Headless:
  Login otomatis ke portal V-Class (id=2) via single-stage POST credential + KMSI tanpa browser GUI dan tanpa interaksi 2FA manual.
- Fresh Session Isolation:
  Setiap sesi login menginisialisasi requests.Session() bersih dengan minimal User-Agent untuk mencegah loop redirect OAuth Microsoft.
- Discovery Lintas Course via AJAX:
  Mengambil daftar course aktif via endpoint core_course_get_enrolled_courses_by_timeline_classification, digabung dengan verifikasi kalender untuk mendeteksi course tersembunyi (misal modul praktikum).
- Dynamic Activity Demarcation:
  Membedakan tipe aktivitas secara presisi: modtype_assign (dokumen), modtype_quiz (kuis pilihan ganda/tabel dropdown), dan modtype_forum (diskusi).

================================================================================
2. AUTONOMOUS ENGINES (PENYELESAIAN TUGAS)
================================================================================
A. KUIS OTONOM (quiz_solver.py)
   - Dynamic Section RAG:
     Otomatis mengunduh materi perkuliahan (.pptx, .pdf, .xlsx, .page, atau transkrip video YouTube) dari section yang sama ke memori sementara (ephemeral) dan langsung membersihkannya pasca submit.
   - Dual Engine Soal (MCQ & Dropdown Match Table):
     Mendukung kuis pilihan ganda standar (radio r0/r1) dan kuis bertipe tabel analitis dosen (tag select / dropdown match table dengan parsing opsi otomatis).
   - Dynamic Deadline Budgeting:
     Deteksi durasi kuis:
     * <= 15 menit (Pre/Post-Test): Fast mode single-pass inference (temperature 0.1).
     * > 15 menit (Kuis Teori): Multi-pass self-consistency voting (temperature 0.2).
     Target submit minimal 1 menit sebelum cutoff waktu. Emergency flush otomatis submit semua jawaban jika sisa waktu < 60 detik.
   - AI Failover & Auto-Reconnect:
     Koneksi ke primary AI (9router/Gemini) dilengkapi auto-reconnect 3x attempt saat terjadi connection error/timeout sebelum fallback ke provider sekunder.

B. LAPORAN PRAKTIKUM COLAB CLONE (colab_exporter.py - Ide 2)
   - Master Notebook Injection:
     Mengambil master notebook (.ipynb) dosen dari materi kuliah, mengisi kode solusi pada sel # CODE HERE, dan menjaga keaslian struktur sel markdown/HTML alert.
   - Eksekusi Kernel Python Lokal:
     Menjalankan notebook secara lokal menggunakan ExecutePreprocessor nbconvert (~2-3 detik) menghasilkan dataframe dan grafik Matplotlib/Seaborn asli.
   - Headless Chrome Print (Skia/PDF):
     Mencetak ke format PDF US Letter dengan styling Colab, margin anti-clipping CSS, dan menyematkan header/footer URL Google Drive otentik (menghilangkan jejak file:/// lokal).
   - Automated Quality Gate:
     Memeriksa integritas PDF sebelum diserahkan: verifikasi total halaman dan output kesimpulan sel akhir.

C. TUGAS TULIS TANGAN BINDER V3 (handwriting_engine_v3.py)
   - Multiply Composite Paper Grain:
     Merender goresan pena tinta biru/hitam ke atas foto asli kertas binder bergaris (blank_paper_4k.jpg) menggunakan metode blending Multiply agar tekstur kertas dan bayangan alami tetap terjaga.
   - Ruled Line Polynomial Tracking:
     Menyesuaikan kemiringan dan kelengkungan garis baris kertas secara matematis (baseline tracking) agar tulisan tidak melayang atau menabrak garis.
   - Struktur Halaman Fleksibel:
     Halaman pertama menyertakan blok identitas mahasiswa (Nama, NPM, Kelas), sedangkan halaman lanjutan otomatis mengalir penuh tanpa pengulangan header identitas.

D. FORUM DISKUSI (forum_handler.py)
   - Smart Announcement Filter:
     Mendeteksi forum pengumuman read-only dan otomatis melewatinya (skip) tanpa memicu error.
   - RAG Response Generator:
     Menyusun argumen diskusi ilmiah berdasarkan rangkuman materi slide section terkait, mengekstrak token form mform1, mengirim postingan, dan memverifikasi keberhasilan submit ke thread.

================================================================================
3. SYSTEM SAFEGUARDS & RELIABILITY GUARDS (PENJAGA INTEGRITAS)
================================================================================
- Pre-Flight RAG Gate:
  Memeriksa ketersediaan materi perkuliahan sebelum kuis dimulai. Jika section kosong (0 bytes), pengerjaan kuis otomatis dibatalkan/ditahan (ABORT) demi melindungi kuota attempt agar tidak terbuang sia-sia.
- High Score Protection Lock (Nilai >= 75):
  Kuis yang sudah pernah dikerjakan dan memperoleh nilai >= 75 atau 100% otomatis dikunci ke kategori Completed (Selesai). Cronjob maupun eksekusi full blind tidak akan mengulang kuis yang sudah bernilai aman.
- Laporan Konsolidasi Harian (outputs/laporan_pengerjaan_YYYY-MM-DD.txt):
  Setiap penugasan, forum, atau kuis yang selesai dikerjakan otomatis dicatat ke satu file rekap harian terpadu lengkap dengan rincian soal, pilihan jawaban, dan alasan penalaran.

================================================================================
4. REMOTE REMEDIATION ENGINE (PERBAIKAN MANDIRI VIA HERMES)
================================================================================
- Tombol [ Fix via Hermes ] di Telegram:
  Menyediakan jembatan kendali jarak jauh (remote remediation). Saat bot mengalami kendala pada kuis baru atau materi yang belum terpetakan, user cukup menekan satu tombol dari HP.
- Background Autonomous Healing:
  Bot secara otomatis mengekstrak 5 baris error terakhir dari run_log.txt, lalu memanggil hermes.exe chat di background laptop untuk membaca kode sumber, menganalisis akar masalah, melakukan penyesuaian kode, dan menyimpan laporan tindakan ke hermes_fix_output.txt.

================================================================================
5. USER INTERFACE & TELEGRAM CONTROLLER (bot_telegram.py)
================================================================================
- Zero-Emoji Clean Terminal Style:
  Seluruh pesan bot bebas dari emoji AI slop, menggunakan label mandiri dan pembatas garis tegas yang rapi serta anti-mencong di layar HP.
- 3-Baris Live Progress Bubble:
  Selama pengerjaan tugas, pesan Telegram diperbarui secara real-time dengan format:
  [Tugas / Matkul] | [Tipe Tugas]
  [Status Proses Berjalan]
  [Status Eksekusi: dalam proses / reconnecting / berhasil]
- Menu Interaktif:
  * [ Eksekusi Tugas ]: Eksekusi otonom seluruh tugas terbuka secara berurutan.
  * [ Laporan Hari Ini ]: Mengunduh file laporan harian .txt langsung ke chat.
  * [ Status Log ]: Menampilkan 12 baris log diagnosa sistem terakhir dan tombol perbaikan Hermes.
  * [ Setting AI ]: Konfigurasi API Key, Model, dan Base URL untuk Primary serta Fallback.
  * [ Tugas Selesai ]: Menampilkan rekap tugas yang sudah tuntas dikerjakan beserta nilainya.

================================================================================
6. SCHEDULED EXECUTION (CRONJOB FULL BLIND)
================================================================================
- Jadwal Rutin: 09:00 WIB & 21:00 WIB (0 9,21 * * *).
- Prinsip Zero-Stdout: Script berjalan senyap tanpa output konsol liar agar cron no_agent tidak mengirim spam, lalu hasil rekapitulasi dikirim langsung ke chat Telegram user.
