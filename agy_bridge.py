"""
AGY Bridge Facade: Re-exports modular Zero-LLM handlers for Quiz, Forum, and Assignment.

Semua reasoning dan pembuatan jawaban dilakukan di dalam runtime resmi Antigravity (AGY).
"""

from handler import (
    scan_tasks,
    get_materials,
    quiz_inspect,
    quiz_submit,
    assign_inspect,
    assign_submit,
    forum_inspect,
    forum_post,
)

__all__ = [
    "scan_tasks",
    "get_materials",
    "quiz_inspect",
    "quiz_submit",
    "assign_inspect",
    "assign_submit",
    "forum_inspect",
    "forum_post",
]
