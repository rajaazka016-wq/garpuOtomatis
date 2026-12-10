# Security Policy

![Security](https://img.shields.io/badge/security-report--privately-red?logo=github)
![Public repo](https://img.shields.io/badge/repo-public-orange)
![Secrets](https://img.shields.io/badge/secrets-never--commit-red)

## This is a public repository

Everything committed here is visible to anyone. Never commit:

- `.env` files or any file containing real credentials
- Telegram bot tokens
- V-Class / Microsoft account passwords
- LLM API keys
- Student IDs, personal email addresses, or full names
- Absolute machine paths (use environment variables with relative defaults)
- Task inbox/outbox files, answer queues (`muse_queue/`, `muse_answers/`),
  `outputs/`, `temp/`, `state/`, or log files

Placeholders in `.env.example` are fine. Real values are never fine.

## Before every push

1. Run `git status` and confirm only intended files are included.
2. Confirm no `.env`, `*.pem`, or `*.key` file is tracked
   (`git ls-files | grep -iE '\.env$|\.pem$|\.key$'` should print nothing).
3. Search the diff for token patterns (`ghp_`, `gho_`, long `sk-`,
   `xox[baprs]-`) and for filled values of `TELEGRAM_BOT_TOKEN`,
   `VCLASS_PASSWORD`, and `LLM_API_KEY` outside `.env.example`.
4. Confirm `.gitignore` covers `.env`, `muse_queue/`, `muse_answers/`,
   `outputs/`, `temp/`, `state/`, `*.log`, `target/`, `inbox/`, and
   `outbox/`.

## Reporting a problem

If you find a secret, token, or personal data committed to this repository,
do not open a public issue about it. Contact a maintainer privately so the
secret can be revoked and the history cleaned up first.

If you find a security bug in the code (for example, a path that lets quiz
answers be submitted without review, or credentials written to a log),
please open an issue describing the impact and a minimal reproduction, or
contact a maintainer privately if the issue would expose a live account.
