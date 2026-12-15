# 11: Tailored Resume: select, render, upload

**What to build:** Each Application gets a one-page Tailored Resume built from the Master Resume.

- The Master Resume is structured data with stable item IDs.
- The LLM selects and orders items for the job.
- The template takes employers, titles and dates from the Master Resume, never from LLM text.
- The resume is rendered with Typst through one fixed template. If it runs past one page, the lowest-ranked items are dropped.
- The PDF is attached to the review with a short change list.
- It is uploaded to file fields under a neutral filename and stored with the Application as sent.

**Blocked by:** 03

**Status:** ready-for-agent

- [x] The Master Resume loads from the Profile and is validated. The sample Profile includes a fake Master Resume longer than one page.
- [x] The review attaches a one-page PDF and a change list describing what was selected, moved or dropped.
- [x] A scripted selection that overflows one page is trimmed to one page before the review.
- [x] The fixture's file field receives the PDF under a neutral filename built from the user's name.
- [x] The exact PDF sent is stored with the Application and can be retrieved after submission.

## Comments

**Done (2026-12-05).** All acceptance criteria are met. Merged into `main` (#7).
