# 02: Walking skeleton: paste a link, get a review

**What to build:** The thinnest end-to-end path through the agent at the agreed test seam:

1. The user pastes one link to a single-page, Google-Form-style fixture into the chat.
2. The agent replies with a Batch receipt and creates an Application.
3. The agent fills a Fill Plan from the Profile.
4. The agent sends a review with a screenshot of the filled form, the filled fields, and Submit and Skip buttons. Skip works.

This ticket also establishes:
- the tracker;
- the Application status rules;
- Profile loading;
- the first fixture form;
- the five adapter interfaces, each with its test stand-in: an in-memory chat, local Chromium serving fixture forms, a scripted fake LLM, an in-memory file store, and a controllable clock.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] A test pastes a fixture link into the in-memory chat and receives a receipt saying one new Lead was found.
- [ ] The Application moves Queued → Filling → Awaiting Review, and every transition is recorded with a timestamp. Disallowed transitions are rejected.
- [ ] The review message shows the company and role, a screenshot of the filled fixture form, the Profile-sourced values, and Submit and Skip buttons.
- [ ] Each Fill Plan entry records label, kind, required flag, value and source.
- [ ] Tapping Skip moves the Application to Skipped and the chat confirms it.
- [ ] The Profile loads from a Profile file and is validated. A sample (fake) Profile ships with the repo.
- [ ] Tests assert only chat messages, stored Application state and what the fixture received. No internal mocks.
- [ ] A message from any Telegram user other than the configured one is ignored.
