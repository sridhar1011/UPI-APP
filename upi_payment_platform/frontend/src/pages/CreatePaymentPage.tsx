import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { QrCode, ShieldCheck } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { Payment } from "../types";

export function CreatePaymentPage() {
  const navigate = useNavigate();
  const [amountRupees, setAmountRupees] = useState("500");
  const [description, setDescription] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerEmail, setCustomerEmail] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [upiOnly, setUpiOnly] = useState(false);
  const [generateProviderQr, setGenerateProviderQr] = useState(true);
  const [expiresMinutes, setExpiresMinutes] = useState("60");
  const [idempotencyKey] = useState(() => crypto.randomUUID());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await api.post<Payment>(
        "/payments/create-link",
        {
          amount_rupees: Number(amountRupees),
          description,
          customer_name: customerName || null,
          customer_email: customerEmail || null,
          customer_phone: customerPhone || null,
          upi_only: upiOnly,
          generate_provider_qr: generateProviderQr,
          expires_in_minutes: expiresMinutes ? Number(expiresMinutes) : null,
        },
        {
          headers: { "Idempotency-Key": idempotencyKey },
        }
      );
      navigate(`/payments/${res.data.id}/qr`);
    } catch (err) {
      setError(extractApiError(err, "Unable to create payment link"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Create UPI Payment Request</h1>
        <p className="text-sm text-slate-500">
          Generates a hosted INR Razorpay payment link &amp; scannable QR code protected by idempotency keys.
        </p>
      </div>

      <div className="card">
        {error && <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}

        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">Amount (INR ₹)</label>
              <input
                type="number"
                step="0.01"
                min="1"
                max="100000"
                required
                className="input-field font-semibold"
                value={amountRupees}
                onChange={(e) => setAmountRupees(e.target.value)}
              />
              <p className="mt-1 text-xs text-slate-500">Supports ₹1.00 up to ₹1,00,000.00 (UPI transaction cap)</p>
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">Expiry Window (Minutes)</label>
              <select
                className="input-field"
                value={expiresMinutes}
                onChange={(e) => setExpiresMinutes(e.target.value)}
              >
                <option value="30">30 minutes</option>
                <option value="60">1 hour</option>
                <option value="1440">24 hours</option>
                <option value="10080">7 days</option>
                <option value="">No expiry</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">Payment Description</label>
            <input
              required
              minLength={3}
              maxLength={250}
              className="input-field"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Invoice #INV-2026-104 — Consulting retainer"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Payer Name (Optional)</label>
              <input
                className="input-field"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                placeholder="Rohan Verma"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Payer Email (Optional)</label>
              <input
                type="email"
                className="input-field"
                value={customerEmail}
                onChange={(e) => setCustomerEmail(e.target.value)}
                placeholder="payer@example.com"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Payer Mobile (Optional)</label>
              <input
                className="input-field"
                value={customerPhone}
                onChange={(e) => setCustomerPhone(e.target.value)}
                placeholder="9876543210"
              />
            </div>
          </div>

          <div className="space-y-2 rounded-lg bg-slate-50 p-4">
            <label className="flex items-start gap-2.5 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={upiOnly}
                onChange={(e) => setUpiOnly(e.target.checked)}
                className="mt-0.5 rounded border-slate-300 text-indigo-600"
              />
              <span>
                <strong>UPI-Only Intent Mode</strong> (best for mobile apps: Google Pay, PhonePe, Paytm, BHIM). Leave
                unchecked for Razorpay Standard Hosted Checkout (desktop UPI QR + mobile apps).
              </span>
            </label>
            <label className="flex items-start gap-2.5 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={generateProviderQr}
                onChange={(e) => setGenerateProviderQr(e.target.checked)}
                className="mt-0.5 rounded border-slate-300 text-indigo-600"
              />
              <span>Request dedicated provider UPI QR when enabled on merchant account (falls back to link QR).</span>
            </label>
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 pt-4">
            <span className="flex items-center gap-1.5 text-xs text-slate-500">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              Idempotency Key: <code className="font-mono">{idempotencyKey.slice(0, 13)}...</code>
            </span>
            <button type="submit" disabled={loading} className="btn-primary">
              <QrCode className="h-4 w-4" />
              {loading ? "Generating Link..." : "Generate UPI Payment Link"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
