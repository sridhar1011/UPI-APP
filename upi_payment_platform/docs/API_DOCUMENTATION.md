# API Documentation — UPI Payment Link Platform (v1)

Base URL (local dev): `http://localhost:8000` (or `http://localhost` via Nginx)  
Prefix: `/api/v1`

## Authentication & Security Model

- **Access Token:** Short-lived JWT (`15 minutes` default), sent in `Authorization: Bearer <token>`. Stored **only in memory** by the React frontend.
- **Refresh Token:** Opaque 48-byte random token stored as an **HttpOnly, SameSite=Lax** (`Secure` in production) cookie named `upi_refresh_token` scoped to `/api/v1/auth`.
- **CSRF Protection:** Cookie-authenticated endpoints (`/auth/refresh`, `/auth/logout`) require the double-submit header `X-CSRF-Token` matching the `upi_csrf_token` cookie.
- **Idempotency:** Payment link creation (`POST /payments/create-link`) and refunds (`POST /payments/{id}/refund`) support the `Idempotency-Key` header.

---

## Health & Observability

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Liveness check (`{"status":"ok"}`). |
| `GET` | `/ready` | Public | Readiness check executing `SELECT 1` on PostgreSQL/DB. |
| `GET` | `/metrics` | Internal / Restricted | Prometheus metrics (`http_requests_total`, `upi_payments_created_total`, `upi_webhooks_received_total`, etc.). |

---

## Authentication Endpoints

### `GET /api/v1/auth/csrf`
Issues a fresh `upi_csrf_token` cookie and returns `{"csrf_token": "..."}`.

### `POST /api/v1/auth/register` (Rate limit: `5/minute`)
Registers a `customer` account with Argon2id password hashing and triggers an email verification token.
- **Request:**
```json
{
  "full_name": "Aarav Sharma",
  "email": "aarav@example.com",
  "phone": "9876543210",
  "business_name": "Sharma Digital",
  "password": "StrongPassword!2026"
}
```
- **Response (`201`):**
```json
{
  "id": "b16f53d2-...",
  "email": "aarav@example.com",
  "full_name": "Aarav Sharma",
  "is_email_verified": false,
  "message": "Registration successful. Please verify your email address before making live requests."
}
```

### `POST /api/v1/auth/verify-email` (`10/minute`)
Verifies a user's email address with `{"token": "..."}`.

### `POST /api/v1/auth/resend-verification` (`3/minute`)
Accepts `{"email": "..."}` and sends a new verification link if unverified (non-enumerating `200`).

### `POST /api/v1/auth/login` (`10/minute` + per-account lockout after 5 failures)
Authenticates credentials, sets `upi_refresh_token` (`HttpOnly`) & `upi_csrf_token` cookies, and returns:
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 900,
  "user": {
    "id": "...",
    "email": "aarav@example.com",
    "full_name": "Aarav Sharma",
    "role": "customer",
    "is_active": true,
    "is_email_verified": true
  }
}
```

### `POST /api/v1/auth/refresh` (`30/minute`)
Requires `upi_refresh_token` cookie + `X-CSRF-Token` header. Rotates the refresh token, issues a new access token, and revokes the entire token family if reuse of an old token is detected.

### `POST /api/v1/auth/logout`
Requires `X-CSRF-Token` when a session cookie is present. Revokes the token family and clears cookies.

### `POST /api/v1/auth/forgot-password` (`5/minute`)
Accepts `{"email": "..."}`. Always returns generic `200` to prevent account enumeration.

### `POST /api/v1/auth/reset-password` (`5/minute`)
Accepts `{"token": "...", "new_password": "..."}`. Resets password and revokes all active refresh tokens.

---

## User Endpoints

### `GET /api/v1/users/me`
Returns authenticated user's profile.

### `PATCH /api/v1/users/me`
Updates `full_name`, `phone`, and/or `business_name` and writes an audit log.

### `POST /api/v1/users/me/change-password`
Requires `{"current_password": "...", "new_password": "..."}`. Updates hash and revokes refresh sessions.

---

## Payment Endpoints

### `POST /api/v1/payments/create-link` (`20/minute`)
Creates a Razorpay Payment Link in INR (and optionally a dynamic UPI QR code).
- **Headers:** `Authorization: Bearer <token>`, optional `Idempotency-Key: <unique-key>`
- **Request:**
```json
{
  "amount_rupees": 500.50,
  "description": "Invoice #1042",
  "customer_name": "Rohan Verma",
  "customer_email": "rohan@example.com",
  "customer_phone": "9876543210",
  "upi_only": false,
  "generate_provider_qr": true,
  "expires_in_minutes": 60
}
```
- **Errors:** `409` if `Idempotency-Key` reused with a different payload; `503` if Razorpay credentials are missing; `502` on provider errors.

### `GET /api/v1/payments/history`
Paginated list of the logged-in user's payments (`?status=paid&q=Invoice&page=1&page_size=20`).

### `GET /api/v1/payments/{payment_id}`
Detailed payment record including provider event timeline (`events`) and refunds (`refunds`).

### `POST /api/v1/payments/{payment_id}/sync` (`30/minute`)
Queries Razorpay `GET /v1/payment_links/{provider_link_id}` server-side to reconcile status safely.

### `GET /api/v1/payments/{payment_id}/qr`
Returns `image/png` QR code encoding the payment's hosted checkout URL.

### `GET /api/v1/payments/{payment_id}/receipt`
Returns `application/pdf` payment receipt (`409` if payment is not yet `paid`, `partially_refunded`, or `refunded`).

### `POST /api/v1/payments/{payment_id}/refund` (**Admin Only**, `10/minute`)
Initiates a partial or full refund via Razorpay `POST /v1/payments/{provider_payment_id}/refunds`.
- **Request:**
```json
{
  "amount_rupees": 250.00,
  "reason": "Partial order cancellation",
  "speed": "optimum"
}
```

---

## Webhooks

### `POST /api/v1/webhooks/razorpay`
- **Headers Required:**
  - `X-Razorpay-Signature`: HMAC-SHA256 hex digest of raw body computed using `RAZORPAY_WEBHOOK_SECRET`
  - `X-Razorpay-Event-Id`: Unique Razorpay event ID for idempotent deduplication
- **Handled Events:** `payment_link.paid`, `payment_link.partially_paid`, `payment_link.cancelled`, `payment_link.expired`, `payment.failed`, `qr_code.credited`, `qr_code.closed`, `refund.created`, `refund.processed`, `refund.failed`.

---

## Admin & Support Endpoints

| Method | Path | Allowed Roles | Description |
|---|---|---|---|
| `GET` | `/api/v1/admin/dashboard` | `admin`, `support` | Revenue KPIs, status breakdown, 14-day daily volume, recent payments. |
| `GET` | `/api/v1/admin/payments` | `admin`, `support` | Cross-tenant search by UUID, reference, plink ID, email, status, date range. |
| `GET` | `/api/v1/admin/users` | `admin`, `support` | Search users by email/name/business, role, and active status. |
| `PATCH` | `/api/v1/admin/users/{user_id}` | `admin` | Change role (`customer`, `support`, `admin`), disable/enable, or unlock account. |
| `GET` | `/api/v1/admin/refunds` | `admin`, `support` | Paginated refund ledger. |
| `GET` | `/api/v1/admin/audit-logs` | `admin`, `support` | Immutable redacted audit log stream. |
