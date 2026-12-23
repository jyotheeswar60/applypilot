# ApplyPilot

[![ApplyPilot CI](https://github.com/jyotheeswar60/applypilot/actions/workflows/ci.yml/badge.svg)](https://github.com/jyotheeswar60/applypilot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)

A production-ready, multi-user AI-powered job search and application automation SaaS platform tailored for India.

Built with **FastAPI**, **SQLAlchemy**, **PostgreSQL**, **Celery + Redis**, **OpenAI Structured Outputs**, **PyMuPDF**, **python-docx**, **ReportLab**, and **Next.js (TypeScript + Tailwind CSS)**.

---

## Core Safety Guarantees

1. **Mandatory Human Approval**: No application is ever submitted without explicit user approval.
2. **SHA-256 Content-Hash Locking**: Approvals bind to the exact canonical hash of the tailored resume, cover letter, screening answers, and target job. Any edit after approval automatically invalidates the approval and requires fresh sign-off.
3. **Zero Fabrication**: Resume parsing, tailoring, cover letter generation, and screening answers are grounded strictly in verified candidate facts. Unknown or sensitive declarations (visa sponsorship, legal authorization, notice buyout, exact salary) are flagged `needs_user_input: true`.
4. **Honest Platform Compliance**: Uses official APIs (Greenhouse, Lever) and permitted public RSS/JSON-LD feeds. Never scrapes, bypasses CAPTCHAs, or pretends unauthorized job-board APIs work. LinkedIn, Naukri, Indeed, Wellfound, and Internshala provide direct discovery URLs + manual job import + manual handoff workflows.
5. **Prompt-Injection Defense**: External job descriptions and resume text are fenced in untrusted data tags before being sent to OpenAI.

---

## Architecture — 9 Specialized AI Agents

| # | Agent | Responsibility | Module |
|---|-------|---------------|--------|
| 1 | Resume Intelligence | Parses PDF/DOCX into structured JSON without hallucination | `backend/app/agents/resume_intelligence.py` |
| 2 | Candidate Profile | Manages editable profiles, encryption, and job preferences | `backend/app/agents/candidate_profile.py` |
| 3 | Job Discovery | Queries connectors, deduplicates via SHA-256 fingerprint, tracks expiry | `backend/app/agents/job_discovery.py` |
| 4 | Job Matching | Computes explainable 0–100 score (35/20/15/10/10/10 formula) | `backend/app/agents/job_matching.py` |
| 5 | Resume Optimization | Reorders & tailors verified skills/projects; exports PDF & DOCX | `backend/app/agents/resume_optimization.py` |
| 6 | Cover Letter | Generates grounded, personalized cover letters | `backend/app/agents/cover_letter.py` |
| 7 | Application Preparation | Assembles verified screening answers; flags sensitive/unknown items | `backend/app/agents/application_preparation.py` |
| 8 | Application Submission | Verifies approval hash, deduplicates, checks active, routes to connector | `backend/app/agents/application_submission.py` |
| 9 | Application Tracking | Manages full lifecycle status updates, audit logs, and notifications | `backend/app/agents/application_tracking.py` |

---

## Quick Start (Docker Compose)

1. Copy environment template:
   ```bash
   cp .env.example .env
   ```
2. Update `SECRET_KEY` (and optionally `OPENAI_API_KEY`, `ENCRYPTION_KEY`, `GREENHOUSE_DEFAULT_BOARDS`, `LEVER_DEFAULT_COMPANIES`).
3. Start the entire stack (PostgreSQL, Redis, FastAPI backend, Celery worker, Celery beat, Next.js frontend):
   ```bash
   docker compose up --build
   ```
4. Access the platform:
   - **Frontend Dashboard**: http://localhost:3000
   - **Backend Swagger API Docs**: http://localhost:8000/docs
   - **ReDoc**: http://localhost:8000/redoc
   - **Health Check**: http://localhost:8000/health

---

## Local Development (Without Docker)

### Prerequisites
- Python 3.11+
- Node.js 20+ (LTS)
- PostgreSQL 15+ (or SQLite URL for quick local testing)
- Redis 7+ (required for Celery background tasks)

### Backend Setup
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env
# Edit .env with your DATABASE_URL, SECRET_KEY, and optional OPENAI_API_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Celery Worker & Beat (Optional, in separate terminals)
```powershell
cd backend
.venv\Scripts\Activate.ps1
celery -A app.tasks.celery_app.celery_app worker --loglevel=info
celery -A app.tasks.celery_app.celery_app beat --loglevel=info
```

### Frontend Setup
```powershell
cd frontend
npm install
# Create .env.local with: NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
npm run dev
```

---

## Running Automated Tests

All tests run in isolated SQLite with mock connectors and zero real submissions:

```powershell
cd backend
pytest -v
```

Frontend typecheck & production build:

```powershell
cd frontend
npm run typecheck
npm run build
```

---

## Platform Credentials Guide

- **OpenAI API**: Create a key at https://platform.openai.com/api-keys and set `OPENAI_API_KEY`. When omitted, the platform runs in transparent `deterministic_fallback` mode.
- **Greenhouse ATS**: Set `GREENHOUSE_DEFAULT_BOARDS` (e.g., `razorpay,postman`) for free public discovery. Obtain a Job Board / Harvest key in Greenhouse Admin to enable `GREENHOUSE_API_KEY` authorized submissions.
- **Lever ATS**: Set `LEVER_DEFAULT_COMPANIES` (comma-separated slugs) for free public discovery. Obtain `LEVER_API_KEY` under Lever Settings > Integrations & API.
- **LinkedIn / Naukri / Indeed / Wellfound / Internshala**: Automated scraping is restricted by their Terms of Service. Use the generated discovery URLs and the **Import Job Manually** button in the Job Discovery page to match & tailor applications legally.

---

## Additional Documentation
- [API Reference](docs/API.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Render Blueprint](render.yaml)
- [MIT License](LICENSE)
