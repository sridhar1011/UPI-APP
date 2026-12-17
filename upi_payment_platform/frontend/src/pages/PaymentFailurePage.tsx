import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertCircle, PlusCircle, RefreshCw } from "lucide-react";
import { api, extractApiError, formatINR } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { PaymentDetail } from "../types";

export function PaymentFailurePage() {
  const { id } = useParams<{ id: string }>();
  const [payment, setPayment] = useState<PaymentDetail | null>(null);
  const [error, setError] = useState("");
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    if (!id) return;
    api
      .get<PaymentDetail>(`/payments/${id}`)
      .then((res) => setPayment(res.data))
      .catch((err) => setError(extractApiError(err, "Unable to load payment record")));
  }, [id]);

  async function handleRecheck() {
    if (!id) return;
    setSyncing(true);
    try {
      const res = await api.post<PaymentDetail>(`/payments/${id}/sync`);
      setPayment(res.data);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSyncing(false);
    }
  }

  return (
    <div className="mx-auto max-w-lg card space-y-6 text-center">
      <AlertCircle className="mx-auto h-14 w-14 text-rose-600" />
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Payment Not Completed</h1>
        <p className="mt-1 text-sm text-slate-600">
          {payment?.failure_reason || "This payment link failed, expired, or was cancelled before completion."}
        </p>
      </div>

      {error && <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}

      {payment && (
        <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4 text-left text-sm">
          <div className="flex justify-between">
            <span className="text-slate-500">Amount</span>
            <span className="font-semibold">{formatINR(payment.amount_paise)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Status</span>
            <StatusBadge status={payment.status} />
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Reference</span>
            <span className="font-mono text-xs">{payment.provider_reference}</span>
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <Link to="/payments/new" className="btn-primary flex-1 justify-center">
          <PlusCircle className="h-4 w-4" /> Create Fresh Link
        </Link>
        <button onClick={handleRecheck} disabled={syncing} className="btn-secondary flex-1 justify-center">
          <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} /> Re-check Status
        </button>
      </div>
    </div>
  );
}
