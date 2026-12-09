# Project Context: V-Class Gunadarma Automation Engine

## 1. Project Overview
Automation engine for Universitas Gunadarma Moodle LMS (V-Class), featuring:
- Headless Microsoft 365 Entra ID SSO Authentication.
- Dynamic course enumeration and activity scanning via Moodle internal AJAX API.
- Autonomous assignment solver (PDF/PPTX slide RAG + DOCX compilation).
- Timed quiz attempt state-machine solver (`quiz_solver.py`).
- Silent background watchdog for Telegram alerts.
- Interactive Telegram Bot controller.

Location: `C:\Users\Hp\Documents\devMode\forkVclassAutomation`
Environment: Python 3.11 Virtualenv (`.venv\Scripts\python.exe`)

---

## 2. CRITICAL FACTS & ANTI-HALLUCINATION RULES

### Rule A: Headless Microsoft SSO is Already Solved (NO Browser, NO 2FA)
- DO NOT suggest or implement browser automation, Playwright, Selenium, or computer-use for login.
- Gunadarma student accounts DO NOT require interactive 2FA/approval.
- `moodle.py` contains a fully functional single-stage POST + KMSI headless handshake that authenticates in ~2.5 seconds using `requests.Session`.
- **Anti-WAF Rule:** Never maintain a long-lived persistent session or background ping. Always instantiate a clean `requests.Session()` per run. Reusing sessions with existing M365 cookies causes an infinite redirect loop (AADSTS900144).

### Rule B: Dynamic Course Enumeration (Boost Theme)
- Modern Moodle does NOT render course links in static HTML on `/my/`.
- Courses must be fetched dynamically via Moodle's internal AJAX Web Service:
  `POST /lib/ajax/service.php?sesskey=<sesskey>&info=core_course_get_enrolled_courses_by_timeline_classification`
  with payload:
  `[{"index": 0, "methodname": "core_course_get_enrolled_courses_by_timeline_classification", "args": {"offset": 0, "limit": 0, "classification": "all", "sort": "fullname"}}]`

### Rule C: Quiz Engine & Grading Constraints
- **Answer keys are NOT visible:** Quizzes that have been submitted do not expose `review.php` or a "Review" row while the quiz is open. Dosen hides the review options.
- **Grades are hidden:** The gradebook shows `-` for ongoing quizzes. Blind retries without feedback will consume attempts wastefully.
- **RAG from Slides is 100% effective:** In tests, 20/20 quiz questions matched lecture slides (`Slide M01a / M01b / M01c`) located in the same section. Always download sibling `modtype_resource` (PPTX/PDF) from the same section to solve quizzes and assignments.
- **Dynamic question & choice ordering:** Questions and multiple-choice options (A, B, C, D) are shuffled dynamically per student. Always extract choices directly from the live HTML attempt page.
- **Attempt button wording:** Initial attempt is `Kerjakan kuis`, but retakes are `Mengerjakan kuis kembali`. Match substring or key off `startattempt.php`.

### Rule D: Telegram Formatting & UX Rules
- **NO EMOJIS:** The user strictly prohibits emojis in Telegram messages and terminal output (treated as AI slop).
- **No space-padded colon alignment:** Telegram uses proportional fonts. `Label   : value` renders crooked. Use:
  `<b>Label:</b>`
  `Value`
- Always use `parse_mode=HTML` and escape user strings with `html.escape()`.

---

## 3. File Inventory & Responsibilities

| File | Role | Status |
|---|---|---|
| `config.py` | Environment variables, paths, LLM settings (.env loader) | Stable |
| `moodle.py` | `MoodleClient`: SSO login, course/activity parsing, assign draft upload | Stable |
| `solver.py` | Solves assignment prompts with LLM, compiles DOCX, converts to PDF | Stable |
| `runner.py` | High-level orchestrator: scans pending items, executes assignments | Stable |
| `notifier.py` | Silent watchdog for cron: checks new items, sends Telegram alert | Stable |
| `bot_telegram.py` | Interactive Telegram bot interface | Stable |
| `quiz_solver.py` | State machine for `mod/quiz` (`startattempt` -> `attempt` -> `summary` -> `finishattempt`) | In Progress |
| `STATUS_PROYEK.md` | Full project history, decisions, and pause notes | Reference |
| `specs/QUIZ_ENGINE.md` | Full architectural spec for autonomous quiz solver | Spec |
| `specs/FORUM_HANDLER.md`| Spec for forum task handler | Spec |

---

## 4. Current Work Roadmap for Antigravity

1. **Complete `quiz_solver.py`**:
   - Follow `specs/QUIZ_ENGINE.md`.
   - Parse questions via `div[class*='que']`.
   - Handle Modern Boost choice labels (`div.r0`, `div.r1`, `data-region="answer-label"`).
   - Support hidden `sequencecheck` tokens.
   - Verify all answers reach `"Jawaban tersimpan"` before calling `finishattempt=1`.
   - Implement sibling slide text extraction (PPTX/PDF) for context.

2. **Implement Forum Handler (`specs/FORUM_HANDLER.md`)**:
   - Differentiate announcement forums (read-only) from graded assignment forums.
   - Post to `mod/forum/post.php`.

3. **Telegram UI Cleanup**:
   - Simplify main menu to:
     `[ Kerjain Tugas ]  [ Cek Log Terakhir ]`
     `[ Setting AI ]     [ Status Sistem ]`
   - Zero emojis.

---

## 5. Verification Commands

Run all commands from `C:\Users\Hp\Documents\devMode\forkVclassAutomation`:

```bash
# Test M365 Headless Login & Course Enumeration
.venv\Scripts\python.exe -c "import moodle; c = moodle.MoodleClient(); c.login(); print('User:', c.user_fullname); print('Courses:', c.get_enrolled_courses())"

# Test Activity Scan
.venv\Scripts\python.exe -c "import moodle; c = moodle.MoodleClient(); c.login(); print(c.scan_course_activities('8'))"

# Run Bot Telegram
.venv\Scripts\python.exe bot_telegram.py
```
