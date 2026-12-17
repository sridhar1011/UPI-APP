import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  IndianRupee,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  Users,
} from "lucide-react";
import { api, extractApiError, formatINR } from "../api/client";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { AdminUser, AuditLog, DashboardStats, PaginatedResponse, Payment, UserRole } from "../types";

type AdminTab = "overview" | "payments" | "users" | "audit";

export function AdminDashboardPage() {
  const { user: currentUser } = useAuth();
  const isAdmin = currentUser?.role === "admin";

  const [tab, setTab] = useState<AdminTab>("overview");
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [paymentSearch, setPaymentSearch] = useState("");
  const [paymentStatus, setPaymentStatus] = useState("");
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [userSearch, setUserSearch] = useState("");
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [auditAction, setAuditAction] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Refund modal state
  const [refundTarget, setRefundTarget] = useState<Payment | null>(null);
  const [refundAmount, setRefundAmount] = useState("");
  const [refundReason, setRefundReason] = useState("");
  const [refunding, setRefunding] = useState(false);

  const loadOverview = useCallback(async () => {
    try {
      const res = await api.get<DashboardStats>("/admin/dashboard");
      setStats(res.data);
    } catch (err) {
      setError(extractApiError(err, "Failed to load admin analytics"));
    }
  }, []);

  const loadPayments = useCallback(async () => {
    try {
      const params = new URLSearchParams({ page: "1", page_size: "30" });
      if (paymentSearch.trim()) params.set("q", paymentSearch.trim());
      if (paymentStatus) params.set("status", paymentStatus);
      const res = await api.get<PaginatedResponse<Payment>>(`/admin/payments?${params.toString()}`);
      setPayments(res.data.items);
    } catch (err) {
      setError(extractApiError(err, "Failed to search payments"));
    }
  }, [paymentSearch, paymentStatus]);

  const loadUsers = useCallback(async () => {
    try {
      const params = new URLSearchParams({ page: "1", page_size: "30" });
      if (userSearch.trim()) params.set("q", userSearch.trim());
      const res = await api.get<PaginatedResponse<AdminUser>>(`/admin/users?${params.toString()}`);
      setUsers(res.data.items);
    } catch (err) {
      setError(extractApiError(err, "Failed to load users"));
    }
  }, [userSearch]);

  const loadAuditLogs = useCallback(async () => {
    try {
      const params = new URLSearchParams({ page: "1", page_size: "40" });
      if (auditAction.trim()) params.set("action", auditAction.trim());
      const res = await api.get<PaginatedResponse<AuditLog>>(`/admin/audit-logs?${params.toString()}`);
      setAuditLogs(res.data.items);
    } catch (err) {
      setError(extractApiError(err, "Failed to load audit logs"));
    }
  }, [auditAction]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (tab === "payments") loadPayments();
    if (tab === "users") loadUsers();
    if (tab === "audit") loadAuditLogs();
  }, [tab, loadPayments, loadUsers, loadAuditLogs]);

  async function handleSyncPayment(paymentId: string) {
    setError("");
    setNotice("");
    try {
      await api.post(`/payments/${paymentId}/sync`);
      setNotice("Reconciled payment status directly with Razorpay.");
      loadPayments();
      loadOverview();
    } catch (err) {
      setError(extractApiError(err, "Sync failed"));
    }
  }

  async function handleRefundSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!refundTarget) return;
    setRefunding(true);
    setError("");
    setNotice("");
    try {
      await api.post(
        `/payments/${refundTarget.id}/refund`,
        {
          amount_rupees: refundAmount ? Number(refundAmount) : null,
          reason: refundReason,
          speed: "optimum",
        },
        { headers: { "Idempotency-Key": crypto.randomUUID() } }
      );
      setNotice(`Refund initiated for ${refundTarget.provider_reference}.`);
      setRefundTarget(null);
      setRefundAmount("");
      setRefundReason("");
      loadPayments();
      loadOverview();
    } catch (err) {
      setError(extractApiError(err, "Refund failed"));
    } finally {
      setRefunding(false);
    }
  }

  async function handleUpdateUser(target: AdminUser, updates: { role?: UserRole; is_active?: boolean; unlock_account?: boolean }) {
    setError("");
    setNotice("");
    try {
      await api.patch(`/admin/users/${target.id}`, updates);
      setNotice(`Updated account ${target.email}.`);
      loadUsers();
    } catch (err) {
      setError(extractApiError(err, "User update failed"));
    }
  }

  const maxDailyVolume = stats
    ? Math.max(1, ...stats.daily_volume.map((d) => d.paid_amount_paise))
    : 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Admin Operations &amp; Analytics</h1>
          <p className="text-sm text-slate-500">
            Role: <strong className="uppercase">{currentUser?.role}</strong> · RBAC-protected payment monitoring,
            refunds, and audit logs.
          </p>
        </div>

        <div className="flex flex-wrap gap-1 rounded-lg border border-slate-200 bg-white p-1">
          {(
            [
              ["overview", "Analytics"],
              ["payments", "Payments & Refunds"],
              ["users", "Customers & RBAC"],
              ["audit", "Audit Logs"],
            ] as [AdminTab, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                tab === key ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
      {notice && <div className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{notice}</div>}

      {tab === "overview" && stats && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Net Collected"
              value={formatINR(stats.net_collected_paise)}
              subtext={`Gross: ${formatINR(stats.gross_collected_paise)}`}
              icon={<IndianRupee className="h-5 w-5" />}
            />
            <StatCard
              label="Total Refunded"
              value={formatINR(stats.total_refunded_paise)}
              subtext={`${stats.refunded_payments} refunded transactions`}
              icon={<RotateCcw className="h-5 w-5" />}
            />
            <StatCard
              label="Payments Breakdown"
              value={`${stats.paid_payments} / ${stats.total_payments}`}
              subtext={`${stats.pending_payments} pending · ${stats.failed_payments} failed · ${stats.expired_payments} expired`}
              icon={<Activity className="h-5 w-5" />}
            />
            <StatCard
              label="Registered Accounts"
              value={stats.total_users}
              subtext={`${stats.active_users} active · ${stats.verified_users} verified`}
              icon={<Users className="h-5 w-5" />}
            />
          </div>

          <div className="card">
            <h2 className="mb-4 text-base font-bold text-slate-900">14-Day Paid Collection Volume (INR)</h2>
            <div className="flex h-44 items-end gap-2 border-b border-slate-200 pb-2">
              {stats.daily_volume.map((point) => {
                const heightPct = Math.max(4, Math.round((point.paid_amount_paise / maxDailyVolume) * 100));
                return (
                  <div key={point.date} className="group flex flex-1 flex-col items-center justify-end gap-1">
                    <div
                      title={`${point.date}: ${formatINR(point.paid_amount_paise)} (${point.paid_count} paid)`}
                      style={{ height: `${heightPct}%` }}
                      className="w-full rounded-t bg-indigo-500 transition group-hover:bg-indigo-700"
                    />
                    <span className="hidden text-[10px] text-slate-400 sm:block">{point.date.slice(5)}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="card">
            <h2 className="mb-3 text-base font-bold text-slate-900">Recent Platform Payments</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Reference</th>
                    <th className="py-2 pr-4">Description</th>
                    <th className="py-2 pr-4">Amount</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {stats.recent_payments.map((p) => (
                    <tr key={p.id}>
                      <td className="py-2.5 pr-4 font-mono text-xs">{p.provider_reference}</td>
                      <td className="py-2.5 pr-4">{p.description}</td>
                      <td className="py-2.5 pr-4 font-semibold">{formatINR(p.amount_paise)}</td>
                      <td className="py-2.5 pr-4">
                        <StatusBadge status={p.status} />
                      </td>
                      <td className="py-2.5 text-xs text-slate-500">
                        {new Date(p.created_at).toLocaleString("en-IN")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === "payments" && (
        <div className="card space-y-4">
          <div className="flex flex-wrap gap-3">
            <div className="relative min-w-[220px] flex-1">
              <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <input
                className="input-field pl-9"
                placeholder="Search payment UUID, reference, plink ID, or email..."
                value={paymentSearch}
                onChange={(e) => setPaymentSearch(e.target.value)}
              />
            </div>
            <select
              className="input-field w-44"
              value={paymentStatus}
              onChange={(e) => setPaymentStatus(e.target.value)}
            >
              <option value="">All Statuses</option>
              <option value="created">Created</option>
              <option value="paid">Paid</option>
              <option value="failed">Failed</option>
              <option value="expired">Expired</option>
              <option value="partially_refunded">Partially Refunded</option>
              <option value="refunded">Refunded</option>
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">ID / Reference</th>
                  <th className="py-2 pr-4">Amount</th>
                  <th className="py-2 pr-4">Refunded</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.map((p) => {
                  const canRefund = isAdmin && ["paid", "partially_refunded"].includes(p.status);
                  return (
                    <tr key={p.id}>
                      <td className="py-3 pr-4">
                        <p className="font-medium text-slate-900">{p.description}</p>
                        <p className="font-mono text-xs text-slate-400">
                          {p.provider_reference} · {p.provider_link_id || "no-link"}
                        </p>
                      </td>
                      <td className="py-3 pr-4 font-semibold">{formatINR(p.amount_paise)}</td>
                      <td className="py-3 pr-4 text-xs">{formatINR(p.refunded_paise)}</td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={p.status} />
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex gap-2">
                          {p.provider_link_id && (
                            <button
                              onClick={() => handleSyncPayment(p.id)}
                              className="btn-secondary py-1 text-xs"
                            >
                              <RefreshCw className="h-3.5 w-3.5" /> Sync
                            </button>
                          )}
                          {canRefund && (
                            <button
                              onClick={() => {
                                setRefundTarget(p);
                                setRefundAmount(String((p.amount_paise - p.refunded_paise) / 100));
                                setRefundReason("Customer requested refund");
                              }}
                              className="btn-danger py-1 text-xs"
                            >
                              <RotateCcw className="h-3.5 w-3.5" /> Refund
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "users" && (
        <div className="card space-y-4">
          <div className="relative max-w-md">
            <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              className="input-field pl-9"
              placeholder="Search users by email, name, or business..."
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">User</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2 pr-4">State</th>
                  <th className="py-2 text-right">Controls</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-3 pr-4">
                      <p className="font-medium text-slate-900">{u.full_name}</p>
                      <p className="text-xs text-slate-500">{u.email}</p>
                    </td>
                    <td className="py-3 pr-4">
                      {isAdmin && u.id !== currentUser?.id ? (
                        <select
                          className="rounded border border-slate-300 px-2 py-1 text-xs font-semibold"
                          value={u.role}
                          onChange={(e) => handleUpdateUser(u, { role: e.target.value as UserRole })}
                        >
                          <option value="customer">customer</option>
                          <option value="support">support</option>
                          <option value="admin">admin</option>
                        </select>
                      ) : (
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold uppercase">{u.role}</span>
                      )}
                    </td>
                    <td className="py-3 pr-4 text-xs">
                      <span className={u.is_active ? "font-semibold text-emerald-700" : "font-semibold text-rose-700"}>
                        {u.is_active ? "Active" : "Disabled"}
                      </span>
                      {u.locked_until && <span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-amber-800">Locked</span>}
                    </td>
                    <td className="py-3 text-right">
                      {isAdmin && u.id !== currentUser?.id && (
                        <div className="inline-flex gap-2">
                          <button
                            onClick={() => handleUpdateUser(u, { is_active: !u.is_active })}
                            className="btn-secondary py-1 text-xs"
                          >
                            {u.is_active ? "Disable" : "Enable"}
                          </button>
                          {(u.locked_until || u.failed_login_attempts > 0) && (
                            <button
                              onClick={() => handleUpdateUser(u, { unlock_account: true })}
                              className="btn-secondary py-1 text-xs"
                            >
                              Unlock
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "audit" && (
        <div className="card space-y-4">
          <div className="flex items-center gap-3">
            <ShieldCheck className="h-5 w-5 text-indigo-600" />
            <input
              className="input-field max-w-sm"
              placeholder="Filter by action (e.g., refund, auth.login)"
              value={auditAction}
              onChange={(e) => setAuditAction(e.target.value)}
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 uppercase text-slate-500">
                  <th className="py-2 pr-4">Timestamp</th>
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Resource</th>
                  <th className="py-2 pr-4">IP</th>
                  <th className="py-2">Details (Redacted)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2.5 pr-4 whitespace-nowrap text-slate-500">
                      {new Date(log.created_at).toLocaleString("en-IN")}
                    </td>
                    <td className="py-2.5 pr-4 font-mono font-semibold text-slate-800">{log.action}</td>
                    <td className="py-2.5 pr-4">
                      {log.resource_type} {log.resource_id ? `(${log.resource_id.slice(0, 8)}...)` : ""}
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-slate-500">{log.ip_address || "-"}</td>
                    <td className="py-2.5 font-mono text-slate-600">{JSON.stringify(log.details)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {refundTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md card space-y-4">
            <h2 className="text-lg font-bold text-slate-900">Initiate Provider Refund</h2>
            <p className="text-xs text-slate-500">
              Payment Ref: <code className="font-mono">{refundTarget.provider_reference}</code> · Remaining refundable:{" "}
              <strong>{formatINR(refundTarget.amount_paise - refundTarget.refunded_paise)}</strong>
            </p>
            <form onSubmit={handleRefundSubmit} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Refund Amount (INR)</label>
                <input
                  type="number"
                  step="0.01"
                  min="1"
                  max={(refundTarget.amount_paise - refundTarget.refunded_paise) / 100}
                  required
                  className="input-field"
                  value={refundAmount}
                  onChange={(e) => setRefundAmount(e.target.value)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Audit Reason</label>
                <input
                  required
                  minLength={3}
                  maxLength={255}
                  className="input-field"
                  value={refundReason}
                  onChange={(e) => setRefundReason(e.target.value)}
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setRefundTarget(null)} className="btn-secondary">
                  Cancel
                </button>
                <button type="submit" disabled={refunding} className="btn-danger">
                  {refunding ? "Processing..." : "Confirm Refund"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
