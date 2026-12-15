# 20: Email-apply Leads

**What to build:** Posts that ask for a CV by email ("send your resume to hr@company.com") become Email-apply Leads. The agent prepares everything and hands it to the user:
- the Tailored Resume;
- a ready-to-send email with recipient, subject, and a body drafted within the style rules;
- "I applied" and "Skip" buttons.

The agent never sends the email itself.

**Blocked by:** 05, 08, 13

**Status:** ready-for-agent

- [x] A pasted post containing only an email address creates an Email-apply Lead and an Application.
- [x] The Application goes to Needs Me with a handoff containing the recipient, subject, body and the Tailored Resume PDF.
- [x] "I applied" marks it Submitted, recorded as confirmed by the user.
- [x] No email is sent by the agent.

## Comments

**Done (2026-12-08).** All acceptance criteria are met. Merged into `main` (#19). Covered by `tests/test_email_apply.py`. No email is sent by construction: the agent has no adapter that can send one.
