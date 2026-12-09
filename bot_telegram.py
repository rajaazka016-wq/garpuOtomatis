import os
import re
import sys
import logging
import asyncio
import time
from pathlib import Path
from datetime import datetime

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters
)

import config
from moodle import MoodleClient
from handler.solver import (
    extract_text_from_file,
    solve_with_llm,
    generate_solution_docx,
    convert_docx_to_pdf
)

LOG_FILE = config.BASE_DIR / "run_log.txt"
ENV_FILE = config.BASE_DIR / ".env"

# In-memory session state for user input
USER_STATE = {}
TEMP_DATA = {}
ACTIVE_SOLVERS = {}  # quiz_id -> QuizSolver instance (untuk cancel)
CURRENT_ACTIVE_QUIZ = None
PENDING_WIZARD = {}  # user_id -> {'tasks': list, 'idx': int}
REVIEW_MESSAGE_IDS = {}  # user_id -> list of message_ids sent during review

def log_event(level: str, tag: str, message: str, status_code: str = "-"):
    """Write structured diagnostic telemetry to run_log.txt."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_line = f"{timestamp} | {level:<5} | [{tag}] [HTTP: {status_code}] {message}\n"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_line)
    except Exception:
        pass
    print(log_line.strip())

def mask_secret(val: str) -> str:
    """Mask sensitive string like API keys for UI display."""
    if not val:
        return "Belum diset"
    val = val.strip()
    if len(val) <= 8:
        return "****"
    return f"{val[:4]}...{val[-4:]} (Aktif)"

def update_env_variable(key: str, value: str):
    """Safely update or add key in .env file without leaking."""
    if not ENV_FILE.exists():
        ENV_FILE.write_text(f"{key}={value}\n", encoding="utf-8")
        return

    content = ENV_FILE.read_text(encoding="utf-8")
    pattern = rf"^{key}=.*$"
    if re.search(pattern, content, flags=re.MULTILINE):
        new_content = re.sub(pattern, f"{key}={value}", content, flags=re.MULTILINE)
    else:
        new_content = content.rstrip() + f"\n{key}={value}\n"
    ENV_FILE.write_text(new_content, encoding="utf-8")

def is_user_allowed(user_id: int) -> bool:
    allowed = config.TELEGRAM_ALLOWED_USER_ID.strip()
    if not allowed:
        config.TELEGRAM_ALLOWED_USER_ID = str(user_id)
        update_env_variable("TELEGRAM_ALLOWED_USER_ID", str(user_id))
        return True
    return str(user_id) == allowed

def get_completed_tasks_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("Unduh Rekap Semua Tugas (.txt)", callback_data="download_all_completed_txt")
        ],
        [
            InlineKeyboardButton("Kembali", callback_data="menu_main")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_main_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("Eksekusi Tugas", callback_data="run_mode_hybrid")
        ],
        [
            InlineKeyboardButton("Laporan Hari Ini", callback_data="action_report"),
            InlineKeyboardButton("Status Log", callback_data="action_logs")
        ],
        [
            InlineKeyboardButton("Setting AI", callback_data="menu_provider"),
            InlineKeyboardButton("Tugas Selesai", callback_data="action_completed")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_kerjain_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("Mulai Eksekusi (Full Blind)", callback_data="run_mode_full_blind")
        ],
        [
            InlineKeyboardButton("Kembali", callback_data="menu_main")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_provider_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton("Primary: Set Key", callback_data="prov_key"),
            InlineKeyboardButton("Primary: Model", callback_data="prov_model")
        ],
        [
            InlineKeyboardButton("Primary: Base URL", callback_data="prov_baseurl")
        ],
        [
            InlineKeyboardButton("Fallback: Set Key", callback_data="fb_key"),
            InlineKeyboardButton("Fallback: Model", callback_data="fb_model")
        ],
        [
            InlineKeyboardButton("Fallback: Base URL", callback_data="fb_baseurl")
        ],
        [
            InlineKeyboardButton("Kembali", callback_data="menu_main")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def format_provider_line(api_key: str, model: str, base_url: str) -> str:
    if not api_key:
        return "Belum diset (Nonaktif) - | -"
    val = api_key.strip()
    masked = "****" if len(val) <= 8 else f"{val[:4]}...{val[-4:]}"
    m_name = model or "-"
    b_url = base_url or "-"
    return f"{masked} (Aktif) {m_name} | {b_url}"

def build_vclass_panel(gw_status: str, open_tasks: list) -> str:
    p_status = "Aktif" if config.LLM_API_KEY else "Belum diset"
    p_model = config.LLM_MODEL or "-"
    p_url = config.LLM_BASE_URL or "-"

    fb_ready = bool(config.FALLBACK_LLM_API_KEY and config.FALLBACK_LLM_MODEL)
    fb_status = "Aktif" if fb_ready else "Nonaktif"
    fb_model = config.FALLBACK_LLM_MODEL or "-"
    fb_url = config.FALLBACK_LLM_BASE_URL or "-"

    total_open = len(open_tasks) if open_tasks else 0

    lines = [
        "V-CLASS CONTROLLER",
        "──────────────────────────",
        "MAHASISWA",
        f"{config.STUDENT_NAME}",
        f"NPM: {config.STUDENT_NPM} | Kelas: {config.STUDENT_CLASS}",
        "",
        "KONEKSI KAMPUS",
        f"Portal: {config.VCLASS_BASE_URL.replace('https://', '')}",
        f"Status: {gw_status}",
        "",
        "AI ENGINE",
        f"Primary: {p_model} ({p_status})",
        f"Endpoint: {p_url}",
        f"Fallback: {fb_model} ({fb_status})",
        "",
        f"DAFTAR TUGAS TERBUKA ({total_open})",
    ]

    if open_tasks:
        for idx, t in enumerate(open_tasks, 1):
            title = t if isinstance(t, str) else t.get("info", t.get("title", "Tugas"))
            lines.append(f"{idx}. {title}")
    else:
        lines.append("Semua tugas saat ini sudah selesai dikerjakan.")

    lines.append("──────────────────────────")
    lines.append("Pilih aksi:")
    return "\n".join(lines)

async def show_wizard_task(query, user_id: int, client: MoodleClient):
    """Menampilkan 1 kartu tugas aktif secara berurutan (Wizard Pagination)."""
    wizard = PENDING_WIZARD.get(user_id)
    if not wizard or not wizard.get("tasks"):
        PENDING_WIZARD.pop(user_id, None)
        await query.message.reply_text("Tidak ada tugas yang sedang ditinjau.", reply_markup=get_main_keyboard())
        return

    tasks = wizard["tasks"]
    idx = wizard.get("idx", 0)

    if idx >= len(tasks):
        PENDING_WIZARD.pop(user_id, None)
        await query.message.reply_text("Semua kartu tugas telah selesai ditinjau.", reply_markup=get_main_keyboard())
        return

    p = tasks[idx]
    total = len(tasks)
    cur_no = idx + 1
    act_type = p.get("type", "assign")
    title = p.get("title", "Aktivitas V-Class")
    course_title = p.get("course_title", "Mata Kuliah")

    loop = asyncio.get_running_loop()

    # Tombol navigasi bawah
    nav_row = []
    if cur_no < total:
        nav_row.append(InlineKeyboardButton(f"Tugas Berikutnya ({cur_no+1}/{total})", callback_data="wizard_next"))
    nav_row.append(InlineKeyboardButton("Batal / Keluar", callback_data="wizard_cancel"))

    if act_type == "quiz":
        qid = p.get("quiz_id")
        q_detail = client.get_quiz_detail(qid)
        quiz_msg = (
            f"Tugas ({cur_no}/{total}) — Kuis Online\n"
            f"{title}\n\n"
            f"Matkul  : {course_title}\n"
            f"Ketentuan: {q_detail.get('info', 'Metode penilaian: Nilai tertinggi')}\n\n"
            "Silakan pilih aksi:"
        )
        quiz_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("Kerjakan Kuis Ini Sekarang", callback_data=f"run_quiz_{qid}")],
            nav_row
        ])
        log_event("INFO", "QUIZ_WIZARD", f"Quiz {title} shown in wizard ({cur_no}/{total})", "200")
        await query.message.reply_text(quiz_msg, reply_markup=quiz_kb)

    elif act_type == "forum":
        fid = p.get("forum_id")
        from handler.forum_core import ForumHandler
        f_handler = ForumHandler(client, forum_id=fid, section_resources=p.get("section_resources"))
        f_res = await loop.run_in_executor(None, f_handler.process_forum, "draft")
        draft_reply = f_res.get("response_text", "")
        forum_msg = (
            f"Tugas ({cur_no}/{total}) — Diskusi Forum\n"
            f"{title}\n\n"
            f"Matkul  : {course_title}\n\n"
            f"Draft Tanggapan Akademik:\n{draft_reply}"
        )
        forum_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("Posting ke Forum", callback_data=f"post_forum_{fid}")],
            nav_row
        ])
        log_event("INFO", "FORUM_WIZARD", f"Forum {title} shown in wizard ({cur_no}/{total})", "200")
        await query.message.reply_text(forum_msg, reply_markup=forum_kb)

    else:
        # Penugasan Dokumen / Colab / Handwriting
        from handler.runner import process_assignment
        log_event("INFO", "ASSIGN_WIZARD", f"Assignment {title} generating draft ({cur_no}/{total})", "200")
        await loop.run_in_executor(None, process_assignment, client, p, "draft")

        clean_title = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).rstrip()
        base_name = f"{config.STUDENT_NAME}_{config.STUDENT_CLASS}_{clean_title}"
        pdf_path = config.OUTPUT_DIR / f"{base_name}.pdf"
        docx_path = config.OUTPUT_DIR / f"{base_name}.docx"

        cap = (
            f"Tugas ({cur_no}/{total}) — Penugasan Berkas\n"
            f"{title}\n\n"
            f"Matkul  : {course_title}\n\n"
            "Periksa draf di atas. Silakan pilih aksi:"
        )
        approve_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("Approve & Submit ke V-Class", callback_data=f"submit_assign_{p.get('assign_id')}")],
            nav_row
        ])

        if pdf_path.exists():
            await query.message.reply_document(
                document=open(pdf_path, "rb"),
                caption=cap,
                reply_markup=approve_kb
            )
        elif docx_path.exists():
            await query.message.reply_document(
                document=open(docx_path, "rb"),
                caption=cap,
                reply_markup=approve_kb
            )

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_user_allowed(user.id):
        log_event("WARN", "AUTH_GUARD", f"Unauthorized access attempt by user_id {user.id}", "403")
        await update.message.reply_text("Akses ditolak.")
        return

    status_msg = await update.message.reply_text("Memeriksa V-Class & tugas yang tersedia...")

    loop = asyncio.get_running_loop()
    from handler.runner import get_all_tasks_status
    client = MoodleClient()
    try:
        probe = await loop.run_in_executor(None, client.probe_login)
        gw_status = "Online" if probe.get("status_code") == 200 else f"Error ({probe.get('status_code')})"
        await loop.run_in_executor(None, client.login)
        tasks_status = await loop.run_in_executor(None, get_all_tasks_status, client)
        open_tasks = tasks_status["open_tasks"]
    except Exception as e:
        gw_status = "Unknown"
        open_tasks = []

    welcome_text = build_vclass_panel(gw_status, open_tasks)
    await status_msg.edit_text(
        welcome_text,
        reply_markup=get_main_keyboard()
    )

async def text_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_user_allowed(user.id):
        return

    user_id = user.id
    state = USER_STATE.get(user_id)
    if not state:
        return

    raw_text = update.message.text.strip()

    if state == "WAITING_API_KEY":
        try:
            await update.message.delete()
        except Exception:
            pass

        config.LLM_API_KEY = raw_text
        update_env_variable("LLM_API_KEY", raw_text)
        USER_STATE.pop(user_id, None)
        log_event("INFO", "CONFIG", "LLM API Key updated securely", "200")

        msg = (
            "API Key Berhasil Disimpan\n\n"
            "Pesan asli telah dihapus dari chat demi privasi.\n"
            f"Status Key: `{mask_secret(raw_text)}`"
        )
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN, reply_markup=get_provider_keyboard())

    elif state == "WAITING_MODEL":
        config.LLM_MODEL = raw_text
        update_env_variable("LLM_MODEL", raw_text)
        USER_STATE.pop(user_id, None)
        log_event("INFO", "CONFIG", f"Model changed to {raw_text}", "200")

        msg = f"Model AI Berhasil Diubah\nModel aktif sekarang: `{raw_text}`"
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN, reply_markup=get_provider_keyboard())

    elif state == "WAITING_BASE_URL":
        clean_url = raw_text.rstrip("/")
        TEMP_DATA[user_id] = clean_url
        USER_STATE[user_id] = "WAITING_PROVIDER_NAME"

        msg = (
            f"Base URL Terbaca:\n`{clean_url}`\n\n"
            "Beri nama untuk provider ini (contoh: 9router, OpenRouter, Groq, Local LLM):"
        )
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)

    elif state == "WAITING_PROVIDER_NAME":
        prov_name = raw_text.strip()
        base_url = TEMP_DATA.pop(user_id, config.LLM_BASE_URL)
        
        config.LLM_BASE_URL = base_url
        config.LLM_PROVIDER = prov_name
        
        update_env_variable("LLM_BASE_URL", base_url)
        update_env_variable("LLM_PROVIDER", prov_name)
        USER_STATE.pop(user_id, None)
        
        log_event("INFO", "CONFIG", f"Primary Base URL set to {base_url} ({prov_name})", "200")

        msg = (
            "Konfigurasi Primary Berhasil Disimpan!\n\n"
            f"Provider: {prov_name}\n"
            f"Base URL: {base_url}"
        )
        await update.message.reply_text(msg, reply_markup=get_provider_keyboard())

    elif state == "WAITING_FB_API_KEY":
        try:
            await update.message.delete()
        except Exception:
            pass

        config.FALLBACK_LLM_API_KEY = raw_text
        update_env_variable("FALLBACK_LLM_API_KEY", raw_text)
        USER_STATE.pop(user_id, None)
        log_event("INFO", "CONFIG", "Fallback API Key updated securely", "200")

        msg = (
            "API Key Fallback Berhasil Disimpan!\n\n"
            "Pesan asli telah dihapus dari chat demi privasi.\n"
            f"Status Fallback Key: {mask_secret(raw_text)}"
        )
        await update.message.reply_text(msg, reply_markup=get_provider_keyboard())

    elif state == "WAITING_FB_MODEL":
        config.FALLBACK_LLM_MODEL = raw_text
        update_env_variable("FALLBACK_LLM_MODEL", raw_text)
        USER_STATE.pop(user_id, None)
        log_event("INFO", "CONFIG", f"Fallback Model set to {raw_text}", "200")

        msg = f"Model Fallback Berhasil Diubah!\nModel aktif: {raw_text}"
        await update.message.reply_text(msg, reply_markup=get_provider_keyboard())

    elif state == "WAITING_FB_BASE_URL":
        clean_url = raw_text.rstrip("/")
        TEMP_DATA[user_id] = clean_url
        USER_STATE[user_id] = "WAITING_FB_PROVIDER_NAME"

        msg = (
            f"Base URL Fallback Terbaca:\n{clean_url}\n\n"
            "Sekarang beri nama untuk fallback provider ini:\n"
            "(contoh: Groq, OpenRouter, OpenAI, Mistral, dll)"
        )
        await update.message.reply_text(msg)

    elif state == "WAITING_FB_PROVIDER_NAME":
        prov_name = raw_text.strip()
        base_url = TEMP_DATA.pop(user_id, config.FALLBACK_LLM_BASE_URL)

        config.FALLBACK_LLM_BASE_URL = base_url
        config.FALLBACK_LLM_PROVIDER = prov_name

        update_env_variable("FALLBACK_LLM_BASE_URL", base_url)
        update_env_variable("FALLBACK_LLM_PROVIDER", prov_name)
        USER_STATE.pop(user_id, None)

        log_event("INFO", "CONFIG", f"Fallback Base URL set to {base_url} ({prov_name})", "200")

        msg = (
            "Konfigurasi Fallback Berhasil Disimpan!\n\n"
            f"Provider Fallback: {prov_name}\n"
            f"Base URL: {base_url}"
        )
        await update.message.reply_text(msg, reply_markup=get_provider_keyboard())

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global CURRENT_ACTIVE_QUIZ
    query = update.callback_query
    await query.answer()

    user = update.effective_user
    if not is_user_allowed(user.id):
        await query.edit_message_text("Akses ditolak.")
        return

    data = query.data

    if data == "menu_main":
        USER_STATE.pop(user.id, None)
        cache_file = config.BASE_DIR / "state" / "task_status_cache.json"
        cached_open = []
        if cache_file.exists():
            try:
                cdata = json.loads(cache_file.read_text(encoding="utf-8"))
                cached_open = cdata.get("open", [])
            except Exception:
                pass
        text = build_vclass_panel("Online", cached_open)
        await query.edit_message_text(text, reply_markup=get_main_keyboard())

    elif data == "action_report":
        today_str = datetime.now().strftime("%Y-%m-%d")
        report_file = config.OUTPUT_DIR / f"laporan_pengerjaan_{today_str}.txt"
        
        # Cari laporan hari ini atau laporan terbaru
        if not report_file.exists():
            all_reports = sorted(config.OUTPUT_DIR.glob("laporan_pengerjaan_*.txt"), key=lambda x: x.stat().st_mtime, reverse=True)
            if all_reports:
                report_file = all_reports[0]
            else:
                report_file = None

        if not report_file or not report_file.exists():
            await query.message.reply_text("Belum ada laporan pengerjaan tugas yang tercatat.", reply_markup=get_main_keyboard())
            return

        content = report_file.read_text(encoding="utf-8", errors="ignore").strip()
        header_info = f"Laporan Pengerjaan ({report_file.name}):\n\n"
        
        if len(content) <= 3200:
            await query.message.reply_text(header_info + content, reply_markup=get_main_keyboard())
        else:
            preview_txt = header_info + content[:2500] + "\n\n... (laporan lengkap terlampir di file dokumen bawah)"
            await query.message.reply_text(preview_txt)
            await query.message.reply_document(
                document=open(report_file, "rb"),
                caption=f"File Laporan Terpadu: {report_file.name}",
                reply_markup=get_main_keyboard()
            )

    elif data == "action_logs":
        log_file = config.BASE_DIR / "run_log.txt"
        if log_file.exists():
            raw_lines = [l.strip() for l in log_file.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
            clean_entries = []
            for l in raw_lines[-30:]:
                # Bersihkan prefix tanggal panjang jika ada
                # Contoh: 2026-11-03 10:11:33,715 [INFO] Colab practicum...
                m = re.search(r'(\d{2}:\d{2}:\d{2})(?:,\d+)?\s*(?:\[([A-Z]+)\]|\|\s*([A-Z]+)\s*\|)\s*(.*)', l)
                if m:
                    t_str = m.group(1)
                    lvl = m.group(2) or m.group(3) or "INFO"
                    base_str = str(config.BASE_DIR)
                    msg = m.group(4).replace(base_str + "\\", "").replace(base_str + "/", "").replace(base_str, "")
                    clean_entries.append(f"[{t_str}] {lvl:<5} | {msg}")
                elif not l.startswith("="):
                    clean_entries.append(l[:100])
            last_lines = "\n".join(clean_entries[-12:]) if clean_entries else "Log masih kosong."
        else:
            last_lines = "Log masih kosong."

        # Cek apakah ada output perbaikan terbaru dari Hermes
        fix_out = config.BASE_DIR / "hermes_fix_output.txt"
        hermes_status = ""
        if fix_out.exists():
            f_lines = [l.strip() for l in fix_out.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
            if f_lines:
                hermes_status = f"\nHASIL PERBAIKAN HERMES TERAKHIR:\n{f_lines[-1][:120]}\n"

        text = (
            "STATUS LOG SISTEM\n"
            "──────────────────────────\n"
            f"{last_lines}\n"
            f"{hermes_status}"
            "──────────────────────────\n"
            "Status: Siap"
        )
        kb_log = InlineKeyboardMarkup([
            [InlineKeyboardButton("Fix via Hermes", callback_data="run_hermes_fix")],
            [InlineKeyboardButton("Kembali", callback_data="menu_main")]
        ])
        await query.message.reply_text(text, reply_markup=kb_log)

    elif data == "run_hermes_fix":
        status_fix = await query.message.reply_text(
            "HERMES AUTO-FIX RUNNER\n"
            "──────────────────────────\n"
            "Status: Memanggil Hermes Agent di background...\n"
            "Menganalisis baris error terakhir di run_log.txt..."
        )
        try:
            loop = asyncio.get_running_loop()
            import subprocess

            log_file = config.BASE_DIR / "run_log.txt"
            recent_err = "Periksa kegagalan terakhir pada pengerjaan tugas/kuis V-Class."
            if log_file.exists():
                err_lines = [l.strip() for l in log_file.read_text(encoding="utf-8", errors="ignore").splitlines() if "ERROR" in l or "FAIL" in l or "Traceback" in l]
                if err_lines:
                    recent_err = "\n".join(err_lines[-5:])

            hermes_prompt = (
                f"Perbaiki masalah berikut pada project V-Class Automation:\n{recent_err}\n\n"
                f"Lokasi project: {config.BASE_DIR}\n"
                "Baca file run_log.txt, temukan akar masalah (misal: RAG context kosong, timeout, atau dependensi), "
                "perbaiki kode sumber terkait, dan verifikasi bahwa sintaksnya valid."
            )

            hermes_bin = r"C:\Users\Hp\AppData\Local\hermes\hermes-agent\venv\Scripts\hermes.exe"
            runner_script = config.BASE_DIR / "run_hermes_fix.py"
            output_txt = config.OUTPUT_DIR / "hermes_fix_latest.txt"

            # Buat runner script yang mengeksekusi Hermes dan menulis output real-time
            runner_script.write_text(
                f'import subprocess, sys\n'
                f'prompt = """{hermes_prompt}"""\n'
                f'cmd = [r"{hermes_bin}", "chat", "-q", prompt]\n'
                f'res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)\n'
                f'with open(r"{output_txt}", "w", encoding="utf-8") as f:\n'
                f'    f.write(res.stdout + "\\n" + res.stderr)\n'
                f'with open(r"{config.BASE_DIR / "hermes_fix_output.txt"}", "w", encoding="utf-8") as f:\n'
                f'    f.write(res.stdout + "\\n" + res.stderr)\n',
                encoding="utf-8"
            )

            # Spawn proses runner
            proc = subprocess.Popen(
                [sys.executable, str(runner_script)],
                cwd=str(config.BASE_DIR),
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )

            # Live Indicator Polling Loop
            indicator_steps = [
                "Hermes sedang membaca error & run_log.txt...",
                "Hermes sedang menganalisis kode sumber...",
                "Hermes sedang menerapkan perbaikan & verifikasi sintaks...",
                "Hermes sedang menyelesaikan perbaikan..."
            ]
            step_idx = 0

            while proc.poll() is None:
                await asyncio.sleep(4)
                step_msg = indicator_steps[step_idx % len(indicator_steps)]
                step_idx += 1
                try:
                    await status_fix.edit_text(
                        "HERMES AUTO-FIX RUNNER\n"
                        "──────────────────────────\n"
                        f"Status: {step_msg}\n"
                        "──────────────────────────\n"
                        "Mohon tunggu, laporan .txt akan otomatis dikirimkan..."
                    )
                except Exception:
                    pass

            # Begitu selesai, ambil hasil dan kirim file .txt
            await status_fix.edit_text(
                "HERMES AUTO-FIX RUNNER\n"
                "──────────────────────────\n"
                "Status: Perbaikan oleh Hermes selesai tuntas!\n"
                "Mengirimkan file laporan hasil perbaikan...",
                reply_markup=get_main_keyboard()
            )

            if output_txt.exists() and output_txt.stat().st_size > 0:
                await query.message.reply_document(
                    document=open(output_txt, "rb"),
                    caption="Laporan Hasil Perbaikan Hermes (.txt)"
                )

        except Exception as err_fix:
            await status_fix.edit_text(f"Gagal memanggil Hermes: {err_fix}", reply_markup=get_main_keyboard())

    elif data == "menu_kerjain":
        USER_STATE.pop(user.id, None)
        text = "Pilih mode pengerjaan:"
        await query.edit_message_text(text, reply_markup=get_kerjain_keyboard())

    elif data == "menu_provider":
        USER_STATE.pop(user.id, None)
        is_fallback_ready = bool(config.FALLBACK_LLM_API_KEY and config.FALLBACK_LLM_BASE_URL and config.FALLBACK_LLM_MODEL)
        status_fb = "Aktif" if is_fallback_ready else "Nonaktif"
        status_p = "Aktif" if config.LLM_API_KEY else "Belum diset"
        text = (
            "PENGATURAN MODEL AI\n"
            "──────────────────────────\n"
            "PRIMARY PROVIDER\n"
            f"Status: {status_p}\n"
            f"Provider: {config.LLM_PROVIDER}\n"
            f"Model: {config.LLM_MODEL}\n"
            f"API Key: {mask_secret(config.LLM_API_KEY)}\n"
            f"Base URL: {config.LLM_BASE_URL or '-'}\n\n"
            "FALLBACK PROVIDER\n"
            f"Status: {status_fb}\n"
            f"Provider: {config.FALLBACK_LLM_PROVIDER}\n"
            f"Model: {config.FALLBACK_LLM_MODEL or '-'}\n"
            f"API Key: {mask_secret(config.FALLBACK_LLM_API_KEY)}\n"
            f"Base URL: {config.FALLBACK_LLM_BASE_URL or '-'}\n"
            "──────────────────────────\n"
            "Pilih konfigurasi:"
        )
        await query.edit_message_text(text, reply_markup=get_provider_keyboard())

    elif data == "prov_key":
        USER_STATE[user.id] = "WAITING_API_KEY"
        text = (
            "Kirimkan API Key Primary:\n\n"
            "Paste API Key di chat ini. Pesan akan langsung dihapus otomatis."
        )
        await query.message.reply_text(text)

    elif data == "prov_model":
        USER_STATE[user.id] = "WAITING_MODEL"
        text = (
            f"Model Primary saat ini: {config.LLM_MODEL}\n\n"
            "Ketik nama model baru (contoh: ag/gemini-3.8-flash-high, openai/gpt-4o-mini):"
        )
        await query.message.reply_text(text)

    elif data == "prov_baseurl":
        USER_STATE[user.id] = "WAITING_BASE_URL"
        text = (
            f"Base URL Primary saat ini: {config.LLM_BASE_URL}\n\n"
            "Ketik endpoint URL baru (contoh: https://9router.com/v1):"
        )
        await query.message.reply_text(text)

    elif data == "fb_key":
        USER_STATE[user.id] = "WAITING_FB_API_KEY"
        text = (
            "Kirimkan API Key Fallback:\n\n"
            "Paste API Key fallback di chat ini (Groq, OpenRouter, OpenAI, dll).\n"
            "Pesan akan langsung dihapus otomatis."
        )
        await query.message.reply_text(text)

    elif data == "fb_model":
        USER_STATE[user.id] = "WAITING_FB_MODEL"
        text = (
            f"Model Fallback saat ini: {config.FALLBACK_LLM_MODEL or '-'}\n\n"
            "Ketik nama model fallback (contoh: llama-3.3-70b-versatile):"
        )
        await query.message.reply_text(text)

    elif data == "fb_baseurl":
        USER_STATE[user.id] = "WAITING_FB_BASE_URL"
        text = (
            f"Base URL Fallback saat ini: {config.FALLBACK_LLM_BASE_URL or '-'}\n\n"
            "Ketik endpoint URL fallback (contoh: https://api.groq.com/openai/v1):"
        )
        await query.message.reply_text(text)

    elif data in ["wizard_cancel", "cancel_all_review"]:
        PENDING_WIZARD.pop(user.id, None)
        log_event("INFO", "REVIEW_CANCEL", f"User {user.id} cancelled review")
        
        # Hapus pesan-pesan kartu review yang sempat dikirim jika ada
        msg_ids = REVIEW_MESSAGE_IDS.pop(user.id, [])
        for mid in msg_ids:
            try:
                await query.message.get_bot().delete_message(chat_id=query.message.chat_id, message_id=mid)
            except Exception:
                pass

        await query.message.reply_text(
            "Eksekusi tugas dibatalkan.\n"
            "Kembali ke menu utama.",
            reply_markup=get_main_keyboard()
        )

    elif data == "wizard_next":
        wizard = PENDING_WIZARD.get(user.id)
        if not wizard:
            await query.message.reply_text("Sesi peninjauan telah berakhir.", reply_markup=get_main_keyboard())
            return
        wizard["idx"] = wizard.get("idx", 0) + 1
        client = MoodleClient()
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, client.login)
        await show_wizard_task(query, user.id, client)

    elif data in ["action_status", "action_completed"]:
        status_msg = await query.message.reply_text("Mengambil daftar tugas yang sudah selesai...")
        try:
            loop = asyncio.get_running_loop()
            from handler.runner import get_all_tasks_status
            client = MoodleClient()
            await loop.run_in_executor(None, client.login)
            tasks_status = await loop.run_in_executor(None, get_all_tasks_status, client)
            completed_list = tasks_status["completed"]

            # 1. Simpan seluruh rekap lengkap ke file .txt (outputs/rekap_semua_tugas_selesai.txt)
            all_txt_path = config.OUTPUT_DIR / "rekap_semua_tugas_selesai.txt"
            all_txt_lines = [
                "======================================================================",
                f"REKAP LENGKAP TUGAS SELESAI — V-CLASS GUNADARMA",
                f"Mahasiswa : {config.STUDENT_NAME} ({config.STUDENT_NPM})",
                f"Kelas     : {config.STUDENT_CLASS}",
                f"Waktu     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} WIB",
                f"Total     : {len(completed_list)} Tugas Tuntas",
                "======================================================================\n"
            ]
            for idx, c_item in enumerate(completed_list, 1):
                c_title = c_item.get("title", "")
                c_course = c_item.get("course_title", "")
                c_status = c_item.get("status", "Selesai")
                c_info = c_item.get("info", "")
                all_txt_lines.append(f"{idx}. [{c_status}] {c_info}")
                if c_course:
                    all_txt_lines.append(f"   Matkul: {c_course}")
            all_txt_lines.append("\n======================================================================")
            all_txt_path.write_text("\n".join(all_txt_lines), encoding="utf-8")

            # 2. Filter tugas 1 pekan terakhir untuk tampilan chat Telegram
            # Ambil item dari modul terbaru (M6/M7) atau kuis/tugas terkini (maks 8 teratas)
            week_items = []
            for item in completed_list:
                info_low = (item.get("info", "") + " " + item.get("title", "")).lower()
                # Prioritaskan aktivitas modul pekan berjalan (M6, M7, kuis statistika yang baru diselesaikan)
                if any(m in info_low for m in ["m6", "m7", "minggu ke-6", "ukuran statistik", "pendahuluan bagian 2", "integral", "matif 3"]):
                    week_items.append(item)

            # Jika filter modul kosong, ambil 7 tugas paling baru yang terdaftar
            if not week_items:
                week_items = completed_list[-7:] if len(completed_list) > 7 else completed_list

            text_lines = [
                "DAFTAR TUGAS SELESAI (1 PEKAN TERAKHIR)",
                "──────────────────────────",
                f"Mahasiswa: {config.STUDENT_NAME}",
                f"NPM: {config.STUDENT_NPM} | Kelas: {config.STUDENT_CLASS}",
                f"Selesai Sepekan : {len(week_items)} Tugas",
                f"Total Kumulatif : {len(completed_list)} Tugas",
                "──────────────────────────",
                "RINCIAN TUGAS SEPEKAN:"
            ]

            for idx, c_item in enumerate(week_items, 1):
                status_lbl = c_item.get("status", "Selesai")
                text_lines.append(f"{idx}. [{status_lbl}] {c_item['info']}")

            text_lines.append("──────────────────────────")
            text_lines.append("Gunakan tombol di bawah untuk mengunduh rekap SEMUA tugas (.txt):")
            text = "\n".join(text_lines)

            await status_msg.edit_text(text, reply_markup=get_completed_tasks_keyboard())
        except Exception as e:
            await status_msg.edit_text(f"Error mengambil daftar tugas selesai: {e}", reply_markup=get_main_keyboard())

    elif data == "download_all_completed_txt":
        all_txt_path = config.OUTPUT_DIR / "rekap_semua_tugas_selesai.txt"
        if all_txt_path.exists():
            await query.message.reply_document(
                document=open(all_txt_path, "rb"),
                caption=f"Rekap Seluruh Tugas Selesai ({config.STUDENT_NAME})"
            )
        else:
            await query.answer("File rekap belum tersedia. Silakan klik menu Tugas Selesai terlebih dahulu.", show_alert=True)

    elif data == "cancel_current_quiz":
        if CURRENT_ACTIVE_QUIZ and CURRENT_ACTIVE_QUIZ in ACTIVE_SOLVERS:
            solver_inst = ACTIVE_SOLVERS[CURRENT_ACTIVE_QUIZ]
            solver_inst.cancel_requested = True
            log_event("WARN", "USER_CANCEL_QUIZ", f"User requested cancel for Quiz {CURRENT_ACTIVE_QUIZ}", "499")
            await query.answer("Pembatalan diproses! Menyelesaikan submit jawaban yang sudah terisi...", show_alert=True)
            await query.message.reply_text(
                "PERINGATAN: EKSEKUSI DIBATALKAN OLEH USER\n"
                "──────────────────────────\n"
                f"Kuis ID : {CURRENT_ACTIVE_QUIZ}\n"
                "Tindakan: Memaksa Early Submit ke V-Class!\n"
                "Semua jawaban yang sempat terjawab sedang diserahkan ke dosen agar tidak kena nilai 0 karena timeout.\n"
                "──────────────────────────",
                reply_markup=get_main_keyboard()
            )
        else:
            await query.answer("Tidak ada kuis yang sedang berjalan aktif untuk dibatalkan.", show_alert=True)

    elif data.startswith("submit_assign_"):
        assign_id = data.replace("submit_assign_", "").strip()
        status_sub = await query.message.reply_text(f"Mengirimkan tugas (ID: {assign_id}) secara final ke V-Class...")
        try:
            loop = asyncio.get_running_loop()
            client = MoodleClient()
            await loop.run_in_executor(None, client.login)

            # Cari file yang sesuai di OUTPUT_DIR
            form_params = await loop.run_in_executor(None, client.get_submission_form_params, assign_id)
            if not form_params:
                await status_sub.edit_text("Gagal mengambil form parameter V-Class.")
                return

            # Cari file PDF atau DOCX yang cocok
            matched_files = list(config.OUTPUT_DIR.glob(f"*{assign_id}*"))
            if not matched_files:
                # Ambil file teranyar
                all_outputs = sorted(
                    [f for f in config.OUTPUT_DIR.glob("*.*") if f.suffix in [".pdf", ".docx"]],
                    key=lambda x: x.stat().st_mtime,
                    reverse=True
                )
                if all_outputs:
                    matched_files = [all_outputs[0]]

            if not matched_files:
                await status_sub.edit_text("File jawaban draft tidak ditemukan di folder outputs.")
                return

            file_to_upload = matched_files[0]
            await loop.run_in_executor(
                None,
                client.upload_draft_file,
                form_params["draft_itemid"],
                file_to_upload,
                form_params["sesskey"],
                form_params["author"]
            )
            sub_ok = await loop.run_in_executor(
                None,
                client.submit_assignment,
                assign_id,
                form_params["sesskey"],
                form_params["draft_itemid"]
            )

            if sub_ok:
                log_event("SUCCESS", "HYBRID_SUBMIT", f"Assignment {assign_id} approved and submitted", "200")
                await status_sub.edit_text(
                    f"BERHASIL! Tugas ID {assign_id} telah diserahkan (submitted) ke dosen di V-Class.",
                    reply_markup=get_main_keyboard()
                )
            else:
                log_event("ERROR", "HYBRID_SUBMIT_FAIL", f"Submit failed for {assign_id}", "500")
                await status_sub.edit_text(
                    f"Gagal saat klik tombol submit V-Class untuk ID {assign_id}.",
                    reply_markup=get_main_keyboard()
                )
        except Exception as err:
            log_event("ERROR", "HYBRID_SUBMIT_EX", f"{type(err).__name__}: {err}", "500")
            await status_sub.edit_text(f"Error: {err}", reply_markup=get_main_keyboard())

    elif data.startswith("run_quiz_"):
        quiz_id = data.replace("run_quiz_", "").strip()
        CURRENT_ACTIVE_QUIZ = quiz_id

        cancel_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("Batalkan & Paksa Submit", callback_data="cancel_current_quiz")]
        ])

        status_quiz = await query.message.reply_text(
            f"Memulai pengerjaan Kuis ID {quiz_id} via AI...\n"
            "Section RAG + Dynamic Budgeting aktif...\n\n"
            "Klik tombol di bawah jika ingin membatalkan & submit jawaban awal:",
            reply_markup=cancel_kb
        )
        try:
            loop = asyncio.get_running_loop()
            from handler.quiz_solver import QuizSolver
            client = MoodleClient()
            await loop.run_in_executor(None, client.login)

            def quiz_step_cb(step_text, exec_status="dalam proses"):
                txt = (
                    f"Kuis ID {quiz_id} | Sedang Dikerjakan\n"
                    "──────────────────────────\n"
                    f"{step_text}\n"
                    f"Status: {exec_status}"
                )
                asyncio.run_coroutine_threadsafe(status_quiz.edit_text(txt, reply_markup=cancel_kb), loop)

            solver = QuizSolver(client, quiz_id=quiz_id, progress_callback=quiz_step_cb)
            ACTIVE_SOLVERS[quiz_id] = solver

            res = await loop.run_in_executor(None, solver.solve_entire_quiz)

            if res.get("status") == "aborted":
                abort_reason = res.get("reason", "Kuis tidak didukung otomatis")
                await status_quiz.edit_text(
                    f"PENGERJAAN KUIS DIBATALKAN OTOMATIS\n"
                    f"──────────────────────────\n"
                    f"Kuis ID : {quiz_id}\n"
                    f"Alasan  : {abort_reason}\n\n"
                    f"Kuis ini mengandung soal esai / uraian manual atau materi tidak tersedia.\n"
                    f"Attempt tidak dikorbankan. Silakan kerjakan manual di V-Class.",
                    reply_markup=get_main_keyboard()
                )
                return

            total_q = res.get("total_answered", 0)
            attempt_id = res.get("attempt_id", "-")
            rev_info = "\n".join(res.get("review_info", []))
            was_cancelled = getattr(solver, "cancel_requested", False)

            status_header = "Kuis Dibatalkan & Disubmit Awal!" if was_cancelled else f"Kuis ID {quiz_id} Selesai Dikerjakan!"
            result_msg = (
                f"{status_header}\n\n"
                f"Total Soal : {total_q} soal\n"
                f"Attempt ID : {attempt_id}\n\n"
                f"Status Attempt:\n{rev_info or 'Selesai mengerjakan & tersubmit.'}"
            )
            await status_quiz.edit_text(result_msg, reply_markup=get_main_keyboard())

            txt_report = config.OUTPUT_DIR / f"hasil_kuis_id_{quiz_id}.txt"
            if txt_report.exists():
                await query.message.reply_document(
                    document=open(txt_report, "rb"),
                    caption=f"Rekap Jawaban Kuis ID {quiz_id}"
                )

            today_str = datetime.now().strftime("%Y-%m-%d")
            today_report = config.OUTPUT_DIR / f"laporan_pengerjaan_{today_str}.txt"
            if today_report.exists():
                await query.message.reply_document(
                    document=open(today_report, "rb"),
                    caption=f"Laporan Pengerjaan Terpadu ({today_str})"
                )

        except Exception as err:
            log_event("ERROR", "QUIZ_EXEC_FAIL", f"Failed solving quiz {quiz_id}: {err}", "500")
            await status_quiz.edit_text(f"Gagal mengerjakan kuis {quiz_id}: {err}", reply_markup=get_main_keyboard())
        finally:
            ACTIVE_SOLVERS.pop(quiz_id, None)
            CURRENT_ACTIVE_QUIZ = None

    elif data.startswith("post_forum_"):
        forum_id = data.replace("post_forum_", "").strip()
        status_forum = await query.message.reply_text(f"Mengirimkan postingan ke Forum ID {forum_id}...")
        try:
            loop = asyncio.get_running_loop()
            from handler.forum_core import ForumHandler
            client = MoodleClient()
            await loop.run_in_executor(None, client.login)

            handler = ForumHandler(client, forum_id=forum_id)
            res = await loop.run_in_executor(None, handler.process_forum, "auto")

            if res.get("status") == "success":
                await status_forum.edit_text(
                    f"Tanggapan forum berhasil diposting!\n\nThread: {res.get('title')}\nStatus: {'Terverifikasi Live di LMS' if res.get('is_verified') else 'Terkirim'}\n\n* Forum function still in development",
                    reply_markup=get_main_keyboard()
                )
            else:
                await status_forum.edit_text(f"Status: {res.get('message', res.get('status'))}", reply_markup=get_main_keyboard())
        except Exception as err:
            await status_forum.edit_text(f"Gagal posting forum: {err}", reply_markup=get_main_keyboard())

    elif data in ["run_mode_full_blind", "run_mode_hybrid"]:
        if not config.LLM_API_KEY:
            await query.message.reply_text(
                "LLM_API_KEY Primary belum diisi.\n\n"
                "Masuk ke menu Setting AI -> Primary: Set API Key terlebih dahulu.",
                reply_markup=get_main_keyboard()
            )
            return

        status_msg = await query.message.reply_text(
            "Memeriksa tugas terbuka di V-Class..."
        )

        try:
            loop = asyncio.get_running_loop()
            from handler.runner import scan_all_pending, process_assignment
            from handler.quiz_solver import QuizSolver
            from handler.forum_core import ForumHandler
            client = MoodleClient()

            probe = await loop.run_in_executor(None, client.probe_login)
            if probe.get("status_code") != 200:
                log_event("ERROR", "GATEWAY_DOWN", f"Cannot run: V-Class returned HTTP {probe.get('status_code')}", str(probe.get("status_code")))
                await status_msg.edit_text(
                    f"Gagal: Gateway V-Class Error {probe.get('status_code')}\n"
                    "Server kampus sedang tidak bisa diakses.",
                    reply_markup=get_main_keyboard()
                )
                return

            await loop.run_in_executor(None, client.login)
            from handler.runner import get_all_tasks_status
            tasks_status = await loop.run_in_executor(None, get_all_tasks_status, client)
            pending = [x["raw"] for x in tasks_status["open_tasks"]]
            completed_list = tasks_status["completed"]

            if not pending:
                text_lines = [
                    "STATUS PENGERJAAN TUGAS",
                    "──────────────────────────",
                    "Semua tugas saat ini sudah selesai dikerjakan.",
                    f"Total Selesai: {len(completed_list)} Tugas",
                    "Tugas Terbuka: 0",
                    "──────────────────────────",
                    "RINCIAN TUGAS TUNTAS:"
                ]
                for idx, c_item in enumerate(completed_list[:15], 1):
                    status_lbl = c_item.get("status", "Selesai")
                    text_lines.append(f"{idx}. [{status_lbl}] {c_item['info']}")
                text_lines.append("──────────────────────────")
                await status_msg.edit_text("\n".join(text_lines), reply_markup=get_main_keyboard())
                return

            # Opsi A: Munculkan seluruh kartu tugas sekaligus + 1 Tombol Batal Global di atas
            REVIEW_MESSAGE_IDS[user.id] = []
            
            global_cancel_kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("Batalkan Semua & Kembali", callback_data="cancel_all_review")]
            ])
            await status_msg.edit_text(
                f"Ditemukan {len(pending)} tugas terbuka.\n"
                "Silakan pilih tugas di bawah untuk dieksekusi, atau batalkan:",
                reply_markup=global_cancel_kb
            )

            for p in pending:
                act_type = p.get("type", "assign")
                title = p.get("title", "Aktivitas V-Class")
                course_title = p.get("course_title", "Mata Kuliah")

                if act_type == "quiz":
                    qid = p.get("quiz_id")
                    q_detail = client.get_quiz_detail(qid)
                    quiz_msg = (
                        f"Deteksi Kuis Online: {title}\n\n"
                        f"Matkul  : {course_title}\n"
                        f"Ketentuan: {q_detail.get('info', 'Metode penilaian: Nilai tertinggi')}\n\n"
                        "Silakan klik tombol di bawah untuk mengeksekusi pengerjaan kuis ini via AI:"
                    )
                    quiz_kb = InlineKeyboardMarkup([
                        [InlineKeyboardButton("Kerjakan Kuis Ini Sekarang", callback_data=f"run_quiz_{qid}")],
                        [InlineKeyboardButton("Lewati", callback_data="cancel_all_review")]
                    ])
                    log_event("INFO", "QUIZ_DETECTED", f"Quiz {title} presented for review.", "200")
                    sent_msg = await query.message.reply_text(quiz_msg, reply_markup=quiz_kb)
                    REVIEW_MESSAGE_IDS[user.id].append(sent_msg.message_id)

                elif act_type == "forum":
                    fid = p.get("forum_id")
                    from handler.forum_core import ForumHandler
                    f_handler = ForumHandler(client, forum_id=fid, section_resources=p.get("section_resources"))
                    f_res = await loop.run_in_executor(None, f_handler.process_forum, "draft")
                    draft_reply = f_res.get("response_text", "")
                    forum_msg = (
                        f"Tugas Diskusi Forum Terdeteksi: {title}\n\n"
                        f"Matkul  : {course_title}\n\n"
                        f"Draft Tanggapan Akademik:\n{draft_reply}"
                    )
                    forum_kb = InlineKeyboardMarkup([
                        [InlineKeyboardButton("Posting ke Forum", callback_data=f"post_forum_{fid}")],
                        [InlineKeyboardButton("Lewati", callback_data="cancel_all_review")]
                    ])
                    log_event("INFO", "FORUM_DRAFT", f"Draft generated for forum {fid}", "200")
                    sent_msg = await query.message.reply_text(forum_msg, reply_markup=forum_kb)
                    REVIEW_MESSAGE_IDS[user.id].append(sent_msg.message_id)

                else:
                    # Penugasan Dokumen / Colab / Handwriting
                    log_event("INFO", "ASSIGN_DETECTED", f"Presenting assignment {title}", "200")
                    from handler.runner import process_assignment
                    await loop.run_in_executor(None, process_assignment, client, p, "draft")

                    clean_title = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).rstrip()
                    base_name = f"{config.STUDENT_NAME}_{config.STUDENT_CLASS}_{clean_title}"
                    pdf_path = config.OUTPUT_DIR / f"{base_name}.pdf"
                    docx_path = config.OUTPUT_DIR / f"{base_name}.docx"

                    cap = (
                        f"Preview Draft: {title}\n\n"
                        f"Matkul  : {course_title}\n\n"
                        "Silakan periksa file di atas. Klik tombol di bawah untuk submit ke V-Class:"
                    )
                    approve_kb = InlineKeyboardMarkup([
                        [InlineKeyboardButton("Approve & Submit ke V-Class", callback_data=f"submit_assign_{p.get('assign_id')}")],
                        [InlineKeyboardButton("Lewati", callback_data="cancel_all_review")]
                    ])

                    if pdf_path.exists():
                        sent_msg = await query.message.reply_document(
                            document=open(pdf_path, "rb"),
                            caption=cap,
                            reply_markup=approve_kb
                        )
                        REVIEW_MESSAGE_IDS[user.id].append(sent_msg.message_id)
                    elif docx_path.exists():
                        sent_msg = await query.message.reply_document(
                            document=open(docx_path, "rb"),
                            caption=cap,
                            reply_markup=approve_kb
                        )
                        REVIEW_MESSAGE_IDS[user.id].append(sent_msg.message_id)

        except Exception as e:
            log_event("ERROR", "SOLVER_FAILED", f"{type(e).__name__}: {str(e)}", "500")
            await status_msg.edit_text(f"Terjadi Error saat eksekusi: {type(e).__name__}: {str(e)}", reply_markup=get_main_keyboard())

def main():
    token = config.TELEGRAM_BOT_TOKEN.strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN is missing!")
        return

    print("Starting Telegram V-Class Bot with Diagnostic Telemetry...")
    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message_handler))

    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
