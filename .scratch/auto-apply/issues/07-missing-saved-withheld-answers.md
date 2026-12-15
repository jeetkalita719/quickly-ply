# 07: Missing Answers, Saved Answers and Withheld Answers

**What to build:** The agent fills every field it can answer from the Profile, required or optional, and never guesses.

- **Missing Answers.** A question the Profile can't answer puts the Application into Awaiting Input, and the question is asked in chat. The user's reply fills the field, filling resumes, and the reply is kept as a Saved Answer.
- **Saved Answers.** A later question that means the same thing reuses the Saved Answer, and the reuse is always flagged in the review.
- **Withheld Answers.** A voluntary diversity question with no Profile answer gets "Prefer not to say" and is recorded as a Withheld Answer.
- **Declarations.** Declaration and consent checkboxes are ticked and always listed in the review.

**Blocked by:** 02

**Status:** ready-for-agent

- [x] Optional fields answerable from the Profile are filled, not skipped.
- [x] An unanswerable field moves the Application Filling → Awaiting Input and sends the question to chat. Answering returns it to Filling and then to Awaiting Review.
- [x] The answer is stored as a Saved Answer. On a second Application with a differently worded question of the same meaning, it is reused and shown in the review as a reused Saved Answer.
- [x] A voluntary diversity question with no Profile answer gets "Prefer not to say" and is recorded as a Withheld Answer for the Application.
- [x] Declaration and consent checkboxes are ticked and listed in the review.

## Comments

**Implemented (2026-12-02).** Notes for review and later tickets:

- The user's reply to a Missing Answer is recorded with source **Saved Answer**, as the glossary defines it. The review lists answers given for this Application under "Your answers" and reused ones under "Saved Answers I reused, check they fit", quoting the question the user originally answered.
- Saved Answers live in `saved_answers.sqlite3` on the data volume, not in the Profile file, so sending an updated Profile file never loses them. The LLM matches them by meaning in the same call that builds the Fill Plan. A reused answer on a choice field must be the exact answer the user gave, or the question is asked again.
- Withheld Answers are read from the Application's latest Fill Plan (`Application.withheld_answers`). A list across every Application, for turning them into Saved Answers, is left for when that feature is built.
- Code guards on Withheld Answers: a required question is never withheld, and a choice field can only get an option that declines.
- Optional questions get a "Leave it blank" button. "Treated like required ones" is read as "asked, not skipped". Blank answers aren't saved.
- While a question that needs a typed answer is waiting, the user's next text message is taken as the answer. A question with buttons leaves text free for Batches. This is a known trade-off: a Batch pasted while a typed question waits is taken as the answer.
- If the form changed before the post-answer refill, the Application is handed over (ticket 08's Needs Me handoff, listing the answers too); a job that closed meanwhile is marked Closed. Rebuilding the Fill Plan instead, as ADR-0001 describes, belongs with ticket 10.
- Checkbox groups and file fields aren't asked about yet, because Form work can't fill them (tickets 22 and 11).
- Single checkboxes are filled since this ticket, so ticket 08's unsupported-widget test now uses a checkbox group. A Profile fact or Saved Answer can only tick a single checkbox as Yes or No.

**Done (2026-12-02).** All acceptance criteria are met. Merged into `main` (#5).
