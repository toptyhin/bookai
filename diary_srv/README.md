# Diary Service

Orchestrates diary creation: setup (character + avatars/events), generate (planning + entry generation via Celery), and internal callback API for workers.

- **API**: `POST /setup`, `POST /generate`, `GET /{diary_id}`, `PUT /{diary_id}/regenerate/{entry_id}`
- **Internal**: `POST /internal/callback` (worker callbacks)
- **Stack**: FastAPI, PostgreSQL, Redis, Celery (plan_diary, generate_entry)
