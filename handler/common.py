"""Shared Moodle session, task scanning, and section material extraction helpers."""

from typing import Any, Dict, List

import config
from moodle import MoodleClient
from handler.runner import get_all_tasks_status
from handler.quiz_solver import SectionRAGLoader


def create_logged_in_client() -> MoodleClient:
    """Inisialisasi MoodleClient baru per eksekusi (Rule A: fresh session)."""
    client = MoodleClient()
    client.login()
    return client


def find_section_resources(client: MoodleClient, cmid: str) -> List[Dict]:
    """Cari section_resources milik cmid tertentu lintas course."""
    try:
        courses = client.get_enrolled_courses()
        for course in courses:
            acts = client.scan_course_activities(course["id"])
            for act in acts:
                if (
                    str(act.get("cmid", "")) == str(cmid)
                    or str(act.get("quiz_id", "")) == str(cmid)
                    or str(act.get("assign_id", "")) == str(cmid)
                    or str(act.get("forum_id", "")) == str(cmid)
                ):
                    return act.get("section_resources", [])
    except Exception:
        pass
    return []


def load_and_save_materials(client: MoodleClient, cmid: str, resources: List[Dict]) -> tuple[str, str]:
    """Download & ekstrak teks materi section lalu simpan ke temp/materials_<cmid>.txt."""
    rag = SectionRAGLoader(client, quiz_id=str(cmid), section_resources=resources)
    try:
        context_text = rag.load_context()
    finally:
        rag.cleanup()

    out_file = config.TEMP_DIR / f"materials_{cmid}.txt"
    out_file.write_text(context_text, encoding="utf-8")
    return context_text, str(out_file)


def scan_tasks(include_completed: bool = False) -> Dict[str, Any]:
    """Scan semua course & aktivitas di V-Class."""
    client = create_logged_in_client()
    status = get_all_tasks_status(client, update_cache=True)
    result: Dict[str, Any] = {
        "ok": True,
        "student": {
            "name": client.user_fullname or config.STUDENT_NAME,
            "npm": config.STUDENT_NPM,
            "class": config.STUDENT_CLASS,
        },
        "counts": {
            "open": len(status.get("open_tasks", [])),
            "completed": len(status.get("completed", [])),
            "locked": len(status.get("locked_tasks", [])),
        },
        "open_tasks": status.get("open_tasks", []),
    }
    if include_completed:
        result["completed"] = status.get("completed", [])
        result["locked_tasks"] = status.get("locked_tasks", [])
    return result


def get_materials(cmid: str) -> Dict[str, Any]:
    """Download & ekstrak teks materi slide/PDF/PPTX di section yang sama dengan cmid."""
    client = create_logged_in_client()
    resources = find_section_resources(client, str(cmid))
    context_text, out_file = load_and_save_materials(client, str(cmid), resources)

    return {
        "ok": True,
        "cmid": str(cmid),
        "char_count": len(context_text),
        "materials_file": out_file,
        "preview": context_text[:3000],
    }
