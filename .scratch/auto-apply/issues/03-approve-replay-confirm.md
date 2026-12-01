# 03: Approve, replay and confirm

**What to build:** Approving a review submits the Application safely, per ADR-0001. When the user taps Submit, the agent:

1. opens a fresh browser;
2. replays the approved Fill Plan;
3. reads every field back to verify it;
4. clicks the final button;
5. classifies the result page.

A confirmed result marks the Application Submitted and sends "Submitted ✓" with a screenshot of the confirmation page. If no confirmation appears, the Application is marked Unconfirmed and the user gets "It went through" and "It didn't" buttons.

**Blocked by:** 02

**Status:** ready-for-agent

- [x] Tapping Submit moves the Application Awaiting Review → Submitting, and the fixture form receives exactly the approved Fill Plan values.
- [x] Replay happens in a fresh browser session, not the one used for filling.
- [x] A confirmation fixture page leads to Submitted, recorded as confirmed by the site, with a "Submitted ✓" message carrying a screenshot.
- [x] A post-submit fixture page without confirmation leads to Unconfirmed, with "It went through" and "It didn't" buttons.
- [x] "It went through" marks the Application Submitted, recorded as confirmed by the user. "It didn't" returns it to Awaiting Review for a fresh approval.
- [x] Nothing in Submitting or Unconfirmed is ever retried without a new approval. A test proves no second submission reaches the fixture.

## Comments

**2026-12-01, built (agent).** All acceptance criteria are met. Each is covered by a test in `tests/test_submitting.py` that drives the agent through the in-memory chat.
- **Fresh browser:** the fixture server gives each browser a cookie. A test checks that the browser that submitted is not the one that filled.
- **Confirmation:** a result page counts as confirmed only if its text changed after the click and matches a known confirmation phrase. Anything else is Unconfirmed, so an unrecognised page can never mark an Application Submitted.
- **No retry:** only Awaiting Review can move to Submitting. An old or double-tapped Submit is refused with a message, and tests prove the fixture receives one submission.
- **Read-back:** if a field doesn't hold its planned value after the replay, the Submit button is never pressed. The same happens if a planned field is missing or the final button is ambiguous. The Application goes to Needs Me with "Nothing was sent".
- **Left for later tickets** (found in code review):
  - A missing or changed field goes to Needs Me for now. Ticket 10 replaces this with a rebuild and re-review.
  - The Needs Me message has no prepared values or "I applied" / "Skip" buttons yet (08).
  - An unexpected browser error during replay leaves the Application in Submitting with no message (08). It is never retried, but the user isn't told.
  - The result-page screenshot is sent in chat but not kept in the tracker as confirmation evidence (spec story 72).
  - The final-button rule recognises only one Submit/Apply/Send/Finish button (09), and the confirmation phrase list is narrow, so real sites will often end up Unconfirmed (04/22).

**Done (2026-12-01).** All acceptance criteria are met. Squash-merged into `main`.
