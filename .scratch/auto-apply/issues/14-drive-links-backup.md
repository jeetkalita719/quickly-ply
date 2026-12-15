# 14: Drive resume links and nightly backup

**What to build:**
- **Resume links.** Forms that ask for a resume link instead of a file get a link to that Application's Tailored Resume. The resume is uploaded to a dedicated Google Drive folder and shared "anyone with the link".
- **Nightly backup.** The tracker database is copied to the same folder every night.
- **Drive adapter.** This adds the real Drive adapter, which needs a one-time Google sign-in, alongside the in-memory stand-in, plus its contract smoke test.

**Blocked by:** 11

**Status:** ready-for-agent

- [x] A fixture field asking for a resume link receives a share link from the file store, pointing at that Application's Tailored Resume.
- [x] Advancing the controllable clock past the nightly time places a database backup in the file store.
- [x] A hand-run smoke test uploads a file to the real Drive folder and gets a working share link.

## Comments

**Built (2026-12-07).** Merged into `main` (#13). The first two criteria are covered by `tests/test_drive_links_backup.py`. The real-Drive smoke test (`tests/smoke/test_drive_smoke.py`) exists but hasn't been run by hand yet, because no Google sign-in is set up. The ticket is done once it passes.

**Done (2026-12-15).** All acceptance criteria are met. The user signed in to Google, and both Drive smoke tests passed against the real folder: a file read back, was private until shared, and its share link opened for anyone.
