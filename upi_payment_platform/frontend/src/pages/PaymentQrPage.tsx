import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Check, Copy, ExternalLink, RefreshCw, ShieldCheck } from "lucide-react";
import { api, extractApiError, formatINR } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { PaymentDetail } from "../types";

export function PaymentQrPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [payment, setPayment] = useState<PaymentDetail | null>(null);
  const [qrObjectUrl, setQrObjectUrl] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");

  const handleStatusRedirect = useCallback(
    (data: PaymentDetail) => {
      if (["paid", "partially_refunded", "refunded"].includes(data.status)) {
        navigate(`/payments/${data.id}/success`, { replace: true });
      } else if (["failed", "expired", "cancelled", "creation_failed"].includes(data.status)) {
        navigate(`/payments/${data.id}/failure`, { replace: true });
      }
    },
    [navigate]
  );

  const fetchPayment = useCallback(async () => {
    if (!id) return;
    try {
      const res = await api.get<PaymentDetail>(`/payments/${id}`);
      setPayment(res.data);
      handleStatusRedirect(res.data);
    } catch (err) {
      setError(extractApiError(err, "Unable to load payment details"));
    }
  }, [id, handleStatusRedirect]);

  useEffect(() => {
    fetchPayment();
  }, [fetchPayment]);

  useEffect(() => {
    if (!id || !payment?.payment_url) return;
    let revoked = false;
    let createdUrl: string | null = null;
    api
      .get(`/payments/${id}/qr`, { responseType: "blob" })
      .then((res) => {
        if (!revoked) {
          createdUrl = URL.createObjectURL(res.data);
          setQrObjectUrl(createdUrl);
        }
      })
      .catch(() => {});
    return () => {
      revoked = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [id, payment?.payment_url]);

  // Poll verified status every 6 seconds while awaiting payment
  useEffect(() => {
    if (!payment || !["created", "pending", "partially_paid"].includes(payment.status)) return;
    const timer = window.setInterval(fetchPayment, 6000);
    return () => window.clearInterval(timer);
  }, [payment, fetchPayment]);

  async function handleSyncFromProvider() {
    if (!id) return;
    setSyncing(true);
    setError("");
    try {
      const res = await api.post<PaymentDetail>(`/payments/${id}/sync`);
      setPayment(res.data);
      handleStatusRedirect(res.data);
    } catch (err) {
      setError(extractApiError(err, "Provider status sync failed"));
    } finally {
      setSyncing(false);
    }
  }

  function handleCopyLink() {
    if (!payment?.payment_url) return;
    navigator.clipboard.writeText(payment.payment_url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  if (!payment && !error) {
    return <p className="py-12 text-center text-sm text-slate-500">Loading payment request...</p>;
  }

  if (error && !payment) {
    return (
      <div className="mx-auto max-w-lg card text-center">
        <p className="text-sm text-rose-700">{error}</p>
        <Link to="/dashboard" className="btn-secondary mt-4">
          Back to Dashboard
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="card grid gap-8 md:grid-cols-2">
        <div className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-slate-50 p-6">
          {qrObjectUrl ? (
            <img src={qrObjectUrl} alt="UPI Payment QR Code" className="h-56 w-56 rounded-lg bg-white p-2 shadow" />
          ) : (
            <div className="flex h-56 w-56 items-center justify-center rounded-lg bg-white text-xs text-slate-400">
              Generating QR...
            </div>
          )}
          <p className="mt-3 text-center text-xs text-slate-500">
            Scan to open hosted checkout in Google Pay, PhonePe, Paytm, or BHIM.
          </p>
        </div>

        <div className="flex flex-col justify-between space-y-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">Payment Request</span>
              {payment && <StatusBadge status={payment.status} />}
            </div>
            <p className="mt-2 text-3xl font-extrabold text-slate-900">
              {payment ? formatINR(payment.amount_paise) : ""}
            </p>
            <p className="mt-1 text-sm text-slate-700">{payment?.description}</p>
            <p className="mt-2 font-mono text-xs text-slate-400">Ref: {payment?.provider_reference}</p>
          </div>

          {error && <div className="rounded-lg bg-rose-50 p-2.5 text-xs text-rose-700">{error}</div>}

          <div className="space-y-2.5">
            {payment?.payment_url && (
              <a
                href={payment.payment_url}
                target="_blank"
                rel="noreferrer"
                className="btn-primary w-full justify-center"
              >
                Open Hosted UPI Checkout <ExternalLink className="h-4 w-4" />
              </a>
            )}
            <button onClick={handleCopyLink} className="btn-secondary w-full justify-center">
              {copied ? <Check className="h-4 w-4 text-emerald-600" /> : <Copy className="h-4 w-4" />}
              {copied ? "Payment Link Copied!" : "Copy Payment Link"}
            </button>
            <button onClick={handleSyncFromProvider} disabled={syncing} className="btn-secondary w-full justify-center">
              <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
              {syncing ? "Reconciling with Razorpay..." : "Check Verified Status"}
            </button>
          </div>

          <div className="flex items-center gap-2 rounded-lg bg-indigo-50 p-3 text-xs text-indigo-800">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            <span>Status updates automatically via signed provider webhook or server reconciliation.</span>
          </div>
        </div>
      </div>

      {payment && payment.events.length > 0 && (
        <div className="card">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500">Provider Event Timeline</h2>
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {payment.events.map((ev) => (
              <li key={ev.id} className="flex items-center justify-between py-2.5">
                <div>
                  <span className="font-semibold text-slate-800">{ev.event_type}</span>
                  <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500">{ev.source}</span>
                </div>
                <span className="text-xs text-slate-500">{new Date(ev.received_at).toLocaleString("en-IN")}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
