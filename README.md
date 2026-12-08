# Job Portal

Personal job search portal built on [JobSpy](https://github.com/speedyapply/JobSpy).
Full plan: [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md).

## Run

    powershell -ExecutionPolicy Bypass -File start.ps1

Then open http://127.0.0.1:8000. Scheduled searches only run while this is running.

To start it automatically when you sign in to Windows (add `-Remove` to undo):

    powershell -ExecutionPolicy Bypass -File autostart.ps1

## Optional settings

Copy `backend/.env.example` to `backend/.env`, fill in what you want, and restart. `.env` is not committed.

**Claude** (reads your CV, scores jobs; billed per use): set `ANTHROPIC_API_KEY`. The model is `claude-opus-5-5`; `PORTAL_AI_MODEL` changes it.

**Telegram alerts** for new jobs:

1. In Telegram, message `@BotFather`, send `/newbot` and copy the token into `TELEGRAM_BOT_TOKEN`.
2. Send any message to your new bot.
3. Open `https://api.telegram.org/bot<token>/getUpdates` and copy `chat.id` into `TELEGRAM_CHAT_ID`.
4. On the Searches page, press "Send test message".

After updating the code, reinstall and rebuild once:

    backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
    cd frontend; npm run build

## Works now

- CV upload (PDF, DOCX, LinkedIn "Save to PDF"), editable profile, suggested roles
- Fit score for every job from your profile (free), plus optional Claude scoring of the top 10 (billed; profile and adverts are sent, adverts cut at 8000 characters)
- Companies page: 876 remote-friendly companies from [remoteintech/remote-jobs](https://github.com/remoteintech/remote-jobs). "Check openings" works where a Greenhouse, Lever or Ashby board can be found; followed companies are checked daily
- Freelance page: opens Freelancer.com and Upwork searches for your skills
- Telegram alert after each run for new jobs that fit
- Saved searches with filters, run on demand or every N hours
- Jobs list with details and application status
- Tracker page: saved, applied, interview, offer and rejected jobs in one view, with CSV download
- Duplicate removal, per-site error and warning messages

## Not built yet

Collecting freelance projects into the portal. Freelancer.com's [user agreement](https://www.freelancer.com/about/terms) does not allow showing its listings alongside other sites' without written permission.

## Develop

    cd backend;  .venv\Scripts\python -m pytest
    cd frontend; npm run dev      # needs the backend running on port 8000
    cd frontend; npm run build    # after UI changes, for start.ps1

Your data is in `backend/data/portal.db`.
