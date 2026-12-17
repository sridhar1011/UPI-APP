# Regulatory, Compliance & Security Audit Checklist (India UPI)

> **CRITICAL BOUNDARY:**  
> This software is a **merchant payment-link orchestration application** integrating with an RBI-authorized Payment Aggregator (Razorpay). It does **not** operate as an NPCI UPI Third-Party Application Provider (TPAP), bank PSP, or Payment Aggregator (PA).

## 1. Regulatory & Provider Onboarding Requirements

Before switching Razorpay from **Test Mode** to **Live Mode**, the merchant organization must complete:

1. **Merchant KYC & KYB Onboarding:** Submit PAN, GSTIN, business incorporation certificates, bank settlement account details, and website/app privacy policy + refund policy to Razorpay (or chosen RBI-licensed PA).
2. **RBI Payment Aggregator / Merchant Guidelines:**
   - Ensure settlement accounts, refund SLAs, and customer grievance redressal contacts are published on the merchant's public website.
   - Maintain **India Data Residency**: Deploy PostgreSQL and backups inside Indian cloud regions (e.g., AWS `ap-south-1` Mumbai or Azure `Central India`) per RBI Payment System Data storage directives.
3. **Prohibition on Sensitive Payment Credentials:**
   - Never collect, transmit, proxy, or log **UPI PINs, bank OTPs, MPINs, netbanking passwords, or raw card numbers/CVVs**. All authentication occurs exclusively inside the user's UPI app / NPCI-certified PSP screen.
4. **Never Trust Client-Side Payment Status:**
   - Browser callback parameters (`razorpay_payment_link_status`) can be forged. Always confirm transaction finality exclusively via HMAC-SHA256 verified webhooks (`POST /api/v1/webhooks/razorpay`) or authenticated server-to-server reconciliation (`POST /api/v1/payments/{id}/sync`).

## 2. Pre-Production Security Audit Checklist

- [ ] **VAPT / Penetration Test:** Conduct independent Vulnerability Assessment and Penetration Testing (CERT-In empaneled auditor recommended for fintech production).
- [ ] **Secrets Rotation:** Replace all dev placeholders; enable 90-day rotation for `SECRET_KEY`, database credentials, and webhook secrets in Secrets Manager / Key Vault.
- [ ] **TLS Everywhere:** Enforce HTTPS (`TLS 1.2/1.3`, HSTS preload) on ALB/Nginx and SSL connections (`sslmode=require`) to PostgreSQL.
- [ ] **Database Encryption & Backups:** Enable KMS encryption at rest on RDS/EBS volumes and test restore drills monthly.
- [ ] **Admin Account Hardening:** Enforce MFA/SSO on cloud/provider dashboards and restrict `/admin` access + `/metrics` endpoint by VPN/IP allowlist where applicable.
- [ ] **Log Retention & PII Redaction:** Verify log aggregation retains immutable audit trails while masking PII/tokens per DPDPA (Digital Personal Data Protection Act) and internal retention policies.
