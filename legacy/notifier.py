"""
V-Class Watchdog Notifier
--------------------------
Dipanggil oleh cron. Login ke V-Class, scan tugas/kuis yang masih terbuka,
bandingin dengan state sebelumnya, lalu kirim notif Telegram HANYA untuk
item yang BARU muncul.

Prinsip:
- stdout SENGAJA KOSONG saat sukses -> cron (no_agent) jadi senyap, gak spam.
- Semua error dikirim ke Telegram langsung (biar gak gagal senyap).
- Run pertama = seeding (daftar item yang ada sekarang dianggap "sudah diliat",
  biar gak nge-flood notif lama).
"""

import sys
import os
import json
import html
import time
import logging
import traceback
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import config
import requests
from moodle import MoodleClient
from runner import scan_all_pending


def _go_silent():
    """
    Bikin proses ini benar-benar senyap di stdout.

    WAJIB untuk cron mode no_agent: stdout non-kosong dianggap pesan untuk
    dikirim ke user, jadi setiap tick akan jadi spam. Notifikasi user dikirim
    oleh fungsi send_telegram(), bukan lewat stdout.

    Dipanggil dari main(), BUKAN saat import, supaya modul ini tetap bisa
    di-import untuk preview/tes tanpa membunuh stdout pemanggilnya.
    """
    # 1. Buang handler logging yang nulis ke stdout (runner.py memasangnya).
    targets = [logging.getLogger()]
    for name in list(logging.Logger.manager.loggerDict.keys()):
        targets.append(logging.getLogger(name))
    for lg in targets:
        for h in list(getattr(lg, "handlers", [])):
            if getattr(h, "stream", None) is sys.stdout:
                lg.removeHandler(h)

    # 2. Belt & braces: stray print() apa pun dibuang ke /dev/null
    try:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass

STATE_DIR = BASE_DIR / "state"
STATE_FILE = STATE_DIR / "seen_items.json"
LOG_FILE = BASE_DIR / "run_log.txt"


def log_event(level: str, tag: str, message: str, status_code: str = "-"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{timestamp} | {level:<7} | [{tag}] [HTTP: {status_code}] {message}\n"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def send_telegram(text: str) -> bool:
    """Kirim pesan Telegram pakai HTML mode.

    Kenapa HTML, bukan Markdown?
    - Judul tugas sering mengandung '_' / '*' / '[' yang merusak Markdown.
    - HTML aman: kita escape semua isi dinamis lewat html.escape(), dan hanya
      tag <b>/<i> yang kita kontrol sendiri yang dikirim mentah.

    Kalau gagal, penyebab aslinya dicatat ke run_log.txt supaya bisa didebug
    (rate limit 429, chat_id salah, HTML invalid, dsb).
    """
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

        # Diagnostik: kenapa ditolak?
        detail = r.text[:400]
        log_event("ERROR", "TG_SEND_FAIL", f"HTTP {r.status_code}: {detail}", str(r.status_code))

        # 429 = rate limit -> hormati retry_after lalu coba sekali lagi
        retry_after = 0
        try:
            retry_after = int(r.json().get("parameters", {}).get("retry_after", 0))
        except Exception:
            pass
        if retry_after:
            log_event("INFO", "TG_RETRY", f"Rate limit, tunggu {retry_after}s lalu kirim ulang", "429")
            time.sleep(retry_after + 1)
            r = requests.post(
                url, data={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=20
            )
            if r.status_code == 200:
                return True

        # Fallback: kirim polos supaya info tetap sampai walau HTML ditolak
        r = requests.post(
            url, data={"chat_id": chat_id, "text": _strip_tags(text)}, timeout=20
        )
        if r.status_code != 200:
            log_event("ERROR", "TG_SEND_FAIL_PLAIN", f"HTTP {r.status_code}: {r.text[:400]}", str(r.status_code))
        return r.status_code == 200
    except Exception as e:
        log_event("ERROR", "TG_EXCEPTION", f"{type(e).__name__}: {e}", "500")
        return False


def _strip_tags(text: str) -> str:
    """Buang tag HTML sederhana untuk fallback teks polos."""
    import re as _re
    return html.unescape(_re.sub(r"</?[a-zA-Z][^>]*>", "", text))


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {"seen_ids": [], "first_run_done": False}
    return {"seen_ids": [], "first_run_done": False}


def save_state(state: dict):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def build_item_key(item: dict) -> str:
    itype = item.get("type")
    if itype == "quiz":
        return f"quiz_{item.get('quiz_id')}"
    if itype == "forum":
        return f"forum_{item.get('forum_id')}"
    return f"assign_{item.get('assign_id')}"


def scan_items(client) -> list:
    return scan_all_pending(client)


HARI_ID = {
    "Monday": "Senin", "Tuesday": "Selasa", "Wednesday": "Rabu",
    "Thursday": "Kamis", "Friday": "Jumat", "Saturday": "Sabtu", "Sunday": "Minggu",
}
BULAN_ID = {
    "January": "Januari", "February": "Februari", "March": "Maret",
    "April": "April", "May": "Mei", "June": "Juni", "July": "Juli",
    "August": "Agustus", "September": "September", "October": "Oktober",
    "November": "November", "December": "Desember",
}


def format_tanggal_id(text: str) -> str:
    """Ubah tanggal Moodle (Inggris) jadi format Indonesia."""
    if not text:
        return "-"
    out = text
    for en, idn in HARI_ID.items():
        out = out.replace(en, idn)
    for en, idn in BULAN_ID.items():
        out = out.replace(en, idn)
    # "5:30 PM" -> "17:30", "8:00 AM" -> "08:00"
    import re as _re

    def _to24(m):
        h, mi, mer = int(m.group(1)), m.group(2), m.group(3).upper()
        if mer == "PM" and h != 12:
            h += 12
        if mer == "AM" and h == 12:
            h = 0
        return f"{h:02d}:{mi}"

    out = _re.sub(r"(\d{1,2}):(\d{2})\s*(AM|PM)", _to24, out, flags=_re.IGNORECASE)
    return out


LINE = "\u2500" * 26


def _esc(text) -> str:
    """Escape isi dinamis supaya aman di parse_mode HTML Telegram."""
    return html.escape(str(text if text is not None else "-"))


def build_item_fields(it: dict) -> list:
    """Kumpulkan pasangan (label, nilai) untuk satu tugas/kuis.

    Format tampilan: label di baris sendiri, nilainya di baris bawahnya.
    Contoh:
        Tipe:
        [Kuis] Kuis M01: An Overview of Big Data Computing

    CATATAN soal perataan: Telegram memakai font PROPORSIONAL, bukan
    monospace, jadi padding spasi tidak akan pernah bikin titik dua sejajar.
    Karena itu label ditaruh di baris terpisah saja - tidak perlu sejajar.
    """
    itype = it.get("type")
    is_quiz = itype == "quiz"
    is_forum = itype == "forum"
    if is_quiz:
        label = "Kuis"
    elif is_forum:
        label = "Forum"
    else:
        label = "Tugas"
    item_id = it.get("quiz_id") or it.get("forum_id") or it.get("assign_id")

    fields = [
        ("Tipe", f"[{label}] {it.get('title')}"),
        ("Matkul", it.get("course_title")),
    ]

    if is_quiz:
        qd = it.get("quiz_detail") or {}
        f = qd.get("fields") or {}
        fields.append(("Hari/Tgl", format_tanggal_id(f.get("Hari / Tanggal", "-"))))

        pukul = f.get("Pukul", "-")
        durasi = f.get("Durasi", "")
        fields.append(("Pukul", f"{pukul}" + (f" ({durasi})" if durasi else "")))

        bentuk = f.get("Jenis Soal", "")
        kesemp = f.get("Kesempatan menjawab", "")
        extra = " - ".join(x for x in [bentuk, kesemp] if x)
        if extra:
            fields.append(("Bentuk", extra))

        att = qd.get("attempt_summary") or {}
        if att.get("Status"):
            kapan = format_tanggal_id(att.get("Selesai") or att.get("Dimulai", ""))
            fields.append(("Attempt", att.get("Status") + (f" ({kapan})" if kapan else "")))
    elif is_forum:
        fields.append(("Bentuk", "Diskusi Forum"))
        fields.append(("Status", "Forum Terbuka"))
        fields.append(("Catatan", "* Forum function still in development"))
    else:
        detail = it.get("detail") or {}
        fields.append(("Deadline", format_tanggal_id(detail.get("due_date", "-"))))

    fields.append(("ID", item_id))
    return fields


def build_item_block(it: dict) -> list:
    """Susun blok teks: label di baris sendiri, nilai di bawahnya, lalu
    baris kosong sebagai pemisah antar field.

    Contoh hasil:
        Tipe:
        [Kuis] Kuis M01: An Overview of Big Data Computing

        Matkul:
        PTA 2026/2027 | 2-FTI | Komputasi Big Data | TEAM TEACHING
    """
    lines = []
    for idx, (label, value) in enumerate(build_item_fields(it)):
        if idx:
            lines.append("")  # baris kosong pemisah antar field
        lines.append(f"<b>{_esc(label)}:</b>")
        lines.append(_esc(value))
    return lines


def build_notification(new_items: list) -> str:
    lines = [
        "<b>INPOOO TUGASS BROKK.....</b>",
        LINE,
    ]
    for idx, (key, it) in enumerate(new_items):
        if idx:
            lines.append("")
            lines.append(LINE)
        lines.extend(build_item_block(it))
    lines.append(LINE)
    lines.append("<i>Terdeteksi otomatis oleh V-Class Watchdog</i>")
    return "\n".join(lines)


def main():
    _go_silent()  # wajib: pastikan stdout nol byte untuk cron no_agent

    state = load_state()
    seen = set(state.get("seen_ids", []))
    first_run = not state.get("first_run_done", False)

    client = MoodleClient()
    client.login()
    log_event("INFO", "WATCHDOG", "Cron scan started", "INIT")

    items = scan_items(client)
    log_event("SUCCESS", "WATCHDOG_SCAN", f"Found {len(items)} open item(s)", "200")

    new_items = []
    all_keys = []
    for it in items:
        key = build_item_key(it)
        all_keys.append(key)
        if key not in seen:
            new_items.append((key, it))

    # ---- First run: seeding, jangan spam ----
    if first_run:
        state["seen_ids"] = sorted(set(seen) | set(all_keys))
        state["first_run_done"] = True
        state["last_run"] = datetime.now().isoformat()
        save_state(state)
        log_event("INFO", "WATCHDOG_SEED", f"First run seeding done ({len(all_keys)} item(s) recorded)", "200")
        # stdout tetap kosong -> cron senyap
        return

    # ---- Run normal: notif hanya untuk item baru ----
    if new_items:
        msg = build_notification(new_items)
        ok = send_telegram(msg)
        log_event("SUCCESS" if ok else "ERROR", "WATCHDOG_NOTIFY",
                  f"Notified {len(new_items)} new item(s). Telegram sent={ok}", "200" if ok else "500")

    state["seen_ids"] = sorted(set(seen) | set(all_keys))
    state["last_run"] = datetime.now().isoformat()
    save_state(state)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log_event("ERROR", "WATCHDOG_FAIL", f"{type(e).__name__}: {e}", "500")
        send_telegram(
            "V-Class Watchdog ERROR\n\n"
            f"{type(e).__name__}: {e}\n\n"
            "Cek koneksi / kredensial V-Class."
        )
        # Tetap keluar 0 supaya cron gak ngirim alert duplikat
        sys.exit(0)