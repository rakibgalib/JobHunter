# Personal Job Search Portal: Project Plan

Status: draft for review. No code written yet.

## 1. Goal

A single-user web portal that:

1. Takes your CV (upload) or LinkedIn profile.
2. Extracts your skills and experience, and suggests which roles suit you.
3. Searches many job boards, with detailed filters, on demand or on a schedule.
4. Finds full-time, part-time, contract and freelance work, local or abroad.
5. Ranks results by fit and tells you what is new.

Not in v1: auto-apply, CV tailoring, multiple users, hosting for others.

## 2. Constraints that shape the design

| Topic | Reality | Plan |
|---|---|---|
| LinkedIn profile link | Profiles sit behind a login, and scraping them breaks LinkedIn's terms and risks your account. JobSpy searches jobs, not profiles. | Use LinkedIn's "Save to PDF" on your profile and upload that file. The profile URL is stored as a reference only. |
| Freelance projects | JobSpy covers job boards. `job_type=contract` is not the same as freelance marketplaces. | Add separate adapters (section 6). |
| Blocking | LinkedIn returns 429 on bursts; Glassdoor limits above about 2 requests/second. Indeed is the most tolerant. | Run searches in a queue with delays, per-site back-off and optional proxies. |
| Site support | Google Jobs is currently unavailable. ZipRecruiter is US/Canada, Naukri India, HelloWork France, BDJobs Bangladesh. | Pick sites automatically from the chosen country. |
| Unsupported filters | JobSpy ignores them and reports a warning. | Apply every filter again locally and show the warnings in the UI. |
| Visa sponsorship, relocation | JobSpy has no such filter. | Detect from the job description, labelled yes / no / not stated. |

## 3. How it works

```
CV / LinkedIn PDF -> text extraction -> AI profile parser -> you review and edit
                                                               |
                                            suggested roles + keywords
                                                               |
                                    saved searches (filters + schedule)
                                                               |
              scheduler or "Run now" -> JobSpy + freelance adapters
                                                               |
              normalize -> dedupe -> hard filters -> fit score -> database
                                                               |
                                  web portal + optional Telegram alert
```

## 4. Technology

| Layer | Choice | Reason |
|---|---|---|
| Backend | Python 3.10+, FastAPI | JobSpy is Python and needs 3.10+ |
| Job search | `python-jobspy` | The base library |
| Database | SQLite with SQLAlchemy | Single user, no server to run |
| Scheduler | APScheduler | Interval and daily runs inside the app |
| CV reading | `pdfplumber`, `python-docx` | PDF and DOCX |
| AI | Claude API, behind one small interface | CV parsing, role suggestions, fit scoring |
| Frontend | React, Vite, Tailwind | Many filters and tables need a real UI |

AI cost control: hard filters and a free keyword score run first, only the best candidates get AI scoring, and each result is cached. Without an API key the app still works using keyword scoring, with manual profile entry.

Privacy: data stays on your machine. CV text is sent to the AI provider for parsing and scoring; contact details are removed first.

## 5. Features

### 5.1 Profile
- Upload PDF or DOCX.
- Extract skills (with years), job titles, experience, education, languages, location, seniority.
- You review and correct everything before it is used.
- Suggested roles, each with a reason and missing skills.
- More than one profile (for example "Full-time" and "Freelance").

### 5.2 Filters

| Group | Filters | Applied by |
|---|---|---|
| Role | titles, include and exclude keywords, seniority | search + local |
| Type | full-time, part-time, contract, freelance, internship, temporary | search + local |
| Work mode | remote, hybrid, onsite | search + local |
| Location | country, city, distance, home country / abroad / both | search |
| Abroad | target countries, visa sponsorship, relocation, remote open to your country | local, from description |
| Pay | minimum salary, currency, option to hide jobs with no salary | local |
| Freshness | posted within N hours | search + local |
| Source | sites on or off, easy apply | search |
| Company | blacklist, favourites, size, industry (when provided) | local |
| Language | required language | local |
| Fit | minimum score | local |

A set of filters is saved as a **search**, each with its own schedule.

### 5.3 Portal pages
- **Dashboard:** new matches, last run, source status.
- **Jobs:** list with score, filters and detail view.
- **Searches:** create, edit, schedule, run now.
- **Freelance:** projects, kept apart from jobs.
- **Tracker:** saved, applied, interview, offer, rejected.
- **Profile** and **Settings** (API keys, proxies, notifications).

### 5.4 Scheduling
- Run now, every N hours, or daily at a set time.
- Missed runs execute once when the app next starts.
- Only new jobs trigger alerts.
- The app must be running for schedules to fire. It can be started with Windows login.

## 6. Sources

| Source | Kind | Status |
|---|---|---|
| JobSpy: Indeed, LinkedIn, Glassdoor, ZipRecruiter, SEEK, Naukri, HelloWork, Bayt, BDJobs | jobs | From the library |
| RemoteOK, Remotive, We Work Remotely | remote and contract | Adapters exist in this repo's git history |
| [remoteintech/remote-jobs](https://github.com/remoteintech/remote-jobs) | company directory, not job listings | ISC licence; see 6.1 |
| Freelancer.com | freelance projects | Public API; confirm access and terms first |
| Upwork | freelance projects | API needs approval; add only if granted |

### 6.1 Remote company directory

Each company is a Markdown file with `careers_url`, `region`, `remote_policy`, `company_size` and `technologies`.

1. Sync the repo periodically and import the files into a `companies` table.
2. Match companies to your profile by technology and region.
3. Where `careers_url` leads to a Greenhouse, Lever or Ashby board, read openings from that board's public job API.
4. Otherwise show the company in a **Companies** page with a link to check by hand.

Some profiles are out of date, so treat the fields as hints. `remote_policy` includes hybrid, so each opening still goes through the filters.

## 7. Data model

`profiles`, `saved_searches` (filters, schedule), `jobs` (normalized fields, source, type, salary, flags), `job_scores` (profile, score, reason), `applications` (status, notes), `search_runs` (counts, errors, warnings), `source_health`, `blacklist`, `companies`.

## 8. Layout

```
backend/app/
  api/         routes
  profile/     CV extraction, AI parsing, role suggestions
  sources/     jobspy adapter, freelance adapters, health
  pipeline/    normalize, dedupe, filters, scoring
  scheduler/
  notify/
  db/
backend/tests/
frontend/src/
docs/
```

## 9. Reuse from the earlier project

The previous commits hold a working, tested ingestion pipeline. Its files are currently deleted in the working folder but still in git. Worth porting: blacklist, fuzzy dedup, seen-job check, source health, Telegram notifier, and the three remote-board adapters. Its hand-written LinkedIn, FlexJobs and NoDesk scrapers can be dropped.

## 10. Phases

| Phase | Delivers | Done when |
|---|---|---|
| 0. Spike | JobSpy run against your target countries and sites | We know which sites return usable data |
| 1. Search core | database, JobSpy adapter, normalize, dedupe, filters, API | One saved search stores clean, filtered jobs |
| 2. Portal | Jobs, Searches and Run now pages | You can search and browse in the browser |
| 3. Profile | CV upload, parsing, review, role suggestions | A search can be created from your CV |
| 4. Matching | keyword and AI scores with reasons | Jobs are ranked by fit |
| 5. Automation | scheduler, alerts, source health | New matches arrive without clicking |
| 6. Freelance, abroad and companies | extra adapters, visa and relocation detection, remote company directory | Freelance and Companies pages and abroad filters work |
| 7. Tracker and polish | application tracking, export, Windows start script | Daily use is comfortable |

Phases 1 and 2 already give a usable tool. Tests use saved sample responses, not live sites.

## 11. Decisions needed

1. Your home country, and the countries you want to target.
2. AI: Claude API key (pay per use), or no AI at first?
3. Run only on this PC, or on a server so schedules run all day?
4. Alerts: Telegram, email, or portal only?
5. Is this a work-managed PC? If so, check that scraping job sites and storing your CV here is acceptable.
