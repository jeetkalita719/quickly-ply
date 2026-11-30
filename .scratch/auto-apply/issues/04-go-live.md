# 04: Go live on the phone

**What to build:** Replace the test stand-ins with the real services and deploy, so the user can use the agent from their phone:
- real Telegram transport, using long polling and accepting only the configured user ID;
- Kernel as the real cloud browser provider, as chosen in ticket 01 (ADR-0005): phone-sized live-view sessions in kiosk mode;
- the real OpenAI-backed LLM;
- a Fly.io deployment on one always-on small machine, with a persistent volume for the database and files.

All secrets come from environment configuration. Contract smoke tests prove each real adapter behaves like its stand-in.

**Blocked by:** 01, 03

**Status:** ready-for-agent

- [ ] The bot runs on Fly.io and survives a restart with tracker data intact on the volume.
- [ ] Pasting a real Google Form link from the user's phone produces a real review. Tapping Submit on a test form the user controls produces "Submitted ✓".
- [ ] Messages from any other Telegram account are ignored.
- [ ] Switching browser provider or LLM provider is a configuration change, with no code edits.
- [ ] Contract smoke tests do one real round-trip each for Telegram, the browser provider (session, live-view URL, profile save and reuse) and the LLM (structured output). They are run by hand and excluded from the default test run.
- [ ] No secret appears in the repository.
- [ ] The GitHub repo `jeetkalita719/quickly-ply` is switched to public after a final check of history for secrets and personal data. The local pre-push hook is removed, and all local work is pushed. `main` is protected: a pull request is required before merging, and force pushes are blocked.
