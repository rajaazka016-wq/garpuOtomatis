# KhususAbri

musa kunyuk

V-Class automation for Universitas Gunadarma (Moodle LMS): a headless Moodle
client with Microsoft 365 SSO login, an activity scanner (quiz / assignment /
forum), quiz and forum engines, and a Telegram bot as the remote interface.
This fork is maintained at `tlemuxk89/garpuOtomatis`, forked from
`rajaazka016-wq/garpuOtomatis`. The working rules and architecture are
documented in [`AGENTS.md`](AGENTS.md).

## Features

- **Headless V-Class check** — read courses, assignments, quizzes, and forum
  activity without opening a browser. Check-only by default: nothing is
  submitted, answered, or posted unless explicitly requested.
- **Telegram bot interface** — check tasks, see completed work, and read the
  daily report from Telegram. See `bot_telegram.py` and `rust/vclass_bot/`.
- **Quiz and forum engines** — draft quiz answers and forum replies from
  course material. Drafts stay drafts until a human reviews them.
- **Scheduled checks** — periodic task checks with a consolidated daily report
  (`laporan_consolidator.py`, `cron_full_blind.py`).
- **Muse mode (default in this fork)** — answers come directly from Muse
  through a file queue, with no LLM API key and no external LLM call.
- **Rust checker and bot** — the auto-check and the Telegram bot are also
  available as full Rust programs under `rust/`.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in your own credentials, never commit .env
```

Configure with `.env` (see [`.env.example`](.env.example) for every variable).
The only required values are your V-Class credentials and, if you use it, your
Telegram bot token. Keep `.env` out of version control — it is already in
`.gitignore`.

```bash
python agy_cli.py --help
python bot_telegram.py
```

## Muse mode (no LLM API key)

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
   `MuseAnswerPending` is raised with the `queue_id` — an answer is never
   invented.
4. Helpers `read_answer(queue_id)` and `list_pending()` live in
   `handler/muse_llm.py`.

Previous providers still work unchanged: `LLM_PROVIDER=openai_compatible`
(OpenRouter and similar, needs `LLM_API_KEY`) or `LLM_PROVIDER=gemini`
(needs an API key). Muse mode needs no `LLM_API_KEY`.

Safety rule in Muse mode: if an answer is still pending for a quiz question,
the question is left unanswered. It is never guessed from the first option.
See `handler/quiz_solver.py` (`get_best_choice` raises `MuseAnswerPending`).

## Rust: checker and bot

Rust sources live in `rust/` (no `target/` directory is committed):

- `rust/vclass_check/` — V-Class auto-check in full Rust, check-only mode.
  Credentials come only from the environment (`VCLASS_USERNAME`,
  `VCLASS_PASSWORD`).
- `rust/vclass_bot/` — Telegram bot in full Rust. The bot token is read from
  stdin once at startup and is never written to a file.

```bash
cd rust/vclass_check && cargo build --release
cd rust/vclass_bot && cargo build --release
```

Paths in the Rust code are configured through environment variables
(`VCLASS_REPORT_PATH`, `VCLASS_BOT_INBOX`, `VCLASS_BOT_OUTBOX`,
`VCLASS_REPORT_DIR`) with relative-path defaults. No absolute machine paths
are hardcoded.

## Ethics boundary

Do not build injection scripts or APK patches that read a live exam and
auto-answer it, and do not build payloads that manipulate a live quiz.
Administrative tools are allowed: deadline recaps, material downloads,
notifications, and practice-question generation from slides. See
`AGENTS.md` section 0.

## Contributing

Contributions are welcome. Please read [`CONTRIBUTING.md`](CONTRIBUTING.md)
before opening a pull request — it covers the branch workflow, the checks to
run (`py_compile`, `cargo check`), and the security rules for public
repositories.

## Security

If you find a credential, token, or other secret committed to this public
repository, please report it privately instead of opening a public issue.
See [`SECURITY.md`](SECURITY.md).
