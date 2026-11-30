# The user approves a Fill Plan, which is replayed in a fresh browser at submit time

Approval can come hours after filling, long after a live browser's session and form tokens would have expired, and keeping one browser open per Application needs an always-on browser. So the agent records a Fill Plan (field → value, including the Tailored Resume), the user reviews that, and on approval the agent re-fills the form in a fresh browser, verifies every field took its value, and only then clicks the final button. If the form no longer matches the plan, the agent rebuilds the Fill Plan and sends it back for a fresh review (Awaiting Review), showing what changed; only a rebuild that is itself Blocked goes to Needs Me.

## Consequences

- What the user approves is the plan, not the literal page; the replay-and-verify step is what makes that safe.
- Edits are edits to the plan, so they need no live browser.
- Anything that needs the user mid-submit (a CAPTCHA, an expired Portal Session) happens at approval time, while the user is already on their phone.
- During Filling the agent may click Next/Continue to see later pages, but never a button that may be the final one; when unsure, a button is treated as final.
