# Links are resolved to Apply URLs over plain HTTP, behind a sixth adapter

Dedup needs every Lead's Apply URL as soon as the Batch arrives, so that the receipt can say which Leads are new. Intake learns where a link really ends up with an ordinary HTTP request that follows its redirects, then drops tracking parameters itself. The request goes through a sixth adapter interface, the link resolver, so the agent still reaches the outside world only through adapters, and tests use a stand-in table of short links.

## Considered Options

- **Open each link in the cloud browser.** This would follow JavaScript redirects and hop pages too, and see what a logged-in user sees. Rejected for now: it starts a paid browser session for every pasted link before the user has even been told the Batch arrived.
- **Leave the request inside Intake with no adapter.** This is simpler, but it would make Intake the only module that talks to the outside world directly, and tests would need a real HTTP redirect for every case.

## Consequences

- **Hop pages:** shorteners that redirect with an HTML or JavaScript page (such as `lnkd.in` for outside links), and sites that send anonymous requests to a login or consent wall, resolve to that page instead. Two links to one job can then become two Applications. If this shows up in real use, a browser-backed resolver can replace the HTTP one without changing Intake.
- **Latency:** links are resolved one at a time with a 10-second timeout, so a Batch with dead links delays its receipt.
