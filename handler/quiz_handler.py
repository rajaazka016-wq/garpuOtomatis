"""Zero-LLM Quiz Handler (mod/quiz) for Antigravity Bridge."""

import re
from typing import Any, Dict, Optional
from urllib.parse import urljoin
from bs4 import BeautifulSoup

import config
from handler.quiz_solver import QuizSolver
from laporan_consolidator import append_task_report
from handler.common import (
    create_logged_in_client,
    find_section_resources,
    load_and_save_materials,
)


def quiz_inspect(quiz_id: str, start_attempt: bool = True, with_materials: bool = True) -> Dict[str, Any]:
    """Ambil detail kuis dan seluruh soal + opsi jawaban live (tanpa memanggil LLM)."""
    client = create_logged_in_client()
    detail = client.get_quiz_detail(str(quiz_id))
    resources = find_section_resources(client, str(quiz_id))

    materials_file = None
    materials_chars = 0
    if with_materials:
        ctx, materials_file = load_and_save_materials(client, str(quiz_id), resources)
        materials_chars = len(ctx)

    result: Dict[str, Any] = {
        "ok": True,
        "quiz_id": str(quiz_id),
        "detail": detail,
        "materials_file": materials_file,
        "materials_chars": materials_chars,
        "attempt_id": None,
        "pages": [],
    }

    if not start_attempt or not detail.get("can_attempt"):
        return result

    solver = QuizSolver(client, quiz_id=str(quiz_id), section_resources=resources)
    attempt_url = solver.start_or_resume_attempt()
    m_att = re.search(r"attempt=(\d+)", attempt_url)
    attempt_id = m_att.group(1) if m_att else None
    result["attempt_id"] = attempt_id
    result["attempt_url"] = attempt_url

    pages = []
    page_idx = 0
    seen_q_ids = set()
    while page_idx < 30:
        page_url = (
            attempt_url
            if page_idx == 0
            else f"{config.VCLASS_BASE_URL}/mod/quiz/attempt.php?attempt={attempt_id}&cmid={quiz_id}&page={page_idx}"
        )
        resp = client.session.get(page_url)
        if "summary.php" in resp.url:
            break
        parsed = solver.parse_attempt_page(resp.text, resp.url)
        if parsed.get("type") != "attempt":
            break
        questions = parsed.get("questions", [])
        new_qs = [q for q in questions if q.get("id") not in seen_q_ids]
        if not new_qs:
            break
        for q in new_qs:
            seen_q_ids.add(q.get("id"))
        pages.append({
            "page_index": page_idx,
            "page_url": resp.url,
            "action_url": parsed.get("action_url"),
            "questions": questions,
        })
        soup = BeautifulSoup(resp.text, "html.parser")
        has_next_page_link = any(
            f"page={page_idx + 1}" in a.get("href", "")
            for a in soup.find_all("a", href=True)
        )
        if not has_next_page_link:
            break
        page_idx += 1

    result["pages"] = pages
    return result


def _resolve_question_answer(q: Dict, raw_answer: Any, payload: Dict[str, str]) -> Optional[Dict[str, str]]:
    """Petakan jawaban dari AGY ke field form Moodle untuk 1 soal."""
    if raw_answer is None:
        return None

    q_num = str(q.get("num", ""))
    q_text = q.get("text", "")

    if q.get("is_essay") and q.get("essay_name"):
        ans_str = str(raw_answer)
        payload[q["essay_name"]] = ans_str
        payload[q["essay_name"].replace("_answer", "_answerformat")] = "1"
        return {
            "number": q_num,
            "question": q_text,
            "selected_option": "ESSAY",
            "selected_value": ans_str,
            "reasoning": "Solved by AGY",
        }

    if q.get("is_shortanswer") and q.get("shortanswer_name"):
        ans_str = str(raw_answer)
        payload[q["shortanswer_name"]] = ans_str
        return {
            "number": q_num,
            "question": q_text,
            "selected_option": "SHORT",
            "selected_value": ans_str,
            "reasoning": "Solved by AGY",
        }

    if q.get("select_controls"):
        if isinstance(raw_answer, dict):
            matched = []
            for ctrl in q["select_controls"]:
                c_name = ctrl.get("name")
                c_prompt = ctrl.get("prompt", "")
                chosen = raw_answer.get(c_name) or raw_answer.get(c_prompt)
                if chosen is not None:
                    chosen_val = str(chosen)
                    for opt in ctrl.get("options", []):
                        if str(opt["value"]) == chosen_val or opt["text"].strip().lower() == chosen_val.strip().lower():
                            chosen_val = str(opt["value"])
                            break
                    payload[c_name] = chosen_val
                    matched.append(f"{c_name}={chosen_val}")
            return {
                "number": q_num,
                "question": q_text,
                "selected_option": "MATCH",
                "selected_value": "; ".join(matched),
                "reasoning": "Solved by AGY",
            }

    if q.get("options") and q.get("radio_name"):
        ans_str = str(raw_answer).strip()
        sel_val = None
        sel_letter = ans_str.upper()
        for opt in q["options"]:
            if str(opt["value"]) == ans_str:
                sel_val = str(opt["value"])
                sel_letter = opt.get("letter") or sel_letter
                break
            if opt.get("letter") and opt["letter"].upper() == ans_str.upper():
                sel_val = str(opt["value"])
                sel_letter = opt["letter"].upper()
                break
            if opt.get("text", "").strip().lower() == ans_str.lower():
                sel_val = str(opt["value"])
                sel_letter = opt.get("letter") or sel_letter
                break
        if sel_val is not None:
            payload[q["radio_name"]] = sel_val
            return {
                "number": q_num,
                "question": q_text,
                "selected_option": sel_letter,
                "selected_value": sel_val,
                "reasoning": "Solved by AGY",
            }

    return None


def quiz_submit(quiz_id: str, answers: Dict[str, Any], finish: bool = True) -> Dict[str, Any]:
    """Isi jawaban kuis dari AGY ke attempt aktif, verifikasi summary, dan submit jika finish=True."""
    client = create_logged_in_client()
    detail = client.get_quiz_detail(str(quiz_id))
    solver = QuizSolver(client, quiz_id=str(quiz_id))
    current_url = solver.start_or_resume_attempt()

    all_answers_log = []
    summary_url = ""
    summary_html = ""

    for _ in range(30):
        resp = client.session.get(current_url)
        if "summary.php" in resp.url:
            summary_url = resp.url
            summary_html = resp.text
            break

        parsed = solver.parse_attempt_page(resp.text, resp.url)
        if parsed.get("type") == "summary":
            summary_url = resp.url
            summary_html = resp.text
            break

        action_url = parsed["action_url"]
        payload = dict(parsed["hidden_fields"])
        payload["next"] = parsed.get("next_btn_val", "Halaman selanjutnya")

        for q in parsed.get("questions", []):
            q_num = str(q.get("num", "")).strip()
            q_id = str(q.get("id", "")).strip()
            raw_ans = answers.get(q_num)
            if raw_ans is None and q_id:
                raw_ans = answers.get(q_id)

            logged = _resolve_question_answer(q, raw_ans, payload)
            if logged:
                all_answers_log.append(logged)

            if q.get("seq_name") and q.get("seq_val"):
                payload[q["seq_name"]] = q["seq_val"]

        post_resp = client.session.post(action_url, data=payload)
        current_url = post_resp.url
        if "summary.php" in current_url:
            summary_url = current_url
            summary_html = post_resp.text
            break

    if not summary_html:
        m_att = re.search(r"attempt=(\d+)", current_url)
        att_id = m_att.group(1) if m_att else ""
        resp_sum = client.session.get(f"{config.VCLASS_BASE_URL}/mod/quiz/summary.php?attempt={att_id}")
        summary_url = resp_sum.url
        summary_html = resp_sum.text

    soup_sum = BeautifulSoup(summary_html, "html.parser")
    sum_table = soup_sum.find("table", class_="quizattemptsummary")
    summary_rows = []
    unanswered = 0
    if sum_table:
        for row in sum_table.find_all("tr"):
            cells = [c.get_text().strip() for c in row.find_all(["th", "td"])]
            if len(cells) >= 2:
                summary_rows.append({"slot": cells[0], "status": cells[1]})
                if "belum" in cells[1].lower():
                    unanswered += 1

    attempt_id_match = re.search(r"attempt=(\d+)", summary_url)
    attempt_id = attempt_id_match.group(1) if attempt_id_match else ""
    finished = False

    if finish:
        finish_form = None
        for f in soup_sum.find_all("form"):
            if "processattempt.php" in f.get("action", ""):
                finish_form = f
                break
        if not finish_form:
            modal_form = soup_sum.find("div", class_="modal")
            if modal_form:
                finish_form = modal_form.find("form")

        sesskey_m = re.search(r'name="sesskey" value="([^"]+)"', summary_html)
        sesskey = sesskey_m.group(1) if sesskey_m else ""
        finish_payload = {
            "attempt": attempt_id,
            "finishattempt": "1",
            "timeup": "0",
            "slots": "",
            "sesskey": sesskey,
        }
        final_post_url = f"{config.VCLASS_BASE_URL}/mod/quiz/processattempt.php"
        if finish_form:
            for inp in finish_form.find_all("input"):
                name = inp.get("name")
                if name:
                    finish_payload[name] = inp.get("value", "")
            finish_payload["finishattempt"] = "1"
            final_post_url = urljoin(summary_url, finish_form.get("action"))

        client.session.post(final_post_url, data=finish_payload)
        finished = True

        append_task_report(
            materi=detail.get("title", f"Quiz {quiz_id}"),
            task_title=f"Quiz ID {quiz_id}",
            task_type="quiz",
            soal_dan_jawaban=all_answers_log,
            notes=f"Solved via AGY Bridge | Attempt ID: {attempt_id} | Unanswered: {unanswered}",
        )

    return {
        "ok": True,
        "quiz_id": str(quiz_id),
        "attempt_id": attempt_id,
        "answered_count": len(all_answers_log),
        "unanswered_count": unanswered,
        "finished": finished,
        "summary_rows": summary_rows,
    }
