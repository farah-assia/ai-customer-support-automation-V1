# Backend — Version 2 (FastAPI + PostgreSQL + Alembic + Gemini Tool Calling)

## Structure

```text
backend/
├── alembic.ini
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── 20261210_0001_create_tickets_table.py
│       └── 20261222_0002_add_catalog_orders_kb_tables.py
├── app/
│   ├── __init__.py
│   ├── ai_service.py  # Two-phase Gemini tool loop + structured JSON output
│   ├── config.py      # Loads .env, DATABASE_URL, GEMINI_API_KEY, GEMINI_MODEL
│   ├── database.py    # SQLAlchemy Engine, SessionLocal, Base, get_db
│   ├── models.py      # Ticket, Order, Product, KnowledgeArticle ORM tables
│   ├── schemas.py     # Pydantic models (Create, Update, Review, Response)
│   ├── seed.py        # Idempotent sample data seeder (runs on startup)
│   ├── storage.py     # PostgreSQL CRUD and review queries
│   ├── tools.py       # 8 PostgreSQL-backed Gemini function-calling tools
│   └── main.py        # FastAPI routes
├── tests/
│   ├── test_api.py         # Offline API endpoint tests
│   └── test_tools_demo.py  # Offline tests for all 8 DB tools
├── gemini_ticket_demo.py      # Basic single-prompt Gemini demo
├── gemini_tool_step1_demo.py  # Step 1 single-tool manual loop demo
├── gemini_tools_demo.py       # Multi-tool CLI demo backed by PostgreSQL
└── requirements.txt
```

## Database Tools Available to Gemini (`app/tools.py`)

1. `get_order_status(order_number)` — checks order & delivery status with customer ownership verification
2. `get_product_details(product_name)` — reads specs, description, and price (`DZD`) from `products`
3. `check_product_stock(product_name)` — checks `stock_quantity` and `availability`
4. `get_return_policy()` — reads return policy article (`K002`)
5. `search_knowledge_base(query)` — searches FAQs, delivery/payment policies, and technical guides
6. `get_customer_orders()` — lists orders belonging to the active customer
7. `get_customer_previous_tickets()` — retrieves recent tickets for the active customer
8. `check_return_eligibility(order_number)` — computes exact days since delivery vs. the 14-day window

## Setup & Run Locally (CMD / PowerShell)

1. **Ensure `.env` at the repository root has `GEMINI_API_KEY` set** (and `POSTGRES_PORT=5433` if local Postgres already uses `5432`).

2. **Start PostgreSQL** (from repository root):
   ```powershell
   cd C:\Users\lenovo\ai-customer-support-automation
   docker compose up -d postgres
   docker compose ps
   ```

3. **Install dependencies, run offline unit tests, and apply migrations**:
   ```powershell
   cd C:\Users\lenovo\ai-customer-support-automation\backend
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
   python -m unittest discover -s tests -v
   alembic upgrade head
   ```

4. **Start FastAPI** (auto-seeds `orders`, `products`, and `knowledge_base` on first startup):
   ```powershell
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

## Test Flow in Swagger UI (`http://127.0.0.1:8000/docs`)

1. **`GET /health`** → confirm `"database": "connected"` and `"ai_configured": true`.
2. **`POST /tickets`** → test with Sara (`C001`, `"Where is my order #1052?"`), Adam (`C002`, `"Does the X Laptop have 16 GB RAM, and is it available?"`), or Lina (`C003`, `"I want to return the headphones I bought last week."`). Gemini automatically calls the PostgreSQL tools and returns a fact-grounded `suggested_reply` with `"processing_status": "Pending Human Review"`.
3. **`POST /tickets/{id}/analyze`** → re-runs the full Gemini tool loop on any existing ticket.
4. **`POST /tickets/{id}/review`** → approves, edits, or rejects the draft reply as a human agent (`processing_status: "Completed"`).
