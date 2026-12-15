# 17: /status, /profile and Profile updates

**What to build:** Let the user see the whole picture from their phone:
- `/status` shows counts per Application status and lists everything in Awaiting Review, Awaiting Input, Needs Me or Unconfirmed.
- `/profile` shows the current Profile.
- Sending an updated Profile file to the bot replaces the Profile only if it validates. Otherwise the bot explains what's wrong and keeps the old one.

**Blocked by:** 02

**Status:** ready-for-agent

- [x] `/status` returns correct counts and the lists of waiting Applications.
- [x] `/profile` returns a readable summary of the Profile.
- [x] A valid Profile file replaces the old Profile and is used by the next Application.
- [x] An invalid Profile file is rejected with a specific error, and the old Profile stays in use.

## Comments

**2026-12-02, built (agent).** All acceptance criteria are met. Each is covered by a test that drives the agent through the in-memory chat (`tests/test_status_and_profile.py`). Document downloads in the real Telegram transport are covered in `tests/test_telegram.py`.
- **Chat port:** a new `FileReceived` update carries a file the user sent. The Telegram transport downloads the allowed user's documents with `getFile`. A file Telegram won't give a bot (over 20 MB) is logged and dropped, so the updates around it still arrive.
- **Profile updates:** every file sent is read as a Profile file. It is validated with the same rules as at startup, and the bot also accepts UTF-8 with a byte order mark (as Notepad saves it). A valid file replaces the Profile file on the volume all at once, so it survives restarts. Fill Plans already built keep their values, and the reply says so.
- **Commands:** `/status` and `/profile` work even while a typed question waits. Other text starting with "/" still answers a waiting question; with no question waiting, the bot lists the commands.
- **Long messages:** the Telegram transport now splits text over Telegram's 4096-character limit at line breaks and puts the buttons on the last part. Without this, a long `/profile` or `/status` would get no reply.
- **Left for later:**
  - While the bot waits for a valid Profile at startup, it can't take one from chat; it still has to be uploaded to the volume (`docs/deploy.md`).
  - An Application already in Awaiting Input finishes with the Profile values its Fill Plan was built from.

**Done (2026-12-05).** All acceptance criteria are met. Merged into `main` (#8).
