"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ExternalLink, Plus, Search, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { ScoreRing } from "@/components/ScoreRing";
import type { JobMatch, SourceStatusReport } from "@/lib/types";

export default function JobsPage() {
  const router = useRouter();
  const [matches, setMatches] = useState<JobMatch[]>([]);
  const [reports, setReports] = useState<SourceStatusReport[]>([]);
  const [query, setQuery] = useState("Python");
  const [location, setLocation] = useState("India");
  const [boards, setBoards] = useState("");
  const [leverCompanies, setLeverCompanies] = useState("");
  const [minScore, setMinScore] = useState(0);
  const [workModeFilter, setWorkModeFilter] = useState("");
  const [searching, setSearching] = useState(false);
  const [batchPreparing, setBatchPreparing] = useState(false);
  const [preparingId, setPreparingId] = useState<string | null>(null);
  const [showImport, setShowImport] = useState(false);
  const [importForm, setImportForm] = useState({
    title: "",
    company: "",
    location: "Bengaluru",
    source: "linkedin",
    job_url: "",
    salary: "",
    work_mode: "hybrid",
    description: "",
  });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadMatches = async () => {
    const data = await api.getJobMatches({
      min_score: minScore,
      location: location.trim() || undefined,
      work_mode: workModeFilter || undefined,
    });
    setMatches(data);
  };

  useEffect(() => {
    loadMatches().catch(() => {});
  }, [minScore, workModeFilter]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setSearching(true);
    setError("");
    setMessage("");
    try {
      const res = await api.searchJobs({
        query,
        location,
        greenhouse_boards: boards.split(",").map((b) => b.trim()).filter(Boolean),
        lever_companies: leverCompanies.split(",").map((c) => c.trim()).filter(Boolean),
      });
      setReports(res.source_reports);
      setMessage(
        `Search completed: ${res.total_found} role(s) fetched, ${res.new_jobs_added} new, ${res.duplicates_skipped} duplicate(s) skipped.`
      );
      await loadMatches();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Job search failed.");
    } finally {
      setSearching(false);
    }
  };

  const handlePrepare = async (jobId: string) => {
    setPreparingId(jobId);
    setError("");
    try {
      await api.prepareApplication(jobId);
      router.push("/dashboard/approvals");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to prepare application.");
    } finally {
      setPreparingId(null);
    }
  };

  const handlePrepareAllInLocation = async () => {
    setBatchPreparing(true);
    setError("");
    setMessage("");
    try {
      const res = await api.prepareApplicationsBatch({
        location: location.trim() || undefined,
        min_score: minScore,
      });
      setMessage(
        `Prepared ${res.prepared_count} new application(s) in ${res.location} ` +
        `(${res.skipped_existing_count} already prepared). Opening Approval Queue...`
      );
      if (res.prepared_count > 0 || res.total_matching_jobs > 0) {
        router.push("/dashboard/approvals");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch prepare failed.");
    } finally {
      setBatchPreparing(false);
    }
  };

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const m = await api.importManualJob(importForm);
      setMessage(`Imported "${m.job.title}" at ${m.job.company} — Match Score: ${m.match_score}%`);
      setShowImport(false);
      setImportForm({ title: "", company: "", location: "Bengaluru", source: "linkedin", job_url: "", salary: "", work_mode: "hybrid", description: "" });
      await loadMatches();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import job.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Job Discovery &amp; Matching</h1>
          <p className="mt-1 text-sm text-slate-600">
            Search official ATS feeds (Greenhouse, Lever) and get compliant discovery links for Indian job boards.
          </p>
        </div>
        <button onClick={() => setShowImport((v) => !v)} className="btn-secondary">
          <Plus className="h-4 w-4" /> Import Job Manually
        </button>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {message && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div>}

      {/* Manual import panel (for LinkedIn/Naukri/Indeed/Wellfound/Internshala postings) */}
      {showImport && (
        <form onSubmit={handleImport} className="card p-6 space-y-4">
          <h2 className="text-base font-semibold text-slate-900">Import Job from Any Platform</h2>
          <p className="text-xs text-slate-500">
            Found a great job on LinkedIn, Naukri, Indeed, Wellfound, or Internshala? Paste the details to score it and tailor your documents.
          </p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <input required className="input-field" placeholder="Job Title" value={importForm.title} onChange={(e) => setImportForm({ ...importForm, title: e.target.value })} />
            <input required className="input-field" placeholder="Company" value={importForm.company} onChange={(e) => setImportForm({ ...importForm, company: e.target.value })} />
            <input required className="input-field" placeholder="Location" value={importForm.location} onChange={(e) => setImportForm({ ...importForm, location: e.target.value })} />
            <select className="input-field" value={importForm.source} onChange={(e) => setImportForm({ ...importForm, source: e.target.value })}>
              <option value="linkedin">LinkedIn</option>
              <option value="naukri">Naukri</option>
              <option value="indeed">Indeed</option>
              <option value="wellfound">Wellfound</option>
              <option value="internshala">Internshala</option>
              <option value="company_career">Company Career Site</option>
            </select>
            <input required type="url" className="input-field" placeholder="Original Job URL (https://...)" value={importForm.job_url} onChange={(e) => setImportForm({ ...importForm, job_url: e.target.value })} />
            <input className="input-field" placeholder="Salary (e.g. 15–22 LPA)" value={importForm.salary} onChange={(e) => setImportForm({ ...importForm, salary: e.target.value })} />
          </div>
          <textarea required minLength={10} rows={4} className="input-field" placeholder="Paste the full job description..." value={importForm.description} onChange={(e) => setImportForm({ ...importForm, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowImport(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Import &amp; Match</button>
          </div>
        </form>
      )}

      {/* Search Form */}
      <form onSubmit={handleSearch} className="card p-6 space-y-4">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="label-text">Role / Keyword</label>
            <input className="input-field" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Backend Engineer" />
          </div>
          <div>
            <label className="label-text">Location</label>
            <input className="input-field" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Bengaluru / India" />
          </div>
          <div>
            <label className="label-text">Greenhouse Boards (Optional)</label>
            <input className="input-field" value={boards} onChange={(e) => setBoards(e.target.value)} placeholder="razorpay,postman" />
          </div>
          <div>
            <label className="label-text">Lever Companies (Optional)</label>
            <input className="input-field" value={leverCompanies} onChange={(e) => setLeverCompanies(e.target.value)} placeholder="company-slug" />
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
            <label className="flex items-center gap-2">
              Min Match Score:
              <select className="rounded border border-slate-300 px-2 py-1" value={minScore} onChange={(e) => setMinScore(Number(e.target.value))}>
                <option value={0}>All (0%+)</option>
                <option value={50}>50%+</option>
                <option value={65}>65%+</option>
                <option value={80}>80%+</option>
              </select>
            </label>
            <label className="flex items-center gap-2">
              Work Mode:
              <select className="rounded border border-slate-300 px-2 py-1" value={workModeFilter} onChange={(e) => setWorkModeFilter(e.target.value)}>
                <option value="">Any</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">Onsite</option>
              </select>
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            {matches.length > 0 && (
              <button
                type="button"
                onClick={handlePrepareAllInLocation}
                disabled={batchPreparing}
                className="btn-secondary border-indigo-200 bg-indigo-50 text-indigo-700 hover:bg-indigo-100"
              >
                <Sparkles className="h-4 w-4" />
                {batchPreparing
                  ? "Preparing All..."
                  : `Prepare All in ${location.trim() || "All Locations"} (${matches.length})`}
              </button>
            )}
            <button type="submit" disabled={searching} className="btn-primary">
              <Search className="h-4 w-4" />
              {searching ? "Searching..." : "Search Jobs"}
            </button>
          </div>
        </div>
      </form>

      {/* Connector Reports / Discovery Links */}
      {reports.length > 0 && (
        <div className="card p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Source Connector Results</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {reports.map((r) => (
              <div key={r.source} className="rounded-lg border border-slate-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold capitalize text-slate-900">{r.source.replace("_", " ")}</span>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">{r.status}</span>
                </div>
                <p className="mt-1.5 text-slate-600">{r.message}</p>
                {r.discovery_url && (
                  <a
                    href={r.discovery_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-2 inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline"
                  >
                    Open discovery page <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Matched Job Cards */}
      <div className="space-y-4">
        {matches.length === 0 ? (
          <div className="card p-10 text-center text-sm text-slate-500">
            No matched jobs yet. Enter a role and search Greenhouse/Lever boards, or import a posting manually.
          </div>
        ) : (
          matches.map((m) => (
            <div key={m.id} className="card p-5 transition hover:border-indigo-200">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-lg font-semibold text-slate-900">{m.job.title}</h3>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium capitalize text-slate-700">
                      {m.job.source.replace("_", " ")}
                    </span>
                    {m.job.work_mode && (
                      <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium capitalize text-indigo-700">
                        {m.job.work_mode}
                      </span>
                    )}
                  </div>
                  <p className="text-sm font-medium text-slate-700">
                    {m.job.company} • <span className="text-slate-500">{m.job.location}</span>
                    {m.job.salary ? <span className="ml-2 text-emerald-700">• {m.job.salary}</span> : null}
                  </p>
                  <p className="text-xs text-slate-600">{m.explanation}</p>

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {m.matching_skills.map((s) => (
                      <span key={s} className="rounded bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 border border-emerald-200">
                        ✓ {s}
                      </span>
                    ))}
                    {m.missing_skills.slice(0, 6).map((s) => (
                      <span key={s} className="rounded bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700 border border-amber-200">
                        Missing: {s}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-4 sm:flex-col sm:items-end">
                  <ScoreRing score={m.match_score} size={60} />
                  <div className="flex gap-2">
                    <a
                      href={m.job.job_url}
                      target="_blank"
                      rel="noreferrer"
                      className="btn-secondary px-3 py-1.5 text-xs"
                    >
                      Source <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                    <button
                      onClick={() => handlePrepare(m.job.id)}
                      disabled={preparingId === m.job.id}
                      className="btn-primary px-3 py-1.5 text-xs"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      {preparingId === m.job.id ? "Preparing..." : "Prepare Application"}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
