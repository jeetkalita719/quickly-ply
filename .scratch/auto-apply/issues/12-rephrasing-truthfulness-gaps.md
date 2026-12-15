# 12: Rephrasing, truthfulness checks and Gaps

**What to build:** Tailoring may now reword bullets toward the job description, under ADR-0004's rule that it never adds claims.

- **Truthfulness check.** A checker rejects any rewording that introduces a number not in its source item, or a skill or tool not in the Master Resume.
  - Ticket 13's drafted answers and cover letters need the same check (ADR-0004 applies to drafts too). `drafting._problems` checks length, banned phrases and grounding only, so an invented number or skill in a draft currently passes. Add the checker there as one more problem, so a draft that adds a claim is retried and then shown with a warning.
- **Gaps.** Requirements the job asks for that the Master Resume lacks are listed as Gaps in the review.
- **Job description source.** The job description comes from the application page when present, otherwise from the Lead's pasted text. The page wins on conflicts.
- **No job description.** If there is no job description at all, the agent asks the user for a one-line description as a Missing Answer.

**Blocked by:** 07, 11

**Status:** ready-for-agent

- [x] A scripted rewording that keeps facts is accepted and appears in the PDF and the change list.
- [x] A scripted rewording that adds a number, or a skill not in the Master Resume, is rejected and the original bullet is used.
- [x] A job requirement absent from the Master Resume is shown as a Gap in the review and never appears in the resume.
- [x] With a page job description and different pasted text, the page's version is used.
- [x] With no job description anywhere, the Application goes to Awaiting Input with a request for a one-line role description.

## Comments

**Implemented (2026-12-06).** Notes for review and later tickets:

- The LLM's selection reply may carry a rephrasing per experience bullet (projects aren't reworded) and a list of Gaps. The review lists reworded bullets on a "Reworded:" change line, quoting the Master Resume's words, and shows Gaps in their own section after the Tailored Resume.
- The truthfulness check is deterministic. A rephrasing is rejected, and the bullet keeps its Master Resume words, if:
  - it has a number, taken with a unit written straight after it (`40%`, `10x`, `7B`), that its source bullet doesn't;
  - a word in it names something but isn't in the Master Resume. A word names something if it has a capital after its first letter, a digit or a symbol (`+#./`), a capital mid-sentence, or if the job description writes it that way. So "kubernetes" is caught when the job says "Kubernetes";
  - it mentions a Gap.
- Known limits of the check, safe in one direction and loose in the other:
  - It doesn't catch spelled-out numbers, lowercase tool names the job description never writes as names, a tool as a sentence's first word, or lowercase multi-word skills.
  - It accepts a skill that the Master Resume states for a different job.
  - It rejects rephrasings that borrow the job's capitalised words even when they're harmless.
  - The prompt forbids all of these too. Tighten the check if real rewordings slip through.
- Gaps the Master Resume already mentions, word for word, are dropped from the list.
- Drafts (ticket 13) use the same check, `tailoring.added_claims`, as one more problem in `drafting._problems`. A draft that adds a claim is retried, told what it added, and then shown with a warning. Drafts differ from rephrasings in three ways:
  - their numbers may come from anywhere in the Master Resume;
  - the company, role and the applicant's name may be named freely;
  - a capital mid-sentence alone doesn't mark a name, since letters capitalise "Dear Hiring Manager". So a plain capitalised tool the job never mentions ("Kafka") gets past the check in a draft.
- Job description source: the Fill Plan reply says whether the page describes the job. If it does, the whole page text is the job description, and pasted text is ignored, so the page always wins. Otherwise the text pasted around the link is used, without the link.
- The Tailored Resume and the drafts both use the plan's job description. Drafts were using the raw page text until now.
- The one-line description is asked only when the form has a resume field or something to draft, since nothing else uses the job description. Gaps exist only for forms with a resume field.
- The description question is a Missing Answer that isn't a form field: `JOB_DESCRIPTION` (-1) leads `PlannedApplication.missing`. It's asked first, so the Tailored Resume and the drafts are made as soon as it's answered. The reply isn't kept as a Saved Answer, because it describes this job only.
- Multi-page forms (ticket 09): `with_page` keeps the `-1` marker unshifted and keeps the first job description found. Pages planned after the user's answer use that answer when they have no description of their own.
- Known gap: a job description that only appears on a separate job page (a Workday job page whose Apply link leads to the form) isn't read, because Form work passes the LLM the form pages' text. Such Applications fall back to the pasted text, or to the question.

**Done (2026-12-06).** All acceptance criteria are met. Merged into `main` (#12).
