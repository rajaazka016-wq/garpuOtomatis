"""
Local Lightweight HTTP API Bridge for V-Class Autonomous In-Page Widget.
Menggunakan Python stdlib http.server (Zero extra dependencies, Zero bloat, ~15MB RAM).
Menerapkan Race Condition Guard via threading.Lock() dan CORS Header lengkap.
"""

import os
import sys
import json
import time
import threading
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

import config
import agy_bridge
from moodle import MoodleClient
from handler.runner import get_all_tasks_status, process_assignment
from handler.quiz_solver import QuizSolver
from handler.forum_core import ForumHandler

# Global State & Race Condition Locks
EXECUTION_LOCK = threading.Lock()
IS_RUNNING = False
ACTIVE_JOB_INFO = {"status": "idle", "task": None, "step": "Standby", "logs": []}


def add_log_message(msg: str):
    timestamp = time.strftime("%H:%M:%S")
    entry = f"[{timestamp}] {msg}"
    ACTIVE_JOB_INFO["logs"].append(entry)
    ACTIVE_JOB_INFO["step"] = msg
    if len(ACTIVE_JOB_INFO["logs"]) > 50:
        ACTIVE_JOB_INFO["logs"].pop(0)


def background_executor(mode: str = "auto"):
    global IS_RUNNING
    with EXECUTION_LOCK:
        IS_RUNNING = True
        ACTIVE_JOB_INFO["status"] = "running"
        ACTIVE_JOB_INFO["logs"] = []
        add_log_message("Memulai proses eksekusi otonom...")

        try:
            client = MoodleClient()
            add_log_message("Login ke portal V-Class via SSO Microsoft 365...")
            client.login()
            add_log_message("Mengambil status tugas dan kuis terbuka...")

            tasks_status = get_all_tasks_status(client, update_cache=True)
            pending = [x["raw"] for x in tasks_status.get("open_tasks", [])]

            if not pending:
                add_log_message("Semua tugas saat ini sudah tuntas dikerjakan.")
                ACTIVE_JOB_INFO["status"] = "finished"
                return

            add_log_message(f"Ditemukan {len(pending)} tugas terbuka yang siap dieksekusi.")

            for idx, p in enumerate(pending, 1):
                act_type = p.get("type", "assign")
                title = p.get("title", "Aktivitas V-Class")
                course_title = p.get("course_title", "Mata Kuliah")
                ACTIVE_JOB_INFO["task"] = f"[{act_type.upper()}] {title}"

                def step_cb(step_text, exec_status="dalam proses"):
                    add_log_message(f"({idx}/{len(pending)}) {title[:30]}: {step_text}")

                add_log_message(f"Memproses tugas ({idx}/{len(pending)}): {title}")

                try:
                    if act_type == "quiz":
                        qid = p.get("quiz_id")
                        solver = QuizSolver(
                            client,
                            quiz_id=qid,
                            section_resources=p.get("section_resources"),
                            progress_callback=step_cb
                        )
                        res = solver.solve_entire_quiz()
                        total_q = res.get("total_answered", 0)
                        add_log_message(f"Kuis {qid} selesai: {total_q} soal disubmit.")

                    elif act_type == "forum":
                        fid = p.get("forum_id")
                        handler = ForumHandler(
                            client,
                            forum_id=fid,
                            section_resources=p.get("section_resources")
                        )
                        res = handler.process_forum(mode="auto", progress_callback=step_cb)
                        add_log_message(f"Forum {fid} diproses: {res.get('status')}")

                    else:
                        process_assignment(client, p, mode="auto", progress_callback=step_cb)
                        add_log_message(f"Penugasan {title} berhasil disubmit.")

                except Exception as ex_item:
                    add_log_message(f"Error pada {title}: {type(ex_item).__name__} - {ex_item}")

            add_log_message("Seluruh antrian tugas telah selesai dieksekusi.")
            ACTIVE_JOB_INFO["status"] = "finished"

        except Exception as e_main:
            add_log_message(f"Eksekusi gagal: {type(e_main).__name__} - {e_main}")
            ACTIVE_JOB_INFO["status"] = "error"

        finally:
            IS_RUNNING = False
            ACTIVE_JOB_INFO["task"] = None


class VClassAPIHandler(BaseHTTPRequestHandler):
    def _set_cors_headers(self, status_code=200, content_type="application/json"):
        self.send_response(status_code)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Type", content_type)
        self.end_headers()

    def do_OPTIONS(self):
        self._set_cors_headers(204)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/status":
            cache_file = PROJECT_ROOT / "state" / "task_status_cache.json"
            cached = {}
            if cache_file.exists():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                except Exception:
                    pass

            response_data = {
                "ok": True,
                "student_name": config.STUDENT_NAME,
                "student_npm": config.STUDENT_NPM,
                "student_class": config.STUDENT_CLASS,
                "ai_model": config.LLM_MODEL,
                "is_running": IS_RUNNING,
                "job_info": ACTIVE_JOB_INFO,
                "cache": {
                    "open_count": len(cached.get("open", [])),
                    "completed_count": len(cached.get("completed", [])),
                    "open_tasks": cached.get("open", [])
                }
            }
            self._set_cors_headers(200)
            self.wfile.write(json.dumps(response_data).encode("utf-8"))

        elif path == "/api/logs":
            self._set_cors_headers(200)
            data = {
                "ok": True,
                "is_running": IS_RUNNING,
                "status": ACTIVE_JOB_INFO["status"],
                "step": ACTIVE_JOB_INFO["step"],
                "current_task": ACTIVE_JOB_INFO["task"],
                "logs": ACTIVE_JOB_INFO["logs"][-20:]
            }
            self.wfile.write(json.dumps(data).encode("utf-8"))

        elif path == "/api/report":
            today_str = time.strftime("%Y-%m-%d")
            report_file = PROJECT_ROOT / "outputs" / f"laporan_pengerjaan_{today_str}.txt"
            if report_file.exists():
                content = report_file.read_text(encoding="utf-8", errors="ignore")
            else:
                content = "Belum ada laporan aktivitas untuk hari ini."
            self._set_cors_headers(200, "text/plain; charset=utf-8")
            self.wfile.write(content.encode("utf-8"))

        elif path == "/api/agy/scan":
            qs = parse_qs(parsed.query)
            include_all = qs.get("all", ["0"])[0] in ("1", "true", "True")
            try:
                res = agy_bridge.scan_tasks(include_completed=include_all)
                self._set_cors_headers(200)
                self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            except Exception as exc:
                self._set_cors_headers(500)
                self.wfile.write(json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"))

        elif path == "/api/agy/materials":
            qs = parse_qs(parsed.query)
            cmid = qs.get("cmid", [""])[0]
            if not cmid:
                self._set_cors_headers(400)
                self.wfile.write(json.dumps({"ok": False, "error": "Missing cmid"}).encode("utf-8"))
                return
            try:
                res = agy_bridge.get_materials(cmid=cmid)
                self._set_cors_headers(200)
                self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            except Exception as exc:
                self._set_cors_headers(500)
                self.wfile.write(json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"))

        else:
            self._set_cors_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/execute":
            global IS_RUNNING
            if IS_RUNNING or EXECUTION_LOCK.locked():
                self._set_cors_headers(409)
                self.wfile.write(json.dumps({
                    "ok": False,
                    "error": "Task execution is already running. Duplicate request blocked."
                }).encode("utf-8"))
                return

            # Jalankan worker di background thread
            t = threading.Thread(target=background_executor, daemon=True)
            t.start()

            self._set_cors_headers(202)
            self.wfile.write(json.dumps({
                "ok": True,
                "message": "Autonomous task execution triggered successfully."
            }).encode("utf-8"))

        elif path.startswith("/api/agy/"):
            try:
                content_len = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
                body = json.loads(raw_body.decode("utf-8"))
            except Exception as exc:
                self._set_cors_headers(400)
                self.wfile.write(json.dumps({"ok": False, "error": f"Invalid JSON: {exc}"}).encode("utf-8"))
                return

            try:
                if path == "/api/agy/quiz/inspect":
                    res = agy_bridge.quiz_inspect(
                        quiz_id=str(body["quiz_id"]),
                        start_attempt=body.get("start_attempt", True),
                        with_materials=body.get("with_materials", True),
                    )
                elif path == "/api/agy/quiz/submit":
                    res = agy_bridge.quiz_submit(
                        quiz_id=str(body["quiz_id"]),
                        answers=body["answers"],
                        finish=body.get("finish", True),
                    )
                elif path == "/api/agy/assign/inspect":
                    res = agy_bridge.assign_inspect(assign_id=str(body["assign_id"]))
                elif path == "/api/agy/assign/submit":
                    res = agy_bridge.assign_submit(
                        assign_id=str(body["assign_id"]),
                        delivery_format=body["delivery_format"],
                        content=body.get("content", ""),
                        title=body.get("title"),
                        notebook_path=body.get("notebook_path"),
                        mode=body.get("mode", "auto"),
                    )
                elif path == "/api/agy/forum/inspect":
                    res = agy_bridge.forum_inspect(
                        forum_id=str(body["forum_id"]),
                        with_materials=body.get("with_materials", True),
                    )
                elif path == "/api/agy/forum/post":
                    res = agy_bridge.forum_post(
                        forum_id=str(body["forum_id"]),
                        discussion_id=str(body["discussion_id"]),
                        response_text=body["response_text"],
                        subject=body.get("subject"),
                        mode=body.get("mode", "auto"),
                    )
                else:
                    self._set_cors_headers(404)
                    self.wfile.write(json.dumps({"ok": False, "error": "AGY endpoint not found"}).encode("utf-8"))
                    return

                self._set_cors_headers(200)
                self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            except Exception as exc:
                self._set_cors_headers(500)
                self.wfile.write(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}).encode("utf-8"))

        else:
            self._set_cors_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def log_message(self, format, *args):
        # Mute stdout access logs agar terminal tetap bersih
        return


def start_server(host="127.0.0.1", port=8000):
    server = HTTPServer((host, port), VClassAPIHandler)
    print(f"[V-Class API Bridge] Listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[V-Class API Bridge] Server stopped.")
        server.server_close()


if __name__ == "__main__":
    start_server()
