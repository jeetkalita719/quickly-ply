# 22: Real-form extraction: dropdown options, prefilled values and derived answers

**What to build:** The extraction and Fill Plan rules the ticket 01 spike showed real forms need (see the spec's Form work and Fill Plan builder sections):
- **Dropdown options:** read the options of custom dropdowns before planning. Use Greenhouse's job-board API (`?questions=true`) where available; otherwise open each dropdown, read it and close it.
- **Field extraction:**
  - record each field's prefilled value separately from its label;
  - strip Workday's value and "Required" noise from labels;
  - detect required-ness from that text;
  - ignore `aria-hidden` twin inputs;
  - continue in the newest tab when Apply opens one;
  - treat a Google Form `/closedform` redirect as Closed.
- **Fill Plan:**
  - fill answers that follow directly from the Profile (e.g. "previously employed by <company>?" → No) as Profile-sourced, and list them in the review as judgment fields;
  - keep prefilled values unless the Profile disagrees;
  - split phone numbers when the form has a separate country-code field.

**Blocked by:** 02

**Status:** ready-for-agent

- [x] A react-select-style fixture dropdown, with options only present when opened, gets an option chosen from its real list. A dropdown whose options can't be read becomes a Missing Answer.
- [x] A Workday-style fixture field labelled "Country/Region India Required" is extracted as label "Country/Region", required, current value "India".
- [x] A fixture asking "Have you previously been employed by <company not in the Master Resume>?" is answered No with source Profile, and the review lists it as a judgment field.
- [x] A prefilled fixture field the Profile agrees with is left unchanged. One the Profile disagrees with is changed, and the review shows old → new.
- [x] A form with a separate country-code field receives the country code and the local number in their own fields.
- [x] A fixture whose Apply button opens the form in a new tab is filled in that tab.
- [x] A `/closedform` fixture marks the Application Closed.
- [x] A radio group whose options share no container element is extracted with all of its options.

## Comments

**Implemented (2026-12-02).** Notes for review and later tickets:

- **Greenhouse's job-board API is not used, so the spec's "use a portal's public API where one lists them" is still open.** Every custom dropdown is opened, read and closed instead, which also works on Greenhouse. The API needs a call outside the browser adapter and can't be exercised by the local fixtures, so it is left until opening dropdowns proves too slow or unreliable on real Greenhouse pages.
- An opened dropdown's options are looked for inside it, then in the element its `aria-controls`/`aria-owns` names, then anywhere visible on the page. That last fallback could read another open widget's options. The dropdown is closed with Escape whether or not options showed. A dropdown that shows none within 2 seconds keeps no options. The Fill Plan builder never plans a value for it, and the Missing Answer asks for a typed reply. At fill time the dropdown is opened again, and the reply is chosen if it now shows. If it doesn't, the Application is handed over.
- A native select with no placeholder shows its first option until something is chosen. That counts as prefilled only if the page marked it `selected`.
- Native `<select>` fields are now filled and verified too.
- "Required" is stripped from labels only as a trailing capitalised word (Workday's form), "(required)" or "*". A question that really ends in the word "Required" would lose it.
- The dropdown's shown choice is stripped from the end of its label only for dropdowns, so a text field's label is never cut.
- Prefilled values count as agreeing when they match after ignoring case, spaces, dashes, dots and brackets. An agreeing value is kept exactly as the portal wrote it. A prefilled field that nothing in the Profile answers is kept and not asked about. When the Profile disagrees, the entry records the value it `replaces` and the review shows old → new.
- Derived answers come back from the LLM in their own list. Only an option the field offers is accepted, so they can't carry the LLM's own words. They are applied after Withheld Answers, so a voluntary diversity question is withheld even if the LLM also derives an answer for it. They have source Profile and `derived` set, and the review lists them under "Worked out from your Profile, check these:". The Master Resume is now part of the data the LLM sees.
- The phone number is split only when the Profile's number starts with `+<code>` followed by a separator. The country-code field is found by its label: a "code" together with country, phone, dialling or calling, but never a postal, ZIP or PIN code. A dropdown gets the one option showing the code. A code shared by several options (+1) isn't chosen, and the user is asked.
- On a page with no form fields, Form work follows an Apply **link** (an `<a href>` to another address), matched by label: "Apply", "Apply now", "Apply here", "Apply manually" or "Apply for this job/role/position". It never presses a button, because a signed-in one-click "Apply" button could send an application before approval. A job page whose Apply is a button is handed over. Form work follows a new tab if one opens within 3 seconds, otherwise the same tab.
- The new "derived" and "prefilled" ideas have no GLOSSARY.md entries yet. Worth adding with `/domain-modeling`.
- `/closedform` was already handled by ticket 08 (`test_a_job_that_closes_before_the_submit_is_marked_closed_and_nothing_is_sent`).
- Checkbox groups are still not filled; ticket 07's notes pointed them here, but this ticket doesn't ask for them.

**Done (2026-12-05).** All acceptance criteria are met. Merged into `main` (#9).
