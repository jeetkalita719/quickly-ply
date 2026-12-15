# 18: CAPTCHAs through live view

**What to build:** When the agent meets a CAPTCHA during Filling or Submitting, the Application goes to Awaiting Input and the user gets a live-view link to the cloud browser. Once the user solves it, the agent continues from where it paused, returning to the status it paused from. No CAPTCHA-solving service is used.

**Blocked by:** 03, 07

**Status:** ready-for-agent

- [x] A CAPTCHA fixture during Filling moves the Application to Awaiting Input and sends a live-view link. The test clears the CAPTCHA through the stand-in, and filling resumes.
- [x] A CAPTCHA during Submitting returns the Application to Submitting once it's cleared, and the submission completes.
- [x] A CAPTCHA prompt caused by the user's Submit tap is sent immediately, ahead of queued reviews.

## Comments

**Done (2026-12-05).** All acceptance criteria are met. Merged into `main` (#6). Covered by `tests/test_captchas.py`. The Submit-tap prompt jumping the queue is also covered in `tests/test_review_queue.py`.
