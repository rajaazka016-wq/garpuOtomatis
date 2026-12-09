"""
V-Class Full Blind Cron Runner (09:00 & 21:00 WIB)
--------------------------------------------------
Dipanggil oleh cron job Hermes (c5123dadd090).
Alur eksekusi:
1. Senyap di stdout (no_agent cron requirement).
2. Login Moodle Gunadarma (Headless Entra ID SSO).
3. Scan seluruh aktivitas pending (quiz & assign) yang masih terbuka / can_attempt / can_submit.
4. Eksekusi FULL BLIND langsung:
   - Jika modtype_quiz: panggil QuizSolver untuk jawab semua soal & final submit attempt.
   - Jika modtype_assign: download soal & materi, solve dengan LLM, generate DOCX/PDF, submit final ke Moodle.
5. Catat hasil setiap eksekusi ke laporan konsolidasi harian:
   outputs/laporan_pengerjaan_YYYY-MM-DD.txt (Format: Waktu, Materi, Soal & Jawaban).
6. Kirim notifikasi ringkasan eksekusi ke Telegram pengguna.
"""

import os
import sys
import time
import html
import logging
import traceback
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import config
import requests
from moodle import MoodleClient
from handler.runner import scan_all_pending, process_assignment, get_all_tasks_status
from handler.quiz_solver import QuizSolver
from laporan_consolidator import append_task_report

LOG_FILE = BASE_DIR / "run_log.txt"


def _go_silent():
    """Wajib untuk cron mode no_agent: buang stdout agar tidak memicu alert cron palsu."""
    targets = [logging.getLogger()]
    for name in list(logging.Logger.manager.loggerDict.keys()):
        targets.append(logging.getLogger(name))
    for lg in targets:
        for h in list(getattr(lg, "handlers", [])):
            if getattr(h, "stream", None) is sys.stdout:
                lg.removeHandler(h)
    try:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass


def log_event(level: str, tag: str, message: str, status_code: str = "-"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{timestamp} | {level:<7} | [{tag}] [HTTP: {status_code}] {message}\n"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def send_telegram(text: str) -> bool:
    token = config.TELEGRAM_BOT_TOKEN.strip()
    chat_id = config.TELEGRAM_ALLOWED_USER_ID.strip()
    if not token or not chat_id:
        log_event("ERROR", "TG_CONFIG", "TELEGRAM_BOT_TOKEN atau ALLOWED_USER_ID kosong", "500")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        r = requests.post(
            url, data={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=20
        )
        if r.status_code == 200:
            return True
        # Plain text fallback
        import re as _re
        plain = html.unescape(_re.sub(r"</?[a-zA-Z][^>]*>", "", text))
        r2 = requests.post(
            url, data={"chat_id": chat_id, "text": plain}, timeout=20
        )
        return r2.status_code == 200
    except Exception as e:
        log_event("ERROR", "TG_EXCEPTION", f"{type(e).__name__}: {e}", "500")
        return False


def run_full_blind():
    _go_silent()
    log_event("INFO", "CRON_BLIND", "Cron Full Blind run started", "INIT")

    client = MoodleClient()
    probe = client.probe_login()
    if probe.get("status_code") != 200:
        log_event("ERROR", "GATEWAY_DOWN", f"V-Class returned HTTP {probe.get('status_code')}", str(probe.get("status_code")))
        send_telegram(
            "<b>[V-Class Cron] Gagal Eksekusi Full Blind</b>\n\n"
            f"Gateway V-Class down (HTTP {probe.get('status_code')}). Server kampus sedang maintenance."
        )
        return

    client.login()
    tasks_status = get_all_tasks_status(client, update_cache=True)
    pending = [x["raw"] for x in tasks_status["open_tasks"]]
    completed_prev = tasks_status["completed"]

    log_event("INFO", "CRON_BLIND_SCAN", f"Found {len(pending)} open item(s), {len(completed_prev)} completed", "200")

    if not pending:
        log_event("INFO", "CRON_BLIND_DONE", "Semua tugas sudah selesai dikerjakan.", "200")
        lines = [
            "<b>V-CLASS CRON — STATUS TUGAS</b>",
            "──────────────────────────",
            f"<b>Waktu:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} WIB",
            "<b>Status:</b> Semua tugas aktif sudah selesai dikerjakan",
            f"<b>Total Selesai:</b> {len(completed_prev)} Tugas",
            "<b>Tugas Terbuka:</b> 0",
            "──────────────────────────",
            "<b>RINCIAN TUGAS TUNTAS:</b>"
        ]
        for idx, c_item in enumerate(completed_prev[:15], 1):
            status_lbl = c_item.get("status", "Selesai")
            lines.append(f"{idx}. [{status_lbl}] {html.escape(c_item['info'])}")
        lines.append("──────────────────────────")
        lines.append("<i>Pengecekan otomatis cron 09:00 & 21:00 WIB</i>")
        send_telegram("\n".join(lines))
        return

    success_items = []
    failed_items = []

    for item in pending:
        act_type = item.get("type", "assign")
        title = item.get("title", "Aktivitas V-Class")
        course_title = item.get("course_title", "Mata Kuliah")

        log_event("INFO", "CRON_EXEC", f"Processing {act_type.upper()}: {title}", "START")

        try:
            if act_type == "quiz":
                qid = item.get("quiz_id")
                # Pada cron, paksa fast mode (single pass) agar tidak kehabisan batas waktu timeout 30 menit
                solver = QuizSolver(client, quiz_id=qid, section_resources=item.get("section_resources"), force_fast_mode=True)
                res = solver.solve_entire_quiz()
                total_q = res.get("total_answered", 0)
                success_items.append(f"[Kuis] {title} ({total_q} soal selesai & submit)")
                log_event("SUCCESS", "CRON_QUIZ_DONE", f"Quiz {qid} submitted successfully", "200")

            elif act_type == "forum":
                fid = item.get("forum_id")
                from handler.forum_core import ForumHandler
                handler = ForumHandler(client, forum_id=fid, section_resources=item.get("section_resources"))
                res = handler.process_forum(mode="auto")
                if res.get("status") == "success":
                    success_items.append(f"[Forum] {title} (Tanggapan terposting)\n* Forum function still in development")
                    log_event("SUCCESS", "CRON_FORUM_DONE", f"Forum {fid} response posted", "200")
                elif res.get("status") == "already_submitted":
                    log_event("INFO", "CRON_FORUM_SKIP", f"Forum {title} sudah pernah direspon", "200")
                elif res.get("status") == "skipped_announcement":
                    log_event("INFO", "CRON_FORUM_SKIP", f"Forum {title} adalah pengumuman read-only", "200")
                elif res.get("status") == "empty_lecturer_prompt":
                    log_event("INFO", "CRON_FORUM_SKIP", f"Forum {title} dilewati: dosen tidak menyertakan pertanyaan/instruksi tugas", "200")
                elif res.get("status") in ["locked_or_expired", "standby_new_topic"]:
                    log_event("INFO", "CRON_FORUM_SKIP", f"Forum {title} dilewati: {res.get('message')}", "200")

            else:
                # Assignment (mode='auto' -> submit final)
                process_assignment(client, item, mode="auto")
                success_items.append(f"[Tugas] {title} (dokumen terunggah & disubmit)")
                log_event("SUCCESS", "CRON_ASSIGN_DONE", f"Assignment {title} submitted", "200")

        except Exception as ex:
            err_msg = f"{type(ex).__name__}: {ex}"
            failed_items.append(f"[{act_type.upper()}] {title} -> {err_msg}")
            log_event("ERROR", "CRON_ITEM_FAIL", f"Failed processing {title}: {err_msg}", "500")

    # Send consolidated summary to Telegram
    today_str = datetime.now().strftime("%Y-%m-%d")
    report_path = BASE_DIR / "outputs" / f"laporan_pengerjaan_{today_str}.txt"

    msg_lines = [
        "<b>EKSEKUSI FULL BLIND V-CLASS SELESAI</b>",
        "──────────────────────────",
        f"<b>Waktu:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} WIB",
    ]

    if success_items:
        msg_lines.append("\n<b>Tugas Baru Diselesaikan:</b>")
        for s in success_items:
            msg_lines.append(f"• [Selesai Dikerjakan] {html.escape(s)}")

    if failed_items:
        msg_lines.append("\n<b>Gagal Dikerjakan:</b>")
        for f in failed_items:
            msg_lines.append(f"• [Gagal] {html.escape(f)}")

    if completed_prev:
        msg_lines.append(f"\n<b>Tugas Selesai Sebelumnya ({len(completed_prev)}):</b>")
        for c_item in completed_prev[:10]:
            status_lbl = c_item.get("status", "Selesai")
            msg_lines.append(f"• [{status_lbl}] {html.escape(c_item['info'])}")

    if report_path.exists():
        msg_lines.append(f"\n<b>Laporan Harian:</b>\n<code>{report_path.name}</code>")

    msg_lines.append("──────────────────────────")
    msg_lines.append("<i>Mode Full Blind otomatis cron 09:00 & 21:00 WIB</i>")

    send_telegram("\n".join(msg_lines))
    log_event("INFO", "CRON_BLIND_SUMMARY", f"Completed with {len(success_items)} ok, {len(failed_items)} failed", "200")


if __name__ == "__main__":
    try:
        run_full_blind()
    except Exception as e:
        log_event("ERROR", "CRON_CRASH", f"{type(e).__name__}: {e}", "500")
        send_telegram(
            "<b>[V-Class Cron] CRASH ERROR</b>\n\n"
            f"<code>{html.escape(str(e))}</code>\n\n"
            f"<pre>{html.escape(traceback.format_exc()[-400:])}</pre>"
        )
