# Bread Factory

Direct pre-order site for an artisanal sourdough bakery. Customers choose a delivery morning, then a loaf. Card details stay on Grow.

The visual and technical specification is in `TECH_DESIGN.md`.

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000

Copy `.env.example` to `.env` when you have Grow credentials. With `GROW_API_KEY` empty, checkout uses a local stand-in that confirms the order without collecting a card.

## Configuration

| Variable | Purpose |
| :--- | :--- |
| `DATABASE_URL` | Local default is SQLite (`sqlite:///./data/bakery.db`). Production uses Neon PostgreSQL (see below). |
| `PUBLIC_BASE_URL` | Public origin Grow uses for success, failure, and webhook URLs. |
| `SLOT_CAPACITY` | Loaves available on each bake morning. Default 20. |
| `SESSION_SECRET` | Signs the login session cookie. |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Seeded admin account (`Admin` / `Admin` by default). |
| `GROW_API_KEY` | Bearer token for the hosted payment request. |
| `GROW_PAGE_CODE` | Grow page code. |
| `GROW_USER_ID` | Grow user id. |
| `GROW_API_URL` | Payment-session endpoint. Default follows `TECH_DESIGN.md`. |
| `GROW_WEBHOOK_SECRET` | HMAC-SHA256 secret. The raw webhook body must match `X-Grow-Signature`. Required once `GROW_API_KEY` is set. |

## Neon PostgreSQL (production)

Local development and tests keep SQLite. Production uses [Neon](https://neon.tech) so users and orders survive redeploys. The app uses SQLAlchemy with **psycopg 3** (`postgresql+psycopg://` URLs).

### One-time Neon CLI setup

```bash
npm i -g neon@latest   # or: npx neon@latest
neon login
neon init -y --org-id YOUR_ORG --project-id YOUR_PROJECT --branch production --services postgres
neon deploy           # writes DATABASE_URL into .env.local
```

### Cloud Run

1. In the Neon console, copy the **pooled** connection string for the `production` branch.
2. Cloud Run → your service → **Variables** (or Secret Manager):
   - `DATABASE_URL` = pooled URL with scheme `postgresql+psycopg://` and `?sslmode=require`
   - Optional: `DATABASE_URL_UNPOOLED` for Alembic migrations at startup
   - Optional Google Doc delivery backups: `GOOGLE_DOCS_BACKUP=true`, `GOOGLE_DOC_OWNER_EMAIL=…`, `GOOGLE_DRIVE_FOLDER_ID=…` (a Drive folder shared with the Cloud Run service account as Editor), a **dedicated** runtime service account (avoid relying only on the default compute account), enable **Google Docs API** and **Google Drive API**, no JSON key (`gcloud services enable docs.googleapis.com drive.googleapis.com`).
3. Remove any Cloud SQL instance attachment from the service (not required for Neon).

On startup, Alembic creates tables. Existing `data/bakery.db` is not copied to Neon automatically.

### After deploy — persistence check

1. Register a user or place an order on the live service.
2. Redeploy the same or a new revision.
3. Confirm the user/order is still present. If data vanishes, the service is still on ephemeral SQLite or `DATABASE_URL` is wrong/missing.

## Tests

```bash
pip install -r requirements.txt
python tests/test_checkout.py
```

The checkout script forces `DATABASE_URL` to a local SQLite file and does not need Postgres.

Bake mornings follow the weekly Friday delivery cycle. Ordering closes Wednesday. An unpaid hold still applies for payment-pending edge cases.

Morning invoicing is not connected.