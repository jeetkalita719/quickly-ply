# 15: Free-text edits

**What to build:** On a review, the user can reply in plain words ("change notice period to 30 days", "put the LangGraph project back") instead of tapping Submit or Skip. The agent:
1. turns the reply into a structured change set against the current Fill Plan and Tailored Resume;
2. makes a new Fill Plan version;
3. sends a fresh review showing old → new for each change.

An ambiguous instruction gets a clarifying question instead of a guess. Approving always applies to the version the user was last shown.

**Blocked by:** 11

**Status:** ready-for-agent

- [x] A field edit produces a new review showing the old and new value, and a new Fill Plan version is stored.
- [x] A resume edit produces a new PDF and change list in the new review.
- [x] A scripted ambiguous instruction produces a clarifying question and no change.
- [x] A scripted edit that touches the wrong field is visible as such in the old → new list.
- [x] Tapping Submit on an older review after an edit submits nothing and points the user to the latest version.

## Comments

**2026-12-08, built (agent).** All acceptance criteria are met. Each is covered by a test in `tests/test_free_text_edits.py`.
- **Routing:** reviews now have Submit, Edit and Skip (story 47). A plain reply to the review in front of the user edits it, with no tap needed. A message with a link, or since ticket 20 an email address, is still a Batch, so pasting job posts keeps working. After tapping Edit, or when answering a clarifying question, the next message is an edit even if it holds a link, such as a new LinkedIn URL.
- **Change set:** `editing.edit` asks the LLM for field values by label and page, plus Master Resume item IDs to put onto (first, so they're last to be dropped) or take off the Tailored Resume. Or it asks a clarifying question, which changes nothing. Each value is checked: the field must be on the form, an option must be one it offers, a required field can't be cleared, and nothing is typed into a file field, the resume-link field, a checkbox group or a password field. A value too long for the field is refused too. Refused changes are listed with why.
- **Tailored Resume:** it now stores its ranking, kept items and rewordings, so an edit remakes it with the same rewordings and Gaps (no new claims). A new PDF is stored and, for a link field, shared. A Tailored Resume made before this ticket can't be edited. The edit says so.
- **Versions:** an edit keeps a new Fill Plan version with the previous screenshots, since an edit needs no browser (ADR-0001). The review says the screenshots predate the change. Awaiting Review → Awaiting Review is recorded. Submit buttons carry the version. One from an older review, or from before this ticket, sends nothing and re-sends the latest review.
- **ADR-0008** gains a line: values the user dictates aren't checked for claims, since every change shows old → new instead. A malformed edit reply changes nothing and doesn't hand the Application over.
- **Left as is** (code review):
  - `_refusal` mirrors the Fill Plan builder's rules rather than sharing one check. The builder's rules are inline and LLM-specific.
  - A restart between keeping the new version and recording the transition leaves version 2 without its change list. It's still safe, because the review is re-sent with version 2's Submit.
  - An edited value isn't saved as a Saved Answer. Editing Saved Answers in chat is out of scope.

**Done (2026-12-09).** All acceptance criteria are met. Merged into `main` (#18).
