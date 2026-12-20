# Backend — Version 2 (FastAPI + PostgreSQL + Alembic + n8n)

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
│   ├── config.py      # Loads .env, DATABASE_URL, and N8N_WEBHOOK_URL
│   ├── database.py    # SQLAlchemy Engine, SessionLocal, Base, get_db
│   ├── models.py      # Ticket ORM table definition
│   ├── n8n_client.py  # Background webhook trigger from FastAPI -> n8n
│   ├── schemas.py     # Pydantic models (Create, Update, Review, Response)
│   ├── storage.py     # PostgreSQL CRUD and review queries
│   └── main.py        # FastAPI routes
├── tests/
│   └── test_api.py    # Offline unit/integration tests (SQLite in-memory)
└── requirements.txt
```

## Setup & Run Locally (CMD)

1. **Start n8n + PostgreSQL** (from repository root):
   ```cmd
   cd C:\Users\lenovo\ai-customer-support-automation
   docker compose up -d
   docker compose ps
   ```

2. **Install Python dependencies** inside `.venv`:
   ```cmd
   cd C:\Users\lenovo\ai-customer-support-automation\backend
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   ```

3. **Run unit tests** (optional, runs without Postgres or n8n):
   ```cmd
   python -m unittest discover -s tests -v
   ```

4. **Apply database migrations**:
   ```cmd
   alembic upgrade head
   ```

5. **Start FastAPI** (bind `0.0.0.0` so n8n inside Docker can reach `http://host.docker.internal:8000`):
   ```cmd
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

## Week 3 — Connect n8n (`main-workflow-v2.json`)

1. Open n8n at `http://localhost:5678`.
2. Make sure sub-workflows `WF02`–`WF10` from `n8n/sub-workflows/` are already imported and active.
3. Import `n8n/v2/main-workflow-v2.json`.
4. Attach your Google Gemini credential in `Message a model` and verify each `Execute Workflow` node points to your imported `WF02`–`WF10` sub-workflows.
5. **Activate** the V2 workflow (so the production webhook `/webhook/support-ticket-v2` listens continuously).

### Two Ways to Test End-to-End

- **Option A — Via FastAPI Swagger UI (`http://127.0.0.1:8000/docs`)**:
  1. Call `POST /tickets` with a message (e.g., `"Where is my order #1052?"`).
  2. FastAPI saves the ticket in PostgreSQL and triggers `N8N_WEBHOOK_URL` in the background.
  3. Wait a few seconds, then call `GET /tickets/1` — you should see `category`, `urgency`, `summary`, `suggested_reply`, and `processing_status: "Pending Human Review"`.
  4. Call `POST /tickets/1/review` as a human agent to approve/send and close the ticket (`processing_status: "Completed"`).

- **Option B — Directly via n8n Webhook**:
  Send a `POST` request to `http://localhost:5678/webhook/support-ticket-v2` with:
  ```json
  {
    "customer_id": "C001",
    "customer_name": "Sara Benali",
    "customer_email": "sara@example.com",
    "message": "Where is my order #1052?"
  }
  ```
  n8n calls `POST http://host.docker.internal:8000/tickets` to persist the ticket first, runs Gemini + sub-workflows, and saves the draft reply back via `PATCH /tickets/{id}`.
