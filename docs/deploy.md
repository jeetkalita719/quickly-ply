# Deploying to Fly.io

The bot runs as one always-on Fly.io machine (shared CPU, 512 MB) with a 1 GB volume at `/data`. The volume holds the tracker database (`tracker.sqlite3`), the Profile (`profile.json`) and screenshots, so they survive restarts and deploys. Tailored Resumes and cover letters go to a dedicated Google Drive folder, and the tracker database is copied there every night at 03:00 IST, so losing the volume doesn't lose your history. The machine has no public endpoint: it long-polls Telegram.

All configuration comes from environment variables. `.env.example` lists every one. Non-secret settings are in `fly.toml` under `[env]`, and secrets are set with `fly secrets set`. No secret goes in the repository.

## Switching providers

Choosing a different provider is a configuration change: set `BROWSER_PROVIDER` (`kernel`; `local` works only on a laptop, since the image has no Chromium), `LLM_PROVIDER` (`openai`) or `LLM_MODEL`, or `FILE_STORE` (`drive`; `folder` keeps files under `DATA_DIR` instead, which suits only a laptop: share links open only on that machine, and the backup stays on the same disk), plus that provider's settings, then redeploy or restart. Adding a new provider means writing its adapter and adding one line to the registry in `src/quickly_ply/config.py`.

## First deploy

1. Install `flyctl` and log in: `fly auth login`.
2. Create the bot with @BotFather and keep its token. Get your numeric user ID from @userinfobot.
3. Set up the Google Drive folder, once:
   1. In the [Google Cloud console](https://console.cloud.google.com/), create a project and enable the **Google Drive API** for it.
   2. Under **Google Auth Platform**, configure the consent screen as **External**, add yourself as a test user, then set the publishing status to **In production**. A refresh token issued while it is still in testing stops working after 7 days. The bot asks only for the `drive.file` scope, which lets it see just the files and folder it creates itself.
   3. Under **Clients**, create an OAuth client of type **Desktop app**. Put its ID and secret in `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
   4. Sign in. This opens Google's sign-in in your browser, creates a `quickly-ply` folder in your Drive, and prints `GOOGLE_REFRESH_TOKEN` and `GOOGLE_DRIVE_FOLDER_ID` to add to `.env`:

      ```
      uv run --env-file .env python -m quickly_ply.adapters.drive
      ```

   If the bot later reports that Google sign-in refused it, the refresh token was revoked: sign in again with `GOOGLE_DRIVE_FOLDER_ID` still set, so the same folder is kept, and update the secret.
4. Run the contract smoke tests with your keys in `.env` (copied from `.env.example`). The Telegram one asks you to tap a button on your phone:

   ```
   uv run --env-file .env pytest -m smoke -s
   ```

5. Create the app and its volume. If the name `quickly-ply` is taken, choose another and change `app` in `fly.toml`.

   ```
   fly apps create quickly-ply
   fly volumes create quickly_ply_data --size 1 --region sin
   ```

6. Set the secrets. Type them in your own terminal so they never land in a file:

   ```
   fly secrets set TELEGRAM_BOT_TOKEN=... TELEGRAM_USER_ID=... KERNEL_API_KEY=... OPENAI_API_KEY=... \
     GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... GOOGLE_REFRESH_TOKEN=... GOOGLE_DRIVE_FOLDER_ID=... --stage
   ```

7. Deploy one machine: `fly deploy --ha=false`.
8. Upload your Profile. Until it's there, the bot messages you that it is waiting for a valid Profile and checks again every 30 seconds.

   ```
   fly ssh sftp shell
   put profile.local.json /data/profile.json
   ```

9. Check the logs: `fly logs`. A line like `Running: browser kernel, LLM openai, files in drive, data in /data` means it's up.

## Checking it works

- **Restart:** paste a link, then run `fly machine restart`. After the restart, paste the same link again. The receipt says `0 new`, which shows the tracker survived on the volume.
- **Real review:** paste a real Google Form link from your phone. You get a receipt, then a review with a screenshot.
- **Submit:** on a Google Form you own, tap Submit in the review. You get "Submitted ✓", and the response appears in the form's responses.
- **Resume link:** paste a Google Form of your own that asks for a resume link. The review lists the link as "open to anyone with the link". Open it in a private browser window and you see the Tailored Resume.
- **Backup:** the morning after deploying, the `quickly-ply` Drive folder holds `tracker-<date>.sqlite3`. If a backup fails, the bot tells you once and tries again every hour.
- **Strangers:** message the bot from another Telegram account. It doesn't reply, and nothing appears in `fly logs`.

## Day to day

- `fly logs`: what the bot is doing.
- To change your Profile, send the updated `profile.local.json` to the bot as a file from Telegram on your computer. It replaces the Profile only if it validates; otherwise the bot names what's wrong and keeps the old one. `/profile` shows what's in use, and `/status` shows where every Application stands.
- `fly deploy --ha=false`: ship a new version. The volume and secrets stay.
- To restore the tracker from a backup, stop the bot, download the newest `tracker-<date>.sqlite3` from the Drive folder, upload it with `fly ssh sftp shell` and `put tracker-<date>.sqlite3 /data/tracker.sqlite3`, then start the bot.
- Moving a running bot from `FILE_STORE=folder` to `drive`: do it when nothing is in review. A Fill Plan made before the move points at a file in the old folder, so its review and submit can't find the Tailored Resume.
- `fly scale count 0` / `fly scale count 1`: stop or start the bot. Stop it before running the Telegram smoke test, because Telegram lets only one client poll a bot at a time.
