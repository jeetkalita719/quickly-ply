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
