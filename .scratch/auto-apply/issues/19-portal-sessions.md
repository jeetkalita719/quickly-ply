# 19: Portal Sessions

**What to build:** Account-based portals work after a one-time login, per ADR-0003.

1. When the agent meets a login wall, the Application goes to Awaiting Input and the user gets a live-view link to log in, or to sign up themselves.
2. The resulting browser state is saved as a Portal Session: encrypted, one per portal tenant.
3. The Portal Session is reused for later Applications on that tenant.
4. An expired Portal Session triggers a fresh live-view login request.

The agent never creates accounts or stores passwords.

**Blocked by:** 09, 18

**Status:** ready-for-agent

- [x] A login-wall fixture produces a live-view login prompt. After the test logs in through the stand-in, filling continues and a Portal Session is saved for that tenant.
- [x] A second Application on the same tenant starts logged in, with no prompt.
- [x] Two different tenants of the same portal get separate Portal Sessions.
- [x] An expired session produces a fresh login prompt, and the Application waits in Awaiting Input.
- [x] Stored Portal Sessions are encrypted, and no password is ever stored.
- [x] A form asking for a password goes to the live-view login instead of being Blocked (the stopgap in ADR-0008), and no Portal Session data reaches the LLM.

## Comments

**2026-12-08, built (agent).** All acceptance criteria are met. Each is covered by a test in `tests/test_portal_sessions.py`.
- **Login wall:** any page asking for a password (glossary: Login Wall). Form work stops at it before anything is planned, so neither the page nor a password reaches the LLM. It is held for the live view as a CAPTCHA is: `CaptchaFound`/`CaptchaHold` became `LiveViewNeeded`/`LiveViewHold`, with a `Wait` of CAPTCHA or login. Once the wall is gone, the work starts over from the Apply URL, logged in. An expired Portal Session is found the same way, and the prompt says it expired.
- **Portal Sessions:** one per Tenant, the Apply URL's host (ADR-0003). A login wall met in a browser not started from the Tenant's Portal Session is reopened in one that is, so the login is saved into it when that browser closes. The provider holds the login: Kernel as an encrypted profile, local Chromium as cookies under `DATA_DIR` encrypted with the new `PORTAL_SESSION_KEY`, which `BROWSER_PROVIDER=local` now requires. The tracker keeps only each Tenant's created and last-used times.
- **Fixture:** `FixtureServer.require_login(fixture)` puts a fixture behind a sign-in page per host, so `acme.localhost` and `initech.localhost` are separate Tenants, and `expire_logins()` ends every login. The stand-in's `log_in` signs in through the live view.
- **Beyond the criteria**, from code review, with a test: while a Tenant's Portal Session is open in a browser held for the live view, other Queued Applications on it wait until it closes, since Kernel warns that parallel writers can corrupt a profile.
- **Left as is:**
  - Only a visible password field counts as a login wall, so email-first, SSO-only and magic-link logins aren't caught yet.
  - Local Chromium saves cookies only, not localStorage.
  - A hold lost in a restart is met afresh, as with CAPTCHAs, and its orphaned Kernel browser keeps writing to the profile until it times out.
  - A Submit tapped while the same Tenant's login is held open isn't deferred.
  - The live login hasn't been smoke-tested on Kernel against a real portal.

**Done (2026-12-09).** All acceptance criteria are met. Merged into `main` (#20).
