# CONTEXT & IMPLEMENTATION BRIEF — V-CLASS AUTOMATION (PUBLIC MULTI-USER EDITION)
**Target Tool:** OpenCode / External Coding AI Agent  
**Host Machine:** Windows 11 (HP Victus), Python 3.13.14 Venv, Git Bash environment  
**Dokumen Referensi Wajib:** `Plan/SECURITY_THREAT_MODEL_PUBLIC.md` & `AGENTS.md`  
**Lokasi Project:** `C:\Users\Hp\Documents\hermesDir\vclass-automation`

---

## 1. MISI & TUJUAN PROJECT
Membuat varian **Public Multi-User** dari sistem otomasi V-Class Gunadarma yang ditargetkan untuk **~30 teman sekelas/kampus (whitelist)**.
* **Interface:** Bot Telegram mandiri (terpisah dari bot Admin).
* **Hosting:** Dijalankan di laptop host via **Cloudflare Tunnel (`cloudflared`)** ke port lokal webhook.
* **Prinsip Utama:** 
  1. **Praktis:** User cukup berinteraksi via Telegram (klik menu, terima hasil).
  2. **Zero Leak:** Tidak ada metadata host/owner (`Hp` / `Raja Azka`) yang bocor ke file tugas.
  3. **Anti-Crash:** Menggunakan antrian (FIFO Queue) agar laptop host tidak hang/overload.
  4. **Paranoid Security:** Memblokir seluruh celah payload (RCE, LFI, Prompt Injection, Webhook Spoofing).

---

## 2. ARSITEKTUR EKSISTING (CORE YANG DAPAT DIGUNAKAN KEMBALI)
Engine backend V-Class di repo ini **sudah 100% teruji live** di portal Moodle Gunadarma. Modul-modul yang bisa di-reuse atau dibungkus (wrap):

1. **`moodle.py` (`MoodleClient`)**:
   - Autentikasi Headless SSO Microsoft 365 (`/auth/oauth2/login.php?id=2`).
   - Discovery course & aktivitas via AJAX Web Service (`core_course_get_enrolled_courses_by_timeline_classification`).
   - Parser state machine kuis, penugasan, dan form submission.
   - *Catatan Adaptasi:* Saat ini `MoodleClient` mengambil kredensial dari `config.py` (`.env`). Untuk multi-user, jadikan kredensial bersifat parameter: `MoodleClient(username=..., password=...)` atau passing session terisolasi.

2. **`quiz_solver.py` (`QuizSolver`)**:
   - Engine kuis otonom: `SectionRAGLoader` (download slide PPTX/PDF materi, ekstrak ke memori, auto-delete).
   - `DeadlineBudgeter`: Pembeda kuis $\le 15$ menit (fast single-pass) vs $> 15$ menit (3-pass self-consistency).
   - State machine navigasi Moodle quiz: `startattempt` $\rightarrow$ `processattempt` $\rightarrow$ `summary` $\rightarrow$ `finishattempt=1`.

3. **`solver.py` & `colab_exporter.py`**:
   - Penyelesaian assignment dokumen (`.docx` & konversi `.pdf`).
   - Eksekusi lokal Jupyter Notebook (Ide 2) dengan styling Google Colab dan header/footer Drive autentik.

4. **`forum_handler.py` (`ForumHandler`)**:
   - Filter forum pengumuman vs diskusi, generate tanggapan via LLM, submit ke `post.php`.

---

## 3. YANG HARUS DIBUAT BARU (KOMPONEN PUBLIC)

```text
vclass-public/ (Folder Baru / Namespace Baru)
├── bot_public.py             # Telegram Bot Webhook & Handler Multi-User
├── database.py               # SQLite Schema: users, queue, audit_logs, invite_codes
├── queue_worker.py           # Background Single-Worker Queue (Anti-Crash)
├── security_sanitizer.py     # Regex input validator & Path traversal guard
├── metadata_stripper.py      # Docx & PDF core properties normalizer
├── cloudflare_ai_client.py   # Wrapper LLM via Cloudflare AI Gateway (Prompt Caching)
└── config_public.py          # Konfigurasi khusus bot public
```

---

## 4. PERSYARATAN TEKNIS & KEAMANAN MUTLAK (SECURITY CONTRACT)

OpenCode **WAJIB** mematuhi seluruh batasan ini tanpa kompromi:

### A. Sanitasi Input & Larangan Shell
1. **Dilarang keras menggunakan `shell=True`** pada `subprocess`.
2. Validasi seluruh input user:
   - NPM: `re.match(r'^\d{8}$', npm)` $\rightarrow$ jika gagal, tolak seketika.
   - Nama Mahasiswa: `re.match(r'^[a-zA-Z\s\.,\'-]{2,100}$', name)`.
   - Tolak semua karakter kontrol shell: `;`, `&`, `|`, `` ` ``, `$`, `\n`, `\r`.

### B. Proteksi File & Path Traversal Guard
1. Dilarang menggabungkan path menggunakan raw string concatenation.
2. Gunakan `pathlib.Path`:
   ```python
   safe_filename = re.sub(r'[^a-zA-Z0-9_\-\.]', '', raw_filename)
   target_path = (JOB_SANDBOX_DIR / safe_filename).resolve()
   if not target_path.is_relative_to(JOB_SANDBOX_DIR):
       raise SecurityException("Path traversal attempt blocked.")
   ```
3. Folder kerja per-tugas wajib berbasis UUID:
   `D:\_vclass_public_work\jobs\{uuid4()}\`
   Wajib dibungkus blok `try ... finally: shutil.rmtree(job_dir, ignore_errors=True)`.

### C. Pembersihan Metadata Dokumen (Anti-Leak Host)
Sebelum file `.docx` atau `.pdf` diserahkan ke user atau disubmit ke V-Class:
1. **DOCX:**
   ```python
   doc.core_properties.author = student_fullname
   doc.core_properties.last_modified_by = student_fullname
   doc.core_properties.company = "Universitas Gunadarma"
   doc.core_properties.comments = ""
   ```
2. **PDF:**
   Hapus semua metadata generator (`Creator`, `Producer`) atau overwrite dengan data identitas mahasiswa masing-masing. Hilangkan URI lokal `file:///C:/...`.

### D. Single-Worker FIFO Queue & Concurrency Guard
1. Laptop host memiliki RAM 16GB dan CPU i5-13420H. Menjalankan 2+ Playwright/Chromium bersamaan akan membuat host hang.
2. Bot Telegram hanya bertindak sebagai antarmuka input dan mendaftarkan task ke DB queue.
3. Hanya ada **1 thread worker background** yang memproses tugas satu per satu.
4. User di Telegram diberikan notifikasi antrian: `"Permintaan Anda di antrian #2. Harap tunggu..."`.

### E. Human Jittering (Anti-WAF Gunadarma)
1. Setiap navigasi halaman atau HTTP request ke Moodle diberi delay acak:
   `time.sleep(random.uniform(2.5, 5.5))`
2. Mencegah IP Indihome host terdeteksi sebagai scraping bot massal oleh NOC kampus.

### F. Telegram Webhook Verification via Cloudflare Tunnel
1. Webhook listener lokal (FastAPI / aiohttp / python-telegram-bot webhook) memverifikasi header:
   `X-Telegram-Bot-Api-Secret-Token == CONFIG_SECRET_TOKEN`
2. Request tanpa header yang cocok langsung di-drop dengan HTTP 403.

### G. Cloudflare AI Gateway Integration
1. Endpoint API LLM diarahkan ke Cloudflare AI Gateway:
   `https://gateway.ai.cloudflare.com/v1/{account_id}/{gateway_name}/openai`
2. Fitur Cache Aktif: Soal kuis yang identik antar-mahasiswa akan otomatis dilayani dari cache Cloudflare tanpa memotong saldo/kuota API.

### H. Browser Impersonation via `curl_cffi` (Anti-TLS/JA3 Fingerprinting)
Gunakan `curl_cffi.requests` sebagai pengganti `requests` standar:
```python
from curl_cffi import requests
session = requests.Session(impersonate="chrome124")
```
Mencegah firewall kampus mendeteksi Python SSL handshake dan memastikan request berjalan via HTTP/2 murni seperti Google Chrome asli.

### I. Moodle Reading Delay State Machine (Anti-Audit Log Trap)
Saat mengerjakan kuis, dilarang submit instan. Simulasikan jeda baca manusia:
```python
delay = max(6.0, len(question_text) * 0.12) + random.uniform(2.0, 5.0)
time.sleep(delay)
```
Dan wajib panggil `GET attempt.php?page=X` sebelum mengirim jawaban agar event `attempt_viewed` tercatat di log kampus.

### J. SQLite WAL Mode & Concurrency Lock
Untuk mencegah error fatal `database is locked` saat banyak user berinteraksi:
```python
cursor.execute("PRAGMA journal_mode = WAL;")
cursor.execute("PRAGMA busy_timeout = 5000;")
```
Serta bungkus seluruh transaksi tulis SQLite dengan `asyncio.Lock()`.

### K. SOP Antisipasi & Audit Mandiri Out-of-Band (Jika Terjadi Pelanggaran/Compromise)
PENTING: Jangan mengandalkan pengecekan AI agent jika sistem dicurigai telah ditembus oleh payload jahat (karena penyerang dengan hak akses user dapat memanipulasi file log, memalsukan output, atau mengubah script inspeksi).
Langkah antisipasi audit mandiri yang wajib disediakan dan diinstruksikan kepada admin:
1. **Network Outbound Audit (Deteksi Reverse Shell / C2 Beacon):**
   - Jalankan `netstat -ano | findstr ESTABLISHED` atau gunakan Microsoft Sysinternals **TCPView**.
   - Audit proses: pastikan tidak ada `python.exe`, `powershell.exe`, atau `cmd.exe` yang memiliki koneksi `ESTABLISHED` ke IP publik mencurigakan selain IP resmi Telegram (`149.154.xxx.xxx`) dan endpoint Cloudflare.
2. **Process Hierarchy & Tree Audit (Deteksi Child Process Liar):**
   - Gunakan Microsoft Sysinternals **Process Explorer**.
   - Pantau pohon proses `python.exe` milik bot. Red flag mutlak jika di bawah `python.exe` terdapat child process: `cmd.exe`, `powershell.exe`, `conhost.exe`, `wscript.exe`, atau `curl.exe`.
3. **PowerShell Script Block Logging Audit (Event ID 4104):**
   - Buka `eventvwr.msc` -> `Applications and Services Logs` -> `Microsoft` -> `Windows` -> `PowerShell` -> `Operational`.
   - Periksa **Event ID 4104**: Windows merekam isi script mentah dan perintah base64 yang dieksekusi di OS secara independen dari log aplikasi.
4. **Git Repository Integrity Verification:**
   - Jalankan `git status` dan `git diff` untuk mendeteksi perubahan atau injeksi file `.py` liar di luar repositori resmi.
   - Periksa direktori startup Windows (`shell:startup`) dan Task Scheduler (`taskschd.msc`) untuk memastikan tidak ada persistence script yang ditanam.
5. **Emergency Incident Response Procedure (SOP Pemutusan):**
   - Langkah 1: Matikan adapter jaringan / WiFi seketika untuk memutus akses C2 penyerang.
   - Langkah 2: Kill proses tunnel secara paksa (`taskkill /f /im cloudflared.exe`) dan matikan bot (`taskkill /f /im python.exe`).
   - Langkah 3: Lakukan audit disk offline dan rotasi seluruh token (Telegram Bot Token, Cloudflare Tunnel Secret, API Key LLM).

---

## 5. SKEMA DATABASE MINIMAL (SQLITE)

```sql
-- Tabel User Terdaftar (Whitelist Only)
CREATE TABLE users (
    telegram_id INTEGER PRIMARY KEY,
    username TEXT,
    student_npm TEXT UNIQUE,
    student_name TEXT,
    student_class TEXT,
    session_data TEXT, -- JSON terenkripsi (cookies Moodle)
    is_active INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabel Kode Undangan (1 Kode = 1 User)
CREATE TABLE invite_codes (
    code TEXT PRIMARY KEY,
    created_by TEXT,
    used_by_telegram_id INTEGER,
    is_used INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabel Antrian Eksekusi (FIFO Queue)
CREATE TABLE task_queue (
    job_id TEXT PRIMARY KEY, -- UUID
    telegram_id INTEGER,
    task_type TEXT,          -- 'quiz' | 'assign' | 'forum'
    target_id TEXT,          -- course_id / assign_id / quiz_id
    status TEXT,             -- 'queued' | 'processing' | 'done' | 'failed'
    retry_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);
```

---

## 6. LANGKAH IMPLEMENTASI UNTUK OPENCODE (STEP-BY-STEP)

1. **Step 1 — Isolasi Workspace:** Buat folder `vclass_public/` agar tidak merusak kode bot admin yang sedang berjalan normal.
2. **Step 2 — Data & Security Layer:** Buat `database.py` dan `security_sanitizer.py` (validasi regex, path resolve, token auth).
3. **Step 3 — Adapter Moodle Multi-Tenant:** Buat adapter tipis di atas `moodle.py` & `quiz_solver.py` agar menerima instance user dinamis dari database.
4. **Step 4 — FIFO Task Queue & Worker:** Buat `queue_worker.py` dengan single worker loop dan auto-cleanup sandbox folder.
5. **Step 5 — Metadata Cleaner:** Buat fungsi pembersih EXIF, author, dan core properties untuk file DOCX dan PDF.
6. **Step 6 — Telegram Webhook Bot:** Buat `bot_public.py` dengan menu ringkas (Registrasi via Invite Code, Status Antrian, Eksekusi Tugas, Bantuan).
7. **Step 7 — Emergency Circuit Breaker:** Pasang command khusus admin `/panic_stop` untuk memutus worker seketika jika ada anomali.
