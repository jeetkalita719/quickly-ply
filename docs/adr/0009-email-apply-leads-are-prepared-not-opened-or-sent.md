# Email-apply Leads are prepared as an email, never opened or sent

A post that asks for a CV by email ("send your resume to hr@company.com") has no page to apply on. The agent never sends email (sending is out of scope for v1), so an Email-apply Lead is prepared for the user to send and handed over (ticket 20):
- **Identity.** One address often takes CVs for many roles, so the address alone can't be the Apply URL: a second role sent to `hr@acme` would be dropped as a repeat of the first. The Apply URL is a `mailto:` link to the address tagged with a fingerprint of the post, `mailto:hr@acme.com?post=3f9a1c2b`. The fingerprint ignores WhatsApp's prefix, spacing and case, so the same post pasted again is the same Lead. A reworded repost of the same role is a new Lead, and its handoff carries the usual duplicate warning, since company and role match.
- **Which address.** A post may give several, such as one for questions and one for CVs. The CV goes to the first address whose preceding words ask for a CV, resume or application, or to the first address if none do.
- **A link wins.** A post with both a link and an address is a link Lead, as it was before: the link is more likely the place to apply.
- **Not opened.** ADR-0007 opens each new Lead's page before it becomes an Application. An Email-apply Lead has no page, so it becomes a Queued Application straight away.
- **Planned like a form.** Its Fill Plan holds four entries: the recipient, a subject built from the role and the user's name, a body drafted under the drafting style and the never-add-claims rule (ADR-0004), and the Tailored Resume. A post that doesn't describe the job asks for a one-line description first, as a form does. The Fill Plan has no screenshots.
- **Needs Me by design.** It goes Filling → Needs Me, the spec's transition for an Email-apply Lead, without a review: there is nothing for the agent to submit. The handoff holds the email and the Tailored Resume PDF, with the usual "I applied" and "Skip" buttons, and "I applied" records Submitted as confirmed by the user.

## Considered Options

- **The address alone as the Apply URL.** Simplest, but drops every later role sent to a shared HR address.
- **The address plus the role.** The role is only known once the LLM has read the post, after dedup has run, and a post that names no role would need yet another rule.
- **Review before the handoff.** An Awaiting Review step would let the user edit the email in chat first. Rejected for now: approving it would lead nowhere, since the user sends it anyway and can edit it then.

## Consequences

- A reworded repost of the same role creates a second Application. The duplicate warning flags it, and the user skips it.
- The fingerprinted Apply URL shows in chat only before the LLM has named the company and role, such as in a receipt for a post repeated within one Batch.
