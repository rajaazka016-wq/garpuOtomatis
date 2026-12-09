"""Modular Zero-LLM Handlers for V-Class Activities (Quiz, Forum, Assignment)."""

from handler.common import scan_tasks, get_materials
from handler.quiz_handler import quiz_inspect, quiz_submit
from handler.forum_handler import forum_inspect, forum_post
from handler.assignment_handler import assign_inspect, assign_submit

__all__ = [
    "scan_tasks",
    "get_materials",
    "quiz_inspect",
    "quiz_submit",
    "forum_inspect",
    "forum_post",
    "assign_inspect",
    "assign_submit",
]
