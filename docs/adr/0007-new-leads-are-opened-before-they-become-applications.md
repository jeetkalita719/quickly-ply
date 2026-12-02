# New Leads are opened in the browser before they become Applications

A Lead's link can lead to a careers page listing several roles instead of a form. The listing itself must never become an Application: the user picks roles from it, and each picked role becomes its own Lead (ticket 06). Telling a listing from an application page means looking at the page, so Intake opens each new Lead's page in a short browser session, after the receipt is sent and before any Application is created:
- **A page with form fields** is an application page and becomes a Queued Application, as before. The LLM isn't asked.
- **A page that says the job is closed, or has fewer than two links,** can't be a listing. The LLM isn't asked, and Filling finds it Closed or Blocked (ticket 08).
- **Any other page without form fields** is shown to the LLM, which picks out the links to individual roles (`listings.py`). Only links that are really on the page count, and a link back to the page itself is not a role. Two or more roles make it a listing; anything else, including a page that fails to load or that the LLM can't read, is treated as an application page, and Form work deals with it during Filling.

Dropped Leads (already tracked, or repeated in the Batch) are never opened.

ADR-0006 rejected opening every pasted link in the cloud browser to resolve it, because that starts a paid session before the user is told the Batch arrived. Link resolution stays on plain HTTP. This decision accepts one extra short session per new Lead, but sends the receipt first.

## Considered Options

- **Classify in the fill session.** No extra session: Leads would wait in a new pre-Application queue, and the fill loop would open each one once, filling a form there and then or asking for roles. Rejected for now: it needs a Lead store beside the tracker and reworks what Queued and Reopen mean.
- **Classify over plain HTTP.** Fetch the HTML and look for form fields and role links. Cheap, but JavaScript-rendered careers pages such as Workday show neither, so they would be taken for application pages.

## Consequences

- **Cost:** each new Lead's page is opened twice, once here and once to fill it. On Kernel that is a few extra seconds of session time per Lead.
- **Latency:** the receipt is unaffected, but role questions and Applications follow only after the pages have loaded, one at a time.
- **Picked roles** are not opened again before they become Applications, so a role link that leads to yet another listing is filled as an application page.
- **Visits:** a form page is now loaded once by Intake before it is filled, which fixture tests counting page loads have to allow for.
