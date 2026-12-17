import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Clock, IndianRupee, PlusCircle, QrCode } from "lucide-react";
import { api, extractApiError, formatINR } from "../api/client";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { PaginatedResponse, Payment } from "../types";

export function DashboardPage() {
  const { user } = useAuth();
  const [payments, setPayments] = useState<Payment[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [resendMsg, setResendMsg] = useState("");

  useEffect(() => {
    let active = true;
    api
      .get<PaginatedResponse<Payment>>("/payments/history?page=1&page_size=25")
      .then((res) => {
        if (active) {
          setPayments(res.data.items);
          setTotalCount(res.data.total);
        }
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load dashboard data"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleResendVerification() {
    if (!user) return;
    try {
      const res = await api.post<{ message: string }>("/auth/resend-verification", { email: user.email });
      setResendMsg(res.data.message);
    } catch (err) {
      setResendMsg(extractApiError(err));
    }
  }

  const paidPayments = payments.filter((p) => ["paid", "partially_refunded", "refunded"].includes(p.status));
  const pendingPayments = payments.filter((p) => ["created", "pending", "partially_paid"].includes(p.status));
  const collectedPaise = paidPayments.reduce((sum, p) => sum + p.amount_paise - p.refunded_paise, 0);

  return (
    <div className="space-y-6">
      {user && !user.is_email_verified && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>Your email address is not verified yet. Check your verification link or resend it.</span>
          </div>
          <div className="flex items-center gap-3">
            {resendMsg && <span className="text-xs font-medium">{resendMsg}</span>}
            <button onClick={handleResendVerification} className="btn-secondary py-1.5 text-xs">
              Resend Verification
            </button>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Welcome back, {user?.full_name}</h1>
          <p className="text-sm text-slate-500">
            {user?.business_name ? `${user.business_name} · ` : ""}Manage INR UPI payment links and track verified
            settlements.
          </p>
        </div>
        <Link to="/payments/new" className="btn-primary">
          <PlusCircle className="h-4 w-4" /> Create Payment Request
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label="Net Collected (Recent)"
          value={formatINR(collectedPaise)}
          subtext={`Across ${paidPayments.length} paid requests`}
          icon={<IndianRupee className="h-5 w-5" />}
        />
        <StatCard
          label="Total Payment Links"
          value={totalCount}
          subtext={`${pendingPayments.length} awaiting payment`}
          icon={<Clock className="h-5 w-5" />}
        />
        <StatCard
          label="Verified Payments"
          value={paidPayments.length}
          subtext="Webhook & API reconciled"
          icon={<CheckCircle2 className="h-5 w-5" />}
        />
      </div>

      <div className="card">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-bold text-slate-900">Recent Payment Requests</h2>
          <Link to="/transactions" className="text-sm font-semibold text-indigo-600 hover:underline">
            View all transactions
          </Link>
        </div>

        {error && <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}

        {loading ? (
          <p className="py-8 text-center text-sm text-slate-500">Loading recent transactions...</p>
        ) : payments.length === 0 ? (
          <div className="py-10 text-center">
            <QrCode className="mx-auto h-10 w-10 text-slate-300" />
            <p className="mt-2 text-sm text-slate-600">No payment links created yet.</p>
            <Link to="/payments/new" className="btn-primary mt-4">
              Generate your first UPI link
            </Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-3 pr-4">Description</th>
                  <th className="py-3 pr-4">Amount</th>
                  <th className="py-3 pr-4">Status</th>
                  <th className="py-3 pr-4">Created</th>
                  <th className="py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.slice(0, 8).map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="py-3 pr-4">
                      <p className="font-medium text-slate-900">{p.description}</p>
                      <p className="font-mono text-xs text-slate-400">{p.provider_reference}</p>
                    </td>
                    <td className="py-3 pr-4 font-semibold text-slate-900">{formatINR(p.amount_paise)}</td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={p.status} />
                    </td>
                    <td className="py-3 pr-4 text-xs text-slate-500">
                      {new Date(p.created_at).toLocaleString("en-IN")}
                    </td>
                    <td className="py-3 text-right">
                      <Link
                        to={
                          p.status === "paid" || p.status === "refunded" || p.status === "partially_refunded"
                            ? `/payments/${p.id}/success`
                            : ["failed", "expired", "cancelled", "creation_failed"].includes(p.status)
                              ? `/payments/${p.id}/failure`
                              : `/payments/${p.id}/qr`
                        }
                        className="text-xs font-semibold text-indigo-600 hover:underline"
                      >
                        Open Details
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
