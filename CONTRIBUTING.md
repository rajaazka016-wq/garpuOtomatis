# Contributing to garpuOtomatis

![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen?logo=github)
![Python](https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white)
![Rust](https://img.shields.io/badge/rust-2021-orange?logo=rust&logoColor=white)
![Checks](https://img.shields.io/badge/checks-py__compile%20%7C%20cargo%20check-38b000)

Thank you for contributing. This project automates V-Class (Moodle) checks
for Universitas Gunadarma students, with a Telegram bot as the remote
interface. Keep contributions focused, tested, and free of credentials.

![Tech stack](https://skillicons.dev/icons?i=py,rust,github,md)

## How to contribute

1. Fork the repository and create a branch from `main`:
   `git checkout -b <type>/<short-description>` (for example
   `feat/muse-mode` or `fix/quiz-pending`).
2. Make your change in small, reviewable commits with clear messages.
3. Run the checks below before opening a pull request.
4. Open a pull request against `main` with a short description of what
   changed, why, and how it was tested. One logical change per pull request.

## Checks to run

Python (3.12 or 3.13, in a virtual environment):

```bash
pip install -r requirements.txt
python -m py_compile config.py handler/muse_llm.py handler/solver.py \
  handler/quiz_solver.py handler/forum_core.py
```

Rust (if you touched `rust/`):

```bash
cd rust/vclass_check && cargo check
cd ../vclass_bot && cargo check
```

Do not commit `target/`, `__pycache__/`, `muse_queue/`, `muse_answers/`,
`outputs/`, `temp/`, `state/`, `inbox/`, `outbox/`, `*.log`, or `.env`.
They are already covered by `.gitignore` - if one shows up in
`git status`, stop and fix the ignore rules before committing.

## Rules for Muse mode

- Muse mode (`LLM_PROVIDER=muse`) must never invent an answer. If the
  answer is not in `muse_answers/` yet, raise `MuseAnswerPending` with the
  `queue_id` and let the caller wait or retry.
- A pending quiz answer must never fall back to guessing an option. Leave
  the question unanswered.
- Do not add an LLM API key requirement to the default path. The default
  provider is `muse`; `openai_compatible` and `gemini` are opt-in.

## Rules for the Rust code

- Credentials and tokens come only from the environment or stdin at startup.
  Never hardcode an absolute machine path; use an environment variable with
  a relative-path default.
- Keep the checker check-only: no submissions, answers, or forum posts from
  the checker.

## Ethics boundary

Do not contribute injection scripts, APK patches, or payloads that read a
live exam and auto-answer it, or that manipulate a live quiz. Administrative
tools (deadline recaps, material downloads, notifications, practice
generation from slides) are welcome. See `AGENTS.md` section 0.

## Code style

- Python: follow the existing style in the file you touch; keep functions
  small and names descriptive.
- Rust: `cargo fmt` before committing if you changed Rust sources.
- Write user-facing text in Indonesian, matching the existing messages.
- Do not add emoji to bot messages or reports.
