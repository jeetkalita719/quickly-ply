# 12: Rephrasing, truthfulness checks and Gaps

**What to build:** Tailoring may now reword bullets toward the job description, under ADR-0004's rule that it never adds claims.

- **Truthfulness check.** A checker rejects any rewording that introduces a number not in its source item, or a skill or tool not in the Master Resume.
  - Ticket 13's drafted answers and cover letters need the same check (ADR-0004 applies to drafts too). `drafting._problems` checks length, banned phrases and grounding only, so an invented number or skill in a draft currently passes. Add the checker there as one more problem, so a draft that adds a claim is retried and then shown with a warning.
- **Gaps.** Requirements the job asks for that the Master Resume lacks are listed as Gaps in the review.
- **Job description source.** The job description comes from the application page when present, otherwise from the Lead's pasted text. The page wins on conflicts.
- **No job description.** If there is no job description at all, the agent asks the user for a one-line description as a Missing Answer.

**Blocked by:** 07, 11

**Status:** ready-for-agent

- [ ] A scripted rewording that keeps facts is accepted and appears in the PDF and the change list.
- [ ] A scripted rewording that adds a number, or a skill not in the Master Resume, is rejected and the original bullet is used.
- [ ] A job requirement absent from the Master Resume is shown as a Gap in the review and never appears in the resume.
- [ ] With a page job description and different pasted text, the page's version is used.
- [ ] With no job description anywhere, the Application goes to Awaiting Input with a request for a one-line role description.
