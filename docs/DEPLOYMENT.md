# Deployment Guide

## Recommended Production Topology

- **Frontend (Next.js)**: Vercel
- **Backend API (FastAPI)**: Render Web Service or AWS ECS / App Runner
- **Background Workers**: Render Background Worker (Celery worker + Celery beat)
- **Database**: Managed PostgreSQL (Supabase, Neon, RDS, or Render Postgres)
- **Broker / Cache**: Managed Redis (Upstash Redis or Render Key Value)
- **Object Storage**: Supabase Storage (`STORAGE_BACKEND=supabase`)

---

## 1. Database & Redis Setup
1. Provision a PostgreSQL 15+ instance and record `DATABASE_URL` (`postgresql+psycopg://...`).
2. Provision a Redis 7+ instance and record `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND`.
3. Generate strong production secrets:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

## 2. Backend Deployment (Render / AWS)
- Build context: `./backend` using `backend/Dockerfile`.
- Required env vars: `APP_ENV=production`, `DEBUG=false`, `SECRET_KEY`, `ENCRYPTION_KEY`, `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `CORS_ORIGINS`, `STORAGE_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `OPENAI_API_KEY`.
- Start command (API):
  ```bash
  alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- Start command (Worker):
  ```bash
  celery -A app.tasks.celery_app.celery_app worker --loglevel=info --concurrency=2
  ```
- Start command (Beat Scheduler):
  ```bash
  celery -A app.tasks.celery_app.celery_app beat --loglevel=info
  ```

## 3. Frontend Deployment (Vercel)
1. Import repository and set **Root Directory** to `frontend`.
2. Set environment variable:
   - `NEXT_PUBLIC_API_URL=https://your-backend-domain.com/api/v1`
3. Deploy. Update backend `CORS_ORIGINS` to include the exact Vercel URL.

## 4. Security Checklist
- Ensure `APP_ENV=production` so password reset tokens are never echoed in API responses.
- Serve everything over HTTPS.
- Restrict `CORS_ORIGINS` to your production frontend domain only.
- Never commit `.env` or expose `OPENAI_API_KEY` / `SUPABASE_SERVICE_ROLE_KEY` in `NEXT_PUBLIC_*` variables.
- Back up PostgreSQL regularly and verify account deletion removes Supabase Storage objects.
