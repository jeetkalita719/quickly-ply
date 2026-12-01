# quickly-ply

A personal agent that fills job applications for posts I pick by hand, and submits each one only after I approve it from my phone.

I paste job posts into a private Telegram bot. For each one, the agent opens the application page in a cloud browser and builds a Fill Plan from my Profile. It sends me a review with screenshots and a Tailored Resume, and submits once I approve. Nothing is sent without my yes, and nothing is made up.

## Status

In progress. The walking skeleton (ticket 02) runs end to end against test stand-ins: paste a link, get a receipt, then a review with a screenshot of the filled form. The real Telegram, Kernel and OpenAI adapters arrive with ticket 04.

## Running the tests

```
uv sync
uv run playwright install chromium
uv run pytest
uv run mypy
```

## Where things are

- `.scratch/auto-apply/spec.md`: the spec.
- `.scratch/auto-apply/issues/`: one ticket per file, worked in order.
- `GLOSSARY.md`: the project's vocabulary (Lead, Application, Fill Plan, …).
- `docs/adr/`: architecture decisions.
- `src/quickly_ply/`: the agent. `tests/`: its tests, stand-ins and fixture forms.
- `profile.sample.json`: a fake sample Profile.
- `spikes/01-feasibility/`: the throwaway spike harness, kept until its findings are built in.
