# AI Customer Support Chatbot System

Production-style customer returns platform built with FastAPI, SQLAlchemy, SQLite, OpenAI, and LangGraph. The system automates the full return lifecycle through a web chat interface and exposes admin views for orders and returns.

## What it does

- Detects return intent with OpenAI and falls back to heuristics when the API key is missing.
- Verifies orders from the database.
- Collects return reasons and applies policy-based eligibility checks.
- Decides refund vs replacement automatically.
- Schedules pickup using customer-provided date and time window.
- Tracks return progress through a LangGraph loop:
  `pickup_scheduled -> picked -> in_transit -> received -> refund_processed`
- Processes refund or replacement resolution and closes the case.
- Persists workflow state by `session_id` using LangGraph SQLite checkpoints.

## Project structure

```text
backend/
  app/
    api/
    database/
    graph/
    models/
    nodes/
    schemas/
    services/
    utils/
    main.py
  data/
frontend/
  public/
  src/
app.py
requirements.txt
.env.example
README.md
```

## Main workflow

1. Intent detection
2. Order ID collection
3. Order verification
4. Return reason collection
5. Eligibility check
6. Return type decision
7. Pickup scheduling
8. Status tracking loop
9. Refund or replacement resolution
10. Completion or human escalation

## Setup

1. Create a virtual environment and activate it.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and set `OPENAI_API_KEY`.
4. Start the API:

```bash
uvicorn backend.app.main:app --reload
```

5. Open [http://localhost:8000/api/](http://localhost:8000/api/)

## API endpoints

- `POST /api/chat`
- `GET /api/orders`
- `GET /api/returns`
- `GET /api/health`

### Example chat request

```json
{
  "session_id": "demo-session-1",
  "message": "I want to return ORD-1001 because it arrived damaged."
}
```

### Pickup scheduling message example

```text
Pickup date 2026-04-22 and 09:00-12:00
```

If the pickup address is different:

```text
2026-04-22 09:00-12:00 Address: 221B Pine Street, San Francisco, CA
```

## Demo data

Seeded users and orders are created automatically:

- `ORD-1001` damaged-item demo
- `ORD-1002` change-of-mind or fallback refund demo
- `ORD-1003` expired-window demo

## Architecture notes

- `backend/app/graph/builder.py` defines the LangGraph workflow, conditional branches, and the tracking loop.
- `backend/app/services/chat_orchestrator.py` injects the FastAPI database session and runs the graph with a persistent `thread_id`.
- `backend/app/services/return_service.py` encapsulates return policy logic, CRUD operations, status logging, and refund handling.
- `frontend/public/index.html` and `frontend/src/app.js` provide the web chat and admin dashboard.

## Human escalation

The workflow raises `ask_human` when:

- the order cannot be verified
- the request is outside policy
- the user explicitly asks for a human

## Notes

- SQLite is configured by default for local development.
- The UI is a lightweight browser app served by FastAPI from the `frontend/` directory.
- OpenAI is used for intent detection and natural language replies, with safe fallbacks when the key is not configured.
