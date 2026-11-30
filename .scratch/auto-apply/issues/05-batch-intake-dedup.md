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

- [ ] A multi-post paste produces one Lead per post, with prefixes stripped.
- [ ] A shortened link and a tracking-tagged link to the same fixture resolve to one Apply URL and one Application.
- [ ] Re-sending a Lead never creates a second Application. The receipt says why ("already submitted", "you skipped this on <date>", "in review").
- [ ] Skipped and Closed drops carry a Reopen button that moves the Application back to Queued.
- [ ] A post with no link or email ("DM me", "call +91…") appears in the receipt as "no way to apply found" and creates nothing.
- [ ] Surrounding post text is stored with the Lead.
