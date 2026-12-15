# 05: Batch intake, dedup and receipts

**What to build:** Make intake handle real pastes:
- A Batch with several posts, including WhatsApp `[date, time] Sender:` prefixes, is split into Leads.
- Each link is resolved to its Apply URL by following redirects and dropping tracking parameters.
- There is only ever one Application per Apply URL, and the receipt explains every Lead that was dropped.
- Skipped and Closed Leads can be reopened.
- Posts with no way to apply are listed in the receipt but not tracked.
- Text pasted around a link is kept with the Lead as a fallback job description.

**Blocked by:** 02

**Status:** ready-for-agent

- [x] A multi-post paste produces one Lead per post, with prefixes stripped.
- [x] A shortened link and a tracking-tagged link to the same fixture resolve to one Apply URL and one Application.
- [x] Re-sending a Lead never creates a second Application. The receipt says why ("already submitted", "you skipped this on <date>", "in review").
- [x] Skipped and Closed drops carry a Reopen button that moves the Application back to Queued.
- [x] A post with no link or email ("DM me", "call +91…") appears in the receipt as "no way to apply found" and creates nothing.
- [x] Surrounding post text is stored with the Lead.

## Comments

**2026-12-02, built (agent).** All acceptance criteria are met. Each is covered by a test in `tests/test_batch_intake.py` that drives the agent through the in-memory chat. The only exception is Reopen for Closed (see below).
- **Splitting:** posts are split at WhatsApp's `[date, time] Sender:` prefix (copied from the app) and at the export's `date, time - Sender:` prefix. A paste with no prefixes is one post. Every link in a post becomes a Lead carrying the post's text.
- **Apply URLs:** links are resolved through a new sixth adapter, the link resolver (ADR-0006). The real one follows HTTP redirects with `httpx`, and tests use a stand-in table of short links. Intake then drops tracking parameters (`utm_*`, `fbclid`, `gclid`, `usp`, …) and sorts the query, so parameter order doesn't split one job into two Applications.
- **Receipt:** "Found N Leads: M new." is followed by one line per drop, giving the reason for every status ("already submitted", "you skipped this on Dec 2", "in review", …) or "repeated in this Batch". Dates are shown in IST. Skipped and Closed drops carry a Reopen button, and whether to show one is decided from the lifecycle's transition table.
- **Posts without a link:** a post with an email address is listed as "applying by email isn't supported yet" (Email-apply Leads are ticket 20). Any other post is listed as "no way to apply found". Neither creates anything.
- **Telegram:** a message whose buttons have long labels now puts each button on its own row, so the Reopen labels show in full on a phone.
- **Tracker:** a `post_text` column was added, with a migration for the live database.
- **Left for later tickets** (found in code review):
  - Reopen for Closed shares Skipped's code path but isn't tested end to end, because nothing reaches Closed yet (08).
  - Every link in a post becomes a Lead, so a post that also links a company homepage, LinkedIn profile or `wa.me` chat creates extra Applications. Telling application pages apart from other links belongs with page classification (06/08/22).
  - JavaScript or HTML hop pages and login/consent walls aren't followed (ADR-0006). A browser-backed resolver can replace the HTTP one if real use needs it.
  - Links are resolved one at a time inside the chat loop with a 10-second timeout each, so dead links delay the receipt.
  - "Receipt" and "Drop" aren't in `GLOSSARY.md` yet.

**Done (2026-12-02).** All acceptance criteria are met. Merged into `main` (#2).
