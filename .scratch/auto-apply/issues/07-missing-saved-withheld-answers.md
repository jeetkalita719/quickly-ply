# 07: Missing Answers, Saved Answers and Withheld Answers

**What to build:** The agent fills every field it can answer from the Profile, required or optional, and never guesses.

- **Missing Answers.** A question the Profile can't answer puts the Application into Awaiting Input, and the question is asked in chat. The user's reply fills the field, filling resumes, and the reply is kept as a Saved Answer.
- **Saved Answers.** A later question that means the same thing reuses the Saved Answer, and the reuse is always flagged in the review.
- **Withheld Answers.** A voluntary diversity question with no Profile answer gets "Prefer not to say" and is recorded as a Withheld Answer.
- **Declarations.** Declaration and consent checkboxes are ticked and always listed in the review.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Optional fields answerable from the Profile are filled, not skipped.
- [ ] An unanswerable field moves the Application Filling → Awaiting Input and sends the question to chat. Answering returns it to Filling and then to Awaiting Review.
- [ ] The answer is stored as a Saved Answer. On a second Application with a differently worded question of the same meaning, it is reused and shown in the review as a reused Saved Answer.
- [ ] A voluntary diversity question with no Profile answer gets "Prefer not to say" and is recorded as a Withheld Answer for the Application.
- [ ] Declaration and consent checkboxes are ticked and listed in the review.
