# 01: Feasibility spike: Steel, live view and real Fill Plans

**What to build:** A throwaway script that tests the spec's riskiest assumptions against real sites and real services before the build commits to them. It runs three real forms through Steel with the real LLM: one Google Form, one Greenhouse or Lever form, and one Workday tenant. For each it builds a Fill Plan without ever clicking a final button. It also opens a live view for the user to try on their phone. The outcome is a short findings note, appended to this ticket, that either confirms Steel or switches the plan to Kernel.

**Blocked by:** None (can start immediately)

**Status:** ready-for-human (needs the user's phone, a Steel account and a Workday login)

- [x] A Steel session is started and connected to over CDP from Python Playwright. Its live-view URL is opened on the user's phone, and the findings record whether typing and tapping work with a phone keyboard.
- [x] A login performed in the live view is saved as a persistent profile and reused in a second session, which starts already logged in. The findings record whether this works on Steel's free plan.
- [x] For each of the three real forms, the extracted field list and an LLM-built Fill Plan (using a sample Profile) are captured. The findings judge whether each Fill Plan is usable as-is.
- [x] No final button is clicked on any real form.
- [x] The findings note records three things: whether Steel is confirmed or the plan switches to Kernel (and why), any surprises about page structure, and anything the spec should change.

## Comments

**2026-11-30, harness built (agent).** The spike script is in `spikes/01-feasibility/`; `README.md` there is the runbook. It covers the live-view typing test, login with a saved profile, reuse (profile, with session context as fallback), and read-only field extraction plus an OpenAI Fill Plan with deterministic checks. The script never clicks on any page, so the "no final button" criterion holds by construction. Answers and measurements collect in `out/findings-log.jsonl`, which is the raw material for the findings note below.

Not yet run against Steel or OpenAI: no keys were available. What's known so far:
- **Profiles on the free plan:** Steel's docs (steel.dev/docs/logins/profiles) describe `persist_profile` / `profile_id` and name no plan restriction, but they don't confirm free-plan access either. The `login`/`reuse` steps settle it. Profiles are deleted after 30 days unused, which matters for Portal Sessions.
- **Greenhouse page structure** (checked read-only in local Chrome): react-select dropdowns hide their options until opened, an invisible reCAPTCHA Enterprise is loaded, and upload helper buttons ("Attach", "Dropbox", "Enter manually") are unclassifiable under the final-button rule. Details are in the spike README.

**2026-11-30, first live-view attempts.**
- **Phone:** the user saw only a still picture and could not type.
- **Desktop Chrome (agent):** the live view streamed video (the session is headful), and a click did reach the remote page: the checkbox was ticked in the readback.
  - The player opens in "View-only mode" behind a "Click to interact" prompt. The first click only dismisses it.
  - Typed text landed in the remote browser's address bar, not the focused field. The name and sentence boxes read back empty.
  - The remote browser is a desktop-sized window, so on a phone it renders tiny.
- **Next attempt:** the `?hideInteractionDialog=true` link, plus `live-view --mobile` (Steel `device_config` mobile, 508Ã—1074). The phone and browser used will be recorded.

**2026-11-30, phone live view works but is hard to use.** iPhone 15 / Chrome, `live-view --mobile`, first link (with the "Click to interact" prompt).
- **It works.** Every input reached the page: the name, a sentence with punctuation, the dropdown, the checkbox and the button. The phone keyboard opened.
- **Usability: poor.** The user rated it "very less usable".
  - The view filled about half the screen and stayed zoomed out.
  - It lagged.
  - Every tap outside a field auto-scrolled the view down and to the right, and the user had to scroll back.
  - Selecting text was hard.
- **What it means:** it is good enough for an occasional login or CAPTCHA, but not for anything longer. Keep it in mind for the Steel vs Kernel decision, and compare against Kernel's live view if the login step is painful.

**2026-11-30, phone login through the live view is not workable.** iPhone 15 / Chrome, `login --mobile`, HP's Workday tenant (hp.wd5.myworkdayjobs.com).
- **What the phone showed:** Steel's player draws the whole remote Chrome window, tabs and address bar included, as a small box of about 40% of the screen width. It does not fit the page to the phone's width.
- **Result:** the sign-in form is too small to log in reliably, even though the keyboard opens.
- **Workaround:** finish the login from a laptop browser using the same live-view link. That still tests whether a saved login persists.
- **Not yet answered:** is Kernel's live view better on a phone, or do we need our own phone-sized viewer (CDP screencast plus input forwarding) whatever the provider?

**2026-11-30, next: compare other providers' live views on the phone (user's choice).** Treat phone login as not possible through Steel's player. Run the same typing test through Kernel's and Browserbase's live views on the iPhone.
- **If one fits the page to the phone:** switch providers.
- **If neither does:** build our own phone-sized viewer (CDP screencast plus input forwarding).
- **Meanwhile:** logins can still be done from a laptop.

**2026-11-30, Kernel's live view is usable on the phone.** iPhone 15 / Chrome, `live-view --provider kernel` (390Ã—844 viewport, kiosk mode).
- Every input reached the page, and the phone keyboard opened.
- The user's verdict: "a bit zoomed out but it was usable". Steel's was "very less usable".
- Kernel's free (Developer) plan allows creating profiles: the agent created and deleted one through the API.
- **Next:** save a login with `login --provider kernel` and reuse it with `reuse`.
- Browserbase not tried, since Kernel passed.

**2026-11-30, saved login works on Kernel's free plan.**
- **Login:** the user logged into HP's Workday tenant through Kernel's live view on the iPhone (`login --provider kernel`, rated "usable"), and accepted HP's cookie banner.
- **Reuse:** a new Kernel browser started from the saved profile `spike-workday` was already logged in. On the job page, the â˜° menu showed the account email, Candidate Home and Settings, and no Sign In. The cookie banner did not reappear.
- **Mobile layout:** the 390Ã—844 viewport makes Workday show its mobile layout. Sign In and the account sit behind â˜°, so login detection can't rely on visible header text.
- **Steel not tested:** Steel's saved profiles were not tried, because its phone live view had already ruled it out.

**2026-11-30, Fill Plan 1 of 3: Greenhouse** (Anthropic "Account Executive, AI Native", Kernel, gpt-5-mini, sample Profile).
- **Field list:** 23 fields found. The user checked it against the page: "Yes it matches. Nothing missed."
- **What the plan filled:**
  - 6 from the Profile, all correct.
  - 1 resume file (`Asha_Verma_Resume.pdf`).
  - 2 drafted answers.
  - 14 Missing Answers.
- **Agent's verdict: not usable as-is.** The user answered "yes", but 8 required fields are empty.
  - All 11 react-select dropdowns have no options until opened, so the model correctly refused to guess any of them.
  - The voluntary diversity dropdowns became Missing Answers instead of Withheld Answers for the same reason.
  - "Why Anthropic?" drafted at 218 words against a 100-word limit; the deterministic check caught it.
  - The other draft (91 words) stuck to Master Resume facts.
- **What the build needs:** Form work must read dropdown options before building the Fill Plan. Either open each combobox (a non-final click) and read its options, or, for Greenhouse specifically, use the public job-board API (`boards-api.greenhouse.io/v1/boards/<board>/jobs/<id>?questions=true`), which does return each question's options. This was confirmed for this job: e.g. "Have you ever interviewed at Anthropic before?" lists Yes | No.

**2026-11-30, deferred (user's idea): choosing dropdown answers.** Once the options are known, pick the answers in a separate LLM call with the same context (Profile, field, page text), using **Jev**, Typesafe's "System One" model (typesafe.ai/blog/introducing-system-one-models-and-jev).
- **What Jev is:** a non-generative model for fast structured decisions. It takes structured state plus a question and returns a typed choice with a calibrated confidence.
- **Vendor claims:** up to 255 choices per question; 70–500 ms; $0.042 per million input tokens, with output free. No benchmark numbers are published.
- **Fit:** picking one option from a known list is the shape Jev is built for. Low confidence could fall back to a Missing Answer or to the LLM.
- **Other candidate uses:** classifying buttons as final or non-final, and classifying pages (form, closed, login wall).
- **Caveats:**
  - Jev is in early access through a waitlist, and the post shows no request schema or Python SDK.
  - Long dropdowns (country lists of about 250 entries) sit near the 255-choice cap.
  - The claims are the vendor's and haven't been tested here.
- **How it would plug in:** as a second adapter behind the provider-neutral LLM interface, used only for choice questions.

The Google Form run showed gpt-5-mini choosing dropdown options correctly once it could see them, so Jev would be a cost and latency gain rather than a correctness fix. Pick this up when building the Fill Plan builder.

**2026-11-30, Fill Plan 2 of 3: Google Form** (a public 9-field job form found by web search, Kernel, gpt-5-mini, sample Profile; unattended run, judged by the agent).
- **Field list:** all 9 fields found, with the options of both dropdowns and of the yes/no question read correctly. Google Forms keeps listbox options in the DOM.
- **Plan: usable as-is.** 8 of 8 required fields were filled correctly and the checks found no problems.
  - Dropdown choices: "B.Tech" became "Bachelor's Degree", and 3 years became "3".
  - Graduation year 2022 came from the education entry.
  - "Currently working: YES" was inferred from the "present" end date.
  - The optional certification field became a Missing Answer instead of a guess.
- **Closed forms:** a closed Google Form redirects to `/closedform` and shows no fields. That is a reliable Closed signal (2 of 7 forms probed).
- **Extractor bug:** on another probed form, the first radio question came back with 1 of its 2 options. The real extractor needs a fixture for this.
- **Dropdown choices:** with options visible, the model picks dropdown answers well. This partly answers the deferred dropdown note above.

**2026-11-30, Fill Plan 3 of 3: Workday** (HP tenant, "Machine Learning Engineer", Kernel with the saved `spike-workday` login, first page of Apply Manually).
- **First attempt:** read the job description page (0 fields), because Enter was pressed before the form showed. The script now refuses to build a plan from an empty page, and reads the newest tab.
- **Second attempt:** read the real form (`.../apply/applyManually`) on the same tab. 15 fields were found, and the plan filled 6 from the Profile with 9 Missing Answers.
- **Agent's verdict: not usable as-is.** The user answered "yes i approve", but:
  - **Dropdowns:** Workday dropdowns are `button[aria-haspopup=listbox]` with no options in the DOM. "How did you hear about us", Country and Phone Device Type all ended up empty. The extracted "current" value is an internal ID hash, not text.
  - **Labels:** they absorb the selected value and the word "Required" ("How Did You Hear About Us? Google Required", "Country/Region India Required"). Those fields were also marked not-required, which is wrong.
  - **Phone:** the country-code multiselect was split into two fields, one labelled "items selected". The phone number was given with its +91 prefix even though the country code is a separate field.
  - **Over-caution:** the model left "Have you previously been employed by HP?" as a Missing Answer, although the Master Resume lists no HP employment, so "No" follows from it.
  - **Prefilled fields:** some fields already held values (the name fields), and the model ignored them.
- **Buttons:** "Save and Continue" (non-final, saves a draft), "Back to Job Posting", and error-summary buttons ("Errors Found", "Error-Phone Number") that the final-button rule treats as final. The error buttons suggest the page had been validated once, i.e. Save and Continue was tapped at some point. That is not a final button: Workday submits only from its Review page.

### Findings

**Verdict: switch to Kernel.**
- **Phone live view:** Steel's player shrinks the whole desktop window, address bar and tabs included, into part of the phone screen, and logging in through it on an iPhone was not workable. Kernel, run phone-sized and in kiosk mode, was rated "usable" for both the typing test and a real Workday login.
- **Saved logins:** Kernel's free plan allows profiles. A login saved through the live view was reused by a fresh session, which was already logged in.
- **Steel's profiles:** not tested. Once its phone live view failed, they no longer mattered.
- **Cost:** Kernel's free plan includes $5 of usage a month. Check that against the ~$10/month budget once real usage is known.

**Page-structure surprises:**
1. **Dropdown options:** custom dropdowns hide their options until opened: Greenhouse (react-select) and Workday (button + listbox). Native selects and Google Forms listboxes expose them. Without options the model rightly fills nothing.
   - Greenhouse's public job-board API (`?questions=true`) returns every question's options with no clicks.
2. **Workday labels:** they include the current value and the word "Required", which hides whether a field is required. Workday also splits one phone field into two controls.
3. **Hidden twin inputs:** react-select renders an `aria-hidden` twin input for each dropdown. Without filtering, every dropdown is counted twice.
4. **Unclassifiable buttons:** under the final-button rule, the following count as final:
   - upload helpers ("Attach", "Dropbox", "Google Drive", "Enter manually");
   - Workday's error-summary buttons;
   - the job page's "Apply", which only opens the form.
5. **Closed Google Forms:** they redirect to `/closedform`, which is a reliable Closed signal.
6. **Invisible reCAPTCHA:** Greenhouse loads reCAPTCHA Enterprise invisibly, so expect challenges at submit time.
7. **Mobile layout:** at a phone-sized viewport, Workday hides Sign In and the account behind â˜°. Login detection can't rely on visible header text.
8. **Draft length:** a drafted answer ran to 218 words against a 100-word limit. The planned deterministic check plus one retry is needed.

**What the spec should change:**
1. **Platform: cloud browser.** Kernel first, not Steel. Drop the Steel-specific 15-minute session note and use Kernel's configurable timeout. Keep the provider swappable.
2. **Live view.** Open it phone-sized (390Ã—844) in kiosk mode. Live-view prompts can still go to the phone (stories 54 and 58 stand).
3. **Form work: reading options.** Before building a Fill Plan, read the options of every custom dropdown:
   - per-ATS APIs where they exist (Greenhouse);
   - otherwise open each dropdown, which is a non-final click, and close it again.
   Spell out that opening a dropdown is allowed during Filling.
4. **Final-button rule.** Add an explicit allow-list of known non-final controls: dropdown triggers, upload helpers, "Save and Continue"/"Next", error summaries, and navigation menus. Keep "unclassifiable means final" for everything else.
5. **Field extraction.** Record each field's current (prefilled) value separately from its label, strip the "Required" and value noise from Workday labels, and detect required fields from that text.
6. **Fill Plan builder (decision for the user).**
   - Answers that follow directly from the Master Resume, such as "previously employed by <company>? â†’ No" when the company is absent, could be allowed as Profile-sourced, instead of becoming Missing Answers.
   - Prefilled values should be shown and kept unless the Profile disagrees.
   - Phone numbers need splitting when the form has a separate country-code field.
7. **Fixture forms.** Add fixtures for:
   - a react-select dropdown with options hidden until opened;
   - a Workday-style button + listbox dropdown with "Required" in its label;
   - the radio-group case where one option was dropped;
   - a Google Forms `/closedform` page.

**Spec updated (2026-11-30).**
- **Decision recorded:** the user decided that answers derived from the Profile are filled automatically.
- **Documents:** the spec, ADR-0005 (Kernel) and tickets 04 and 09 now reflect these findings.
- **New ticket:** ticket 22 carries the extraction and Fill Plan changes.

**Done (2026-11-30).** All acceptance criteria are met. The spike harness in `spikes/01-feasibility/` can be deleted once these spec changes are made. It was deleted on 2026-12-15, and git history still has it.
