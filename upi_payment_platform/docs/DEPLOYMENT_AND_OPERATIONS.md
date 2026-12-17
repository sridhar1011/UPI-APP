# Production Deployment, Security & Operations Guide

## 1. Pre-Deployment Configuration Checklist

1. Generate a unique 48-byte `SECRET_KEY`:
   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
2. Set `ENVIRONMENT=production`, `COOKIE_SECURE=true`, and explicit HTTPS `FRONTEND_URL` & `CORS_ORIGINS` (never `*`).
3. Configure PostgreSQL (`DATABASE_URL=postgresql+psycopg://...`) with SSL required (`?sslmode=require` on managed RDS/Azure DB).
4. Store `SECRET_KEY`, `DATABASE_URL`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, and `SMTP_PASSWORD` in **AWS Secrets Manager** or **Azure Key Vault**—never commit `.env` files.

---

## 2. AWS Deployment (ECS Fargate + RDS PostgreSQL + ALB HTTPS)

Reference Terraform is included in [infra/aws/main.tf](../infra/aws/main.tf) targeting **`ap-south-1` (Mumbai)** for India data residency and low-latency UPI provider calls.

1. **Provision Database, VPC & Secrets:**
   ```bash
   cd infra/aws
   terraform init
   terraform apply -var="db_master_password=<STRONG_PASSWORD>"
   ```
2. **Build & Push Containers to Amazon ECR:**
   ```bash
   aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com
   docker build -t upi-payment-backend ./backend
   docker build -t upi-payment-frontend --build-arg VITE_API_BASE_URL=/api/v1 ./frontend
   # Tag and push both images to ECR
   ```
3. **Run Alembic Migrations via One-Off ECS Task:**
   ```bash
   alembic upgrade head
   ```
4. **TLS / HTTPS Termination:** Attach an AWS ACM certificate (`TLS 1.2+` / `TLS 1.3`) to the Application Load Balancer forwarding `/api/*` to the backend target group (port `8000`) and `/` to the frontend target group (port `80`). Alternatively, use the reference TLS configuration in [infra/nginx/nginx.conf](../infra/nginx/nginx.conf).

---

## 3. Azure Deployment (Container Apps + Azure Database for PostgreSQL)

1. Provision an **Azure Database for PostgreSQL Flexible Server** in **Central India** (`--storage-size 64 --backup-retention 30 --geo-redundant-backup Enabled`).
2. Store secrets in **Azure Key Vault** and bind them via Managed Identity to **Azure Container Apps**.
3. Deploy `backend` (port `8000`, health probe `/ready`, min replicas `2` in production) and `frontend` (port `80`) behind **Azure Front Door** or **Application Gateway** with WAF enabled.

---

## 4. Database Backups & Restore Drills

### Automated Backups
- **Linux / Cron:** Run `infra/scripts/backup_postgres.sh` daily.
- **Windows Task Scheduler:** Run `infra/scripts/backup_postgres.ps1` daily.
- **Managed Cloud (RDS / Azure):** Enable automated daily snapshots (30-day retention) + Point-In-Time Recovery (PITR).

### Monthly Restore Drill (Mandatory Before Production)
```bash
# Restore a custom-format dump into an isolated verification database
createdb -U upipay upipay_restore_drill
pg_restore -U upipay -d upipay_restore_drill --no-owner ./backups/upipay_YYYYMMDDTHHMMSSZ.dump
psql -U upipay -d upipay_restore_drill -c "SELECT count(*) FROM payments;"
dropdb -U upipay upipay_restore_drill
```

---

## 5. Monitoring, Logging & Alerting

- **Structured JSON Logs:** Emitted to stdout by `app/core/logging_config.py` with `request_id` correlation and automatic redaction of Bearer tokens, Razorpay secrets, passwords, OTPs, and UPI PINs. Forward stdout to CloudWatch Logs / Azure Monitor / ELK.
- **Prometheus & Grafana:** Configured in [docker-compose.yml](../docker-compose.yml) and [infra/monitoring/](../infra/monitoring/prometheus.yml).
- **Recommended Production Alerts:**
  1. `HTTP 5xx rate > 1%` for 5 minutes.
  2. `upi_webhooks_received_total{outcome="invalid_signature"} > 5` in 5 minutes (potential webhook tampering or misconfigured secret).
  3. `upi_auth_events_total{outcome="locked"} > 10` in 10 minutes (credential stuffing / brute-force alert).
  4. Backend `/ready` probe failure or P95 latency > `1.5s`.
