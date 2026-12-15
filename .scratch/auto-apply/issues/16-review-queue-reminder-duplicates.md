# 16: Review queue, reminder and duplicate warning

**What to build:**
- **One review at a time.** Reviews arrive oldest first, with an "N more waiting" footer. The next one arrives once the user acts.
- **Urgent prompts jump the queue.** Prompts caused by the user's latest action, such as a CAPTCHA right after Submit, skip the queue.
- **Daily reminder.** A reminder is sent at 20:00 IST if anything has waited in Awaiting Review or Awaiting Input for more than 24 hours.
- **Duplicate warning.** A review warns, without blocking, when an earlier Application had a closely matching company and role through a different Apply URL.

**Blocked by:** 03

**Status:** ready-for-agent

- [x] Three Applications reaching Awaiting Review produce one review message with "2 more waiting". Acting on it sends the next.
- [x] With the controllable clock, the reminder fires at 20:00 IST only when something has waited over 24 hours, and at most once a day.
- [x] A second Application for the same company and role via another link shows a duplicate warning naming the earlier Application's date. Submit still works.

## Comments

**Done (2026-12-08).** All acceptance criteria are met. Merged into `main` (#14). Covered by `tests/test_review_queue.py`.
