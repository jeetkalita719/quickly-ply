# 10: Form changed at submit, so re-review

**What to build:** At replay time, the form may no longer match the approved Fill Plan: fields may have been added, removed or relabelled, or have different options. When that happens, the agent does not submit. It rebuilds the Fill Plan and sends a fresh review showing what changed, returning the Application to Awaiting Review. If the rebuild itself is Blocked, the Application goes to Needs Me.

**Blocked by:** 03

**Status:** ready-for-agent

- [x] A fixture that changes its fields between visits causes Submitting → Awaiting Review, with a review listing the differences. Nothing is submitted.
- [x] Approving the new review submits the rebuilt Fill Plan.
- [x] A fixture that breaks on the second visit causes Submitting → Needs Me.

## Comments

**2026-12-08, built (agent).** All acceptance criteria are met. Each is covered by a test in `tests/test_form_changed.py`.
- **Detection:** each Fill Plan now records every field of the form as it was planned, blank ones included. Before filling each page, the replay compares what that page's fields ask with the plan's, and raises `FormChanged` on any difference, or if the form has fewer pages. What a field asks is `fill_plan.asks`: label, kind, required, and options in any order, since some forms shuffle them. Prefilled values don't count. A Fill Plan kept from before this ticket records no fields, so it keeps the old behaviour: a missing field is Blocked, and an added field isn't caught. Only Applications already in review when this ships have such plans.
- **Rebuild:** the agent fills the form in afresh in a new browser while the Application is still Submitting (the glossary's Submitting entry now says so). The fresh review goes out straight away, since the user's Submit caused it. It lists what changed, worked out by matching the approved and rebuilt field lists: relabelled in place, new, gone, other options, other kind, now required or optional. If the rebuild sees nothing the replay did, the review says so rather than listing nothing.
- **Fixture:** `FixtureServer.vary(fixture, *variants)` hands each later visit the next variant in a cookie. The Google-Form-style fixture has `changed` and `broken` variants.
- **Beyond the criteria**, each with a test:
  - A new question on the changed form is asked as a Missing Answer, Submitting → Awaiting Input. Answering it returns to Submitting, and then the fresh review goes out. Before this, answering always moved the Application to Filling, which isn't allowed from a pause in Submitting.
  - A CAPTCHA met while filling it in again carries on to the fresh review once solved.
- **Left as is** (code review). Each case is safe: nothing is sent without a fresh approval.
  - The change list is held only for the review it goes out with. If the agent restarts before the review is seen, the review is sent again without it. Both Fill Plan versions are kept in the tracker.
  - A restart while a rebuild waits on a CAPTCHA, after its questions were answered, starts the rebuild over. Those answers are Saved Answers by then, so they're usually reused.
  - A rebuild Blocked after a CAPTCHA is handed over with the submit's message ("I stopped before sending, because …"), not the changed-form one.

**Done (2026-12-08).** All acceptance criteria are met. Squash-merged into `main` (#16).
