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

- [ ] A react-select-style fixture dropdown, with options only present when opened, gets an option chosen from its real list. A dropdown whose options can't be read becomes a Missing Answer.
- [ ] A Workday-style fixture field labelled "Country/Region India Required" is extracted as label "Country/Region", required, current value "India".
- [ ] A fixture asking "Have you previously been employed by <company not in the Master Resume>?" is answered No with source Profile, and the review lists it as a judgment field.
- [ ] A prefilled fixture field the Profile agrees with is left unchanged. One the Profile disagrees with is changed, and the review shows old → new.
- [ ] A form with a separate country-code field receives the country code and the local number in their own fields.
- [ ] A fixture whose Apply button opens the form in a new tab is filled in that tab.
- [ ] A `/closedform` fixture marks the Application Closed.
- [ ] A radio group whose options share no container element is extracted with all of its options.
