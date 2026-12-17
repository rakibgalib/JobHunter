# F.R.I.D.A.Y.: Project Plan (v3)

Status: draft for approval, 2026-12-09. No v3 code written yet.

## 1. Goal

A personal assistant that you can talk to and that handles all of your work and personal tasks. Job search, email and client messages come first, and more areas will be added. For jobs, it finds them, tells you what is new and why it fits, and updates your tracker when you ask, inside an interface inspired by Iron Man's JARVIS.

Example requests:

- "Friday, find remote Python jobs in Germany posted this week."
- "What's new since yesterday?"
- "Tell me about the second one. Does it mention visa support?"
- "Save it." / "Mark the Acme one as applied."
- "Run that search every morning."

It also prepares job applications, drafts replies to email and WhatsApp clients, shows a dashboard and gives a morning summary (section 5).

Not planned: controlling the rest of your PC, multiple users.

## 2. What exists today

Kept as the engine: JobSpy search, filters, dedupe, scheduler, CV parsing, fit scoring, Telegram alerts, company directory, tracker, CSV export.

Replaced: the interface.

Gaps seen by reading the code (the UI has not been re-tested for this plan):

- No dashboard or settings page. API keys are edited in `backend\.env` by hand.
- Refreshing the browser returns you to the Jobs page, and the Back button does not move between pages.
- The tracker is a plain list with drop-downs.
- Search progress shows no per-site detail.
- No hybrid filter, no multiple profiles, no LinkedIn description fetching.
- No real job search has been run yet, so site behaviour is unknown.

## 3. Ideas taken from the reference projects

| Project | Licence | Use |
|---|---|---|
| [adewaskar/jarvis](https://github.com/adewaskar/jarvis) | MIT | Reactor visual, boot sequence, listening/thinking/speaking states, interrupting by speaking, push-to-talk, read-only tools by default. Code may be reused with the copyright notice kept. |
| [isair/jarvis](https://github.com/isair/jarvis) | Custom, non-commercial | Ideas only, no code: memory you can view and delete, pause-listening switch, removing personal data before it reaches the model, follow-ups like "that one". |

This is based on their READMEs and licence files, not their source code.

## 4. How it works

```
microphone -> speech to text -> /api/assistant -> Claude with tools -> portal functions
                                                        |
speakers  <- text to speech  <- short spoken reply + cards on screen
```

- The assistant lives in the existing FastAPI app. No second server.
- It can only call the portal's own functions: search jobs, read a job, run or create a search, change a job's status, summarise what is new, show a page.
- Changes that are easy to undo happen at once and are shown on screen. Deleting, sending and applying need your click.
- Job adverts are outside text. They are treated as data, and instructions inside them are ignored.
- Typing always works, so the portal is usable without a microphone.

## 5. Secretary features

### 5.1 Hold and ask
Anything that leaves your PC (an application, an email, a WhatsApp message) is prepared, then held in an **Approvals** queue. You approve, edit or reject it, by click or by voice after it reads it back. When it is unsure (salary expectation, visa question, notice period, an unclear message) it holds the task and asks you, and remembers the answer if you want. It never invents facts about you.

### 5.2 Applying
| Route | How |
|---|---|
| Employer asks for email | Drafts the email with your CV; you approve; it sends |
| Company forms (Greenhouse, Lever, Ashby and similar) | Fills the form in a visible browser; you check and press submit |
| LinkedIn, Indeed and other job boards | Prepares your answers and opens the page; you apply. Their terms restrict automated applying, and your account can be banned |

CAPTCHAs and logins are always yours to complete. Every application is logged in the tracker.

### 5.3 Email
Gmail or Outlook through their official sign-in. It sorts mail (recruiter, client, interview, other), summarises, and drafts replies. Interview dates update the tracker.

### 5.4 WhatsApp
Only through the official WhatsApp Business Platform, which needs a business account, a registered number, a public address to receive messages (so an always-on server or tunnel) and may charge per message. Free-form replies are limited to 24 hours after the client's last message. Terms and prices are to be checked before building.

| Account | What works |
|---|---|
| Business | Incoming messages appear in the portal; replies are drafted and sent after your approval |
| Personal | There is no official way to read or send automatically, and unofficial tools risk a ban. You paste a message into the portal, it drafts the reply, and a button opens WhatsApp with the text filled in for you to send |

### 5.5 Dashboard and morning summary
New matches, applications and their status, replies waiting, held questions, interviews today. Delivered at a time you choose, spoken in the portal and optionally by Telegram. The computer running it must be on.

### 5.6 Safety
Emails, messages and adverts are outside text: instructions in them are never followed. Account tokens are stored encrypted. An activity log shows everything sent, and one switch pauses all outgoing actions.

## 5a. Voice

| Part | First version | Possible later |
|---|---|---|
| Speech to text | Edge/Chrome built-in recognition | Local Whisper (`faster-whisper`) |
| Text to speech | Voices built into the browser | Local Piper, or ElevenLabs (paid) |
| Activation | Press Space or click the reactor | "Jarvis" wake word |

Privacy: browser speech recognition sends your audio to the browser vendor's service. Local Whisper keeps it on this PC but is slower to set up and run. The microphone is off unless you switch it on.

Wake word listening works only while the portal tab is open.

## 6. Interface

Dark holographic style: a central reactor that shows idle, listening, thinking and speaking; glass panels; one accent colour; readable text before decoration. React and Vite with hand-written CSS (Tailwind was not needed). Animation respects the "reduce motion" setting, and everything works with a keyboard.

| Screen | Content |
|---|---|
| Command (home) | Reactor, conversation, new matches, last run, today's briefing |
| Jobs | Cards with fit score and reason, filter panel, detail drawer |
| Tracker | Columns: saved, applied, interview, offer, rejected; drag or menu |
| Searches | Guided form, run now, live progress per site |
| Companies and Freelance | Current features, restyled |
| Profile and Settings | CV, skills, voice, API keys, alerts, memory |

Saved API keys are never sent back to the browser.

## 7. Personalisation

- Greets you by name with a briefing: new matches, interviews, follow-ups due.
- Uses your CV profile to suggest searches and explain fit.
- Remembers preferences you state ("no on-site jobs"), in a list you can view and delete. Stored in a new table, because the database has no migrations.

Needed from you: see section 10.

## 8. Phases

One at a time, each approved before the next.

| Phase | Delivers | Done when |
|---|---|---|
| A. Prove the search | Real searches for your countries; fix what breaks | Real jobs appear in the portal |
| B. New interface | Design system, dashboard, all screens rebuilt | Every current feature works in the new UI, checked in a real browser |
| C. Text assistant | `/api/assistant`, tools, approvals queue | The example requests work by typing |
| D. Voice | Push-to-talk, spoken replies, reactor states, interrupt | The same requests work by speaking |
| E. Morning summary and memory | Daily briefing, remembered preferences, settings | It tells you what changed each morning |
| F. Applying | Application drafts, form filling, log | A real application is filled and you submit it |
| G. Email | Sign-in, sorting, drafts, approved sending | A real reply goes out after your approval |
| H. WhatsApp | Business Platform connection, drafts, approved replies | A client reply goes out after your approval |
| I. Optional | Wake word, local voice, hybrid filter, multiple profiles, auto-send for narrow cases you choose | Chosen after daily use |

Tests use fake model and job-site responses. Live checks are listed separately.

## 9. Limits carried over from v1

- LinkedIn profiles are not scraped. Upload LinkedIn's "Save to PDF" file.
- Freelance sites get search links only, because Freelancer.com's terms do not allow aggregating its listings.
- Job sites rate-limit, and JobSpy ignores some filters, so filters are applied again locally.
- Schedules run only while the app is running.

## 10. Decisions

Made on 2026-12-09:

- Runs on a separate computer used only for this app.
- Brain: Claude API key. Voice: browser built-in to start.
- Email: Gmail.
- WhatsApp: personal and business, as in 5.4.

Set in the app, not in code: your name, home country, target countries and roles, language, morning summary time and delivery. Language starts with English; others depend on the voices and recognition the browser offers.

Still needed when its phase starts: the Claude API key, Gmail sign-in setup, and the WhatsApp Business account.

## 11. Moving to the new computer

1. Install Python 3.10+, Node.js, Git and Edge.
2. Clone the repository and run `start.ps1` (these steps assume Windows).
3. Add keys to `backend\.env`. Never commit them.
4. Run `autostart.ps1` so it starts at sign-in, and stop the computer from sleeping so schedules and the morning summary run.
