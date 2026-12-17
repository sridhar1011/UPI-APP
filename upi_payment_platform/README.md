# UPI Payment Link Platform — Production Reference Architecture

A full-stack, security-hardened **UPI Payment Link Platform** for India built with **FastAPI**, **SQLAlchemy 2.0**, **PostgreSQL**, **Alembic**, **React + TypeScript + Vite + Tailwind CSS**, **Docker**, **Nginx**, **Prometheus**, and **Grafana**.

> **Important Regulatory & Architectural Scope:**  
> This application is a **merchant-side payment-link integration** using an authorized Payment Aggregator (**Razorpay Payment Links & Refunds REST API**). It does **not** connect directly to NPCI UPI switches and does **not** claim independent TPAP (Third-Party Application Provider) or Payment Aggregator authorization. Customers pay inside Razorpay's certified hosted checkout using **Google Pay, PhonePe, Paytm, BHIM**, or any supported UPI app. See [docs/REGULATORY_AND_SECURITY_CHECKLIST.md](docs/REGULATORY_AND_SECURITY_CHECKLIST.md) for KYC, compliance, and audit requirements before accepting live money.

---

## 1. Project Folder Structure

```text
upi_payment_platform/
├── .github/workflows/ci-cd.yml        # GitHub Actions CI/CD (Alembic, Pytest, Vite build, Docker)
├── backend/
│   ├── alembic/                       # Database migrations (initial normalized 7-table schema)
│   ├── alembic.ini
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py                # Auth & RBAC dependencies (customer, support, admin)
│   │   │   └── v1/
│   │   │       ├── admin.py           # Analytics dashboard, user RBAC, payment search, audit logs
│   │   │       ├── auth.py            # Register, verify email, login, CSRF, rotating refresh, reset
│   │   │       ├── payments.py        # Create link (idempotent), QR PNG, PDF receipt, sync, refunds
│   │   │       ├── router.py          # V1 router aggregator
│   │   │       ├── users.py           # Profile view/update & password change
│   │   │       └── webhooks.py        # Signed Razorpay webhook receiver & deduplication
│   │   ├── core/
│   │   │   ├── config.py              # Environment-driven settings + production safety guards
│   │   │   ├── database.py            # SQLAlchemy 2.0 engine, pooling, SQLite FK pragma
│   │   │   ├── logging_config.py      # JSON structured logger with secret redaction filter
│   │   │   ├── metrics.py             # Prometheus counters & FastAPI HTTP instrumentation
│   │   │   ├── rate_limit.py          # SlowAPI rate limiter
│   │   │   └── security.py            # Argon2id hashing, PyJWT tokens, cookies, CSRF, redaction
│   │   ├── models/models.py           # Normalized UUID models (7 tables + constraints)
│   │   ├── schemas/                   # Pydantic v2 input/output validation schemas
│   │   ├── services/
│   │   │   ├── audit.py               # Immutable audit log writer with IP & redaction
│   │   │   ├── email_service.py       # SMTP sender with safe local dev outbox fallback
│   │   │   ├── payment_provider.py    # Official Razorpay v1 REST client + HMAC verification
│   │   │   ├── receipt_service.py     # ReportLab PDF payment receipt generator
│   │   │   └── seed.py                # Role seeding & optional env admin bootstrap
│   │   └── main.py                    # FastAPI app factory, CORS, security headers, health/metrics
│   ├── scripts/bootstrap_admin.py     # CLI tool to create or promote an admin user safely
│   ├── tests/                         # Unit + integration Pytest suite
│   ├── .env.example
│   ├── Dockerfile
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/client.ts              # Axios with in-memory JWT, silent cookie refresh, CSRF header
│   │   ├── components/                # Layout, ProtectedRoute, StatusBadge, StatCard
│   │   ├── context/AuthContext.tsx    # Authentication state provider
│   │   ├── pages/                     # All 15 customer & admin pages
│   │   └── types/index.ts             # TypeScript API contracts
│   ├── .env.example
│   ├── Dockerfile
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.ts                 # Proxies /api to backend for same-origin HttpOnly cookies
├── infra/
│   ├── aws/main.tf                    # Reference Terraform (VPC, encrypted RDS, Secrets Manager, ECS)
│   ├── monitoring/                    # Prometheus config + provisioned Grafana dashboard
│   ├── nginx/                         # Local Docker Nginx & production TLS Nginx configs
│   └── scripts/                       # PostgreSQL backup scripts (.ps1 and .sh)
├── docs/
│   ├── API_DOCUMENTATION.md
│   ├── DEPLOYMENT_AND_OPERATIONS.md
│   ├── REGULATORY_AND_SECURITY_CHECKLIST.md
│   └── postman_collection.json
└── docker-compose.yml                 # Full stack: Postgres, Backend, Frontend, Nginx, Prometheus, Grafana
```

---

## 2. Module-by-Module Explanation

- **`app/core/`**: Centralizes configuration validation (`config.py`), SQLAlchemy session management (`database.py`), Argon2id password hashing + short-lived JWT + double-submit CSRF + sensitive-data redaction (`security.py`), JSON logging that strips secrets/tokens (`logging_config.py`), Prometheus metrics (`metrics.py`), and IP rate limiting (`rate_limit.py`).
- **`app/models/models.py` & `alembic/`**: Normalized PostgreSQL schema with UUID primary keys across 7 tables: `roles`, `users`, `refresh_tokens`, `payments`, `payment_events`, `refunds`, and `audit_logs`. Enforces positive amounts, `INR` currency checks, user-scoped idempotency uniqueness, and webhook event deduplication.
- **`app/services/payment_provider.py`**: Calls Razorpay's official REST API (`POST /v1/payment_links`, `POST /v1/qr_codes`, `GET /v1/payment_links/{id}`, `POST /v1/payments/{id}/refunds`) using HTTP Basic Auth, timeouts, exponential backoff retries, and constant-time HMAC-SHA256 webhook verification. Never fakes payment success.
- **`app/api/v1/auth.py` & `users.py`**: Registration with email verification, login with per-account lockout throttling, HttpOnly cookie refresh-token rotation with token-family reuse detection, logout revocation, password reset, and profile management.
- **`app/api/v1/payments.py` & `webhooks.py`**: Idempotent payment link creation, server-side status reconciliation (`/sync` — never trusting browser query strings!), QR PNG generation, PDF receipt downloads, admin-only refunds, and deduplicated webhook processing.
- **`app/api/v1/admin.py`**: RBAC-protected analytics (`dashboard`), payment search, customer management (role assignment, disable/unlock), and redacted audit log viewer.
- **`frontend/`**: React 19 + TypeScript + Tailwind CSS SPA keeping the JWT strictly in JS memory, syncing sessions via HttpOnly refresh cookies, and fetching protected QR images and PDF receipts securely via Axios blobs.

---

## 3. Windows PowerShell Local Setup (Beginner-Friendly)

### Prerequisites
1. Install **Python 3.12+** (from python.org, check "Add Python to PATH").
2. Install **Node.js 20+ LTS** (includes `npm`).
3. Optional for full stack / PostgreSQL: Install **Docker Desktop for Windows**.
4. Create a free **Razorpay** account and switch to **Test Mode** to obtain test keys.

> **Note on Windows PowerShell Script Policy:** If PowerShell blocks `npm` or `.ps1` activation scripts, use `cmd /c "npm ..."` or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in PowerShell.

### Step A — Start the Backend (Terminal 1)

```powershell
cd S:\Proj\UPI\upi_payment_platform\backend

# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install Python dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Create .env and generate a strong SECRET_KEY
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Open `backend\.env` and paste the generated string into `SECRET_KEY`. Also add your Razorpay **Test Mode** credentials (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`).

```powershell
# 4. Run database migrations
alembic upgrade head

# 5. (Optional) Create an initial admin user
python scripts\bootstrap_admin.py --email admin@example.com --name "Platform Admin"

# 6. Start the FastAPI server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive Swagger docs: `http://localhost:8000/docs`  
Health check: `http://localhost:8000/health`  
Prometheus metrics: `http://localhost:8000/metrics`

### Step B — Start the Frontend (Terminal 2)

```powershell
cd S:\Proj\UPI\upi_payment_platform\frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173` in your browser! (Vite automatically proxies `/api` requests to `http://localhost:8000` so HttpOnly refresh cookies work seamlessly on the same origin.)

### Step C — Run Backend Tests

```powershell
cd S:\Proj\UPI\upi_payment_platform\backend
.\.venv\Scripts\pytest.exe --cov=app --cov-report=term-missing
```

---

## 4. Razorpay Sandbox Setup

1. Sign in to the [Razorpay Dashboard](https://dashboard.razorpay.com/) and toggle **Test Mode** ON (top bar).
2. Navigate to **Account & Settings → API Keys** and generate **Test Key ID** (`rzp_test_...`) and **Key Secret**. Put them into `backend/.env`.
3. To test webhooks locally, start an HTTPS tunnel (e.g., `ngrok http 8000` or Cloudflare Tunnel) so Razorpay can reach your machine.
4. In Razorpay Dashboard → **Developers → Webhooks → Add New Webhook**:
   - **Webhook URL:** `https://<your-tunnel-domain>/api/v1/webhooks/razorpay`
   - **Secret:** Generate a strong secret and save it in `RAZORPAY_WEBHOOK_SECRET` in `backend/.env`.
   - **Active Events:** Select `payment_link.paid`, `payment_link.partially_paid`, `payment_link.cancelled`, `payment_link.expired`, `payment.failed`, `refund.created`, `refund.processed`, `refund.failed`, and optionally `qr_code.credited`.
5. Use Razorpay **Test Mode UPI IDs** (such as `success@razorpay` or `failure@razorpay`) in the hosted checkout—never real money.

---

## 5. Run Full Stack with Docker Compose (PostgreSQL + Nginx + Prometheus + Grafana)

1. Ensure `backend/.env` exists (copied from `backend/.env.example`) with a valid `SECRET_KEY` and Razorpay test credentials.
2. From the repository root:

```powershell
cd S:\Proj\UPI\upi_payment_platform
docker compose up --build
```

Services available:
- **Unified Web App (via Nginx):** `http://localhost`
- **Backend API Direct:** `http://localhost:8000/docs`
- **PostgreSQL 16:** `localhost:5432`
- **Prometheus:** `http://localhost:9090`
- **Grafana:** `http://localhost:3000` (default `admin` / `change_grafana_password`, change via env before production!)

To create an admin user inside the running Docker stack:
```powershell
docker compose exec backend python scripts/bootstrap_admin.py --email admin@example.com
```

---

## 6. Further Documentation

- **API Reference:** [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md)
- **Postman Collection:** [docs/postman_collection.json](docs/postman_collection.json)
- **Cloud Deployment, TLS, Backups & Monitoring:** [docs/DEPLOYMENT_AND_OPERATIONS.md](docs/DEPLOYMENT_AND_OPERATIONS.md)
- **Indian Regulatory, KYC & Security Audit Checklist:** [docs/REGULATORY_AND_SECURITY_CHECKLIST.md](docs/REGULATORY_AND_SECURITY_CHECKLIST.md)
