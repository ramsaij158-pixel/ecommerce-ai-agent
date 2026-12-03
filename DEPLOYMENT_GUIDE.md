# Cloud deployment guide

This guide deploys the project as three public services backed by one Neon
PostgreSQL database:

```text
Next.js on Vercel ── FastAPI on Render ── Neon PostgreSQL
                                             ↑
Streamlit Community Cloud ── shared Python services/database
```

Next.js uses the public FastAPI contract. Streamlit runs server-side, reuses
the same backend models and business services, and connects to the same Neon
database through its encrypted Community Cloud secret.

No MacBook or local terminal needs to remain running after deployment. Never
commit database URLs, passwords, `SECRET_KEY`, Groq keys, `.env` files, or
`.streamlit/secrets.toml`.

## Current prepared infrastructure

- Neon project: `ecommerce-ai-agent`
- Neon project ID: `spring-king-72828766`
- Region: AWS Singapore (`aws-ap-southeast-1`)
- Database: `ecommerce_ai`
- Role: `ecommerce_admin`
- Branch: `production`
- Existing SQLite data was migrated transactionally and verified:
  1 admin, 5 products, 3 customers, 4 orders, 5 inventory rows, 4 order items,
  and 1 recommendation.

The connection strings are secrets and are intentionally not included here.
Open the Neon dashboard for this project and copy:

- **Pooled URL** (`-pooler` hostname): normal Render and Streamlit traffic.
- **Direct URL** (no `-pooler`): migrations and administrative commands only.

## 1. Commit and push the prepared files

The deployment-ready branch is published at
`https://github.com/ramsaij158-pixel/ecommerce-ai-agent` because the currently
authenticated GitHub account cannot write to the original upstream repository.
For future updates, review, commit, and push to the `deployment` remote:

```bash
git status
git diff --check
git add .
git commit -m "feat: prepare complete cloud deployment"
git push deployment main
```

Before pushing, confirm that this command prints nothing:

```bash
git ls-files | grep -E '(^|/)(\.env|\.admin-login|secrets\.toml)$'
```

## 2. Set your permanent cloud administrator

Run this once with the **direct** Neon URL. The password is requested through a
hidden terminal prompt and is never added to shell history.

```bash
source .venv/bin/activate
read -s "DATABASE_URL?Paste direct Neon URL: "
export DATABASE_URL
python -m backend.scripts.configure_admin --email your-email@example.com
unset DATABASE_URL
```

Use at least 12 characters and save the password in a password manager. The
command verifies the hash before committing it. It also removes obsolete local
`ADMIN_*` settings and `.admin-login` only after the database update succeeds.
Credentials remain in Neon across restarts and are shared by both dashboards.

## 3. Deploy FastAPI on Render

The repository includes `render.yaml`. In the Render dashboard:

1. Select **New > Blueprint** and connect
   `ramsaij158-pixel/ecommerce-ai-agent`.
2. Choose the `main` branch and root `render.yaml`.
3. Confirm the `ecommerce-ai-api` free web service in Singapore.
4. Enter these requested environment variables:

| Variable | Value |
|---|---|
| `DATABASE_URL` | Pooled Neon URL |
| `GROQ_API_KEY` | Your Groq key, entered only in Render |
| `CORS_ORIGINS` | Initially `["http://localhost:3000"]`; replace after steps 4–5 |

Render generates `SECRET_KEY` from the Blueprint. Do not reuse the database
password as the JWT secret. Wait for `/health` to return HTTP 200 and record the
public URL, for example `https://ecommerce-ai-api.onrender.com`.

Render free web services can sleep when idle, so the first request after an
idle period can be slower. This does not require your MacBook to be online.

Official references: [FastAPI on Render](https://render.com/docs/deploy-fastapi),
[Render environment variables](https://render.com/docs/configure-environment-variables),
and [Render free-plan limits](https://render.com/docs/free).

## 4. Deploy Next.js on Vercel

1. Import `ramsaij158-pixel/ecommerce-ai-agent` into Vercel.
2. Set **Root Directory** to `frontend`.
3. Keep Framework Preset as **Next.js**. `frontend/vercel.json` supplies the
   reproducible install and build commands.
4. Add this Production environment variable:

```text
NEXT_PUBLIC_API_URL=https://YOUR-RENDER-SERVICE.onrender.com
```

5. Deploy and record the final production URL, such as
   `https://ecommerce-ai-agent.vercel.app`.

`NEXT_PUBLIC_API_URL` is intentionally public because browser code needs it; it
must contain only the API origin, never a secret.

Official references: [Vercel monorepos](https://vercel.com/docs/monorepos) and
[Vercel environment variables](https://vercel.com/docs/environment-variables).

## 5. Deploy Streamlit Community Cloud

1. Open [share.streamlit.io](https://share.streamlit.io) and create an app.
2. Select `ramsaij158-pixel/ecommerce-ai-agent` and the `main` branch.
3. Set the entrypoint to `streamlit_app.py`.
4. In Advanced settings, select Python **3.12**.
5. Paste the following into **Secrets**, replacing both values:

```toml
DATABASE_URL = "PASTE_THE_POOLED_NEON_URL"
GROQ_API_KEY = "PASTE_YOUR_GROQ_KEY"
GROQ_MODEL = "llama-3.3-70b-versatile"
```

6. Deploy and record the final `https://...streamlit.app` URL.

The root `requirements.txt` installs the same backend, AI, database, and
Streamlit dependencies. The application automatically uses `DATABASE_URL` in
cloud and does not create a separate SQLite account.

Official references: [deploying a Community Cloud app](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy),
[app dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies),
and [secrets management](https://docs.streamlit.io/deploy/concepts/secrets).

## 6. Finalize production CORS

Return to Render and replace `CORS_ORIGINS` with a JSON array containing the
exact two frontend origins, without trailing slashes:

```json
["https://YOUR-PROJECT.vercel.app","https://YOUR-PROJECT.streamlit.app"]
```

Save and deploy. Preview Vercel URLs are not included by default because broad
wildcard origins are inappropriate for authenticated requests. Add an exact
preview origin temporarily only when you intentionally test that preview.

## 7. Verify the deployed system

1. Open `https://YOUR-RENDER-SERVICE.onrender.com/health`; status must be
   `healthy`.
2. Open the Vercel URL, sign in with the permanent admin, and verify Dashboard,
   Products, Inventory, Orders, Analytics, AI Assistant, and Settings.
3. Open the Streamlit URL and sign in with the **same** credentials.
4. Change the password from either Settings page, then verify the new password
   works on both dashboards and the old password fails.
5. Run an AI recommendation. With a valid Groq key its source is Groq; otherwise
   the explicitly labelled local fallback remains available.
6. Restart/redeploy Render and Streamlit, then sign in again to prove the
   database-backed account persisted.

Backend API smoke test without exposing a password:

```bash
curl -fsS https://YOUR-RENDER-SERVICE.onrender.com/health
```

## SQLite-to-Neon migration and rollback

The migration has already completed for the prepared Neon project. The command
below is retained for disaster recovery or a new Neon project. It refuses a
pooled URL, refuses a non-empty target, verifies every table before commit, and
records a source fingerprint so an exact retry performs no duplicate writes.

```bash
source .venv/bin/activate
read -s "DATABASE_URL_UNPOOLED?Paste direct Neon URL: "
export DATABASE_URL_UNPOOLED
python -m backend.scripts.migrate_sqlite_to_postgres --source streamlit_demo.db
python -m backend.scripts.migrate_sqlite_to_postgres --source streamlit_demo.db --execute
unset DATABASE_URL_UNPOOLED
```

The first invocation is a dry run. Keep `streamlit_demo.db` as the local
rollback source until cloud verification is complete. For application traffic,
use Neon's pooled URL; direct URLs are reserved for migrations, as documented
in [Neon connection pooling](https://neon.com/docs/connect/connection-pooling).

## Secret placement checklist

| Secret | GitHub | Render | Vercel | Streamlit Cloud |
|---|---:|---:|---:|---:|
| Pooled Neon URL | Never | `DATABASE_URL` | Not needed | `DATABASE_URL` |
| Direct Neon URL | Never | Not needed | Not needed | Not needed |
| Groq API key | Never | `GROQ_API_KEY` | Not needed | `GROQ_API_KEY` |
| JWT secret | Never | Generated `SECRET_KEY` | Not needed | Not needed |
| Admin password | Never | Not stored | Not stored | Not stored |

Only the PBKDF2 password hash is stored in PostgreSQL.
