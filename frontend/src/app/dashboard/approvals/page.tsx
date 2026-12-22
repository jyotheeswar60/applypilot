"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, ExternalLink, ShieldCheck, XCircle } from "lucide-react";
import { api, downloadProtectedFile } from "@/lib/api";
import { ScoreRing } from "@/components/ScoreRing";
import { StatusBadge } from "@/components/StatusBadge";
import type { Application, BatchApproveResponse, ScreeningAnswerItem } from "@/lib/types";

export default function ApprovalsPage() {
  const [items, setItems] = useState<Application[]>([]);
  const [selected, setSelected] = useState<Application | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [batchResult, setBatchResult] = useState<BatchApproveResponse | null>(null);
  const [coverLetterDraft, setCoverLetterDraft] = useState("");
  const [resumeSummaryDraft, setResumeSummaryDraft] = useState("");
  const [resumeSkillsDraft, setResumeSkillsDraft] = useState("");
  const [answersDraft, setAnswersDraft] = useState<ScreeningAnswerItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [manualUrl, setManualUrl] = useState<string | null>(null);

  const loadPending = async () => {
    const data = await api.listPendingApplications();
    setItems(data);
    setSelectedIds(data.map((d) => d.id));
    if (data.length > 0) {
      const target = selected ? data.find((d) => d.id === selected.id) || data[0] : data[0];
      selectApp(target);
    } else {
      setSelected(null);
    }
  };

  const toggleSelected = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleSelectAll = () => {
    if (selectedIds.length === items.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(items.map((i) => i.id));
    }
  };

  const handleApproveBatch = async () => {
    if (selectedIds.length === 0) return;
    setBusy(true);
    setError("");
    setMessage("");
    setBatchResult(null);
    try {
      const res = await api.approveApplicationsBatch({ application_ids: selectedIds });
      setBatchResult(res);
      setMessage(
        `Applied summary: ${res.submitted_count} submitted via API, ` +
        `${res.manual_action_count} ready for manual apply, ` +
        `${res.failed_count} failed, ${res.skipped_count} already applied.`
      );
      await loadPending();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch approval failed.");
    } finally {
      setBusy(false);
    }
  };

  const selectApp = (app: Application) => {
    setSelected(app);
    setCoverLetterDraft(app.cover_letter_text || "");
    const resumeObj = (app.tailored_resume_data || {}) as {
      summary?: string | null;
      skills?: { technical?: string[]; soft?: string[] };
    };
    setResumeSummaryDraft(resumeObj.summary || "");
    setResumeSkillsDraft((resumeObj.skills?.technical || []).join(", "));
    setAnswersDraft(app.screening_answers?.items || []);
    setManualUrl(null);
  };

  useEffect(() => {
    loadPending().catch((e) => setError(e instanceof Error ? e.message : "Failed to load queue."));
  }, []);

  const handleSaveEdits = async () => {
    if (!selected) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const existingResume = (selected.tailored_resume_data || {}) as Record<string, unknown>;
      const existingSkills = (existingResume.skills || {}) as { technical?: string[]; soft?: string[] };
      const updatedResume = {
        ...existingResume,
        summary: resumeSummaryDraft,
        skills: {
          ...existingSkills,
          technical: resumeSkillsDraft.split(",").map((s) => s.trim()).filter(Boolean),
        },
      };
      const updated = await api.updateApplicationContent(selected.id, {
        tailored_resume_data: updatedResume,
        cover_letter_text: coverLetterDraft,
        screening_answers: { items: answersDraft },
      });
      selectApp(updated);
      setMessage("Changes saved & new document bundle generated. Approval hash updated — review and approve below.");
      await loadPending();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save edits.");
    } finally {
      setBusy(false);
    }
  };

  const handleApprove = async () => {
    if (!selected) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const res = await api.approveApplication(selected.id, {
        expected_content_hash: selected.current_content_hash,
        auto_submit: true,
      });
      setMessage(res.message);
      if (res.manual_apply_url) {
        setManualUrl(res.manual_apply_url);
      }
      await loadPending();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    if (!selected) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await api.rejectApplication(selected.id, "Declined by candidate during review.");
      setMessage("Application rejected and removed from approval queue.");
      await loadPending();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reject application.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Application Approval Queue</h1>
        <p className="mt-1 text-sm text-slate-600">
          Every application requires explicit approval. Editing any document or answer automatically invalidates prior approval.
        </p>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <p>{message}</p>
          {manualUrl && (
            <a href={manualUrl} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 font-semibold underline">
              Open Original Application Page <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      )}

      {batchResult && (
        <div className="card border-indigo-200 bg-indigo-50/40 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-slate-900">Batch Application Summary</h2>
            <div className="flex flex-wrap gap-2 text-xs font-semibold">
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-emerald-800">
                Applied: {batchResult.submitted_count}
              </span>
              <span className="rounded-full bg-blue-100 px-2.5 py-0.5 text-blue-800">
                Manual Ready: {batchResult.manual_action_count}
              </span>
              <span className="rounded-full bg-rose-100 px-2.5 py-0.5 text-rose-800">
                Failed: {batchResult.failed_count}
              </span>
              {batchResult.skipped_count > 0 && (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-slate-700">
                  Skipped: {batchResult.skipped_count}
                </span>
              )}
            </div>
          </div>
          <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
            {batchResult.results.map((r) => (
              <div key={r.application_id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs">
                <div>
                  <span className="font-semibold text-slate-900">{r.job_title}</span>
                  <span className="text-slate-500"> — {r.company} ({r.location})</span>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={r.status} />
                  {r.manual_apply_url && (
                    <a
                      href={r.manual_apply_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline"
                    >
                      Apply Link <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {items.length === 0 ? (
        <div className="card p-12 text-center text-sm text-slate-500">
          No applications awaiting approval. Visit Job Discovery and click &ldquo;Prepare Application&rdquo; or &ldquo;Prepare All in Location&rdquo;.
        </div>
      ) : (
        <div className="space-y-4">
          {/* Batch Approve Bar */}
          <div className="card flex flex-wrap items-center justify-between gap-3 bg-slate-50 px-4 py-3">
            <label className="inline-flex items-center gap-2 text-sm font-medium text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={selectedIds.length === items.length && items.length > 0}
                onChange={toggleSelectAll}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Select All ({selectedIds.length} of {items.length} selected)
            </label>
            <button
              type="button"
              disabled={busy || selectedIds.length === 0}
              onClick={handleApproveBatch}
              className="btn-primary bg-emerald-600 hover:bg-emerald-700"
            >
              <CheckCircle2 className="h-4 w-4" />
              Approve &amp; Apply Selected ({selectedIds.length})
            </button>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
          {/* Left Queue List */}
          <div className="space-y-3">
            {items.map((app) => (
              <div
                key={app.id}
                onClick={() => selectApp(app)}
                className={`card w-full cursor-pointer p-4 text-left transition ${
                  selected?.id === app.id ? "border-indigo-500 ring-2 ring-indigo-100" : "hover:border-slate-300"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-2.5 min-w-0">
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(app.id)}
                      onClick={(e) => e.stopPropagation()}
                      onChange={() => toggleSelected(app.id)}
                      className="mt-1 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900">{app.job?.title}</p>
                      <p className="truncate text-xs text-slate-500">{app.job?.company} • {app.job?.location}</p>
                    </div>
                  </div>
                  {app.match_score !== null && app.match_score !== undefined && (
                    <ScoreRing score={app.match_score} size={42} />
                  )}
                </div>
                <div className="mt-2 flex items-center gap-2 pl-6">
                  <StatusBadge status={app.status} />
                  {app.has_unverified_answers && (
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-700">
                      <AlertTriangle className="h-3 w-3" /> Input needed
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* Right Detail & Approval Controls */}
          {selected && (
            <div className="lg:col-span-2 space-y-5">
              <div className="card p-6 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <h2 className="text-xl font-bold text-slate-900">{selected.job?.title}</h2>
                    <p className="text-sm text-slate-600">
                      {selected.job?.company} • {selected.job?.location} • Source:{" "}
                      <span className="capitalize">{selected.job?.source}</span>
                    </p>
                    <p className="mt-1 flex items-center gap-1.5 text-[11px] font-mono text-slate-400">
                      <ShieldCheck className="h-3.5 w-3.5 text-indigo-500" />
                      Hash Lock: {selected.current_content_hash.slice(0, 16)}...
                    </p>
                  </div>
                  {selected.job?.job_url && (
                    <a href={selected.job.job_url} target="_blank" rel="noreferrer" className="btn-secondary text-xs">
                      View Posting <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>

                {/* Documents Download */}
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <p className="mb-2 text-xs font-semibold uppercase text-slate-600">Generated ATS Documents</p>
                  <div className="flex flex-wrap gap-2">
                    {selected.documents.slice(0, 4).map((doc) => (
                      <button
                        key={doc.id}
                        type="button"
                        onClick={() =>
                          downloadProtectedFile(
                            `/applications/${selected.id}/documents/${doc.id}/download`,
                            `${doc.document_type}_v${doc.version}.${doc.document_type.endsWith("_pdf") ? "pdf" : "docx"}`
                          )
                        }
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Download className="h-3.5 w-3.5 text-indigo-600" />
                        {doc.document_type.replace(/_/g, " ").toUpperCase()} (v{doc.version})
                      </button>
                    ))}
                  </div>
                </div>

                {/* Editable Tailored Resume */}
                <div className="space-y-3 rounded-lg border border-slate-200 p-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Tailored Resume Preview &amp; Edit
                  </p>
                  <div>
                    <label className="label-text">Summary</label>
                    <textarea
                      rows={3}
                      className="input-field"
                      value={resumeSummaryDraft}
                      onChange={(e) => setResumeSummaryDraft(e.target.value)}
                    />
                  </div>
                  <div>
                    <label className="label-text">Prioritized Technical Skills (comma-separated)</label>
                    <input
                      className="input-field"
                      value={resumeSkillsDraft}
                      onChange={(e) => setResumeSkillsDraft(e.target.value)}
                    />
                  </div>
                </div>

                {/* Editable Cover Letter */}
                <div>
                  <label className="label-text">Cover Letter (Editable)</label>
                  <textarea
                    rows={8}
                    className="input-field font-sans leading-relaxed"
                    value={coverLetterDraft}
                    onChange={(e) => setCoverLetterDraft(e.target.value)}
                  />
                </div>

                {/* Screening Answers */}
                <div className="space-y-3">
                  <label className="label-text">Screening Question Answers</label>
                  {answersDraft.map((ans, idx) => (
                    <div
                      key={ans.question}
                      className={`rounded-lg border p-3 ${
                        ans.needs_user_input ? "border-amber-300 bg-amber-50/60" : "border-slate-200 bg-white"
                      }`}
                    >
                      <p className="text-xs font-semibold text-slate-800">{ans.question}</p>
                      {ans.reason && <p className="mt-0.5 text-[11px] text-amber-800">{ans.reason}</p>}
                      <input
                        className="input-field mt-2"
                        placeholder="Enter your verified answer..."
                        value={ans.answer || ""}
                        onChange={(e) => {
                          const updated = [...answersDraft];
                          updated[idx] = {
                            ...updated[idx],
                            answer: e.target.value,
                            verified: Boolean(e.target.value.trim()),
                            needs_user_input: !e.target.value.trim(),
                          };
                          setAnswersDraft(updated);
                        }}
                      />
                    </div>
                  ))}
                </div>

                {/* Actions */}
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
                  <button type="button" disabled={busy} onClick={handleReject} className="btn-danger">
                    <XCircle className="h-4 w-4" /> Reject
                  </button>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" disabled={busy} onClick={handleSaveEdits} className="btn-secondary">
                      Save Edits &amp; Regenerate
                    </button>
                    <button type="button" disabled={busy} onClick={handleApprove} className="btn-primary bg-emerald-600 hover:bg-emerald-700">
                      <CheckCircle2 className="h-4 w-4" /> Approve &amp; Submit
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}
          </div>
        </div>
      )}
    </div>
  );
}
