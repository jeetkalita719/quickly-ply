# 13: Drafted answers and cover letters

**What to build:** Custom questions get drafted answers from the Master Resume and the job description, within the agreed style:
- first person, plain English;
- 40–100 words, or the field's own limit if lower;
- at least one concrete link between the job and the user's experience;
- none of the banned stock phrases.

Drafts are checked deterministically. A failing draft is retried once, then shown with a warning. Cover letters follow the same rules, capped at 200 words, and are rendered to PDF only when the form requires a file.

**Blocked by:** 11

**Status:** ready-for-agent

- [ ] A custom-question fixture gets a drafted answer within the length limit, shown in the review as a judgment field.
- [ ] A scripted draft over the limit or containing a banned phrase is retried once. If it still fails, it is shown with a warning.
- [ ] A field with its own lower character limit is respected.
- [ ] A cover-letter text box gets a draft of at most 200 words. A cover-letter file field gets the same text as a PDF.
- [ ] Style limits are read from the Profile.
