# 08: Closed jobs and Needs Me handoffs

**What to build:** Handle two outcomes the agent can't push through:
- **Closed.** A job that no longer accepts applications is marked Closed, whether this is found during Filling or at Submitting.
- **Needs Me.** A Blocked page, such as a broken page or an unsupported widget, is handed back to the user to finish by hand. The handoff includes the link, every prepared value as copy-paste text, and "I applied" and "Skip" buttons.

**Blocked by:** 03

**Status:** ready-for-agent

- [x] A closed-job fixture moves the Application to Closed from Filling, and separately from Submitting, with a chat notice.
- [x] A broken-page fixture moves the Application to Needs Me. The handoff message contains the link and the prepared values as copyable text.
- [x] "I applied" marks the Application Submitted, recorded as confirmed by the user. "Skip" marks it Skipped.

## Comments

**Done (2026-12-02).** All acceptance criteria are met. Merged into `main` (#3).
