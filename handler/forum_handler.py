"""Zero-LLM Forum Handler (mod/forum) for Antigravity Bridge."""

from typing import Any, Dict, Optional
from urllib.parse import urljoin
from bs4 import BeautifulSoup

import config
from handler.forum_core import ForumHandler
from laporan_consolidator import append_task_report
from handler.common import (
    create_logged_in_client,
    find_section_resources,
    load_and_save_materials,
)


def forum_inspect(forum_id: str, with_materials: bool = True) -> Dict[str, Any]:
    """Inspeksi forum, thread diskusi, dan instruksi dosen tanpa memanggil LLM."""
    client = create_logged_in_client()
    resources = find_section_resources(client, str(forum_id))
    detail = client.get_forum_detail(str(forum_id), resources)

    materials_file = None
    if with_materials and detail.get("is_postable"):
        _, materials_file = load_and_save_materials(client, str(forum_id), resources)

    user_idents = [
        (client.user_fullname or "").lower().strip(),
        getattr(config, "STUDENT_NPM", "").strip().lower(),
        getattr(config, "STUDENT_NAME", "").lower().strip(),
    ]
    user_idents = [x for x in user_idents if x]

    discussions_out = []
    for disc in detail.get("discussions", []):
        resp_d = client.session.get(disc["url"])
        soup_d = BeautifulSoup(resp_d.text, "html.parser")
        authors = [a.get_text().strip().lower() for a in soup_d.find_all("a", href=lambda h: h and "user/view.php" in h)]
        already_replied = any(any(ident in aut for ident in user_idents) for aut in authors)

        first_post = soup_d.find("article", class_=lambda c: c and "forum-post" in c) or soup_d.find("div", class_="forumpost")
        content_box = (
            first_post.find("div", class_="post-content-container")
            or first_post.find("div", id=lambda i: i and "post-content-" in i)
            or first_post.find("div", class_="post-message")
            or first_post.find("div", class_="body-content-container")
        ) if first_post else None
        raw_prompt = content_box.get_text(separator=" ", strip=True) if content_box else ""
        clean_prompt = ForumHandler.clean_prompt_text(raw_prompt)
        if not ForumHandler.is_valid_instruction(clean_prompt):
            clean_prompt = detail.get("intro_text", "").strip()

        reply_a = soup_d.find("a", href=lambda h: h and "post.php" in h and "reply=" in h)
        reply_url = urljoin(disc["url"], reply_a["href"]) if reply_a else None

        discussions_out.append({
            "discussion_id": disc["id"],
            "title": disc["title"],
            "url": disc["url"],
            "already_replied": already_replied,
            "prompt": clean_prompt,
            "reply_url": reply_url,
        })

    return {
        "ok": True,
        "forum_id": str(forum_id),
        "title": detail.get("title", f"Forum {forum_id}"),
        "intro_text": detail.get("intro_text", ""),
        "is_announcement": detail.get("is_announcement", False),
        "is_postable": detail.get("is_postable", False),
        "already_participated": detail.get("already_participated", False),
        "materials_file": materials_file,
        "discussions": discussions_out,
    }


def forum_post(
    forum_id: str,
    discussion_id: str,
    response_text: str,
    subject: Optional[str] = None,
    mode: str = "auto",
) -> Dict[str, Any]:
    """Post tanggapan forum yang disusun oleh AGY ke thread diskusi."""
    client = create_logged_in_client()
    detail = client.get_forum_detail(str(forum_id))

    target_disc = None
    for d in detail.get("discussions", []):
        if str(d["id"]) == str(discussion_id):
            target_disc = d
            break
    if not target_disc:
        raise ValueError(f"Discussion ID {discussion_id} tidak ditemukan di Forum {forum_id}")

    resp_d = client.session.get(target_disc["url"])
    soup_d = BeautifulSoup(resp_d.text, "html.parser")
    reply_a = soup_d.find("a", href=lambda h: h and "post.php" in h and "reply=" in h)
    if not reply_a:
        raise RuntimeError(f"Tombol reply tidak ditemukan di diskusi {discussion_id}")

    reply_url = urljoin(target_disc["url"], reply_a["href"])
    if mode != "auto":
        return {"ok": True, "forum_id": str(forum_id), "discussion_id": str(discussion_id), "mode": mode, "posted": False}

    r_form = client.session.get(reply_url)
    s_form = BeautifulSoup(r_form.text, "html.parser")
    moodle_form = s_form.find("form", id="mform1") or s_form.find("form", action=lambda a: a and "post.php" in a)
    if not moodle_form:
        raise RuntimeError("Form posting reply (mform1) tidak ditemukan.")

    action_url, payload = ForumHandler(client, str(forum_id)).extract_form_hidden_fields(moodle_form)
    post_action = urljoin(reply_url, action_url)
    payload["message[text]"] = response_text
    payload["message[format]"] = "1"
    if not payload.get("subject"):
        payload["subject"] = subject or f"Re: {target_disc['title']}"
    elif subject:
        payload["subject"] = subject
    payload["submitbutton"] = "Kirim ke forum"

    client.session.post(post_action, data=payload)
    verify_resp = client.session.get(target_disc["url"])
    is_verified = (client.user_fullname or "") in verify_resp.text

    append_task_report(
        materi=f"{detail.get('title')} - Thread: {target_disc['title']}",
        task_title=f"Forum ID {forum_id}",
        task_type="forum",
        soal_dan_jawaban=response_text,
        notes=f"Solved via AGY Bridge | Discussion ID: {discussion_id} | Verified: {is_verified}",
    )

    return {
        "ok": True,
        "forum_id": str(forum_id),
        "discussion_id": str(discussion_id),
        "is_verified": is_verified,
        "posted": True,
    }
