import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CheckCircle2, Download, PlusCircle } from "lucide-react";
import { api, extractApiError, formatINR } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { PaymentDetail } from "../types";

export function PaymentSuccessPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [payment, setPayment] = useState<PaymentDetail | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) return;
    api
      .get<PaymentDetail>(`/payments/${id}`)
      .then((res) => {
        if (!["paid", "partially_refunded", "refunded"].includes(res.data.status)) {
          navigate(`/payments/${id}/qr`, { replace: true });
          return;
        }
        setPayment(res.data);
      })
      .catch((err) => setError(extractApiError(err, "Failed to load payment receipt details")));
  }, [id, navigate]);

  async function handleDownloadReceipt() {
    if (!payment) return;
    setDownloading(true);
    try {
      const res = await api.get(`/payments/${payment.id}/receipt`, { responseType: "blob" });
      const blobUrl = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = `receipt-${payment.provider_reference}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(blobUrl);
    } catch (err) {
      setError(extractApiError(err, "Unable to download receipt PDF"));
    } finally {
      setDownloading(false);
    }
  }

  if (!payment) {
    return (
      <div className="mx-auto max-w-md card text-center">
        {error ? <p className="text-sm text-rose-700">{error}</p> : <p className="text-sm text-slate-500">Loading...</p>}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl card space-y-6">
      <div className="text-center">
        <CheckCircle2 className="mx-auto h-14 w-14 text-emerald-600" />
        <h1 className="mt-3 text-2xl font-bold text-slate-900">Payment Confirmed</h1>
        <p className="mt-1 text-sm text-slate-500">Verified by payment provider webhook/reconciliation.</p>
      </div>

      {error && <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}

      <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-slate-50 px-4 text-sm">
        <div className="flex justify-between py-3">
          <span className="text-slate-500">Amount Paid</span>
          <span className="font-bold text-slate-900">{formatINR(payment.amount_paise)}</span>
        </div>
        {payment.refunded_paise > 0 && (
          <div className="flex justify-between py-3">
            <span className="text-slate-500">Refunded</span>
            <span className="font-semibold text-purple-700">{formatINR(payment.refunded_paise)}</span>
          </div>
        )}
        <div className="flex justify-between py-3">
          <span className="text-slate-500">Status</span>
          <StatusBadge status={payment.status} />
        </div>
        <div className="flex justify-between py-3">
          <span className="text-slate-500">Description</span>
          <span className="font-medium text-slate-900">{payment.description}</span>
        </div>
        <div className="flex justify-between py-3">
          <span className="text-slate-500">Provider Payment ID</span>
          <span className="font-mono text-xs text-slate-700">{payment.provider_payment_id || "-"}</span>
        </div>
        <div className="flex justify-between py-3">
          <span className="text-slate-500">Reference</span>
          <span className="font-mono text-xs text-slate-700">{payment.provider_reference}</span>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <button onClick={handleDownloadReceipt} disabled={downloading} className="btn-primary flex-1 justify-center">
          <Download className="h-4 w-4" />
          {downloading ? "Preparing PDF..." : "Download PDF Receipt"}
        </button>
        <Link to="/payments/new" className="btn-secondary flex-1 justify-center">
          <PlusCircle className="h-4 w-4" /> Create New Link
        </Link>
      </div>
    </div>
  );
}
