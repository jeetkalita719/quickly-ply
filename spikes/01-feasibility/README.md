# Ticket 01 spike: Steel, live view and real Fill Plans

Throwaway harness for `.scratch/auto-apply/issues/01-feasibility-spike.md`. It is not the app and has no
tests. Delete it once the findings are recorded.

The script never clicks, types or submits on any page. It only reads. Anything that needs clicking you do
by hand in the live view: logging in, or pressing "Apply" / "Apply Manually" on a job *listing* page to open
the form. Those only open the form and send nothing, which is why you may press them even though the spec's
final-button rule would treat any "Apply" button as final. On the form itself, never press Submit, Apply,
Send or Finish.

## Setup

1. Create a free Steel account (Launch plan) and an API key. Use an OpenAI key with credits.
2. Create `spikes/01-feasibility/.env` (gitignored):

   ```
   STEEL_API_KEY=...
   OPENAI_API_KEY=...
   # optional, defaults to gpt-5-mini
   OPENAI_MODEL=gpt-5-mini
   ```

3. Run every command from the repo folder as `uv run --env-file spikes/01-feasibility/.env spikes/01-feasibility/spike.py <command>`.
   `uv` installs the dependencies itself. No local browser is needed for Steel runs. The `--local` flag uses your
   installed Chrome instead.

Each Steel session lasts at most 15 minutes on the free plan.

## Runbook

Every step asks you a few questions at the end. Your answers, together with the results it measured, go to
`out/findings-log.jsonl`. Screenshots, field lists and Fill Plans go to `out/<label>/`.

| # | Checks | Command |
|---|---|---|
| 1 | Typing and tapping in the live view on your phone | `live-view` |
| 2 | Logging in through the live view and saving a persistent profile | `login --name <tenant> --url <workday sign-in url>` |
| 3 | A second session starting from that profile, already logged in | `reuse --name <tenant>` |
| 3b | The session-context fallback, only if 3 fails | `reuse --name <tenant> --via context` |
| 4 | A Google Form | `plan --label google-form --url <apply url>` |
| 5 | A Greenhouse or Lever form | `plan --label greenhouse --url <apply url>` |
| 6 | A Workday form behind your login | `plan --label workday --portal <tenant> --manual --url <apply url>` |

Notes:
- `--manual` pauses so you can navigate to the form in the live view (Apply → Apply Manually), then press
  Enter in the terminal. The fields are read from whatever page is showing at that moment. A multi-page
  Workday flow only gets its first page read. To read a later page, page through it with "Next" by hand.
- `--profile profile.local.json` uses your real Profile instead of the fake sample. That file is gitignored.
- `--no-llm` only extracts fields, which is useful for checking extraction before spending tokens.
- `out/secrets/` holds exported session contexts, which contain login cookies, in plaintext. That's
  acceptable only for the spike, since real Portal Sessions are stored encrypted. Never commit or share it.
- In the code, "profile" means the domain Profile (`--profile`). Steel's persistent browser profile is the
  spike's stand-in for a Portal Session (`--portal`, `profile_id`).
- The Fill Plan's `source` adds a `missing` value that the spec doesn't have, so that a Missing Answer shows
  up inside the plan. The real builder may model Missing Answers separately.

## Already observed (local Chrome, read-only)

Running `plan --local --no-llm` against a public Greenhouse job page (job-boards.greenhouse.io) showed:
- The custom questions are react-select dropdowns. Their options don't exist in the DOM until the dropdown is
  opened, so the field list has no options for them. The real Form work module will need to open each
  dropdown (a non-final click) to read its options, or type and pick.
- Each react-select also renders an `aria-hidden` twin input for `required` validation. The extractor now
  skips those.
- The page loads an invisible reCAPTCHA Enterprise. Expect a challenge at submit time in some cases.
- Its buttons include "Apply", which only scrolls to the form, plus the upload helpers "Attach", "Dropbox",
  "Google Drive" and "Enter manually". Under the spec's rule, "Apply" counts as final and the unknown ones
  count as final too. That's safe, but the agent will need a short allow-list of upload controls.
