# E-commerce AI Operations Agent

An AI-powered operations platform for e-commerce businesses. A multi-agent LLM
pipeline (demand, inventory, and pricing agents synthesized by an executive
agent) analyzes live sales, inventory, and customer data to generate
actionable recommendations — with full reasoning shown and a human-in-the-loop
approval workflow — alongside a full operations dashboard for managing
products, customers, orders, and inventory.

## Fastest Demo: Streamlit

The Streamlit entry point reuses the existing backend models, services, admin
authentication, AI workflow, and sample-data loader. It uses an isolated local
SQLite database by default and does not modify an existing PostgreSQL database.

```bash
source .venv/bin/activate
pip install -r backend/requirements.txt
streamlit run streamlit_app.py
```

Open `http://localhost:8501` and use the existing local admin credentials. The
bootstrap password is stored in the gitignored `.admin-login` file until you
replace it with your own permanent database credential.

For complete Vercel, Render, Streamlit Community Cloud, and Neon instructions,
see [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

## Run the complete local demo

Use three terminals from the repository root. Both frontends share the same
isolated SQLite demo database; an existing PostgreSQL database is not changed.

```bash
# Terminal 1 — FastAPI backend
source .venv/bin/activate
DATABASE_URL=sqlite:///./streamlit_demo.db python -m uvicorn backend.app:app --host 127.0.0.1 --port 8001

# Terminal 2 — Next.js frontend
cd frontend
npm run dev

# Terminal 3 — Streamlit frontend
source .venv/bin/activate
streamlit run streamlit_app.py --server.address=127.0.0.1 --server.port=8501
```

Open `http://localhost:3000` for Next.js or `http://localhost:8501` for
Streamlit. Both dashboards authenticate against the same persistent
`admin_users` database table.

![Dashboard](docs/screenshots/dashboard.png)

## Features

- **AI Recommendations** — a Groq-backed multi-agent workflow (demand →
  inventory → pricing → executive synthesis) produces pricing/inventory
  recommendations with a transparent reasoning breakdown per decision, plus a
  confidence score and approve/reject workflow
- **Operations Dashboard** — real-time sales, inventory, and product metrics
- **Products** — search, low-stock filtering, full CRUD
- **Customers** — segmentation breakdown, lifetime-value ranking, order history
- **Orders** — status workflow (ship / refund / cancel), line-item detail
- **Inventory** — low-stock alerts, one-click reorder, manual adjustment
- **Analytics** — revenue, product performance, and customer segment charts
- **Auth** — JWT-based single-admin authentication

| | | |
|---|---|---|
| ![Analytics](docs/screenshots/analytics.png) | ![Recommendations](docs/screenshots/recommendations.png) | ![Products](docs/screenshots/products.png) |

## Tech Stack

**Backend** — FastAPI · SQLAlchemy · PostgreSQL (Neon) · Groq (Llama 3.3) ·
LangGraph-style agent workflow · ChromaDB · PyJWT

**Frontend** — Next.js 15 (App Router) · React 19 · TypeScript · Tailwind CSS ·
Recharts · Axios

## Project Structure

```
.
├── backend/
│   ├── app.py                  # FastAPI app, metrics & workflow endpoints
│   ├── config.py                # Settings (env-driven)
│   ├── agents/                  # Agent tool definitions
│   ├── database/                # SQLAlchemy models & session
│   ├── llm/                     # Groq client & prompts
│   ├── memory/                  # ChromaDB vector store
│   ├── routers/                 # auth, products, customers, orders,
│   │                             #   inventory, analytics, ai_ops
│   ├── scheduler/                # Scheduled workflow tasks
│   ├── services/                 # Business logic per domain
│   ├── workflows/                # Multi-agent orchestration
│   └── scripts/load_kaggle_data.py  # Sample data loader
│
└── frontend/
    └── src/
        ├── app/
        │   ├── login/            # Login page
        │   └── dashboard/         # Protected app shell + 8 pages
        │       ├── products/ customers/ orders/ inventory/
        │       └── analytics/ recommendations/ settings/
        ├── components/
        │   ├── ui/                # Button, Modal, Badge, StatCard, ...
        │   └── layout/Sidebar.tsx
        ├── context/AuthContext.tsx
        ├── lib/                   # api.ts (API client), format.ts
        └── types/                 # Shared TypeScript types
```

## Prerequisites

- Python 3.12+
- Node.js 18+ and npm
- PostgreSQL/Neon is optional; the app uses a local SQLite database when
  `DATABASE_URL` is unset
- A [Groq API key](https://console.groq.com) is optional; agents use a
  rule-based fallback when it is unavailable

## Setup

### 1. Backend

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux

pip install -r backend/requirements.txt

cp .env.example backend/.env    # optionally fill in DATABASE_URL, GROQ_API_KEY, etc.
```

Run it:

```bash
python -m uvicorn backend.app:app --reload --port 8001
```

The API is now live at `http://localhost:8001` (interactive docs at `/docs`).
On first startup it creates all tables automatically.

### 2. Frontend

```bash
cd frontend
npm install
```

`frontend/.env.local` should point at the backend:

```
NEXT_PUBLIC_API_URL=http://localhost:8001
```

Run it:

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) and log in with the admin
email and the generated password stored in the gitignored `.admin-login` file.

To securely configure your permanent single-admin login, run:

```bash
DATABASE_URL=sqlite:///./streamlit_demo.db \
python -m backend.scripts.configure_admin --email you@example.com
```

The command prompts for the password without putting it in shell history,
stores only a PBKDF2 hash in the database, and removes obsolete local bootstrap
credentials after verification.

## Sample Data

To populate a new local database with deterministic demo products, customers,
orders, and inventory, run:

```bash
python -m backend.scripts.load_kaggle_data
```

The loader is idempotent: it will not overwrite an existing database. Connect
a PostgreSQL/Neon database by setting `DATABASE_URL` before running it.

## API Overview

All endpoints (other than `/health`, `/info`, and `/api/auth/login`) require a
`Bearer` token obtained from `POST /api/auth/login`.

| Area | Base path |
|---|---|
| Auth | `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/change-password` |
| Metrics & Workflow | `GET /api/metrics`, `POST /api/workflow/trigger` |
| Recommendations | `GET /api/recommendations`, `POST /api/approve/{id}`, `POST /api/reject/{id}` |
| Products | `/api/products` (CRUD, `/search`, `/category`, `/low-stock`, `/import`) |
| Customers | `/api/customers` (CRUD, `/segments`, `/lifetime`, `/{id}/orders`) |
| Orders | `/api/orders` (CRUD, `/{id}/items`, `/{id}/ship`, `/{id}/refund`) |
| Inventory | `/api/inventory` (CRUD, `/low-stock`, `/reorder`, `/transfer`) |
| Analytics | `/api/analytics/revenue`, `/products`, `/customers`, `/forecast` |
| AI Ops | `/api/ai/forecast`, `/optimize-inventory`, `/optimize-pricing`, `/performance` |

Full request/response models are visible in the auto-generated Swagger UI at
`http://localhost:8001/docs` once the backend is running.

## Development

```bash
# Type-check, lint, and build the frontend
cd frontend
npm run type-check
npm run lint
npm run build

# From the repository root: run API integration tests
pytest
```
