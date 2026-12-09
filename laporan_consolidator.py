import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Union

import config

OUTPUTS_DIR = config.BASE_DIR / "outputs"

def append_task_report(
    materi: str,
    task_title: str,
    task_type: str,
    soal_dan_jawaban: Union[str, List[Dict]],
    notes: Optional[str] = None
) -> Path:
    """
    Append pengerjaan task ke file laporan harian terpadu:
    outputs/laporan_pengerjaan_YYYY-MM-DD.txt

    Format wajib:
    1. Tanggal pengerjaan (dan jam)
    2. Tugas dari materi apa (Nama Matkul & Section/Pertemuan)
    3. Soal dan Jawaban lengkap
    Multi-task di hari yang sama otomatis di-append dalam 1 file.
    """
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    today_str = datetime.now().strftime("%Y-%m-%d")
    report_file = OUTPUTS_DIR / f"laporan_pengerjaan_{today_str}.txt"

    now_timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    block_lines = []
    block_lines.append("=" * 70)
    block_lines.append(f"WAKTU PENGERJAAN : {now_timestamp} WIB")
    block_lines.append(f"JENIS TUGAS      : {task_type.upper()}")
    block_lines.append(f"JUDUL TUGAS      : {task_title}")
    block_lines.append(f"SUMBER MATERI    : {materi}")
    block_lines.append(f"MAHASISWA        : {config.STUDENT_NAME} ({config.STUDENT_NPM})")
    block_lines.append("-" * 70)
    block_lines.append("DETAIL SOAL DAN JAWABAN:")
    block_lines.append("")

    if isinstance(soal_dan_jawaban, list):
        # Format list pertanyaan kuis [{number, question, selected_option, selected_value, reasoning}]
        for idx, item in enumerate(soal_dan_jawaban, 1):
            q_num = item.get("number", str(idx))
            q_text = item.get("question", "-").strip()
            opt = item.get("selected_option", "-")
            val = item.get("selected_value", "-")
            reason = item.get("reasoning", "-")

            block_lines.append(f"[Soal #{q_num}]")
            block_lines.append(f"Pertanyaan : {q_text}")
            block_lines.append(f"Jawaban    : Opsi {opt} (Value: {val})")
            block_lines.append(f"Alasan     : {reason}")
            block_lines.append("-" * 40)
    else:
        # Format teks penugasan / essay / rangkuman
        block_lines.append(str(soal_dan_jawaban).strip())
        block_lines.append("")

    if notes:
        block_lines.append(f"Catatan Tambahan : {notes}")

    block_lines.append("=" * 70)
    block_lines.append("\n\n")

    entry_text = "\n".join(block_lines)

    # Append to file
    with open(report_file, "a", encoding="utf-8") as f:
        f.write(entry_text)

    return report_file
