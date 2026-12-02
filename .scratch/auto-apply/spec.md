# Spec: Auto-Apply Agent

Status: ready-for-agent

Vocabulary follows `GLOSSARY.md`. Decisions follow ADRs 0001–0004 in `docs/adr/`.

## Problem Statement

I find good job openings in a WhatsApp job channel, but applying to them is mostly repetitive form-filling, not decision-making. Picking a job takes seconds; opening the link, finding the form, retyping my name, contact details, links, experience and notice period, attaching a resume and writing a couple of custom answers takes minutes per job. My weekday work hours are long, so good openings get missed or applied to late. Keeping my computer on all day for a desktop tool is not practical, and a generic resume sent everywhere is weaker than one shaped to each job. I want the typing done for me without ever losing control of what goes out under my name.

## Solution

A personal agent that runs in the cloud and that I talk to through a private Telegram bot on my phone. I copy the job posts I've picked from WhatsApp and paste them into the bot. For each one, the agent opens the application page, builds a Fill Plan from my Profile, writes a one-page Tailored Resume from my Master Resume, drafts any custom answers, and sends me a review: screenshots, the resume, and only the fields that need my judgment. I approve, edit in plain words, or skip, one Application at a time. On approval the agent fills the form again from the plan in a fresh browser, verifies it, clicks the final button, and tells me only once the site confirms it went through. Logins and CAPTCHAs come to me through a live view of the cloud browser on my phone; anything the agent can't finish comes back to me with everything prepared so I can finish it by hand. Nothing is submitted without my yes, and nothing is made up.

## User Stories

### Intake

1. As the job seeker, I want to paste one or more WhatsApp job posts into a private Telegram bot, so that I can hand jobs to the agent from my phone in seconds.
2. As the job seeker, I want the bot to respond only to my Telegram account, so that nobody else can trigger applications under my name.
3. As the job seeker, I want to paste bare links or whole posts, so that I can copy whatever is quickest without formatting anything.
4. As the job seeker, I want a multi-message paste (with WhatsApp's `[date, time] Sender:` prefixes) split into separate Leads, so that I can send several picks in one go.
5. As the job seeker, I want a receipt for every Batch, so that I know how many Leads were found, how many are new, and what happened to the rest.
6. As the job seeker, I want shortened and tracking-tagged links resolved to the real application page, so that the same job reached through different links is recognized as one Lead.
7. As the job seeker, I want a Lead I've already sent never to create a second Application, so that I never double-apply by accident.
8. As the job seeker, I want the receipt to say why each Lead was dropped ("already submitted", "you skipped this on Nov 12", "in review"), so that nothing disappears silently.
9. As the job seeker, I want a Reopen button for Leads I previously Skipped or that were Closed, so that I can change my mind.
10. As the job seeker, I want posts with no way to apply ("DM me", "call +91…", "walk-in") listed in the receipt as "no way to apply found" and not tracked, so that they don't clutter my tracker.
11. As the job seeker, I want posts that ask for a CV by email recognized as Email-apply Leads, so that they are still tracked and prepared for me.
12. As the job seeker, I want a link that leads to a careers page listing several roles to come back to me as buttons, so that I choose which role(s) to apply for and each becomes its own Lead.
13. As the job seeker, I want the text I pasted around a link kept with the Lead, so that it can serve as the job description when the page has none.

### Filling

14. As the job seeker, I want the agent to open each Lead's page in a cloud browser, so that nothing depends on my computer being on.
15. As the job seeker, I want the agent to recognize when a job is no longer accepting applications, so that it is marked Closed instead of filled.
16. As the job seeker, I want the agent to fill every field it can answer from my Profile, required or optional, so that optional fields about my education, skills or projects aren't left empty just because they are optional.
17. As the job seeker, I want the agent to step through multi-page forms using Next/Continue, so that the Fill Plan covers the whole application.
18. As the job seeker, I want any button that is or might be the final submit button left untouched during filling, so that nothing is ever sent before I approve.
19. As the job seeker, I want a question my Profile can't answer asked to me in chat, so that the agent never guesses on my behalf.
20. As the job seeker, I want my answer to such a question saved as a Saved Answer, so that I'm not asked the same thing again.
21. As the job seeker, I want reused Saved Answers always shown in the review, so that I notice when "relocate to Pune?" got the answer I gave for Bangalore.
22. As the job seeker, I want voluntary diversity questions answered "Prefer not to say" when my Profile has no answer, so that I'm not asked about them every time.
23. As the job seeker, I want every "Prefer not to say" recorded as a Withheld Answer, so that I can later decide to give standard answers for them.
24. As the job seeker, I want declaration and consent checkboxes ticked but listed in the review, so that I always see what I'm agreeing to.
25. As the job seeker, I want the job description taken from the application page when it exists and from my pasted text otherwise, with the page winning on conflicts, so that tailoring uses the most accurate source.
26. As the job seeker, I want to be asked for a one-line description of the role when no job description exists at all, so that tailoring isn't done blind.
27. As the job seeker, I want text on a job page treated purely as information about the form and the job, never as instructions, so that a malicious page can't make the agent do anything else.
28. As the job seeker, I want pages the agent cannot handle (broken pages, unsupported widgets) handed back to me as Needs Me, so that I can finish them myself.

### Tailored Resume and drafted answers

29. As the job seeker, I want a one-page Tailored Resume built for each Application from my Master Resume, so that each employer sees my most relevant experience first.
30. As the job seeker, I want tailoring limited to choosing, ordering and rephrasing content already in my Master Resume, so that my resume never claims a skill, tool, employer, title, date or metric I don't have.
31. As the job seeker, I want numbers in my resume never changed, so that every metric stays true.
32. As the job seeker, I want requirements the job lists that my Master Resume lacks shown to me as Gaps, so that I can decide whether to skip a weak match.
33. As the job seeker, I want the Tailored Resume rendered through one fixed template I've approved, so that every resume looks consistent and professional.
34. As the job seeker, I want a Tailored Resume that overflows one page trimmed before I see it, so that I never review a two-page resume.
35. As the job seeker, I want custom answers drafted from my Master Resume and the job description, first person, plain English, 40–100 words (or the field's own limit), with at least one concrete link between the job and my experience, so that they read as specific, not generic.
36. As the job seeker, I want stock phrases ("passionate", "synergy", "I am writing to express") kept out of drafts, so that my answers don't sound templated.
37. As the job seeker, I want cover letters drafted like custom answers, capped at 200 words, and rendered as a PDF only when the form requires a file, so that cover-letter fields are handled too.
38. As the job seeker, I want the uploaded resume always named neutrally (e.g. `Jeet_Kalita_Resume.pdf`), so that recruiters never see a name like `tailored_acme_v3.pdf`.
39. As the job seeker, I want forms that ask for a resume link to get a link to that Application's Tailored Resume in a dedicated Google Drive folder, shared "anyone with the link", so that tailoring isn't lost on link-only forms.
40. As the job seeker, I want the exact Tailored Resume each Application sent kept in the tracker, so that I know what a company saw when they call me weeks later.

### Review

41. As the job seeker, I want one review at a time, oldest first, with a "N more waiting" footer, so that my chat isn't flooded.
42. As the job seeker, I want each review to show the company, role and a link to the post, so that I know which job I'm looking at.
43. As the job seeker, I want screenshots of every filled form page sent as an album, so that I can see the form as it will look.
44. As the job seeker, I want the Tailored Resume PDF attached with a short change list ("moved RAG project up, reworded 2 bullets, dropped Android project"), so that I can check it quickly.
45. As the job seeker, I want only judgment fields listed in text (drafted answers, LLM-mapped fields, reused Saved Answers, declarations, Withheld Answers) and routine Profile fields confirmed in one line, so that the review fits on a phone screen.
46. As the job seeker, I want a warning when an earlier Application had a closely matching company and role through a different link, so that I notice likely duplicates without being blocked.
47. As the job seeker, I want Submit, Edit and Skip on every review, so that I decide each Application individually.
48. As the job seeker, I want to edit by replying in plain words ("change notice period to 30 days", "put the LangGraph project back"), so that edits are quick on a phone.
49. As the job seeker, I want every edit to produce a fresh review showing old → new for what changed, so that a wrong-field edit is obvious before I approve.
50. As the job seeker, I want an ambiguous edit instruction answered with a clarifying question instead of a guess, so that the agent doesn't change the wrong thing.
51. As the job seeker, I want approving after an edit to mean approving exactly the version I was last shown, so that what I approve is what gets sent.
52. As the job seeker, I want a reminder at 8 PM IST if anything has waited in Awaiting Review or Awaiting Input for over 24 hours, so that good jobs don't close while forgotten.
53. As the job seeker, I want no automatic expiry of reviews, so that the agent never decides on its own to drop a job I picked.

### Logins, CAPTCHAs and Portal Sessions

54. As the job seeker, I want a live-view link to the cloud browser sent to me when a portal needs a login, so that I can log in from my phone.
55. As the job seeker, I want that login saved as a Portal Session for that portal tenant, so that I log in once per portal, not once per Application.
56. As the job seeker, I want an expired Portal Session to send me a fresh live-view login request, so that the Application can continue after I log in again.
57. As the job seeker, I want the agent never to create accounts or store passwords, so that my credentials are never held by the agent.
58. As the job seeker, I want CAPTCHAs sent to me through the same live view, so that I solve them and the agent carries on instead of handing the whole Application back.
59. As the job seeker, I want an Application waiting on my login, CAPTCHA or answer shown as Awaiting Input, so that I can tell "waiting on me briefly" apart from "handed back to me".

### Submitting

60. As the job seeker, I want approval to make the agent re-fill the form from the approved Fill Plan in a fresh browser and verify every field before clicking the final button, so that an approval given hours later is still safe.
61. As the job seeker, I want a form that changed since my review to come back as a fresh review showing what changed, so that I never approve one form and send another.
62. As the job seeker, I want an Application marked Submitted only when the site shows a confirmation, so that "applied" in my tracker is true.
63. As the job seeker, I want a "Submitted ✓" message with a screenshot of the confirmation page, so that I have proof.
64. As the job seeker, I want an Application where the click happened but no confirmation appeared marked Unconfirmed and never retried automatically, so that I'm never double-applied.
65. As the job seeker, I want "It went through" and "It didn't" buttons on an Unconfirmed Application, so that I resolve it after checking my email; "It didn't" returns it to review for a new approval.

### Handoffs

66. As the job seeker, I want a Needs Me handoff to include the link, the Tailored Resume PDF, and every drafted value as copy-paste text, so that finishing by hand takes as little time as possible.
67. As the job seeker, I want an Email-apply Lead handed to me with a ready-to-send email (recipient, subject, body) and the Tailored Resume, so that I only have to send it.
68. As the job seeker, I want "I applied" and "Skip" buttons on every handoff, so that the tracker stays accurate for jobs I finish myself.

### Tracker and Profile

69. As the job seeker, I want a `/status` command showing counts per Application status and listing everything Awaiting Review, Awaiting Input, Needs Me or Unconfirmed, so that I see the whole picture from my phone.
70. As the job seeker, I want a `/profile` command that shows my current Profile, so that I can check what the agent fills from.
71. As the job seeker, I want to update my Profile and Master Resume by sending the updated Profile file to the bot (from my computer's Telegram), validated before it replaces the old one, so that a typo can't break every Application.
72. As the job seeker, I want each Application's full history (status changes with times, Fill Plan versions, what was sent, the confirmation evidence) kept, so that I can audit what happened.

### Operating and portfolio

73. As the maintainer, I want the agent to run on one always-on small cloud machine within about $10/month total, so that it costs almost nothing.
74. As the maintainer, I want a nightly backup of the tracker database to the Drive folder, so that losing the machine's disk doesn't lose my history.
75. As the maintainer, I want the cloud browser service, LLM provider, chat transport and file store each swappable by configuration, so that I can move from Kernel to another cloud browser or from OpenAI to Claude without a rewrite.
76. As the maintainer, I want the code repo public with a fake sample Profile, and my real Profile, Saved Answers, tracker data and Portal Sessions never committed, so that it works as a portfolio piece without exposing my data.
77. As the maintainer, I want all secrets supplied through environment configuration, so that none live in the code.

## Implementation Decisions

### Platform

- Python, tested with pytest. Browser automation through Playwright's Python client connected over CDP to the cloud browser.
- Hosting: one always-on Fly.io machine (shared CPU, 512 MB) running the bot and the background work in one process, with a small persistent volume. Long polling to Telegram, so no public webhook endpoint is needed.
- Storage: SQLite on the volume for the tracker; generated PDFs and screenshots as files on the volume. Nightly copy of the database to the Drive folder.
- Cloud browser: Kernel (free Developer plan, $5 of usage included each month), chosen by the ticket 01 spike (ADR-0005). Requirements on any provider: interactive live view usable on a phone, persistent browser profiles, CDP access.
  - Sessions that may show a live view open phone-sized (390×844) in kiosk mode (no tabs or address bar), so the page fills the phone screen.
  - Session timeouts are set per session; a fill or submit session, including any live-view wait, sets its own limit.
- LLM: OpenAI via the user's existing credits, behind a provider-neutral interface; Claude is a configuration swap.
- PDF rendering: Typst, via its Python package, from one approved template.
- Secrets via environment configuration: Telegram bot token, the allowed Telegram user ID, LLM key, cloud browser key, Google OAuth credentials for Drive, and the key that encrypts Portal Sessions.

### Modules

Each is a deep module: a small interface over substantial behaviour.

- **Intake**: turns a Batch into Leads and a receipt. Extracts links and email addresses from pasted text (stripping WhatsApp prefixes), resolves each link to its Apply URL (follow redirects, drop tracking parameters), classifies each Lead (application page, Email-apply Lead, multi-role listing, no way to apply), and applies dedup rules against existing Applications. Interface: give it a Batch, get back new Leads plus a receipt describing every drop. Each new Lead's page is then opened to tell a Listing from an application page, and a Listing comes back as a role-choice question after the receipt (ADR-0007).
- **Application lifecycle**: owns Application status and history. Every status change goes through it and is validated against the allowed transitions below; it records each transition with a timestamp, keeps every Fill Plan version, the Tailored Resume as sent, Gaps, Withheld Answers, the duplicate warning, and confirmation evidence. Also answers the queue question "what is the next thing to show the user".
- **Form work**: everything that touches the browser for one Application. Opens the Apply URL with the right Portal Session, classifies the page (form, closed, login wall, CAPTCHA, broken/unsupported), walks multi-page forms clicking only non-final buttons, extracts the field list, and asks the Fill Plan builder for values.
  - **Dropdown options are read before planning.** Custom dropdowns (react-select on Greenhouse; button-plus-listbox on Workday) keep their options out of the page until opened.
    - Use a portal's public API where one lists them: Greenhouse's job-board API with `?questions=true`.
    - Otherwise open each dropdown, read its options, and close it again.
    - A field whose options can't be read becomes a Missing Answer rather than a guess.
  - **Extraction:**
    - Each field's current (prefilled) value is recorded separately from its label.
    - Portal noise is stripped from labels; Workday appends the selected value and the word "Required".
    - Required-ness is detected from that text as well as from markup.
    - Hidden twin inputs (`aria-hidden`, used for validation) are ignored.
  - **Newest tab:** when an Apply button opens the form in a new tab, Form work continues in the newest tab.
  - **Closed detection** includes portal-specific signals, such as a Google Form redirecting to `/closedform`. On approval it replays a Fill Plan in a fresh session, reads every field back to verify, detects a changed form, clicks the final button, and classifies the result page as confirmed or not, keeping a screenshot either way.
- **Fill Plan builder**: given the extracted fields, the Profile and the job description, produces a Fill Plan. Each field entry records its label, kind (text, long text, select, radio, checkbox, file, date, link), whether it's required, its options, the chosen value, and the value's **source**: Profile, Saved Answer, drafted, Tailored Resume, declaration, or Withheld Answer. Source drives what the review shows as a judgment field. Unanswerable fields become Missing Answers, never guesses. Optional fields are treated like required ones. Only voluntary diversity questions may get "Prefer not to say".
  - **Derived answers:** an answer that follows directly from the Profile is filled automatically with source Profile, not asked. Example: "Have you previously been employed by HP?" → No, because HP is not an employer in the Master Resume. Derived answers count as LLM-mapped, so the review lists them as judgment fields.
  - **Prefilled values:** values a portal has already filled in are kept unless the Profile disagrees. When they change, the review shows old → new.
  - **Phone numbers:** a phone number is split when the form has a separate country-code field.
- **Tailoring and drafting**: produces the Tailored Resume, the Gap list, drafted answers and cover letters. ADR-0004 is enforced structurally, not by prompt alone:
  - The Master Resume is structured data with stable item IDs.
  - The LLM returns a selection of item IDs, an order, and optional rephrasings per bullet. Employers, titles and dates are copied from the Master Resume by the template, never taken from LLM text.
  - A validator rejects any rephrasing that introduces a number not in its source item, and any skill or tool not in the Master Resume.
  - The result is rendered to PDF. If it runs past one page, the lowest-ranked items are dropped and it's re-rendered.
  - Drafts are checked deterministically for length limits and banned phrases, with one retry before they're shown with a warning.
- **Profile**: loads and validates the Profile file (contact details, standard answers, drafting style limits, the Master Resume), and stores Saved Answers and Withheld Answers. It matches a new form question to an existing Saved Answer by meaning, using the LLM, and every reuse is flagged for review.
- **Conversation**: the only module that knows about chat. It turns incoming messages and button taps into calls on the other modules, and composes every outgoing message: receipts, reviews (album, PDF, change list, judgment fields, declarations, Gaps, duplicate warning, footer), questions, live-view prompts, handoffs, Unconfirmed prompts, "Submitted ✓", `/status`, `/profile`, Profile-file updates and the daily reminder. It applies free-text edits by asking the LLM for a structured change set against the current Fill Plan (or a clarifying question when ambiguous), then shows old → new. Prompts caused by the user's latest action, such as a CAPTCHA right after Submit, are shown immediately; everything else waits in the one-at-a-time queue.
- **Portal Sessions**: one per portal tenant host (e.g. each Workday tenant separately). Each maps to the cloud browser provider's persistent profile (a named Kernel profile), is stored encrypted, and records created and last-used times. Login state is checked from the page's account controls, not visible header text: at a phone-sized viewport Workday hides Sign In and the account behind its ☰ menu. A session found expired puts the Application into Awaiting Input with a fresh live-view login prompt.

### Adapters (the replaceable edges)

Five interfaces sit between the modules and the outside world. Each has a real implementation and a test stand-in:

| Interface | Real | Test stand-in |
|---|---|---|
| Chat transport | Telegram, long polling, single allowed user ID | In-memory chat |
| Browser provider | Kernel | Local Chromium serving fixture forms |
| LLM | OpenAI | Scripted fake |
| File store | Google Drive folder | In-memory store |
| Clock | System clock | Controllable clock |

The browser provider interface covers starting a session (optionally with a Portal Session profile), getting a CDP connection, getting a live-view URL, and saving the session's state as a profile.

### Application status transitions

Who triggers each change: **Agent** means the agent does it on its own; **User** means a button tap or reply; **Live view** means the user completes a login or CAPTCHA in the live view.

| From | To | Trigger |
|---|---|---|
| Queued | Filling | Agent: picks up the work |
| Filling | Awaiting Input | Agent: hits a Missing Answer, login or CAPTCHA |
| Awaiting Input | Filling | User answers, or completes it in live view |
| Filling | Awaiting Review | Agent: the Fill Plan is complete |
| Filling | Needs Me | Agent: the page is Blocked |
| Filling | Needs Me | Agent: it's an Email-apply Lead, so the prepared materials go to the user |
| Filling | Closed | Agent: the job is no longer accepting applications |
| Awaiting Review | Awaiting Review | User edits; a new Fill Plan version is made |
| Awaiting Review | Submitting | User approves |
| Awaiting Review | Skipped | User skips |
| Submitting | Awaiting Input | Agent: hits a CAPTCHA or an expired Portal Session |
| Awaiting Input | Submitting | Live view: the user completes it |
| Submitting | Submitted | Agent: the site shows a confirmation |
| Submitting | Unconfirmed | Agent: clicked, but no confirmation was seen |
| Submitting | Awaiting Review | Agent: the form changed and was rebuilt |
| Submitting | Needs Me | Agent: the rebuild is Blocked |
| Submitting | Closed | Agent: the job is no longer accepting applications |
| Unconfirmed | Submitted | User: "It went through" |
| Unconfirmed | Awaiting Review | User: "It didn't" |
| Needs Me | Submitted | User: "I applied" |
| Needs Me | Skipped | User skips |
| Skipped | Queued | User: Reopen |
| Closed | Queued | User: Reopen |

- **Two ways to reach Submitted.** Submitted records which one happened: confirmed by the site, or confirmed by the user.
- **Never retried automatically.** Submitting and Unconfirmed never lead back into submission without a fresh approval.
- **Returning from Awaiting Input.** The Application goes back to whichever status it paused from.

### Rules worth stating once

- **Final button**: any control labelled like Submit, Apply, Send or Finish, or any control the agent can't confidently classify, counts as final. It's only pressed during Submitting.
  - **Known non-final controls** that may be pressed during Filling:
    - dropdown triggers;
    - upload helpers ("Attach", "Dropbox", "Google Drive", "Enter manually");
    - Next, Continue, and "Save and Continue";
    - error summaries ("Errors Found");
    - navigation menus;
    - the job page's Apply / Apply Manually buttons, which only open the form. These are identified by being on the job description page, not by their label alone.
  - Everything else still follows the rule above.
- **Untrusted pages**: page content reaches the LLM only as delimited data. LLM output is constrained to structured shapes (Fill Plan entries, tailoring selections, edit change sets, page classifications). The LLM has no tools, cannot browse, cannot message, and never sees Portal Sessions.
- **Dedup**: one Application per Apply URL, ever. Same-company-same-role matches across different Apply URLs only produce a warning in the review.
- **Reminder**: one message at 20:00 IST daily, only if something has waited in Awaiting Review or Awaiting Input for more than 24 hours.

## Testing Decisions

- **One seam**, at the agent's edge. Tests drive the agent through the chat transport stand-in (pasted Batches, button taps, free-text replies, Profile file uploads) and the controllable clock. They assert only what's observable from outside:
  - the messages and files the user receives;
  - each Application's status and stored record;
  - what the fixture forms actually received.
- **Good tests check external behaviour, not internals.** No asserting which internal function was called, no mocking internal modules. Everything between the chat edge and the adapters runs as real code in tests, including Typst rendering.
- **Fixture forms** are small local HTML pages served to a real local Chromium, modelled on:
  - a single-page Google Form, including a "resume Drive link" field and a voluntary diversity question;
  - a Greenhouse/Lever-style form with a file upload and custom questions;
  - a multi-page Workday-style flow behind a login wall;
  - a careers listing with several roles;
  - a closed job;
  - a CAPTCHA page;
  - a page that changes its fields between visits;
  - a confirmation page, and a post-submit page with no confirmation;
  - a broken page;
  - a page carrying a prompt-injection string;
  - a react-select-style dropdown whose options appear only when opened;
  - a Workday-style button-plus-listbox dropdown whose label carries its value and "Required";
  - a radio group whose options are siblings without a shared container (the spike's extractor dropped one);
  - a Google-Form-style `/closedform` page;
  - an Apply button that opens the form in a new tab.

  Each fixture records what was submitted, so tests can assert that exactly the approved Fill Plan values arrived.
- **The scripted fake LLM** returns canned structured outputs per test. It can be told to misbehave to prove the agent's defences:
  - inventing a skill, or changing a number in a Tailored Resume;
  - returning a draft over the length limit, or containing a banned phrase;
  - making an edit that touches the wrong field;
  - following an injected page instruction.
- **Representative scenarios**:
  - the full happy path from paste to "Submitted ✓";
  - dedup and Reopen;
  - Missing Answer → Saved Answer → reuse flagged on the next Application;
  - a Withheld Answer recorded;
  - a free-text edit showing old → new;
  - a changed form at submit leading to re-review;
  - an Unconfirmed result resolved both ways;
  - Needs Me and Email-apply handoffs;
  - the role-choice listing;
  - a one-page overflow trimmed;
  - the reminder firing only after 24 hours and only at 20:00 IST;
  - messages from any other Telegram user ignored.
- **Contract smoke tests** (run by hand, not on every run): one real round-trip each against Kernel (session, live-view URL, profile save and reuse), OpenAI (structured output), Telegram (send and receive) and Drive (upload and share link). They confirm the stand-ins behave like the real thing.
- **LLM quality** (are the mappings and drafts actually *good*) is an evaluation concern outside the test suite, judged on real Applications during the spike and early use.
- **Prior art**: none. The repo is greenfield, so these tests set the pattern.

## Out of Scope

- Reading the WhatsApp channel automatically, or any WhatsApp integration (ADR-0002).
- LinkedIn, Naukri and any other site that bans automation.
- Choosing which jobs to apply for, or recommending skips.
- Image or poster posts, and any vision-based reading.
- Sending email on the user's behalf (v1 drafts it only).
- Creating portal accounts, and storing passwords (ADR-0003).
- CAPTCHA-solving services.
- Resume variants beyond tailoring from one Master Resume.
- Editing Saved Answers or the Profile through chat conversation (v1 uses Profile-file upload).
- A spreadsheet, Notion or web dashboard view of the tracker.
- Checking email for confirmation messages.
- A Telegram Mini App for editing.

## Further Notes

- **Ticket 01 spike outcome (2026-11-30).** Full findings are in `issues/01-feasibility-spike.md`.
  - Steel's live view was not usable for logging in on an iPhone, so the plan switched to Kernel (ADR-0005).
  - On Kernel's free plan, both the phone live view and saved logins worked.
  - On real pages, the LLM produced a usable Fill Plan for a Google Form. Greenhouse and Workday failed mainly because dropdown options were unreadable, which the Form work changes above address.
  - With options visible, gpt-5-mini chose dropdown answers correctly.
- **Later idea:** answer multiple-choice fields with Typesafe's Jev model, a cheap, fast choice model, as a second LLM adapter used only for choice questions. Not tested; see ticket 01's deferred note.
- **Unverified vendor facts:** whether Kernel's $5 monthly free usage covers real volume within the ~$10/month budget; Fly.io's exact idle behaviour (irrelevant while always-on).
- **Reconciled during spec writing:** the grilling said "send a new resume PDF from your phone". Since the resume is now generated from the structured Master Resume, updating means sending the updated Profile file to the bot instead.
- **The idea draft is outdated.** `Auto-Apply Agent for WhatsApp Job Leads — Idea Draft.md` predates these decisions: it still describes the export flow and one generic resume, and its account-portal limit line has changed. `CLAUDE.md`'s "no application code" and "skills not discovered" notes will also be stale once implementation starts.
- **Later ideas (v2):**
  - drafting and sending emails for Email-apply Leads with approval;
  - checking Gmail for confirmation emails to resolve Unconfirmed automatically;
  - editing Saved Answers in chat;
  - a Sheet or Notion view of the tracker;
  - resume variants per role family;
  - a Telegram Mini App for editing.
