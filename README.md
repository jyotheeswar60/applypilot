# ApplyPilot

[![ApplyPilot CI](https://github.com/jyotheeswar60/applypilot/actions/workflows/ci.yml/badge.svg)](https://github.com/jyotheeswar60/applypilot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)

**ApplyPilot** is a free, production-deployed AI job search and career automation platform built for India's hiring market.

- **Live Website:** [https://applypilot.online](https://applypilot.online)
- **Live API Health:** [https://api.applypilot.online/health](https://api.applypilot.online/health)
- **API Docs (Swagger):** [https://api.applypilot.online/docs](https://api.applypilot.online/docs)

Built with **FastAPI**, **SQLAlchemy**, **PostgreSQL 18**, **OpenAI Structured Outputs**, **PyMuPDF**, **python-docx**, **ReportLab**, **GitHub Actions**, and a **pure HTML/CSS/JS frontend** (`web/`) — with an optional **Next.js + TypeScript + Tailwind CSS** dashboard (`frontend/`).

---

## Key Features

- **Resume Intelligence & Management:** Upload PDF or DOCX resumes (validated by size, MIME, and magic bytes), extract structured candidate profiles without inventing facts, download originals, edit any field, and delete resumes cleanly (auto-promoting the next primary resume).
- **10 Job Platforms & ATS Connectors:**
  - **Zero-Key Live Discovery:** **Remotive** & **Arbeitnow** official public APIs.
  - **Configurable ATS & Feeds:** **Greenhouse**, **Lever**, and **Company Career Websites** (SSRF-guarded RSS/Atom & JSON-LD `JobPosting` feeds).
  - **Compliant Indian Job Boards:** **LinkedIn**, **Naukri**, **Indeed India**, **Wellfound**, and **Internshala** provide direct search links & one-paste manual import (zero scraping or CAPTCHA bypass).
- **Explainable 0–100% Job Matching:** Transparent weighted scoring — Skills **35%**, Experience **20%**, Title **15%**, Location **10%**, Education **10%**, Salary & Preferences **10%** — plus Indian city alias matching (`Bengaluru` ↔ `Bangalore`, `Gurugram` ↔ `Gurgaon`, `Mumbai` ↔ `Bombay`, `Delhi` ↔ `NCR`).
- **One-Click Auto-Pilot & Batch Apply:** Discover live jobs, score matches, prepare tailored ATS-ready PDF & DOCX resumes + cover letters + screening answers, and (only when explicitly authorized) submit via authorized ATS APIs while tracking exact **Applied**, **Manual Ready**, **Pending**, and **Failed** counts.
- **Monthly Walk-In Drives Page:** Dedicated sidebar view filtering walk-in interview drives in any Indian city over the past 7/15/30/60 days, with venue/date/timing capture and direct 30-day walk-in links across Naukri, Indeed, LinkedIn, and Freshersworld.
- **Automated Daily Checks (Free):** GitHub Actions cron ([`.github/workflows/daily-check.yml`](.github/workflows/daily-check.yml)) triggers `POST /api/v1/jobs/daily-check-all` every day at **8:30 AM IST** (secured by `X-Cron-Secret`) — no Redis cost required on Render Free Tier.
- **Personal Email Sending (Gmail / SMTP):** Configure your own Gmail App Password / SMTP account in Settings (encrypted at rest) to receive status digests and send explicitly confirmed recruiter emails with tailored Resume & Cover Letter PDFs attached.
- **Google OAuth 2.0 Sign-In:** Optional Google Identity Services login with server-side ID token verification (`aud`, `iss`, `email_verified`).
- **Skill Gap Insights & CSV Export:** Highlights top missing skills across matched roles and exports your full Application Tracker to CSV.

---

## Core Safety Guarantees

1. **Mandatory Human Approval:** No application or recruiter email is ever sent without explicit user authorization.
2. **SHA-256 Content-Hash Locking:** Editing a tailored resume, cover letter, or screening answer after approval automatically invalidates the prior approval and requires fresh sign-off.
3. **Zero Fabrication:** All tailoring and answers are strictly grounded in verified candidate data; sensitive declarations (visa sponsorship, legal eligibility, missing salary) are flagged for user input.
4. **Security & Privacy:** `bcrypt` password hashing, JWT revocation on logout, Fernet field encryption (when `ENCRYPTION_KEY` is set), rate limiting, PII-redacting logs, SSRF guards, prompt-injection fencing, and permanent account deletion.

---

## Architecture

### Specialized AI Agents (`backend/app/agents/`)
| # | Agent | Module |
|---|-------|--------|
| 1 | Resume Intelligence | `resume_intelligence.py` |
| 2 | Candidate Profile | `candidate_profile.py` |
| 3 | Job Discovery & Deduplication | `job_discovery.py` |
| 4 | Job Matching (35/20/15/10/10/10) | `job_matching.py` |
| 5 | Resume Optimization (PDF & DOCX) | `resume_optimization.py` |
| 6 | Cover Letter Generator | `cover_letter.py` |
| 7 | Application Preparation | `application_preparation.py` |
| 8 | Application Submission | `application_submission.py` |
| 9 | Application Tracking & Alerts | `application_tracking.py` |

### Project Structure
```text
applypilot/
├── index.html                    # Root entry redirect (GitHub Pages & direct open)
├── CNAME                         # Custom domain: applypilot.online
├── web/                          # Pure HTML, CSS & JS SPA (served directly by FastAPI)
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── frontend/                     # Optional Next.js + TypeScript + Tailwind dashboard
├── backend/                      # FastAPI + SQLAlchemy + Alembic + 9 AI Agents + Tests
│   ├── app/
│   ├── alembic/
│   ├── tests/                    # 24 automated pytest tests
│   ├── Dockerfile
│   └── requirements.txt
├── .github/workflows/
│   ├── ci.yml                    # Runs pytest + Next.js typecheck & build on push/PR
│   └── daily-check.yml           # Daily 8:30 AM IST job & walk-in check cron
├── render.yaml                   # Render Blueprint (FastAPI + PostgreSQL)
├── docker-compose.yml            # Full local stack (Postgres + Redis + Celery + API + UI)
└── docs/
    ├── API.md
    └── DEPLOYMENT.md
```

---

## Local Development

### Option 1 — Quickest (1 Server, Pure HTML/CSS/JS Frontend, No Node.js Required)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy ..\.env.example ..\.env
# Set DATABASE_URL=sqlite:///./ai_job_agent.db and a random SECRET_KEY in ..\.env
.\.venv\Scripts\uvicorn.exe app.main:app --app-dir . --reload --port 8000
```
Open:
- **Website:** `http://localhost:8000/`
- **Swagger API Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`

### Option 2 — Docker Compose (PostgreSQL + Redis + Celery + Next.js)
```bash
cp .env.example .env
docker compose up --build
```

### Option 3 — Optional Next.js Frontend
```powershell
cd frontend
npm install
# Create .env.local with: NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
npm run dev
```

---

## Running Automated Tests

All tests run against isolated SQLite with mock connectors and zero real external submissions:

```powershell
# Backend test suite (24 tests)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Pure JS frontend syntax check
node --check ..\web\app.js

# Optional Next.js typecheck & production build
cd ..\frontend
npm run typecheck
npm run build
```

---

## Production Deployment (`applypilot.online`)

- **Frontend:** GitHub Pages (`main` / `/ (root)`) with custom domain `applypilot.online` via [`CNAME`](CNAME).
- **Backend & Database:** Render Blueprint ([`render.yaml`](render.yaml)) serving `https://api.applypilot.online` backed by PostgreSQL 18.
- **Optional Environment Variables (Render → `applypilot-api` → Environment):**
  - `OPENAI_API_KEY` — enables OpenAI Structured Outputs (otherwise runs cleanly in `deterministic_fallback` mode).
  - `ENCRYPTION_KEY` — Fernet key encrypting stored API keys, Gmail App Passwords, phones & salaries at rest.
  - `GOOGLE_CLIENT_ID` — enables **Sign in with Google** (add `https://applypilot.online` to Authorized JavaScript origins).
  - `CRON_SECRET` — match this secret in **GitHub → Settings → Secrets → Actions** to enable the automatic **8:30 AM IST** daily job & walk-in check.
  - `GREENHOUSE_DEFAULT_BOARDS`, `LEVER_DEFAULT_COMPANIES`, `GREENHOUSE_API_KEY`, `LEVER_API_KEY` — configure default ATS boards or authorized apply keys.

---

## Documentation & License
- [API Reference](docs/API.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Render Blueprint](render.yaml)
- [MIT License](LICENSE)
