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

- [x] A test pastes a fixture link into the in-memory chat and receives a receipt saying one new Lead was found.
- [x] The Application moves Queued → Filling → Awaiting Review, and every transition is recorded with a timestamp. Disallowed transitions are rejected.
- [x] The review message shows the company and role, a screenshot of the filled fixture form, the Profile-sourced values, and Submit and Skip buttons.
- [x] Each Fill Plan entry records label, kind, required flag, value and source.
- [x] Tapping Skip moves the Application to Skipped and the chat confirms it.
- [x] The Profile loads from a Profile file and is validated. A sample (fake) Profile ships with the repo.
- [x] Tests assert only chat messages, stored Application state and what the fixture received. No internal mocks.
- [x] A message from any Telegram user other than the configured one is ignored.

## Comments

**2026-12-01, built (agent).** All acceptance criteria are met, and each is covered by a test that drives the agent through the in-memory chat (`tests/test_walking_skeleton.py`, `tests/test_profile_file.py`). Run them with `uv run pytest`.
- **Adapters:** the five interfaces are in `src/quickly_ply/ports.py`, and their stand-ins are in `tests/standins/`. Local Chromium is reached over CDP, the same way Kernel will be.
- **Fill Plan builder:** the LLM only maps a field to a Profile key or picks an option. Text values are copied from the Profile, and an option the form doesn't offer is dropped. A test proves a misbehaving LLM can't change either.
- **Review fixes:** re-pasting a tracked link no longer crashes, and the receipt counts it as not new. Tapping Submit replies that submitting isn't built yet.
- **Left for later tickets** (found in code review):
  - Fields the LLM doesn't map are left out of the Fill Plan, instead of becoming Missing Answers (07).
  - Derived answers (e.g. "Yes, within India" → "Yes") show as plain Profile values, not judgment fields (22).
  - A browser failure or `UnsupportedField` leaves the Application in Filling with no message (08).
  - Fields are matched by label, which breaks if two fields share a label (22).
  - The receipt doesn't explain drops yet (05).

**Done (2026-12-01).** All acceptance criteria are met. Squash-merged into `main`.
