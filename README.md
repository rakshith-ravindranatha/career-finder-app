# 🇫🇷 Career Finder — PO Jobs Dashboard

A personal job-monitoring tool that scrapes French job boards daily and presents results in a filterable dashboard. Built to track **Product Owner**, **Product Manager**, **Chef de Produit**, and **Scrum Master** roles across France.

---

## What it does

- Fetches new listings every day from **Free-Work** and **Welcome to the Jungle**
- Deduplicates by URL so no listing ever appears twice
- Stores all jobs locally in `jobs_data.json`
- Regenerates a self-contained `dashboard.html` after each scan
- Runs automatically via a scheduler (Cowork / Task Scheduler)

## Stack

| Layer | Tech |
|---|---|
| Scraping | Python · `urllib` · `re` |
| Storage | JSON flat file |
| Dashboard | Vanilla HTML/CSS/JS (no build step) |
| Scheduling | Cowork scheduled task |
| Timezone | `zoneinfo` — always Europe/Paris |

## Dashboard features

- Filter by role, contract type, remote policy, and date added
- Toggle between Free-Work and Welcome to the Jungle sources
- FR / EN language switcher
- One-click manual scan trigger (requires `server.py` running locally)

<img width="1920" height="4414" alt="image" src="https://github.com/user-attachments/assets/73ae0a6d-a741-42ed-92df-5e43d671c00e" />


## Project structure

```
PO-Jobs/
├── fetch_jobs.py     # Scraper + HTML generator
├── server.py         # Local API server (scan trigger from dashboard)
├── dashboard.html    # Generated — open in browser
├── start.bat         # Launches server.py on Windows
└── jobs_data.json    # Local data store (gitignored)
```

## Running locally

```bash
# One-off scan
python fetch_jobs.py

# With live dashboard + scan button
start.bat        # Windows
# or
python server.py
```

Then open `dashboard.html` in your browser.

## Scheduling

The scan is configured to run daily at 08:00 (Paris time) via a Cowork scheduled task. `last_scan` is updated on every run — even when no new listings are found — to prevent re-scanning already-seen dates.
