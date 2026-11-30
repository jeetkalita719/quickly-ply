# Kernel is the cloud browser, chosen over Steel

Logins and CAPTCHAs reach the user through the cloud browser's live view on their phone (ADR-0003). The spec started on Steel's free plan with Kernel as the fallback. The ticket 01 spike tested both on the user's iPhone:
- **Steel:** its player shows the whole desktop browser window, tabs and address bar included, shrunk into part of the screen. Typing worked, but logging in to a real Workday tenant was not workable.
- **Kernel:** run at a phone-sized viewport (390×844) in kiosk mode, it was rated usable for both the typing test and a real Workday login.
- **Saved logins:** on Kernel's free plan, a login saved through the live view was reused by a fresh session that started already logged in.

## Considered Options

- **Stay on Steel and do logins from a laptop.** This keeps the cheaper plan, but an Application needing a login or CAPTCHA would wait until the user is at a computer, which defeats the phone-first design.
- **Build our own phone-sized viewer** (CDP screencast plus input forwarding). This would work with any provider, but it is extra code and needs a public endpoint. Not needed while Kernel's own live view is usable.
- **Browserbase.** Not tried: Kernel passed first, and Browserbase's docs say mobile keyboards "aren't officially supported".

## Consequences

- **Sessions:** live-view sessions open phone-sized and in kiosk mode. At that size portals serve their mobile layout (Workday hides Sign In behind ☰), so Form work must handle mobile layouts.
- **Cost:** Kernel's free plan includes $5 of usage a month. Real usage must be checked against the ~$10/month budget.
- **Swappability:** the browser provider stays swappable by configuration, so Steel or another provider can return if Kernel's terms change.
