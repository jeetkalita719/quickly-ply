# 17: /status, /profile and Profile updates

**What to build:** Let the user see the whole picture from their phone:
- `/status` shows counts per Application status and lists everything in Awaiting Review, Awaiting Input, Needs Me or Unconfirmed.
- `/profile` shows the current Profile.
- Sending an updated Profile file to the bot replaces the Profile only if it validates. Otherwise the bot explains what's wrong and keeps the old one.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] `/status` returns correct counts and the lists of waiting Applications.
- [ ] `/profile` returns a readable summary of the Profile.
- [ ] A valid Profile file replaces the old Profile and is used by the next Application.
- [ ] An invalid Profile file is rejected with a specific error, and the old Profile stays in use.
