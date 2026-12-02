# quickly-ply

A personal agent that fills job applications for posts I pick by hand, and submits each one only after I approve it from my phone.

I paste job posts into a private Telegram bot. For each one, the agent opens the application page in a cloud browser and builds a Fill Plan from my Profile. It sends me a review with screenshots and a Tailored Resume, and submits once I approve. Nothing is sent without my yes, and nothing is made up.

## Status

In progress. Paste a link and get a review with a screenshot of the filled form. Tap Submit and it replays the approved Fill Plan in a fresh browser and reports "Submitted ✓" once the site confirms. It runs on Fly.io with Telegram, Kernel and OpenAI; see `docs/deploy.md`.

## Running the tests

```
uv sync
uv run playwright install chromium
uv run pytest
uv run mypy
```

The contract smoke tests make one real round-trip with Telegram, Kernel and OpenAI. They need keys in `.env` (see `.env.example`) and are run by hand: `uv run --env-file .env pytest -m smoke -s`.

## Where things are

- `.scratch/auto-apply/spec.md`: the spec.
- `.scratch/auto-apply/issues/`: one ticket per file, worked in order.
- `GLOSSARY.md`: the project's vocabulary (Lead, Application, Fill Plan, …).
- `docs/adr/`: architecture decisions.
- `src/quickly_ply/`: the agent; `adapters/` holds the real services and `config.py` picks them. `tests/`: its tests, stand-ins and fixture forms; `tests/smoke/` holds the contract smoke tests.
- `Dockerfile`, `fly.toml`, `docs/deploy.md`: the Fly.io deployment.
- `profile.sample.json`: a fake sample Profile.
- `spikes/01-feasibility/`: the throwaway spike harness, kept until its findings are built in.
