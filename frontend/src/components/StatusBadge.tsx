"use client";

const STATUS_STYLES: Record<string, string> = {
  prepared: "bg-slate-100 text-slate-700 border-slate-200",
  waiting_for_approval: "bg-amber-50 text-amber-800 border-amber-200",
  approved: "bg-indigo-50 text-indigo-700 border-indigo-200",
  submitted: "bg-emerald-50 text-emerald-700 border-emerald-200",
  manual_action_required: "bg-blue-50 text-blue-700 border-blue-200",
  submission_failed: "bg-red-50 text-red-700 border-red-200",
  interview_invitation: "bg-purple-50 text-purple-700 border-purple-200",
  rejected: "bg-rose-50 text-rose-700 border-rose-200",
  withdrawn: "bg-slate-100 text-slate-600 border-slate-200",
  offer_received: "bg-green-100 text-green-800 border-green-300",
  connected: "bg-emerald-50 text-emerald-700 border-emerald-200",
  public_discovery_only: "bg-blue-50 text-blue-700 border-blue-200",
  requires_credentials: "bg-amber-50 text-amber-700 border-amber-200",
  manual_workflow: "bg-slate-100 text-slate-700 border-slate-200",
};

export function StatusBadge({ status }: { status: string }) {
  const style = STATUS_STYLES[status] || "bg-slate-100 text-slate-700 border-slate-200";
  const label = status.replace(/_/g, " ");
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${style}`}>
      {label}
    </span>
  );
}
