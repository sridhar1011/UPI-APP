import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Loader2, ShieldCheck } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { PaymentDetail } from "../types";

export function CheckoutRedirectPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const paymentId = searchParams.get("payment_id");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!paymentId) {
      setError("Missing payment reference in callback URL.");
      return;
    }

    // Security guarantee: NEVER inspect razorpay_payment_link_status from query params.
    // Always reconcile directly against the authenticated backend & Razorpay API.
    let active = true;
    api
      .post<PaymentDetail>(`/payments/${paymentId}/sync`)
      .then((res) => {
        if (!active) return;
        const st = res.data.status;
        if (["paid", "partially_refunded", "refunded"].includes(st)) {
          navigate(`/payments/${paymentId}/success`, { replace: true });
        } else if (["failed", "expired", "cancelled", "creation_failed"].includes(st)) {
          navigate(`/payments/${paymentId}/failure`, { replace: true });
        } else {
          navigate(`/payments/${paymentId}/qr`, { replace: true });
        }
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Could not verify payment status with server."));
      });

    return () => {
      active = false;
    };
  }, [paymentId, navigate]);

  return (
    <div className="mx-auto max-w-md card text-center">
      {error ? (
        <div className="space-y-4">
          <p className="text-sm text-rose-700">{error}</p>
          <Link to="/transactions" className="btn-primary w-full justify-center">
            Go to Transaction History
          </Link>
        </div>
      ) : (
        <div className="space-y-3 py-6">
          <Loader2 className="mx-auto h-10 w-10 animate-spin text-indigo-600" />
          <h1 className="text-lg font-bold text-slate-900">Verifying Payment Status</h1>
          <p className="flex items-center justify-center gap-1.5 text-xs text-slate-500">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            Reconciling directly with payment provider API (ignoring browser query params)...
          </p>
        </div>
      )}
    </div>
  );
}
