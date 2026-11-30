# AgriMind AI

AgriMind AI is an agricultural intelligence platform and farmer-to-buyer marketplace (Digital Mandi). It covers the whole farming lifecycle: farm setup, soil testing, crop planning, sowing, monitoring, irrigation, nutrients, pest and disease management, harvest, post-harvest, selling and final profitability.

* **Backend:** FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL (SQLite for local development) · Argon2id · JWT in HttpOnly cookies · LangGraph · Groq
* **Frontend:** React 18 · Vite · TypeScript · Tailwind CSS · React Router · TanStack Query · React Hook Form + Zod · Recharts · Lucide
* **Languages:** English-first interface. Navigation, key farmer labels and all AI answers are also available in Marathi and Hindi.

> **There are no demo accounts, demo users, demo credentials or seeded business data.** A fresh installation has an empty database. Farmers and buyers create their own accounts through registration. Administrators are provisioned with a protected command-line step (see below).

---

## 1. What is in the box

| Area | Highlights |
|---|---|
| Authentication | Separate farmer and buyer registration, email verification (time-limited, single-use tokens), login by email or verified mobile, show/hide password, "keep me signed in", forgot/reset password, Argon2id hashing, password strength rules, login rate limiting, progressive lockout, HttpOnly cookies, double-submit CSRF protection, refresh-token rotation with reuse detection, logout and logout-all, role-based dashboards enforced on the server |
| Farmer workspace | Multiple farms (coordinates, ownership/lease, soil type, irrigation, GeoJSON boundary with computed area, documents, history); crop cycles with crop-specific growth stages and a stage timeline; soil tests with rule-based interpretation; irrigation, fertilizer and inventory (purchases and usage keep stock balances in sync); field observations (pest, disease, nutrient, weather damage) with follow-ups; activity calendar with reminders; harvest, storage, loss, packaging, transport and processing records; planned and actual expenses; off-platform sales; crop closure with a permanent profitability snapshot |
| AI | A real LangGraph `StateGraph` with 15 nodes: Intent Router, Farm Context, Weather, Soil Intelligence, Crop Planning, Crop Health, Pest Risk, Irrigation, Nutrient Management, Market Intelligence, Agronomy RAG, Farm Economics, Government Scheme, Harvest Planning and a Central Decision Engine. Agents run in parallel, return structured results, and are checkpointed. Groq is the only hosted LLM. |
| Weather | Open-Meteo forecasts for the farm's coordinates, plus spraying windows, weather conditions that favour disease, and an irrigation water balance (reference ET0 against forecast rain). If the service fails, the last retrieval is shown and clearly labelled as historical. |
| Crop health | Validated, metadata-stripped image uploads with Pillow/OpenCV photo-quality checks. Screening uses a Groq vision model when one is configured, otherwise text screening from described symptoms. The output lists possible causes, likelihood, uncertainty, next steps and when to consult an expert. |
| Knowledge (RAG) | Admins add PDF, TXT or MD documents. Text is extracted, chunked and embedded locally (scikit-learn hashing, or optional sentence-transformers), then retrieved with citations. If nothing relevant is found, the answer says "no supporting document was found". |
| Market | Official AGMARKNET mandi prices via data.gov.in, each with its source and how old it is. If no API key is set, prices are shown as unavailable. |
| Economics | Deterministic Python only. Actual and estimated figures are kept separate and the two are compared. Covers profit per acre and break-even price, crop-wise, farm-wise and season comparisons, a what-if calculator and CSV export. |
| Digital Mandi | Listings are created only from recorded harvest (advance sale is limited to estimated yield), so overselling is prevented. Buyers can search, filter and save listings. Includes enquiries, messages, offers and counter-offers, and an order state machine: pending confirmation → confirmed → preparing → dispatched → delivered → completed, plus cancelled and disputed. Quantities are tracked as reserved, dispatched and sold. Contact details are shared only after the farmer confirms. The platform never processes payments or marks them as paid. |
| Buyer verification | Separate from registration. GSTIN is optional but validated, including its checksum, when supplied. Buyers can upload documents. Statuses: pending, under review, approved, rejected and more information required, each with reviewer, timestamp and reason. Unverified buyers see exactly which actions are restricted. |
| Admin | User management (suspend/reactivate), buyer verification review, marketplace moderation, order dispute resolution, reference-crop management (source required), knowledge documents, system health with optional live integration checks, recent errors and audit logs |

## 2. Prerequisites (Windows)

* **Python 3.11, 3.12 or 3.13** from python.org. Tick "Add python.exe to PATH" during install.
* **Node.js 20 LTS or newer** (includes npm).
* **Git** (optional).
* **PostgreSQL 15+**: needed for production. For local development, SQLite works with no setup.

Allow PowerShell to run the virtual-environment activation script once (current user only):

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 3. Backend setup (PowerShell)

```powershell
cd agrimind-ai\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate a JWT secret and paste it into `JWT_SECRET_KEY=` in `backend\.env`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 3.1 Database

**SQLite (local development).** The default `DATABASE_URL=sqlite:///./agrimind_dev.db` works as is.

**PostgreSQL (recommended, required in production).**

```powershell
# In psql as the postgres superuser:
#   CREATE USER agrimind WITH PASSWORD 'choose-a-strong-password';
#   CREATE DATABASE agrimind OWNER agrimind;
```

Then set this in `.env`:

```
DATABASE_URL=postgresql+psycopg://agrimind:choose-a-strong-password@localhost:5432/agrimind
```

### 3.2 Run migrations

```powershell
alembic upgrade head
```

This creates every table. It inserts no rows.

### 3.3 Email (SMTP)

Verification and password-reset emails are real emails. Set `EMAIL_BACKEND=smtp` with `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` and `EMAIL_FROM`. For Gmail, use an App Password with `smtp.gmail.com:587` and `SMTP_USE_TLS=true`.

**Local development without SMTP:** set `EMAIL_BACKEND=file`. Each email is written as an `.eml` file in `backend\dev_mail\`. Open it to click the verification or reset link. This changes only where the email goes. It creates no accounts and bypasses no verification, and it is refused when `APP_ENV=production`. If neither option is configured, registration still succeeds but tells the user that the email could not be sent. The app never pretends an email was sent.

### 3.4 Groq (AI)

Create a key at https://console.groq.com and set:

```
GROQ_API_KEY=your-key
GROQ_MODEL=<a current Groq text model id, e.g. from console.groq.com/docs/models>
GROQ_VISION_MODEL=<optional: a Groq model that accepts images>
```

If these are empty, every AI screen shows "AI service not configured". Rule-based findings (weather, soil, economics, risks) still work, because they are computed by Python. AgriMind never switches to another LLM provider.

### 3.5 Optional integrations

* **Market prices:** get an API key at https://data.gov.in and set `DATA_GOV_IN_API_KEY`.
* **Dense embeddings:** run `pip install sentence-transformers` and set `EMBEDDING_BACKEND=sentence-transformers`. This is a large download. The default hashing embedder needs nothing extra.

### 3.6 Secure administrator provisioning

There is no default admin. Create one from the server shell. You will be asked for the password, which is never passed as an argument:

```powershell
python -m app.cli create-admin --email admin@yourorg.in --name "Platform Admin" --mobile 9876543210
```

For unattended provisioning, set `$env:ADMIN_BOOTSTRAP_PASSWORD` for that single command only, then remove it with `Remove-Item Env:ADMIN_BOOTSTRAP_PASSWORD`.

### 3.7 Start the backend

```powershell
uvicorn app.main:app --reload --port 8000
```

API docs (development only): http://localhost:8000/api/docs

## 4. Frontend setup (PowerShell, second terminal)

```powershell
cd agrimind-ai\frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to `http://localhost:8000`, so auth cookies stay on the same origin.

Production build: `npm run build`. The output goes to `frontend\dist\`.

## 5. First use

1. **First farmer:** open the app, choose *I am a farmer*, register, open the verification email, log in, then click *Add farm*. Use *Use my location* while at the farm to record coordinates for weather.
2. **First buyer:** choose *I am a buyer*, register, verify the email, log in, then open *Verification* and submit business details. Until an administrator approves, the buyer can browse and save listings only.
3. **Administrator:** log in with the account created in §3.6, open *Buyer verification*, review and approve. Add knowledge documents and reference crops (each with its source) under the admin menu.

## 6. Running tests

```powershell
cd agrimind-ai\backend
.\.venv\Scripts\Activate.ps1
pytest -q
```

Tests use a temporary SQLite database, upload folder and mail folder created per session. They never touch your real database. Test users are temporary fixtures created through the public API, not demo data.

| Suite | Covers |
|---|---|
| `test_domain_unit.py` | Economics formulas and missing-value handling, soil thresholds, GSTIN checksum, password policy, order/enquiry state machines, quantity ledger (no overselling), weather normalisation, spraying, disease and irrigation rules, RAG chunking and retrieval, image validation |
| `test_auth_api.py` | Registration (farmer/buyer), duplicate email, password hashing, login/logout, invalid login, progressive lockout, email verification, single-use password reset without account enumeration, refresh rotation and reuse detection, CSRF, expired tokens, role enforcement, profile, password change, account deletion |
| `test_farmer_api.py` | Empty workspace, farm CRUD and isolation, full crop lifecycle with linked expenses, inventory, harvest, losses, sales, economics, closure and read-only history; weather unavailable without coordinates or when the service fails (nothing fabricated) |
| `test_integration_workflow.py` | The complete 21-step journey: farmer registers → … → LangGraph analysis → harvest → listing → buyer verification → admin approval → enquiry → negotiation → order lifecycle → profitability |
| `test_ai_api.py` | StateGraph structure, multilingual intent routing, conditional routing to specialists, Groq used when configured (mocked HTTP), explicit status when Groq is missing or failing, RAG ingestion, retrieval, citations and "no sources" handling, crop-health without a vision model, market not configured |
| `test_migrations.py` | `alembic upgrade head` on an empty database, no drift between models and migrations, empty users table, downgrade |

Frontend type-check: `npm run typecheck`.

## 7. Database migrations

`alembic/versions/0001_baseline_schema.py` creates the v1.0 schema. **For every model change**, create a new migration rather than editing the baseline:

```powershell
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

`tests/test_migrations.py` fails if models and migrations drift apart.

## 8. Architecture

```
frontend (React SPA) ── /api ──► FastAPI
                                   ├── routers/        auth, profile, farms, crop-cycles, records, files,
                                   │                   marketplace, buyer, admin, dashboard, ai
                                   ├── domain/         pure Python rules: economics, soil, units, marketplace
                                   │                   state machine & ledger, weather, agronomic rules, RAG core, images
                                   ├── services/       Groq (llm_service.py), weather, market, RAG, email, storage, audit
                                   ├── agents/         LangGraph StateGraph (state.py, nodes.py, graph.py)
                                   └── models/         SQLAlchemy models (44 tables)
```

**LangGraph workflow**

```
START → intent_router → farm_context ─(needs weather?)→ weather_agent → dispatch
                                     └──────────────────────────────→ dispatch
dispatch ─(conditional fan-out, parallel)→ selected specialist agents → decision_engine → END
```

* The backend passes only the authenticated user's id to the graph. Every node scopes its queries by that id, and the LLM never queries the database.
* Each agent returns: agent, status, inputs used, output, sources, timestamp, missing information, errors and limitations. All executions are stored in `agent_executions`.
* The decision engine validates agent outputs, merges missing information, detects conflicts, prioritises risks and labels each recommendation's basis (observation, rule, estimate or knowledge). It then asks Groq to explain only the verified findings, in the user's language.

## 9. Security notes

* Passwords are hashed with Argon2id (m=19 MiB, t=2). Only hashes of verification, reset and refresh tokens are stored.
* The access JWT (15 min) and the rotating refresh token live in HttpOnly cookies. The refresh cookie is restricted to `/api/auth`. A CSRF token must match the `X-CSRF-Token` header on every state-changing request.
* Ownership is checked on the server for every query. Records belonging to someone else return **404**, so their existence is not revealed.
* Uploads are checked by magic bytes and size. Images are re-encoded, which strips EXIF and GPS data. PDFs are parsed before acceptance. Files are stored under random names outside any public folder and served only through `/api/files/{id}` with access checks. Buyer verification documents are visible only to the buyer and to administrators.
* The audit log records registrations, logins, failed logins, profile changes, verification decisions, listing and order transitions, and admin actions.
* **Account deletion** anonymises personal fields, deactivates listings and revokes sessions. Completed transaction records are kept in anonymised form for the other party's history.

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| `JWT_SECRET_KEY must be set...` on start | Generate a secret (§3) and put it in `backend\.env`. |
| `CSRF validation failed` | Clear the site's cookies and log in again. Check that you are using the Vite URL (http://localhost:5173), not the backend port. |
| Verification email not received | Check the SMTP settings, or use `EMAIL_BACKEND=file` and open the `.eml` file in `backend\dev_mail`. |
| Weather "unavailable" | Add latitude/longitude to the farm. Check internet access to `api.open-meteo.com`. |
| "AI service not configured" | Set `GROQ_API_KEY` and `GROQ_MODEL`, then restart the backend. Use *Admin → System health → Run live integration checks* to test. |
| Market prices "not configured" | Set `DATA_GOV_IN_API_KEY`. If the API returns errors, data.gov.in may have changed the resource. Update `DATA_GOV_IN_MARKET_RESOURCE_ID`. |
| `Activate.ps1 cannot be loaded` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| Port already in use | `uvicorn app.main:app --port 8001`, and update the proxy target in `frontend\vite.config.ts`. |
| Scanned PDF fails to index | Run OCR on it first. The extractor needs a text layer. |

## 11. Production deployment considerations

* Set `APP_ENV=production` and use PostgreSQL (SQLite is refused in production). Serve everything over HTTPS, which makes cookies `Secure` automatically.
* Serve `frontend/dist` and proxy `/api` to the backend from the **same origin** (for example nginx or Caddy). Set `CORS_ORIGINS` and `FRONTEND_URL` to the public URL.
* Run the backend with several workers, for example `uvicorn app.main:app --workers 4`. Set `ENABLE_SCHEDULER=true` on one instance only, or set it to false everywhere and schedule `python -m app.cli send-reminders` with cron or Task Scheduler.
* The rate limiter and LangGraph checkpointer are in-process. For multiple instances behind a load balancer, move rate limiting to Redis or the gateway. Analysis reports are already persisted in the database.
* Back up the database and the `UPLOAD_DIRECTORY`. Rotate `JWT_SECRET_KEY` if it leaks (this signs out all users).
* Replace the placeholder Terms and Privacy pages with reviewed legal text.
* Add an external error tracker (for example Sentry). The admin error view only shows recent errors from the current process.
