# quickly-ply

A personal agent that fills job applications for posts I pick by hand, and submits each one only after I approve it from my phone.

I paste job posts into a private Telegram bot. For each one, the agent opens the application page in a cloud browser and builds a Fill Plan from my Profile. It sends me a review with screenshots and a Tailored Resume, and submits once I approve. Nothing is sent without my yes, and nothing is made up.

## Status

Every v1 ticket is built; next is testing each feature on real job pages. It runs on Fly.io with Telegram, Kernel, OpenAI and Google Drive; see `docs/deploy.md`.

- **Intake:** paste one link or a whole batch of WhatsApp posts. Repeats are dropped, careers pages offer their roles to choose from, and posts that ask for a CV by email are prepared as an email for me to send.
- **Filling:** single- and multi-page forms, filled from the Profile, Saved Answers and answers it can derive. It never presses a final button before I approve, and it asks me for anything it doesn't know.
- **Tailoring:** a one-page Tailored Resume, drafted answers and cover letters, reworded toward the job but never adding a claim, with Gaps shown.
- **Review:** one review at a time with screenshots, edited by replying in plain words, with a duplicate warning and an 8 PM reminder.
- **Submitting:** replays the approved Fill Plan, re-reviews if the form changed, and hands over to me through a live view for CAPTCHAs and portal logins, or with copyable values when a page can't be filled.
- **Tracking:** `/status`, `/profile`, Profile updates sent as a file, and a nightly backup to Drive.

## Running the tests

```
uv sync
uv run playwright install chromium
uv run pytest
uv run mypy
```

The contract smoke tests make one real round-trip each with Telegram, Kernel, OpenAI, Google Drive and the link resolver. They need keys in `.env` (see `.env.example`) and are run by hand: `uv run --env-file .env pytest -m smoke -s`.

## Where things are

- `.scratch/auto-apply/spec.md`: the spec.
- `.scratch/auto-apply/issues/`: one ticket per file, worked in order.
- `GLOSSARY.md`: the project's vocabulary (Lead, Application, Fill Plan, …).
- `docs/adr/`: architecture decisions.
- `src/quickly_ply/`: the agent; `adapters/` holds the real services and `config.py` picks them. `tests/`: its tests, stand-ins and fixture forms; `tests/smoke/` holds the contract smoke tests.
- `Dockerfile`, `fly.toml`, `docs/deploy.md`: the Fly.io deployment.
- `profile.sample.json`: a fake sample Profile.
