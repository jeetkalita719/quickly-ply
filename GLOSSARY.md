# Auto-Apply Agent

A personal agent that fills and submits job applications for job posts the user has hand-picked from a WhatsApp channel, with the user approving every submission from their phone.

## Language

### Intake

**Batch**:
One message the user sends to the agent, holding one or more job posts copied from WhatsApp. A Batch contains zero or more **Leads**.
_Avoid_: Export, upload, dump

**Lead**:
One job the user sent in a **Batch**: a link, with whatever post text came with it. A Lead is identified by its **Apply URL**.
_Avoid_: Job, link, opening, pick, posting

**Apply URL**:
The canonical address of the page where a **Lead**'s application actually happens, after redirects and with tracking noise removed. For an **Email-apply Lead** it is a `mailto:` link to the address the CV goes to, tagged with a fingerprint of the post, since one address often takes CVs for many roles. Two Leads with the same Apply URL are the same Lead.
_Avoid_: Link, job URL

**Email-apply Lead**:
A **Lead** whose post asks for a CV by email instead of pointing to an application page.
_Avoid_: Mail lead

**Listing**:
A careers page or job board that a **Lead**'s link leads to, listing several roles instead of an application form. A Listing never becomes an **Application**: the user chooses roles from it, and each role chosen becomes a **Lead** of its own.
_Avoid_: Job board page, careers page (as a term)

### Applying

**Application**:
The agent's attempt to apply to one **Lead**. There is at most one Application per Apply URL, and each has exactly one **Application status**.
_Avoid_: Job, submission, attempt

**Profile**:
Everything the agent fills **Applications** from: the user's contact details, the **Master Resume** and the **Saved Answers**.
_Avoid_: Account, user data

**Master Resume**:
The user's complete career record, longer than one page and never sent to anyone. Every claim in a **Tailored Resume** or a drafted answer must come from it.
_Avoid_: CV, base resume, full resume

**Tailored Resume**:
The one-page resume built from the **Master Resume** for one **Application**, by selecting, reordering and rephrasing, never by adding claims.
_Avoid_: CV, resume variant, custom resume

**Gap**:
Something a job asks for that the **Master Resume** does not contain. Gaps are shown to the user, never filled in.
_Avoid_: Missing skill, weakness

**Fill Plan**:
The list of fields on an Application's form and the value the agent intends to put in each, including its **Tailored Resume**. For an **Email-apply Lead**, the "form" is the email: recipient, subject, body and the Tailored Resume attached. The Fill Plan, not the live page, is what the user reviews, edits and approves.
_Avoid_: Draft, filled form, preview

**Missing Answer**:
A form question the **Profile** cannot answer, which the agent asks the user about instead of guessing.
_Avoid_: Unknown field, gap

**Saved Answer**:
The user's reply to a **Missing Answer**, kept in the **Profile** and reused for later questions that mean the same thing.
_Avoid_: Cached answer, default

**Withheld Answer**:
A voluntary question (such as gender or disability) the agent answered with "Prefer not to say" because the **Profile** has no answer for it. Withheld Answers are recorded so the user can later turn them into **Saved Answers**.
_Avoid_: Skipped field, blank answer

**Blocked**:
A condition the agent cannot get past even with the user's help in chat, such as a broken page or an unsupported widget. A login or CAPTCHA is not Blocked; the user clears those live.
_Avoid_: Error, failure, stuck

**Portal Session**:
A login the user performed once on an account-based applicant-tracking portal, which the agent reuses for later **Applications** on that portal. There is one per **Tenant**.
_Avoid_: Credentials, account, cookie

**Tenant**:
One employer's instance of a portal, told apart by its host (each Workday tenant has its own), which is the host of the **Apply URL**.
_Avoid_: Site, domain

**Login Wall**:
A page asking for a password. The agent never fills it in: the user logs in, or signs up, in the live view from **Awaiting Input**.
_Avoid_: Sign-in form

### Application status

**Queued**:
Created from a **Lead**, not yet being worked on.

**Filling**:
The agent is building the **Fill Plan**.

**Awaiting Review**:
The **Fill Plan** is ready and waits for the user to approve, edit or skip it. An edit, asked for in plain words, makes a new Fill Plan version and a fresh review, still in Awaiting Review. Approving applies only to the version the user was last shown.

**Awaiting Input**:
Paused on the user (a **Missing Answer**, a login or a CAPTCHA) but still the agent's to finish. Returns to the status it paused from.
_Avoid_: Waiting, paused

**Submitting**:
Approved; the agent is replaying the **Fill Plan** and clicking apply. If the form has changed since the review, nothing is sent: the agent builds a new **Fill Plan** from the changed form, still in Submitting, and it returns to Awaiting Review.

**Submitted**:
The application is known to have gone through: either the site showed a confirmation, or the user confirmed they applied. Nothing the agent merely assumes counts as Submitted.
_Avoid_: Applied, sent, done

**Unconfirmed**:
Apply was clicked but no confirmation was seen. Never retried automatically, because a retry may duplicate a real application.

**Needs Me**:
**Blocked**, or an **Email-apply Lead** whose email is ready; handed back to the user to finish by hand.
_Avoid_: Failed, manual

**Skipped**:
The user declined to submit it.

**Closed**:
The job no longer accepts applications.
_Avoid_: Expired
