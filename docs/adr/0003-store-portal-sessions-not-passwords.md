# Store Portal Sessions from a one-time live login, never passwords

Account-based portals (Workday and similar) are in scope, so the agent needs to be logged in. The user logs in once per portal tenant through the cloud browser's live view on their phone, and the agent saves that browser state as a Portal Session to reuse on later Applications; when it expires, the user is asked to log in live again (Awaiting Input). The agent never stores passwords and never creates accounts; the user signs up themselves in the live view.

## Considered Options

- Never store any login, sending every login wall to Needs Me: safest, but makes the most common ATS portals permanently manual.
- Store passwords and log in automatically: rejected; holding credentials is a larger blast radius than holding expiring sessions, and many portals add email or OTP checks anyway.

## Consequences

- Portal Sessions are secrets: kept encrypted, out of the public repo, one per tenant.
- A tenant is the host of the Apply URL, the one thing known before a browser opens, which is when a provider's profile must be chosen. A login met on another host while applying is saved into the same Portal Session.
- A login wall is any page asking for a password. It is shown in a browser started from the tenant's Portal Session, so the login is saved into it when that browser closes, and the work starts over from the Apply URL, logged in. An expired Portal Session is found the same way: the login wall shows again.
- Kernel holds and encrypts the Portal Sessions it keeps as profiles. The local Chromium provider keeps each one's cookies under `DATA_DIR`, encrypted with `PORTAL_SESSION_KEY`. The tracker records only each tenant's created and last-used times.
- The cloud browser service must support an interactive live view usable on a phone and persistent browser profiles; this constrains which service can be used.
