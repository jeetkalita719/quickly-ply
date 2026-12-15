# 06: Careers pages with several roles

**What to build:** Sometimes a Lead's link leads to a careers page or job board listing several roles rather than to a form. In that case the agent asks the user which role or roles they want, as buttons. Each role picked becomes its own Lead with its own role-specific Apply URL. The listing page itself never becomes an Application.

**Blocked by:** 05

**Status:** ready-for-agent

- [x] A listing fixture produces a chat message with one button per role and no Application for the listing itself.
- [x] Picking two roles creates two Leads and two Applications, each with its role's Apply URL.
- [x] Picked roles are subject to the normal dedup rules.

## Comments

**2026-12-02, built (agent).** All acceptance criteria are met. Each is covered by a test in `tests/test_role_listings.py` that drives the agent through the in-memory chat, using the new `tests/fixtures/careers.html`.
- **Finding Listings (ADR-0007):** the receipt is sent first. Then each new Lead's page is opened in a short browser session.
  - A page with form fields becomes a Queued Application.
  - A page without fields goes to the LLM (`listings.py`), which picks out its role links. Only links that are really on the page count, and a link back to the Listing itself doesn't.
  - Two or more roles make it a Listing. Anything else, including a page that won't load or an LLM reply that can't be read, becomes an Application as before.
- **Choosing:** a Listing gets one message with a button per role (at most 30). The roles are kept in a new `role_choices` table, so a button carries only a short id, well inside Telegram's 64-byte callback limit. A chosen role resolves to its Apply URL like any Lead (tracking parameters dropped) and keeps the text pasted with the Listing.
- **Dedup:** a chosen role whose Apply URL is already tracked creates nothing, and the reply says why ("in review", "you skipped this on Dec 1" with Reopen). Tapping a role twice works the same way. A button whose role is unknown gets an "out of date" reply.
- **Cost:** every new form Lead is now loaded once by Intake before it is filled (one extra short session).
- **Left for later tickets** (found in code review):
  - Re-pasting a Listing asks again and stores its roles again. This was left as is, because it lets the user come back for another role; the Listing isn't tracked.
  - A chosen role whose page is itself a Listing is filled as an application page.
  - Role titles are the LLM's wording, shown only as button labels. Only their links are checked against the page.
  - `GLOSSARY.md` now defines Listing; "role" stays an ordinary word.

**Done (2026-12-02).** All acceptance criteria are met. Merged into `main` (#4).
