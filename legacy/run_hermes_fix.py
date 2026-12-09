import subprocess, sys
prompt = """Perbaiki masalah berikut pada project V-Class Automation:
2026-11-04 21:04:43 | ERROR   | [CRON_ITEM_FAIL] [HTTP: 500] Failed processing Tugas V-Class M6: Integral Lipat Dua  Penugasan: RuntimeError: Gagal memanggil LLM setelah 3x reconnect Primary & Fallback: Connection error.
2026-11-05 09:05:05 | ERROR   | [CRON_ITEM_FAIL] [HTTP: 500] Failed processing Forum Hak Merek: RuntimeError: Gagal memanggil semua provider LLM untuk forum: Connection error.
2026-11-05 09:05:57 | ERROR   | [CRON_ITEM_FAIL] [HTTP: 500] Failed processing Tugas V-Class M6: Integral Lipat Dua  Penugasan: RuntimeError: Gagal memanggil LLM setelah 3x reconnect Primary & Fallback: Connection error.
2026-11-05 13:06:59 | WARN  | [PREFLIGHT_FAIL] [HTTP: 400] Quiz 14520 aborted: empty RAG context
2026-11-05 13:07:46 | ERROR | [FULL_BLIND_FAIL] [HTTP: 500] Failed Tugas V-Class M6: Integral Lipat Dua  Penugasan: NameError: name 'course_title' is not defined

Lokasi project: C:\Users\Hp\Documents\hermesDir\vclass-automation
Baca file run_log.txt, temukan akar masalah (misal: RAG context kosong, timeout, atau dependensi), perbaiki kode sumber terkait, dan verifikasi bahwa sintaksnya valid."""
cmd = [r"C:\Users\Hp\AppData\Local\hermes\hermes-agent\venv\Scripts\hermes.exe", "chat", "-q", prompt]
res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
with open(r"C:\Users\Hp\Documents\hermesDir\vclass-automation\hermes_fix_output.txt", "w", encoding="utf-8") as f:
    f.write(res.stdout + "\n" + res.stderr)
