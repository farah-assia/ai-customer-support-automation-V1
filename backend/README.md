# Backend — Version 2 (FastAPI + PostgreSQL + Alembic + Google Gemini)

## Structure

```text
backend/
├── alembic.ini
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 20261210_0001_create_tickets_table.py
├── app/
│   ├── __init__.py
│   ├── ai_service.py  # Direct Gemini structured-output triage (google-genai)
│   ├── config.py      # Loads .env, DATABASE_URL, GEMINI_API_KEY, GEMINI_MODEL
│   ├── database.py    # SQLAlchemy Engine, SessionLocal, Base, get_db
│   ├── models.py      # Ticket ORM table definition
│   ├── schemas.py     # Pydantic models (Create, Update, Review, Response)
│   ├── storage.py     # PostgreSQL CRUD and review queries
│   └── main.py        # FastAPI routes
├── tests/
│   └── test_api.py    # Offline unit/integration tests (SQLite in-memory)
├── gemini_ticket_demo.py  # Standalone Gemini CLI learning script
└── requirements.txt
```

## Setup & Run Locally (CMD)

1. **Make sure `.env` at the repository root has `GEMINI_API_KEY` set** (and `POSTGRES_PORT=5433` if local Postgres already uses `5432`).

2. **Start PostgreSQL** (from repository root):
   ```cmd
   cd C:\Users\lenovo\ai-customer-support-automation
   docker compose up -d postgres
   docker compose ps
   ```

3. **Install Python dependencies** inside `.venv`:
   ```cmd
   cd C:\Users\lenovo\ai-customer-support-automation\backend
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   ```

4. **Run offline unit tests**:
   ```cmd
   python -m unittest discover -s tests -v
   ```

5. **Apply database migrations**:
   ```cmd
   alembic upgrade head
   ```

6. **Start FastAPI**:
   ```cmd
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

## Test Flow in Swagger UI (`http://127.0.0.1:8000/docs`)

1. **`GET /health`** → confirm `"database": "connected"` and `"ai_configured": true`.
2. **`POST /tickets`** → FastAPI saves the ticket in PostgreSQL, calls Gemini directly via `ai_service.py`, and immediately returns the ticket with `category`, `intent`, `urgency`, `summary`, `extracted_entities`, `recommended_action`, `suggested_reply`, and `processing_status: "Pending Human Review"`.
3. **`POST /tickets/{id}/analyze`** → re-runs Gemini triage on any existing ticket.
4. **`POST /tickets/{id}/review`** → approves, edits, or rejects the draft reply as a human agent (`processing_status: "Completed"`).
