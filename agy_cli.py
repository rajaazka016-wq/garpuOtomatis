"""
CLI JSON Interface untuk Antigravity (AGY) -> forkVclassAutomation.
Seluruh output berupa JSON bersih ke stdout agar mudah diparse oleh AGY.
"""

import sys
import json
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

import agy_bridge


def _load_json_arg(raw_str: str = None, file_path: str = None):
    if file_path:
        return json.loads(Path(file_path).read_text(encoding="utf-8"))
    if raw_str:
        return json.loads(raw_str)
    raise ValueError("Harap isi JSON string atau --json-file.")


def _load_text_arg(raw_str: str = None, file_path: str = None) -> str:
    if file_path:
        return Path(file_path).read_text(encoding="utf-8")
    if raw_str is not None:
        return raw_str
    return ""


def main():
    parser = argparse.ArgumentParser(description="AGY Zero-LLM Bridge CLI for V-Class")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan semua aktivitas V-Class")
    p_scan.add_argument("--all", action="store_true", help="Sertakan completed & locked tasks")

    p_mat = sub.add_parser("materials", help="Download & ekstrak materi section untuk cmid")
    p_mat.add_argument("--cmid", required=True)

    p_qi = sub.add_parser("quiz-inspect", help="Ambil soal kuis live + materi")
    p_qi.add_argument("--quiz-id", required=True)
    p_qi.add_argument("--no-start", action="store_true")
    p_qi.add_argument("--no-materials", action="store_true")

    p_qs = sub.add_parser("quiz-submit", help="Submit jawaban kuis dari AGY")
    p_qs.add_argument("--quiz-id", required=True)
    p_qs.add_argument("--answers-json", help="JSON mapping nomor soal -> jawaban")
    p_qs.add_argument("--json-file", help="Path file JSON jawaban")
    p_qs.add_argument("--no-finish", action="store_true", help="Simpan tanpa finishattempt=1")

    p_ai = sub.add_parser("assign-inspect", help="Inspeksi detail tugas & lampiran")
    p_ai.add_argument("--assign-id", required=True)

    p_as = sub.add_parser("assign-submit", help="Render & submit tugas dari konten AGY")
    p_as.add_argument("--assign-id", required=True)
    p_as.add_argument("--format", required=True, choices=["docx", "pdf", "handwriting", "colab"])
    p_as.add_argument("--content", help="Teks jawaban langsung")
    p_as.add_argument("--content-file", help="Path file teks jawaban")
    p_as.add_argument("--notebook-path", help="Path .ipynb (khusus format colab)")
    p_as.add_argument("--title", help="Judul tugas opsional")
    p_as.add_argument("--mode", default="auto", choices=["auto", "draft"])

    p_fi = sub.add_parser("forum-inspect", help="Inspeksi forum & instruksi dosen")
    p_fi.add_argument("--forum-id", required=True)
    p_fi.add_argument("--no-materials", action="store_true")

    p_fp = sub.add_parser("forum-post", help="Post tanggapan forum dari AGY")
    p_fp.add_argument("--forum-id", required=True)
    p_fp.add_argument("--discussion-id", required=True)
    p_fp.add_argument("--text", help="Isi tanggapan langsung")
    p_fp.add_argument("--text-file", help="Path file teks tanggapan")
    p_fp.add_argument("--subject", help="Subjek opsional")
    p_fp.add_argument("--mode", default="auto", choices=["auto", "draft"])

    args = parser.parse_args()

    try:
        if args.cmd == "scan":
            res = agy_bridge.scan_tasks(include_completed=args.all)
        elif args.cmd == "materials":
            res = agy_bridge.get_materials(cmid=args.cmid)
        elif args.cmd == "quiz-inspect":
            res = agy_bridge.quiz_inspect(
                quiz_id=args.quiz_id,
                start_attempt=not args.no_start,
                with_materials=not args.no_materials,
            )
        elif args.cmd == "quiz-submit":
            answers = _load_json_arg(args.answers_json, args.json_file)
            res = agy_bridge.quiz_submit(
                quiz_id=args.quiz_id,
                answers=answers,
                finish=not args.no_finish,
            )
        elif args.cmd == "assign-inspect":
            res = agy_bridge.assign_inspect(assign_id=args.assign_id)
        elif args.cmd == "assign-submit":
            content = _load_text_arg(args.content, args.content_file)
            res = agy_bridge.assign_submit(
                assign_id=args.assign_id,
                delivery_format=args.format,
                content=content,
                title=args.title,
                notebook_path=args.notebook_path,
                mode=args.mode,
            )
        elif args.cmd == "forum-inspect":
            res = agy_bridge.forum_inspect(
                forum_id=args.forum_id,
                with_materials=not args.no_materials,
            )
        elif args.cmd == "forum-post":
            text = _load_text_arg(args.text, args.text_file)
            res = agy_bridge.forum_post(
                forum_id=args.forum_id,
                discussion_id=args.discussion_id,
                response_text=text,
                subject=args.subject,
                mode=args.mode,
            )
        else:
            raise ValueError(f"Unknown command: {args.cmd}")

        print(json.dumps(res, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
