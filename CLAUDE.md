# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## State of the repo

The application is a Python package in `src/quickly_ply/`, managed with `uv`:

- `uv sync`, then `uv run playwright install chromium` once: installs dependencies and the local Chromium the tests drive.
- `uv run pytest`: the test suite. Tests drive the agent through its chat edge using the stand-ins in `tests/standins/`, and the forms they fill are in `tests/fixtures/`.
- `uv run mypy`: typechecks `src` and `tests` in strict mode.
- `uv run --env-file .env pytest -m smoke -s`: the contract smoke tests in `tests/smoke/`, one real round-trip per real adapter. They need real keys and are excluded from the default run.
- `uv run --env-file .env python -m quickly_ply`: runs the bot. `.env.example` lists every setting.

`src/quickly_ply/ports.py` holds the six adapter interfaces: chat, browser, link resolver, LLM, file store and clock. The real adapters are in `src/quickly_ply/adapters/`, and `src/quickly_ply/config.py` picks them from environment variables. Tests use the stand-ins in `tests/standins/`. Deployment to Fly.io is described in `docs/deploy.md`. `profile.sample.json` is the fake sample Profile; a real one goes in `profile.local.json`, which is gitignored.

The repo also holds a set of installed agent skills:

- `.agents/skills/<name>/SKILL.md`: 39 skills installed from the GitHub repo `mattpocock/skills`.
- `skills-lock.json`: pins each skill to a source commit and content hash. The skills are managed by an installer, so don't hand-edit them. Re-install or update through the installer so the lock file stays consistent.

This folder is its own git repo, with GitHub remote `jeetkalita719/quickly-ply` (public). Work follows GitHub Flow:
- one branch per ticket, named like `02-walking-skeleton`;
- push the branch and open a pull request;
- squash-merge into `main` once checks pass.

Never commit straight to `main`.

`main` is protected on GitHub: changes reach it only through a pull request, and force pushes are blocked. The repo is public, so nothing private goes in it: no secrets, no real Profile, no personal data beyond what is already there.

The parent `E:\` drive is a separate, unrelated repo (its remote is a LangGraph project). Never push from there.

## Skills are not auto-discovered by Claude Code

Claude Code looks for skills in `.claude/skills/` (project) or `~/.claude/skills/` (personal). The skills here live in `.agents/skills/`, which Claude Code does not scan, so they do not appear under `/`. Each skill also carries an `agents/openai.yaml`, which suggests the installer targeted a different agent (Codex-style).

To make them invocable, either copy or symlink each skill folder into `.claude/skills/` (the `agents/` subfolders can be ignored), or re-run the installer targeting Claude Code.

## Skill layout

Each skill is a folder with a `SKILL.md` (YAML frontmatter with `name` and `description`, then instructions). Some also have companion docs the main file references, such as `DEEPENING.md` or `ADR-FORMAT.md`, and helper scripts in `scripts/`. Several skills (`tdd`, `domain-modeling`, `codebase-design`) expect a `GLOSSARY.md` and ADRs in the target project. `setup-matt-pocock-skills` configures the issue tracker and triage labels those skills use.

## Agent skills

### Issue tracker

Issues and specs are local markdown files under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`), recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one root `GLOSSARY.md` plus `docs/adr/`. See `docs/agents/domain.md`.
