# 04: Go live on the phone

**What to build:** Replace the test stand-ins with the real services and deploy, so the user can use the agent from their phone:
- real Telegram transport, using long polling and accepting only the configured user ID;
- Kernel as the real cloud browser provider, as chosen in ticket 01 (ADR-0005): phone-sized live-view sessions in kiosk mode;
- the real OpenAI-backed LLM;
- a Fly.io deployment on one always-on small machine, with a persistent volume for the database and files.

All secrets come from environment configuration. Contract smoke tests prove each real adapter behaves like its stand-in.

**Blocked by:** 01, 03

**Status:** ready-for-agent

- [x] The bot runs on Fly.io and survives a restart with tracker data intact on the volume.
- [x] Pasting a real Google Form link from the user's phone produces a real review. Tapping Submit on a test form the user controls produces "Submitted ✓".
- [x] Messages from any other Telegram account are ignored.
- [x] Switching browser provider or LLM provider is a configuration change, with no code edits.
- [x] Contract smoke tests do one real round-trip each for Telegram, the browser provider (session, live-view URL, profile save and reuse) and the LLM (structured output). They are run by hand and excluded from the default test run.
- [x] No secret appears in the repository.
- [x] The GitHub repo `jeetkalita719/quickly-ply` is switched to public after a final check of history for secrets and personal data. The local pre-push hook is removed, and all local work is pushed. `main` is protected: a pull request is required before merging, and force pushes are blocked.

## Comments

**2026-12-01, code built (agent); going live is the user's part.** The code, deploy config and smoke tests are done. No box is ticked yet, because each criterion needs a real account to verify.
- **Telegram:** `adapters/telegram.py` long-polls and drops anything not from `TELEGRAM_USER_ID`, including messages with no sender. Offline tests in `tests/test_telegram.py` drive it against a fake Bot API, a seam agreed for this ticket. Tall screenshots fall back to a document. Text too long for a caption follows the photo.
- **Kernel:** `adapters/kernel.py` opens 390×844 sessions in kiosk mode. A Portal Session is a named Kernel profile, saved on close.
- **OpenAI:** `adapters/openai_llm.py` uses structured output.
- **Configuration:** `config.py` builds every adapter from the environment. Providers come from a registry, so switching is a configuration change. Only OpenAI exists as an LLM so far, by the user's choice.
- **Deploy:** `Dockerfile` and `fly.toml` set up one always-on machine with a volume at `/data`. `docs/deploy.md` is the runbook. The Profile is uploaded to the volume, and the bot waits for it.
- **Smoke tests:** `tests/smoke/` holds one per adapter, run with `-m smoke`, never by default. None has been run against real services yet.
- **History check:** no keys, secret files or personal contact data appear in any commit's contents. The author email on commits is the user's personal Gmail address, which becomes public with the repo.
- **Known gap, for ticket 08:** if handling one update raises, the rest of that `receive()` batch is acknowledged without being handled, and an Application left in Filling stays there. The main loop logs the error and tells the user.

**2026-12-01, smoke tests passed (user).** The user ran `uv run --env-file .env pytest -m smoke -s`, and all three passed against the real services. Telegram: the user tapped the button on their phone and got "Smoke test passed ✓". Kernel: the session was 390 px wide, had a live-view URL, and a cookie saved in one session was found in the next. OpenAI: a structured Fill Plan for the sample Profile came back.

**2026-12-02, live on Fly.io (user + agent).** The bot is deployed as app `quickly-ply` in Singapore (`sin`), because Fly no longer offers Mumbai. It ran on the fake sample Profile, against a Google Form the user owns. Pasting the link gave a review with a screenshot, and tapping Submit gave "Submitted ✓", with the response in the form.
- **Free plan:** Fly stops machines after 5 minutes until the account picks a plan. The user chose the Free plan ($5 of usage a month).
- **libatomic1:** the first real fill crashed because Playwright's bundled Node driver needs `libatomic1`, which the slim image lacks. The Dockerfile now installs it. That crash left the Application stuck in Filling (the ticket 08 gap), so its tracker row was deleted by hand.
- **Silent Submit:** Submit gives no feedback for the 30–60 seconds the replay takes. A "Submitting…" acknowledgement would help.
- **Restart survival:** after `fly machine restart`, pasting the same link again gave "Found 1 Lead: 0 new.", so the tracker survived on the volume.
- **Strangers:** a message from another Telegram account got no reply.
- **Provider switching:** done through `BROWSER_PROVIDER`, `LLM_PROVIDER` and `LLM_MODEL` (see `docs/deploy.md`), with no code edits.

**2026-12-02, public (user + agent).** A final scan of all history found no keys, no secret files and no personal contact data in file contents. The author email on commits stays the user's Gmail address, by the user's choice. Ticket 04 was squash-merged into `main` locally, the pre-push hook was deleted, and `main` was pushed. The user then switched the repo to public and added a branch ruleset on `main`: pull request required, force pushes blocked, deletion blocked. GitHub's API confirms both. From here on, changes reach `main` only through pull requests.

**Done (2026-12-02).** All acceptance criteria are met. Merged into `main` (#1).
