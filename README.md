<div align="center">

![KhususAbri banner](assets/banner.svg)

# KhususAbri

**V-Class automation for Universitas Gunadarma**

> musa kunyuk

[![Python](https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white)](requirements.txt)
[![Rust](https://img.shields.io/badge/rust-2021-orange?logo=rust&logoColor=white)](rust/)
[![Telegram](https://img.shields.io/badge/telegram-bot-2CA5E0?logo=telegram&logoColor=white)](bot_telegram.py)
[![Release](https://img.shields.io/github/v/release/tlemuxk89/garpuOtomatis?logo=github)](https://github.com/tlemuxk89/garpuOtomatis/releases/tag/v0.1.0)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen?logo=github)](CONTRIBUTING.md)
[![Last commit](https://img.shields.io/github/last-commit/tlemuxk89/garpuOtomatis?logo=github)](https://github.com/tlemuxk89/garpuOtomatis/commits/main)
[![Repo size](https://img.shields.io/github/repo-size/tlemuxk89/garpuOtomatis?logo=github)](https://github.com/tlemuxk89/garpuOtomatis)

*Headless Moodle client · Activity scanner · Quiz & forum engines · Telegram bot · Rust checker & bot · Muse mode without an LLM API key*

![Tech stack](https://skillicons.dev/icons?i=py,rust,telegram,github,md)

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
[`AGENTS.md`](AGENTS.md).

| Capability | Where | Status |
| --- | --- | --- |
| Headless V-Class check | `moodle.py`, `agy_cli.py` | ✓ Check-only by default |
| Telegram bot | `bot_telegram.py`, `rust/vclass_bot/` | ✓ Menu, `/cek_tugas`, reports |
| Quiz engine | `handler/quiz_solver.py` | ✓ Drafts, 3-pass voting |
| Forum engine | `handler/forum_core.py` | ✓ Draft replies, never auto-posts |
| Scheduled checks | `cron_full_blind.py` | ✓ Daily consolidated report |
| Rust checker | `rust/vclass_check/` | ✓ Full Rust, check-only |
| Muse mode | `handler/muse_llm.py` | ✓ No LLM API key needed |

> **Check-only by default.** Nothing is submitted, answered, or posted unless
> you explicitly ask for it. Drafts stay drafts until a human reviews them.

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
