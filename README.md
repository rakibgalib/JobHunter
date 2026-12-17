# F.R.I.D.A.Y.

A personal assistant you can type or talk to. It handles your work and personal tasks, such as job search (built on [JobSpy](https://github.com/speedyapply/JobSpy)), email and messages.
It runs on your own computer. Full plan: [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md).

## Run

Needs Windows, Python 3.12, Node.js, Git and Microsoft Edge.

    powershell -ExecutionPolicy Bypass -File start.ps1

Then open http://127.0.0.1:8000. Scheduled searches and the daily summary only run while this is running.

To start it automatically when you sign in to Windows (add `-Remove` to undo):

    powershell -ExecutionPolicy Bypass -File autostart.ps1

`start.ps1` installs only on its first run. After updating the code, run once:

    backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
    cd frontend; npm install; npm run build

## First use

1. **Settings:** your name, target countries and roles, summary time, your AI key (Claude, Gemini or OpenRouter) and model.
2. **Profile:** upload your CV, then add your application details and the CV file to attach.
3. **Searches:** create a search and press **Run now**.
4. **Command:** type a request, or press **Space** (or click the glowing core) once and talk. It listens, answers aloud, listens again, and stops when you say nothing, press Space again or press Esc. Choose the voice and speed on the Settings page.

## What it does

- **Assistant:** finds and reads collected jobs, updates the tracker, creates, runs and schedules searches, prepares applications, reads mail and drafts replies, changes your settings when you ask, and remembers your preferences. Questions, deletions and emails wait for you under "Waiting for you".
- **Voice:** push-to-talk and spoken replies on the Command page, in Edge or Chrome.
- **Daily summary:** new jobs, tracker and anything waiting, in the portal and optionally on Telegram.
- **Search:** saved searches with filters, on demand or every N hours, with duplicate removal and per-site progress. Sites: JobSpy's (Indeed, LinkedIn, Glassdoor, ZipRecruiter, Bdjobs, Naukri, Bayt, HelloWork, and JobStreet/JobsDB/SEEK for Malaysia, Singapore, Indonesia, the Philippines, Thailand and Hong Kong), Jooble through its official API (a free key per country site, 100 requests a day each), and Relocate.me, read by this app's own scraper in `backend/app/sources/`.
- **Work permit and visa:** each job is marked "sponsors visa", "no visa sponsorship" or "visa not mentioned", from the advert's wording (Employment Pass, Blue Card, "citizens only" and so on). A search can show all jobs, hide those that rule out foreign hires, or keep only those that say they arrange it.
- **Fit scores:** free keyword score for every job, optional Claude scoring of the top 10.
- **Applying:** cover letter drafts, form filling on Greenhouse, Lever and Ashby, an email draft where the advert asks for one, and an application log. **It never presses submit.**
- **Tracker:** drag jobs between saved, applied, interview, offer and rejected, with CSV download.
- **Companies:** remote-friendly companies from [remoteintech/remote-jobs](https://github.com/remoteintech/remote-jobs), and companies that help you relocate from [tech-jobs-with-relocation](https://github.com/AndrewStetsenko/tech-jobs-with-relocation), with openings where a supported board is found.
- **Mail:** Gmail through Google's own sign-in. Mail from the last 7 days (not promotions or social) is fetched every 30 minutes and sorted into interview, recruiter, client and other, each with a short summary. An interview invitation moves the matching applied job to "interview". Replies are drafted, then wait under "Waiting for you", where you edit them; **nothing is sent until you press Send email**. Everything sent is listed on the Messages page, and "Pause everything outgoing" on the Settings page stops all sending.
- **WhatsApp (personal):** paste a message on the Messages page, F.R.I.D.A.Y. drafts a reply, and "Open in WhatsApp" opens the chat with the text filled in for you to send. The portal never reads or sends WhatsApp messages itself.
- **Freelance:** search links for Freelancer.com and Upwork. Listings are not collected, because Freelancer.com's [user agreement](https://www.freelancer.com/about/terms) does not allow it without written permission.

## Not built yet

WhatsApp Business (incoming messages and approved replies), a "Friday" wake word, a hybrid work filter and multiple profiles.

## Keys and Telegram

Add keys on the Settings page. They are stored as plain text in `backend/.env`, which is not committed.

Claude needs no API key: the app runs the Claude Code program on this computer (`claude -p`, tools off) and uses its sign-in. Install Claude Code, then press "Sign in with Google or email" under Claude sign-in on the Settings page. The default model is `claude-code:sonnet`. On the Settings page you can pick another Claude model, a Gemini model after saving a Google AI Studio key (from aistudio.google.com/apikey), or any OpenRouter model after saving an OpenRouter key. Models marked "(no tools)" can chat but cannot search or change anything.

For Telegram:

1. Message `@BotFather`, send `/newbot` and copy the token.
2. Send any message to your new bot.
3. Open `https://api.telegram.org/bot<token>/getUpdates` and copy `chat.id`.
4. Save both on the Settings page, then press "Send test message" on the Searches page.

For Gmail (once, about ten minutes):

1. At console.cloud.google.com create a project and enable the **Gmail API**.
2. In **Google Auth Platform**, choose **External** and add your Gmail address as a test user.
3. Under **Clients**, create a **Web application** client with the redirect URI `http://127.0.0.1:8000/api/mail/callback` (the Messages page shows the exact address).
4. Save its client id and secret on the Settings page, then press **Connect Gmail** on the Messages page.
5. While the app is in "Testing", Google ends the sign-in after 7 days. To stay connected, press **Publish app**; Google then warns that the app is not verified, which is expected for an app only you use.

The portal asks only to read mail and to send; it cannot delete or change your mail. The sign-in token is encrypted with Windows (DPAPI), so only your Windows account on this computer can use it; on a new computer, connect again.

## Privacy

Data stays in `backend/data/` on this computer, with these exceptions:

- **The AI provider (Claude, Google, or OpenRouter and the model's maker; may be billed, and free tiers and free models may keep what you send):** your messages, remembered preferences, profile and the job adverts needed to answer. CV text is sent when you choose to read it with Claude, with emails, phone numbers and links removed.
- **Voice:** while you talk, the browser sends the audio to its maker's speech service.
- **Telegram:** alerts and the summary, if you turn them on.
- **Gmail:** mail is read from Google, and the text of each new email is sent to the AI provider to sort it and to draft replies you ask for.
- **WhatsApp:** a message you paste is sent to the AI provider to draft the reply.
- **Application forms:** your details and CV, to the employer's form when you press "Fill the form".

## Develop

    cd backend;  .venv\Scripts\python -m pytest
    cd frontend; npm run dev      # needs the backend running on port 8000
    cd frontend; npm run build    # after UI changes, for start.ps1
