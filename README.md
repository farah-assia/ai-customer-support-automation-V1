# AI Customer Support Automation

An automated customer support triage and reply-drafting system powered by **FastAPI**, **Google Gemini (Tool Calling + Structured Outputs)**, and **PostgreSQL**, with **Human-in-the-Loop** review before replies are sent.

- **Version 1 (No-Code)**: Google Sheets + n8n + Gemini (`n8n/main-workflow.json` & `n8n/sub-workflows/`)
- **Version 2 (Backend + PostgreSQL + Gemini Tools)**: FastAPI + PostgreSQL + Alembic + `google-genai` (`backend/`)

---

## Architecture (V2)

```mermaid
flowchart LR
    Client["Client / Swagger UI"] -->|POST /tickets| API["FastAPI Backend"]
    API <-->|SQLAlchemy + Alembic| DB[("PostgreSQL: tickets, orders, products, knowledge_base")]
    API -->|Prompt + 8 DB Tools| Gemini["Google Gemini (google-genai)"]
    Gemini <-->|Function Calls: Orders, Stock, KB, History| API
    Gemini -->|Structured TicketAIResult JSON| API
    Agent["Support Agent"] -->|POST /tickets/id/review| API
```

*(See [docs/architecture.png](docs/architecture.png) for the original V1 n8n diagram.)*

---

## Project Structure

```text
ai-customer-support-automation/
├── backend/                  # V2 FastAPI app, Gemini tool-calling service, SQLAlchemy, Alembic, tests
├── n8n/
│   ├── main-workflow.json    # V1 Google Sheets orchestrator
│   ├── sub-workflows/        # WF02–WF10 V1 category handlers
│   └── v2/
│       └── main-workflow-v2.json  # Optional n8n webhook orchestrator
├── database/
│   └── sample-data.xlsx      # Synthetic sample data (V1)
├── docs/
│   └── architecture.png      # V1 system diagram
├── compose.yaml              # Docker Compose for PostgreSQL (and n8n)
├── .env.example              # Environment variable template
└── .gitignore
```

---

## V2 API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Check API, PostgreSQL connection, and Gemini configuration |
| `POST` | `/tickets` | Create a ticket and run Gemini triage with PostgreSQL tools |
| `GET` | `/tickets` | List tickets (optional `?processing_status=` / `?review_status=`) |
| `GET` | `/tickets/{id}` | Retrieve one ticket by ID |
| `PATCH` | `/tickets/{id}` | Partially update ticket fields |
| `POST` | `/tickets/{id}/analyze` | Run or re-run Gemini tool-calling triage on an existing ticket |
| `POST` | `/tickets/{id}/review` | Approve, edit, or reject a draft reply as a human agent |

---

## Quick Start (V2)

1. **Create `.env`** from the template and add your `GEMINI_API_KEY` (set `POSTGRES_PORT=5433` if port `5432` is already used locally):
   ```cmd
   copy .env.example .env
   ```

2. **Start PostgreSQL**:
   ```cmd
   docker compose up -d postgres
   ```

3. **Install dependencies, test, migrate, and run FastAPI**:
   ```cmd
   cd backend
   py -m venv .venv
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   python -m unittest discover -s tests -v
   alembic upgrade head
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
   Open **http://127.0.0.1:8000/docs** to test creating, analyzing, and reviewing tickets.

See [backend/README.md](backend/README.md) for full details and CLI tool-calling demos.

---

## Security Notes

- `.env`, `.venv/`, `n8n_data/`, and local database files are excluded via [.gitignore](.gitignore).
- Exported n8n JSONs contain only placeholders (`YOUR_GOOGLE_SHEET_ID`, `YOUR_*_CREDENTIAL_ID`, `YOUR_N8N_INSTANCE_ID`) with empty `pinData`.
- [database/sample-data.xlsx](database/sample-data.xlsx) contains only synthetic sample records (`@example.com`).
