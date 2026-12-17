const STATUS_STYLES: Record<string, string> = {
  paid: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  processed: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  created: "bg-amber-50 text-amber-700 ring-amber-600/20",
  pending: "bg-amber-50 text-amber-700 ring-amber-600/20",
  partially_paid: "bg-sky-50 text-sky-700 ring-sky-600/20",
  partially_refunded: "bg-purple-50 text-purple-700 ring-purple-600/20",
  refunded: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  failed: "bg-rose-50 text-rose-700 ring-rose-600/20",
  creation_failed: "bg-rose-50 text-rose-700 ring-rose-600/20",
  expired: "bg-slate-100 text-slate-600 ring-slate-500/20",
  cancelled: "bg-slate-100 text-slate-600 ring-slate-500/20",
};

export function StatusBadge({ status }: { status: string }) {
  const key = status.toLowerCase();
  const style = STATUS_STYLES[key] || "bg-slate-100 text-slate-700 ring-slate-500/20";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ring-1 ring-inset ${style}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}
