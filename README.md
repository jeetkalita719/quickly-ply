# quickly-ply

A personal agent that fills job applications for posts I pick by hand, and submits each one only after I approve it from my phone.

I paste job posts into a private Telegram bot. For each one, the agent opens the application page in a cloud browser and builds a Fill Plan from my Profile. It sends me a review with screenshots and a Tailored Resume, and submits once I approve. Nothing is sent without my yes, and nothing is made up.

## Status

Pre-build. The feasibility spike (ticket 01) is done, and the first code lands with ticket 02.

## Where things are

- `.scratch/auto-apply/spec.md`: the spec.
- `.scratch/auto-apply/issues/`: one ticket per file, worked in order.
- `GLOSSARY.md`: the project's vocabulary (Lead, Application, Fill Plan, …).
- `docs/adr/`: architecture decisions.
- `spikes/01-feasibility/`: the throwaway spike harness, kept until its findings are built in.
