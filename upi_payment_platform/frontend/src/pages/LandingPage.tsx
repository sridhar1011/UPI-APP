import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Lock, QrCode, RefreshCcw, ShieldAlert, Smartphone } from "lucide-react";
import { useAuth } from "../context/AuthContext";

export function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="space-y-16">
      {/* Hero */}
      <section className="overflow-hidden rounded-2xl bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 px-6 py-14 text-white shadow-xl sm:px-12 sm:py-20">
        <div className="grid items-center gap-10 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full bg-indigo-500/20 px-3 py-1 text-xs font-semibold text-indigo-200 ring-1 ring-indigo-400/30">
              <Lock className="h-3.5 w-3.5" /> Authorized Payment Provider Architecture
            </span>
            <h1 className="mt-4 text-3xl font-extrabold tracking-tight sm:text-5xl">
              Accept UPI Payments via Verified Links &amp; Dynamic QR
            </h1>
            <p className="mt-4 text-base text-slate-300 sm:text-lg">
              Generate INR payment links and dynamic QR codes backed by Razorpay&apos;s official Payment Links API.
              Customers pay seamlessly using Google Pay, PhonePe, Paytm, BHIM, or any UPI app.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              {user ? (
                <Link to="/dashboard" className="btn-primary bg-indigo-500 px-6 py-3 text-base hover:bg-indigo-400">
                  Go to Dashboard <ArrowRight className="h-4 w-4" />
                </Link>
              ) : (
                <>
                  <Link to="/register" className="btn-primary bg-indigo-500 px-6 py-3 text-base hover:bg-indigo-400">
                    Create Merchant Account <ArrowRight className="h-4 w-4" />
                  </Link>
                  <Link
                    to="/login"
                    className="btn-secondary border-slate-600 bg-slate-800/80 px-6 py-3 text-base text-white hover:bg-slate-700"
                  >
                    Sign In
                  </Link>
                </>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-white/10 bg-white/5 p-6 backdrop-blur">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-indigo-300">Supported UPI Apps</h2>
            <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
              {["Google Pay (GPay)", "PhonePe", "Paytm UPI", "BHIM UPI", "Amazon Pay UPI", "Bank UPI Apps"].map((app) => (
                <div key={app} className="flex items-center gap-2 rounded-lg bg-white/5 px-3 py-2.5 text-slate-200">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  <span>{app}</span>
                </div>
              ))}
            </div>
            <div className="mt-5 rounded-lg border border-amber-400/30 bg-amber-500/10 p-3 text-xs text-amber-100">
              <strong className="font-semibold">Zero Credential Storage:</strong> All UPI PINs, OTPs, and bank
              authorizations occur solely inside the customer&apos;s UPI app and NPCI-certified provider checkout.
            </div>
          </div>
        </div>
      </section>

      {/* Capabilities */}
      <section className="grid gap-6 md:grid-cols-3">
        <div className="card">
          <div className="mb-3 inline-flex rounded-lg bg-indigo-50 p-2.5 text-indigo-600">
            <QrCode className="h-6 w-6" />
          </div>
          <h3 className="text-lg font-bold text-slate-900">Instant Links &amp; QR Codes</h3>
          <p className="mt-2 text-sm text-slate-600">
            Create idempotent INR payment links with optional expiry, customer prefill, and scannable QR codes ready for
            WhatsApp, email, or point-of-sale counters.
          </p>
        </div>

        <div className="card">
          <div className="mb-3 inline-flex rounded-lg bg-emerald-50 p-2.5 text-emerald-600">
            <Smartphone className="h-6 w-6" />
          </div>
          <h3 className="text-lg font-bold text-slate-900">Webhook-Verified Status</h3>
          <p className="mt-2 text-sm text-slate-600">
            Every transaction status is verified using HMAC-SHA256 webhook signatures, deduplicated event IDs, and
            server-side provider reconciliation—never browser redirects.
          </p>
        </div>

        <div className="card">
          <div className="mb-3 inline-flex rounded-lg bg-purple-50 p-2.5 text-purple-600">
            <RefreshCcw className="h-6 w-6" />
          </div>
          <h3 className="text-lg font-bold text-slate-900">PDF Receipts &amp; Admin Refunds</h3>
          <p className="mt-2 text-sm text-slate-600">
            Download tamper-evident PDF receipts for completed payments and manage partial or full refunds with complete
            RBAC and immutable audit logging.
          </p>
        </div>
      </section>

      {/* Regulatory notice */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div className="text-sm text-slate-600">
            <h3 className="font-semibold text-slate-900">Regulatory &amp; Compliance Boundary</h3>
            <p className="mt-1">
              This platform operates strictly as a merchant payment-link integration via an RBI-authorized Payment
              Aggregator (Razorpay). It does not claim direct NPCI UPI connectivity or independent TPAP status. Merchant
              KYC, provider onboarding, and VAPT audit sign-off are required before enabling live-mode keys.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
