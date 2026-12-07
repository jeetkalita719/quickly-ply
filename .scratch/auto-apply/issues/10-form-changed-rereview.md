# 10: Form changed at submit, so re-review

**What to build:** At replay time, the form may no longer match the approved Fill Plan: fields may have been added, removed or relabelled, or have different options. When that happens, the agent does not submit. It rebuilds the Fill Plan and sends a fresh review showing what changed, returning the Application to Awaiting Review. If the rebuild itself is Blocked, the Application goes to Needs Me.

**Blocked by:** 03

**Status:** ready-for-agent

- [x] A fixture that changes its fields between visits causes Submitting → Awaiting Review, with a review listing the differences. Nothing is submitted.
- [x] Approving the new review submits the rebuilt Fill Plan.
- [x] A fixture that breaks on the second visit causes Submitting → Needs Me.

## Comments

**2026-12-08, built (agent).** All acceptance criteria are met. Each is covered by a test in `tests/test_form_changed.py`.
- **Detection:** each Fill Plan now records every field of the form as it was planned, blank ones included. Before filling each page, the replay compares that page's labels, kinds, required flags and options with the plan's, and raises `FormChanged` on any difference, or if the form has fewer pages. Prefilled values don't count. A Fill Plan kept from before this ticket records no fields, so it keeps the old behaviour: a missing field is Blocked.
- **Rebuild:** the agent fills the form in afresh in a new browser while the Application is still Submitting. The fresh review goes out straight away, since the user's Submit caused it. It lists what changed, worked out by matching the approved and rebuilt field lists: renamed in place, new, gone, other options, other kind, now required or optional.
- **Fixture:** `FixtureServer.vary(fixture, *variants)` hands each later visit the next variant in a cookie. The Google-Form-style fixture has `changed` and `broken` variants.
- **Beyond the criteria**, each with a test:
  - A new question on the changed form is asked as a Missing Answer, Submitting → Awaiting Input. Answering it returns to Submitting, and then the fresh review goes out. Before this, answering always moved the Application to Filling, which isn't allowed from a pause in Submitting.
  - A CAPTCHA met while filling it in again carries on to the fresh review once solved.
- **Left as is:** the change list is held only for the review it goes out with. If the agent restarts before the review is seen, the review is sent again without it. Both Fill Plan versions are kept in the tracker.
