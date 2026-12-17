import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Search } from "lucide-react";
import { api, extractApiError, formatINR } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { PaginatedResponse, Payment } from "../types";

export function TransactionHistoryPage() {
  const [items, setItems] = useState<Payment[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "15" });
      if (search.trim()) params.set("q", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      const res = await api.get<PaginatedResponse<Payment>>(`/payments/history?${params.toString()}`);
      setItems(res.data.items);
      setTotal(res.data.total);
    } catch (err) {
      setError(extractApiError(err, "Failed to load transaction history"));
    } finally {
      setLoading(false);
    }
  }, [page, search, statusFilter]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  async function downloadReceipt(payment: Payment) {
    try {
      const res = await api.get(`/payments/${payment.id}/receipt`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `receipt-${payment.provider_reference}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(extractApiError(err));
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / 15));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Transaction History</h1>
          <p className="text-sm text-slate-500">Search and inspect all INR payment requests ({total} total)</p>
        </div>
        <Link to="/payments/new" className="btn-primary">
          New Payment Link
        </Link>
      </div>

      <div className="card space-y-4">
        <div className="flex flex-wrap gap-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              className="input-field pl-9"
              placeholder="Search description, reference, or plink ID..."
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
            />
          </div>
          <select
            className="input-field w-48"
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
          >
            <option value="">All Statuses</option>
            <option value="created">Created</option>
            <option value="paid">Paid</option>
            <option value="failed">Failed</option>
            <option value="expired">Expired</option>
            <option value="cancelled">Cancelled</option>
            <option value="partially_refunded">Partially Refunded</option>
            <option value="refunded">Refunded</option>
          </select>
        </div>

        {error && <div className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-3 pr-4">Reference / Description</th>
                <th className="py-3 pr-4">Amount</th>
                <th className="py-3 pr-4">Status</th>
                <th className="py-3 pr-4">Created</th>
                <th className="py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-500">
                    Loading transactions...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-8 text-center text-slate-500">
                    No matching transactions found.
                  </td>
                </tr>
              ) : (
                items.map((p) => {
                  const isPaid = ["paid", "partially_refunded", "refunded"].includes(p.status);
                  const isFailed = ["failed", "expired", "cancelled", "creation_failed"].includes(p.status);
                  return (
                    <tr key={p.id} className="hover:bg-slate-50">
                      <td className="py-3 pr-4">
                        <p className="font-medium text-slate-900">{p.description}</p>
                        <p className="font-mono text-xs text-slate-400">
                          {p.provider_reference} {p.provider_link_id ? `· ${p.provider_link_id}` : ""}
                        </p>
                      </td>
                      <td className="py-3 pr-4 font-semibold text-slate-900">{formatINR(p.amount_paise)}</td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={p.status} />
                      </td>
                      <td className="py-3 pr-4 text-xs text-slate-500">
                        {new Date(p.created_at).toLocaleString("en-IN")}
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex items-center gap-3">
                          <Link
                            to={
                              isPaid
                                ? `/payments/${p.id}/success`
                                : isFailed
                                  ? `/payments/${p.id}/failure`
                                  : `/payments/${p.id}/qr`
                            }
                            className="text-xs font-semibold text-indigo-600 hover:underline"
                          >
                            View
                          </Link>
                          {isPaid && (
                            <button
                              onClick={() => downloadReceipt(p)}
                              className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 hover:underline"
                            >
                              <Download className="h-3.5 w-3.5" /> Receipt
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 pt-4 text-xs text-slate-600">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="btn-secondary py-1.5 text-xs">
              Previous
            </button>
            <button
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="btn-secondary py-1.5 text-xs"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
