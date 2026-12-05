# Deploying to Fly.io

The bot runs as one always-on Fly.io machine (shared CPU, 512 MB) with a 1 GB volume at `/data`. The volume holds the tracker database (`tracker.sqlite3`), the Profile (`profile.json`) and stored files, so they survive restarts and deploys. The machine has no public endpoint: it long-polls Telegram.

All configuration comes from environment variables. `.env.example` lists every one. Non-secret settings are in `fly.toml` under `[env]`, and secrets are set with `fly secrets set`. No secret goes in the repository.

## Switching providers

Choosing a different provider is a configuration change: set `BROWSER_PROVIDER` (`kernel`; `local` works only on a laptop, since the image has no Chromium), `LLM_PROVIDER` (`openai`) or `LLM_MODEL`, plus that provider's key, then redeploy or restart. Adding a new provider means writing its adapter and adding one line to the registry in `src/quickly_ply/config.py`.

## First deploy

1. Install `flyctl` and log in: `fly auth login`.
2. Create the bot with @BotFather and keep its token. Get your numeric user ID from @userinfobot.
3. Run the contract smoke tests with your keys in `.env` (copied from `.env.example`). The Telegram one asks you to tap a button on your phone:

   ```
   uv run --env-file .env pytest -m smoke -s
   ```

4. Create the app and its volume. If the name `quickly-ply` is taken, choose another and change `app` in `fly.toml`.

   ```
   fly apps create quickly-ply
   fly volumes create quickly_ply_data --size 1 --region sin
   ```

5. Set the secrets. Type them in your own terminal so they never land in a file:

   ```
   fly secrets set TELEGRAM_BOT_TOKEN=... TELEGRAM_USER_ID=... KERNEL_API_KEY=... OPENAI_API_KEY=... --stage
   ```

6. Deploy one machine: `fly deploy --ha=false`.
7. Upload your Profile. Until it's there, the bot messages you that it is waiting for a valid Profile and checks again every 30 seconds.

   ```
   fly ssh sftp shell
   put profile.local.json /data/profile.json
   ```

8. Check the logs: `fly logs`. A line like `Running: browser kernel, LLM openai, data in /data` means it's up.

## Checking it works

- **Restart:** paste a link, then run `fly machine restart`. After the restart, paste the same link again. The receipt says `0 new`, which shows the tracker survived on the volume.
- **Real review:** paste a real Google Form link from your phone. You get a receipt, then a review with a screenshot.
- **Submit:** on a Google Form you own, tap Submit in the review. You get "Submitted ✓", and the response appears in the form's responses.
- **Strangers:** message the bot from another Telegram account. It doesn't reply, and nothing appears in `fly logs`.

## Day to day

- `fly logs`: what the bot is doing.
- To change your Profile, send the updated `profile.local.json` to the bot as a file from Telegram on your computer. It replaces the Profile only if it validates; otherwise the bot names what's wrong and keeps the old one. `/profile` shows what's in use, and `/status` shows where every Application stands.
- `fly deploy --ha=false`: ship a new version. The volume and secrets stay.
- `fly scale count 0` / `fly scale count 1`: stop or start the bot. Stop it before running the Telegram smoke test, because Telegram lets only one client poll a bot at a time.
