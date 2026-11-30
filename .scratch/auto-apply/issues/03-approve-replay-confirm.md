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

- [ ] Tapping Submit moves the Application Awaiting Review → Submitting, and the fixture form receives exactly the approved Fill Plan values.
- [ ] Replay happens in a fresh browser session, not the one used for filling.
- [ ] A confirmation fixture page leads to Submitted, recorded as confirmed by the site, with a "Submitted ✓" message carrying a screenshot.
- [ ] A post-submit fixture page without confirmation leads to Unconfirmed, with "It went through" and "It didn't" buttons.
- [ ] "It went through" marks the Application Submitted, recorded as confirmed by the user. "It didn't" returns it to Awaiting Review for a fresh approval.
- [ ] Nothing in Submitting or Unconfirmed is ever retried without a new approval. A test proves no second submission reaches the fixture.
