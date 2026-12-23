"use client";

import { useEffect, useState } from "react";
import { Download, ExternalLink, Search } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";
import type { Application, ApplicationSummary } from "@/lib/types";

const STATUS_OPTIONS = [
  "prepared",
  "waiting_for_approval",
  "approved",
  "submitted",
  "manual_action_required",
  "submission_failed",
  "interview_invitation",
  "rejected",
  "withdrawn",
  "offer_received",
];

export default function TrackerPage() {
  const [apps, setApps] = useState<Application[]>([]);
  const [summary, setSummary] = useState<ApplicationSummary | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    const [data, sum] = await Promise.all([
      api.listTracking(statusFilter || undefined, search || undefined),
      api.getApplicationSummary(),
    ]);
    setApps(data);
    setSummary(sum);
  };

  useEffect(() => {
    load().catch((e) => setError(e instanceof Error ? e.message : "Failed to load tracker."));
  }, [statusFilter]);

  const handleStatusChange = async (appId: string, newStatus: string) => {
    setError("");
    try {
      await api.updateApplicationStatus(appId, { status: newStatus });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status.");
    }
  };

  const handleExportCsv = () => {
    const escapeCell = (val: unknown) => {
      const s = String(val ?? "");
      return `"${s.replace(/"/g, '""')}"`;
    };
    const headers = ["Title", "Company", "Location", "Source", "Match %", "Status", "Reference", "Job URL", "Submitted At"];
    const rows = apps.map((a) => [
      a.job?.title || "",
      a.job?.company || "",
      a.job?.location || "",
      a.job?.source || "",
      a.match_score ?? "",
      a.status,
      a.submission_reference || "",
      a.job?.job_url || "",
      a.submitted_at || "",
    ]);
    const csv = [headers, ...rows].map((row) => row.map(escapeCell).join(",")).join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `applypilot-applications-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Application Tracker</h1>
          <p className="mt-1 text-sm text-slate-600">
            Monitor every application from preparation through interviews and offers.
          </p>
        </div>
        <button type="button" onClick={handleExportCsv} disabled={apps.length === 0} className="btn-secondary">
          <Download className="h-4 w-4" /> Export CSV
        </button>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      {summary && (
        <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-5">
          <div className="card p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Applied (Submitted)</p>
            <p className="mt-1 text-2xl font-bold text-emerald-700">{summary.submitted_count}</p>
          </div>
          <div className="card p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Manual Ready</p>
            <p className="mt-1 text-2xl font-bold text-blue-700">{summary.manual_action_count}</p>
          </div>
          <div className="card p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Pending Approval</p>
            <p className="mt-1 text-2xl font-bold text-amber-700">{summary.waiting_for_approval_count}</p>
          </div>
          <div className="card p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Interviews</p>
            <p className="mt-1 text-2xl font-bold text-purple-700">{summary.interview_count}</p>
          </div>
          <div className="card p-4">
            <p className="text-[11px] font-semibold uppercase text-slate-500">Offers</p>
            <p className="mt-1 text-2xl font-bold text-green-700">{summary.offer_count}</p>
          </div>
        </div>
      )}

      <div className="card p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            className="input-field pl-9"
            placeholder="Search by job title or company..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") load();
            }}
          />
        </div>
        <select className="input-field w-auto" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All Statuses</option>
          {STATUS_OPTIONS.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, " ")}
            </option>
          ))}
        </select>
        <button onClick={load} className="btn-secondary">Filter</button>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Role / Company</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3">Match</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Reference</th>
                <th className="px-4 py-3">Update Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {apps.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                    No applications found matching your filters.
                  </td>
                </tr>
              ) : (
                apps.map((app) => (
                  <tr key={app.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{app.job?.title}</p>
                      <p className="text-xs text-slate-500">
                        {app.job?.company} • {app.job?.location}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-xs capitalize text-slate-600">
                      {app.job?.job_url ? (
                        <a href={app.job.job_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-indigo-600 hover:underline">
                          {app.job.source.replace("_", " ")} <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : (
                        app.job?.source
                      )}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-800">
                      {app.match_score !== null && app.match_score !== undefined ? `${app.match_score}%` : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={app.status} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-500">
                      {app.submission_reference || "—"}
                    </td>
                    <td className="px-4 py-3">
                      <select
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-700"
                        value={app.status}
                        onChange={(e) => handleStatusChange(app.id, e.target.value)}
                      >
                        {STATUS_OPTIONS.map((s) => (
                          <option key={s} value={s}>
                            {s.replace(/_/g, " ")}
                          </option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
