<div align="center">

![KhususAbri banner](assets/banner.svg)

# KhususAbri

**V-Class automation for Universitas Gunadarma**

> musa kunyuk

[![Python](https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white)](requirements.txt)
[![Rust](https://img.shields.io/badge/rust-2021-orange?logo=rust&logoColor=white)](rust/)
[![TypeScript](https://img.shields.io/badge/TypeScript-75%25-3178C6?logo=typescript&logoColor=white)](ui_candidates/)
[![Telegram](https://img.shields.io/badge/telegram-bot-2CA5E0?logo=telegram&logoColor=white)](bot_telegram.py)
[![Release](https://img.shields.io/github/v/release/tlemuxk89/garpuOtomatis?logo=github)](https://github.com/tlemuxk89/garpuOtomatis/releases/tag/v0.1.0)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen?logo=github)](CONTRIBUTING.md)
[![Last commit](https://img.shields.io/github/last-commit/tlemuxk89/garpuOtomatis?logo=github)](https://github.com/tlemuxk89/garpuOtomatis/commits/main)
[![Repo size](https://img.shields.io/github/repo-size/tlemuxk89/garpuOtomatis?logo=github)](https://github.com/tlemuxk89/garpuOtomatis)

*Headless Moodle client · Activity scanner · Quiz & forum engines · Telegram bot · Rust checker & bot · Muse mode without an LLM API key · UI candidates*

![Tech stack](https://skillicons.dev/icons?i=py,rust,ts,react,nextjs,astro,tailwind,bootstrap,telegram,github,md)

</div>

---

## What is this?

**garpuOtomatis** automates [V-Class](https://v-class.gunadarma.ac.id) (Moodle LMS)
checks for Universitas Gunadarma students: it logs in with Microsoft 365 SSO,
scans courses for assignments, quizzes, and forums, drafts quiz answers and
forum replies from course material, and reports everything through a Telegram
bot - so you check your tasks from your phone instead of opening the LMS.

This fork is maintained at `tlemuxk89/garpuOtomatis`, forked from
`rajaazka016-wq/garpuOtomatis`. Working rules and architecture live in
[`AGENTS.md`](AGENTS.md), and the Gemini CLI context lives in
[`GEMINI.md`](GEMINI.md).

> **Check-only by default.** Nothing is submitted, answered, or posted unless
> you explicitly ask for it. Drafts stay drafts until a human reviews them.

## Why the language bar looks like that

GitHub shows this repo as mostly TypeScript, and that is correct but
misleading without context. The repo has **10,754 tracked files**:

| Part | Files | Size | What it is |
| --- | --- | --- | --- |
| `ui_candidates/` | 10,396 | 117 MB | Third-party UI templates, only candidates for a dashboard look |
| Core Python engine | 39 `.py` | ~200 KB | The actual automation: Moodle client, engines, bot, cron |
| `assets/` | 234 | 6.2 MB | Handwriting glyphs, blank paper photos, fonts, banner |
| `legacy/` | 55 | 2.1 MB | Old one-off scripts and experiment artifacts, archived |
| `spikes/` | 14 | 1.1 MB | One Colab automation experiment with screenshots |
| Rust | 2 `.rs` | 136 KB | Full-Rust checker and Telegram bot |
| `docs/`, `specs/` | 10 | 88 KB | Project notes, specs, verification reports |

So TypeScript dominates the file count because of the UI candidates, while
the automation engine itself is 39 Python files plus 2 Rust programs.
The full map is below.

## Repo map - everything in this repo

### Core engine (root)

| File | What it is |
| --- | --- |
| `moodle.py` | Headless Moodle client: Microsoft 365 SSO login, course enumeration, activity scanning, quiz/assignment/forum detail, material download, upload and submit |
| `bot_telegram.py` | Main Telegram bot: `/start`, inline keyboard, task execution wizard, photo/file task inbox for Muse |
| `agy_cli.py` | JSON CLI for the Antigravity runtime, all output is clean JSON on stdout |
| `agy_bridge.py` | Facade that re-exports the modular Zero-LLM handlers for the Antigravity runtime |
| `api_server.py` | Lightweight local HTTP API (stdlib `http.server`) as a bridge for the in-page V-Class widget, with CORS and a race-condition guard |
| `config.py` | `.env` loader, base paths, LLM provider config (default `muse`) |
| `cron_full_blind.py` | Full Blind cron runner, 09:00 and 21:00 WIB: checks all tasks and sends the daily report |
| `laporan_consolidator.py` | Merges task results into one daily report file |
| `requirements.txt` | Python dependencies (111 packages): requests, beautifulsoup4, python-telegram-bot, nbformat, pillow, python-docx, and more |
| `.env.example` | Environment template with placeholder values only, never real credentials |
| `.gitignore` | Keeps `.env`, venv, outputs, temp, state, logs, Muse queues, Rust `target/`, inbox/outbox out of the repo |
| `run_log.txt` | Forum test execution log, not part of the code |

### Engines (`handler/`)

| File | What it is |
| --- | --- |
| `quiz_solver.py` | Largest quiz engine: section RAG, deadline budgeting, 3-pass voting, quiz attempt state machine |
| `quiz_handler.py` | Quiz handler (`mod/quiz`) for the Antigravity bridge |
| `forum_core.py` | Forum engine: task-forum vs read-only announcement filter, reply generation, posting |
| `forum_handler.py` | Forum handler (`mod/forum`) for the Antigravity bridge |
| `solver.py` | Document task solver: answers with the LLM, produces DOCX, converts to PDF |
| `assignment_handler.py` | Assignment handler (`mod/assign`) for the Antigravity bridge |
| `handwriting_engine_v3.py` | Renders handwritten answers from per-letter glyphs onto the real blank binder paper photo |
| `handwriting_validator.py` | Handwriting quality gate with a self-healing loop |
| `colab_exporter.py` | Runs a local `.ipynb` notebook deterministically and exports HTML/PDF with a real Colab-style header and footer |
| `colab_validator.py` | Practicum report quality gate: exactly 10 Letter pages, self-heals if the count is off |
| `muse_llm.py` | Muse mode without an external LLM: writes prompts to a file queue, reads answers, raises `MuseAnswerPending` if none yet, never invents an answer |
| `runner.py` | Orchestrator: scans all tasks, routes to handlers, executes |
| `common.py` | Shared helpers: Moodle session, task scan, section material fetch |
| `__init__.py` | Facade export for the modular Zero-LLM handlers |

### Rust (`rust/`)

| File | What it is |
| --- | --- |
| `vclass_check/` | V-Class auto-check in full Rust, check-only mode, credentials only from the environment |
| `vclass_bot/` | Telegram bot in full Rust, reads the latest report on every request, token read from stdin once at startup and never written to a file |
| `README.md` | Documentation for both Rust programs, including the honest live-verification status |

### UI candidates (`ui_candidates/`)

Five third-party UI templates collected as candidates for a web dashboard
look. None of them is imported by the Python core. They are the reason the
language bar shows TypeScript at 75 percent.

| Template | Files | Size | What it is |
| --- | --- | --- | --- |
| `shadcn-dashboard/` | 6,405 | 65 MB | Full shadcn/ui monorepo: demo app, React component library, registry, helpers, tests |
| `css.gg/` | 2,952 | 14 MB | CSS.gg icon library: 700+ pure CSS/SVG icons, 6000+ glyphs, colors, patterns, layouts |
| `adminlte-dashboard/` | 579 | 34 MB | AdminLTE template (Bootstrap 5 admin dashboard) with built `dist/`, sample pages, docs, tests |
| `shadcn-admin/` | 272 | 2.7 MB | Shadcn Admin Dashboard template, Vite + React, ready to run |
| `shadcn-taxonomy/` | 188 | 2.6 MB | Next.js App Router template (auth, dashboard, editor, marketing, Prisma, Contentlayer), archived upstream |

### Handwriting assets (`assets/`)

| Item | What it is |
| --- | --- |
| `user_glyphs_clean/` | 114 cleaned PNG glyphs of the user's own handwriting, used by the handwriting engine |
| `user_glyphs/` | 112 raw PNG glyphs before cleaning |
| `blank_paper_4k.jpg` | Photo of the real blank binder paper, the answer canvas |
| `im1_4k.jpg`, `im2_4k.jpg` | Sample sheets that already have writing on them |
| `line_polys.json` | Coordinates of the paper ruling lines, used to trace their curve |
| `Kalam-Regular.ttf`, `PatrickHand-Regular.ttf` | Handwriting fallback fonts |
| `banner.svg` | README banner created in this fork |
| `bg_small.jpg` | Small background image |

### Legacy (`legacy/`)

55 files, 2.1 MB. Old one-off scripts and experiment artifacts, replaced by
`handler/` and the root files but kept as an archive. Not used for new
features. Includes the old notification watchdog `notifier.py` (replaced by
`cron_full_blind.py`), `debug_ajax.py`, `inspect_vclass.py`,
`generate_report.py`, four old handwriting renderer variants, four
task-specific run scripts, a forum test suite, and an `artifacts/` folder
with old notebooks, quiz result JSON files, glyph crops, handwriting
previews, `my_dashboard.html`, and a V-Class scan report.

### Docs, specs, spikes

| Path | What it is |
| --- | --- |
| `docs/Fitur_Autonomus.md` | Full recap of the V-Class Autonomous system features |
| `docs/STATUS_PROYEK.md` | Project status, frozen since 5 Oct 2026 while waiting for task-pattern data |
| `docs/LAPORAN_PROYEK.txt` | Project status report, updated 13 Oct 2026 |
| `docs/SESI_BARU_BRIEF.md` | State and readiness recap for a new session, revised 21 Oct 2026 |
| `docs/AGENDA_DISKUSI_BESOK.txt` | Agenda and project recap for a discussion |
| `docs/VERIFIKASI_2026-10-21.md` | 4 findings fixed and re-verified with real execution |
| `docs/Plan/CONTEXT_OPENCODE_PUBLIC_EDITION.md` | Context and implementation brief for the public multi-user edition |
| `docs/Plan/SECURITY_THREAT_MODEL_PUBLIC.md` | Threat model and defense plan for public deployment (30-user whitelist via tunnel) |
| `specs/QUIZ_ENGINE.md` | Quiz engine design spec, Full Blind + Retry Correction, noted as not implemented yet, design notes only |
| `specs/FORUM_HANDLER.md` | Forum handler design spec, noted as not implemented yet, design notes only |
| `spikes/001-colab-firefox-A/` | Colab automation experiment via a Firefox profile: `spike_full.py`, `test_spike.py`, `spike_upload.ipynb`, README, 8 screenshots and 2 result PDFs |

### Windows launchers and scheduler (`schedulerEnabler/` + root)

| File | What it is |
| --- | --- |
| `schedulerEnabler/enable_scheduler.bat` | Registers the scheduled task VClass_AGY_1230 (12:30 and 21:00 WIB) that runs `auto_vclass_agy.ps1` |
| `schedulerEnabler/disable_scheduler.bat` | Removes that scheduled task |
| `schedulerEnabler/status_scheduler.bat` | Checks that scheduled task's status |
| `auto_vclass_agy.ps1` | PowerShell script that runs `agy_cli.py` to check and do V-Class tasks automatically |
| `setup_autostart.bat` | Registers the Telegram bot in Task Scheduler so it starts on every Windows login |
| `start_bot_silent.vbs` | Runs `bot_telegram.py` silently in the Windows background |
| `start_api_silent.vbs` | Runs `api_server.py` silently in the Windows background |

### In-page widget

| File | What it is |
| --- | --- |
| `vclass_widget.user.js` | Tampermonkey userscript v1.3.0: a floating widget on V-Class pages, connected to the local API on port 8000 |
| `api_server.py` | The local API that widget talks to (see core engine above) |

### Working notes

| File | What it is |
| --- | --- |
| `AGENTS.md` | Full handoff context for coding agents: hard rules, file inventory, verified pitfalls, done vs pending status |
| `GEMINI.md` | Project context for Gemini CLI: engine overview, SSO, RAG, quiz solver, watchdog, bot |
| `outputs/`, `temp/` | Empty at rest, runtime result and temporary file locations |
| `__pycache__/` | Python bytecode cache, not source |

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in your own credentials - never commit .env
```

| Variable | Required | Purpose |
| --- | --- | --- |
| `VCLASS_USERNAME` / `VCLASS_PASSWORD` | Yes | V-Class (Microsoft SSO) login |
| `TELEGRAM_BOT_TOKEN` | For the bot | Your own Telegram bot token |
| `LLM_PROVIDER` | No (default `muse`) | `muse`, `openai_compatible`, or `gemini` |
| `LLM_API_KEY` | Only for openai/gemini | Not needed in Muse mode |

```bash
python agy_cli.py --help
python bot_telegram.py
```

## Muse mode - no LLM API key

![Muse mode](https://img.shields.io/badge/LLM_PROVIDER-muse-8b5cf6?logo=openai&logoColor=white)

Set in `.env`:

```env
LLM_PROVIDER=muse
```

How it works:

1. The code writes a prompt to `muse_queue/<id>.json` (id = UTC timestamp +
   short uuid; contains the prompt, context, and time).
2. The operator (Muse) reads the queue and writes the answer to
   `muse_answers/<id>.json`.
3. The code reads the answer. If no answer arrives within a short timeout,
   `MuseAnswerPending` is raised with the `queue_id` - an answer is never
   invented.
4. Helpers `read_answer(queue_id)` and `list_pending()` live in
   `handler/muse_llm.py`.

Previous providers still work unchanged: `LLM_PROVIDER=openai_compatible`
(OpenRouter and similar, needs `LLM_API_KEY`) or `LLM_PROVIDER=gemini`
(needs an API key). Muse mode needs no `LLM_API_KEY`.

**Safety rule in Muse mode:** if an answer is still pending for a quiz
question, the question is left unanswered. It is never guessed from the
first option. See `handler/quiz_solver.py` (`get_best_choice` raises
`MuseAnswerPending`).

## Rust - checker & bot

![Rust](https://img.shields.io/badge/rust-2021-orange?logo=rust&logoColor=white)
![Checker](https://img.shields.io/badge/vclass__check-ready-38b000)
![Bot](https://img.shields.io/badge/vclass__bot-ready-38b000)

Rust sources live in `rust/` (no `target/` directory is committed):

- `rust/vclass_check/` - V-Class auto-check in full Rust, check-only mode.
  Credentials come only from the environment (`VCLASS_USERNAME`,
  `VCLASS_PASSWORD`).
- `rust/vclass_bot/` - Telegram bot in full Rust. The bot token is read from
  stdin once at startup and is never written to a file.

```bash
cd rust/vclass_check && cargo build --release
cd rust/vclass_bot && cargo build --release
```

Paths in the Rust code are configured through environment variables
(`VCLASS_REPORT_PATH`, `VCLASS_BOT_INBOX`, `VCLASS_BOT_OUTBOX`,
`VCLASS_REPORT_DIR`) with relative-path defaults. No absolute machine paths
are hardcoded. Prebuilt Linux binaries are attached to the
[latest release](https://github.com/tlemuxk89/garpuOtomatis/releases/tag/v0.1.0).

## Ethics boundary

![Ethics](https://img.shields.io/badge/ethics-check--only-brightgreen)

Do not build injection scripts or APK patches that read a live exam and
auto-answer it, and do not build payloads that manipulate a live quiz.
Administrative tools are allowed: deadline recaps, material downloads,
notifications, and practice-question generation from slides. See
`AGENTS.md` section 0.

## Contributing

![Contributing](https://img.shields.io/badge/PRs-welcome-brightgreen?logo=github)

Contributions are welcome. Please read [`CONTRIBUTING.md`](CONTRIBUTING.md)
before opening a pull request - it covers the branch workflow, the checks to
run (`py_compile`, `cargo check`), and the security rules for public
repositories.

## Security

![Security](https://img.shields.io/badge/security-report--privately-red?logo=github)

If you find a credential, token, or other secret committed to this public
repository, please report it privately instead of opening a public issue.
See [`SECURITY.md`](SECURITY.md).

## Contributors

- [tlemuxk89](https://github.com/tlemuxk89) - maintainer of this fork:
  Muse mode, Rust checker and bot, docs and releases.
