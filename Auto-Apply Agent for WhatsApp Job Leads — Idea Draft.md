# Auto-Apply Agent for WhatsApp Job Leads — Idea Draft

Nov 29, 2026 · @Jeet

## The problem

Applying to jobs from a WhatsApp job channel is mostly repetitive form-filling, not decision-making. The channel posts openings with links; each one means opening the link, finding the form, and retyping the same details — name, contact, links, experience, notice period, resume — by hand.

- Picking which jobs are worth it takes seconds. Filling each form takes minutes.
- Long weekday work hours leave little time for that repetitive part, so good openings get missed or applied to late.
- Keeping the computer on all day for a desktop tool to do the filling is not practical.

## The idea

A personal agent that runs in the cloud and does the form-filling. I keep the judgment: I pick the jobs, forward them to my own chat, and send the exported batch to the agent from my phone. The agent opens each link, fills the application from my saved profile, and shows me what it filled. Once I approve, it clicks apply. No computer needs to stay on, and nothing goes out under my name without my yes.

It doubles as a portfolio piece: a working, human-in-the-loop AI agent that solves a real problem of mine, and a sibling to my job-intelligence agent idea.

## How it works

&#91;embedded content: application flow · 2 lanes, 1 decision, 1 approval\]

Every application passes through my review before it is sent; forms the agent can't finish come back to me instead of being guessed.

## What stays manual vs automated

The line is simple: choosing is mine, typing is the agent's, and the final click needs my approval.

| Step | Who does it |
| --- | --- |
| Reading the channel and picking relevant jobs | Me |
| Forwarding picks to my own chat | Me |
| Exporting the chat as .txt and sending it to the agent | Me (from my phone) |
| Extracting links and dropping ones already handled | Agent |
| Opening each link and identifying the application form | Agent |
| Filling the form from my profile and drafting custom answers | Agent |
| Reviewing what was filled | Me (from my phone) |
| Clicking apply after approval, confirming it went through | Agent |
| Forms the agent can't finish (logins, CAPTCHAs) | Me |

## Core building blocks

The agent has six parts. A phone messaging bot sits at both ends, so input, review and approval all happen in one app.

| Block | What it does |
| --- | --- |
| Phone channel (a personal bot) | Receives the exported .txt, sends back review summaries, takes Submit / Edit / Skip replies |
| Link intake | Pulls the job links out of the export and skips anything already seen |
| Form recognizer | Works out what kind of page each link leads to: a simple form, a known applicant-tracking portal, or a custom careers page |
| Form filler | Fills known form types the predictable way, and uses an LLM to map unfamiliar forms to my profile |
| Answer drafter | Writes short, tailored answers to custom questions from my resume, projects and the job description |
| Profile and tracker | My saved details and resume, plus a record of every job: filled, submitted, skipped or needs me |

## Guiding principles

1. **Nothing is submitted without my approval.** The agent does the work up to the final click; I approve or edit each job individually before it is sent. As a standalone tool, it is approve-then-submit from the start.
2. **I choose, the agent types.** Selecting jobs stays a human decision; the agent never decides on its own what to apply for.
3. **Flag, don't guess.** When a form asks something the profile can't answer, or a page needs a login or CAPTCHA, the agent hands it back instead of making something up.
4. **Quality over volume.** Fewer, correct applications beat bulk, generic ones. Custom answers stay short and specific to the job.
5. **Phone-first, computer-free.** Everything I do happens on my phone; nothing depends on my computer being on.
6. **Applied means confirmed.** A job is marked submitted only after the site shows that the application went through.

## Out of scope and known limits

The agent covers the repetitive middle of applying, not all of it.

- **Out of scope:** reading the WhatsApp channel automatically (unofficial WhatsApp access risks a ban on my number), choosing jobs, and anything on LinkedIn or Naukri (both ban automation).
- **CAPTCHAs:** expected to show up more often for a cloud-based browser. These go back to me, not to a solving service.
- **Account-based portals** such as Workday stay partly manual: they need an account and a login from me first.
- **Not every form will fill cleanly.** Unusual questions and broken pages get flagged, so some share of each batch will still need me.
- **Delay is accepted.** Applications go out when I approve, not the moment a job is posted.

## Decisions

| Question | Decision |
| --- | --- |
| Which kinds of links should it handle? | All kinds: simple forms, applicant-tracking portals and custom careers pages alike |
| Own tool or part of the job-intelligence agent? | Its own, standalone tool |
| Approval per batch or per job? | Per job |
| How often do batches come in? | Whenever I send one; no fixed schedule |
| Custom answers: approve only, or edit too? | Both: each job can be approved as filled or edited before submitting |
