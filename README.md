# AI Customer Support Automation

An automated customer support triage and reply-drafting system powered by **n8n**, **Google Gemini**, **FastAPI**, and **PostgreSQL**, with **Human-in-the-Loop** review before replies are sent.

- **Version 1 (No-Code)**: Google Sheets + n8n + Gemini (`n8n/main-workflow.json`)
- **Version 2 (Backend + DB)**: FastAPI + PostgreSQL + Alembic + n8n Webhook orchestration (`backend/` + `n8n/v2/main-workflow-v2.json`)

---

## Architecture (V2)

```mermaid
flowchart LR
    Client["Client / Swagger UI"] -->|POST /tickets| API["FastAPI Backend"]
    API <-->|SQLAlchemy + Alembic| DB[("PostgreSQL")]
    API -->|Background Webhook| N8N["n8n V2 Orchestrator"]
    N8N -->|Classify & Extract| Gemini["Google Gemini"]
    N8N -->|Route by Category| Sub["Sub-Workflows WF02-WF10"]
    Sub -->|Lookup Orders / Catalog / KB| Sheets[("Google Sheets")]
    N8N -->|PATCH /tickets/id| API
    Agent["Support Agent"] -->|POST /tickets/id/review| API
```

*(See [docs/architecture.png](docs/architecture.png) for the original V1 diagram.)*

---

## Project Structure

```text
ai-customer-support-automation/
├── backend/                  # V2 FastAPI app, SQLAlchemy models, Alembic migrations, tests
├── n8n/
│   ├── main-workflow.json    # V1 Google Sheets orchestrator
│   ├── sub-workflows/        # WF02–WF10 category handlers (shared by V1 and V2)
│   └── v2/
│       └── main-workflow-v2.json  # V2 FastAPI + PostgreSQL orchestrator
├── database/
│   └── sample-data.xlsx      # Synthetic sample data (Orders, Catalog, Knowledge Base)
├── docs/
│   └── architecture.png      # V1 system diagram
├── compose.yaml              # Docker Compose for n8n + PostgreSQL
├── .env.example              # Environment variable template
└── .gitignore
```

---

## V2 API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Check API and PostgreSQL connection |
| `POST` | `/tickets` | Create a ticket and trigger n8n in the background |
| `GET` | `/tickets` | List tickets (optional `?processing_status=` / `?review_status=`) |
| `GET` | `/tickets/{id}` | Retrieve one ticket by ID |
| `PATCH` | `/tickets/{id}` | Update AI analysis, draft reply, and status (used by n8n) |
| `POST` | `/tickets/{id}/review` | Approve, edit, or reject a draft reply as a human agent |

---

## Quick Start (V2)

1. **Create `.env`** from the template (change `POSTGRES_PORT` to `5433` if `5432` is already used locally):
   ```cmd
   copy .env.example .env
   ```

2. **Start n8n and PostgreSQL**:
   ```cmd
   docker compose up -d
   ```

3. **Set up and start the FastAPI backend**:
   ```cmd
   cd backend
   py -m venv .venv
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   python -m unittest discover -s tests -v
   alembic upgrade head
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
   Open **http://127.0.0.1:8000/docs** to test the API.

4. **Connect n8n**:
   - Open **http://localhost:5678**, ensure `WF02`–`WF10` are imported and active, then import [n8n/v2/main-workflow-v2.json](n8n/v2/main-workflow-v2.json).
   - Attach your Google Gemini credential, link the 9 `Execute Workflow` nodes to `WF02`–`WF10`, and set the workflow **Active**.

See [backend/README.md](backend/README.md) for detailed endpoint testing steps.

---

## Security Notes

- `.env`, `.venv/`, `n8n_data/`, and local database files are excluded via [.gitignore](.gitignore).
- Exported n8n JSONs contain only placeholders (`YOUR_GOOGLE_SHEET_ID`, `YOUR_*_CREDENTIAL_ID`, `YOUR_N8N_INSTANCE_ID`) with empty `pinData`.
- [database/sample-data.xlsx](database/sample-data.xlsx) contains only synthetic sample records (`@example.com`).
