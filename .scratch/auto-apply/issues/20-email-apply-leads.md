# 20: Email-apply Leads

**What to build:** Posts that ask for a CV by email ("send your resume to hr@company.com") become Email-apply Leads. The agent prepares everything and hands it to the user:
- the Tailored Resume;
- a ready-to-send email with recipient, subject, and a body drafted within the style rules;
- "I applied" and "Skip" buttons.

The agent never sends the email itself.

**Blocked by:** 05, 08, 13

**Status:** ready-for-agent

- [ ] A pasted post containing only an email address creates an Email-apply Lead and an Application.
- [ ] The Application goes to Needs Me with a handoff containing the recipient, subject, body and the Tailored Resume PDF.
- [ ] "I applied" marks it Submitted, recorded as confirmed by the user.
- [ ] No email is sent by the agent.
