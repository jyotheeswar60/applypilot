"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Briefcase, CheckSquare, FileText, Send, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { ScoreRing } from "@/components/ScoreRing";
import { StatusBadge } from "@/components/StatusBadge";
import type { Application, ApplicationSummary, CandidateProfile, JobMatch, SkillGapResponse } from "@/lib/types";

export default function DashboardOverviewPage() {
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [matches, setMatches] = useState<JobMatch[]>([]);
  const [summary, setSummary] = useState<ApplicationSummary | null>(null);
  const [tracked, setTracked] = useState<Application[]>([]);
  const [skillGaps, setSkillGaps] = useState<SkillGapResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.getProfile().catch(() => null),
      api.getJobMatches({ limit: 5 }).catch(() => []),
      api.getApplicationSummary().catch(() => null),
      api.listTracking().catch(() => []),
      api.getSkillGaps(8).catch(() => null),
    ]).then(([p, m, sum, trk, gaps]) => {
      setProfile(p);
      setMatches(m);
      setSummary(sum);
      setTracked(trk);
      setSkillGaps(gaps);
      setLoading(false);
    });
  }, []);

  if (loading) {
    return <p className="text-sm text-slate-500">Loading your dashboard...</p>;
  }

  const submittedCount = summary?.submitted_count ?? tracked.filter((a) => a.status === "submitted").length;
  const manualCount = summary?.manual_action_count ?? tracked.filter((a) => a.status === "manual_action_required").length;
  const pendingCount = summary?.waiting_for_approval_count ?? 0;
  const interviewCount = summary?.interview_count ?? tracked.filter((a) => a.status === "interview_invitation").length;
  const skillCount = (profile?.skills?.technical?.length || 0) + (profile?.skills?.soft?.length || 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Dashboard Overview</h1>
        <p className="mt-1 text-sm text-slate-600">
          Track matched roles in India, pending approvals, and application progress.
        </p>
      </div>

      {/* KPI cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase">Extracted Skills</span>
            <FileText className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">{skillCount}</p>
          <Link href="/dashboard/profile" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline">
            Manage profile <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase">Matched Jobs</span>
            <Briefcase className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">{matches.length}</p>
          <Link href="/dashboard/jobs" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline">
            Discover more <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase">Awaiting Approval</span>
            <CheckSquare className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">{pendingCount}</p>
          <Link href="/dashboard/approvals" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline">
            Review &amp; batch apply <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between text-slate-500">
            <span className="text-xs font-semibold uppercase">Total Applied</span>
            <Send className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-3xl font-bold text-slate-900">{submittedCount}</p>
          <p className="mt-1 text-xs text-slate-500">
            {manualCount} manual ready • {interviewCount} interview(s)
          </p>
        </div>
      </div>

      {/* Quick actions if profile incomplete */}
      {skillCount === 0 && (
        <div className="flex flex-col items-start justify-between gap-4 rounded-xl border border-indigo-200 bg-indigo-50 p-5 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <Sparkles className="mt-0.5 h-5 w-5 text-indigo-600" />
            <div>
              <h2 className="text-sm font-semibold text-indigo-950">Start by uploading your resume</h2>
              <p className="text-xs text-indigo-800">
                Upload a PDF or DOCX so our Resume Intelligence Agent can extract your skills, experience, and projects.
              </p>
            </div>
          </div>
          <Link href="/dashboard/profile" className="btn-primary shrink-0">
            Upload Resume
          </Link>
        </div>
      )}

      {/* Top matches & Recent tracker */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Top Job Matches</h2>
            <Link href="/dashboard/jobs" className="text-xs font-medium text-indigo-600 hover:underline">View all</Link>
          </div>
          {matches.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">No job matches yet. Run a search in Job Discovery.</p>
          ) : (
            <div className="space-y-3">
              {matches.map((m) => (
                <div key={m.id} className="flex items-center justify-between gap-4 rounded-lg border border-slate-100 p-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900">{m.job.title}</p>
                    <p className="truncate text-xs text-slate-500">
                      {m.job.company} • {m.job.location} • {m.job.source}
                    </p>
                  </div>
                  <ScoreRing score={m.match_score} size={46} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Recent Applications</h2>
            <Link href="/dashboard/tracker" className="text-xs font-medium text-indigo-600 hover:underline">View all</Link>
          </div>
          {tracked.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">No applications prepared yet.</p>
          ) : (
            <div className="space-y-3">
              {tracked.slice(0, 5).map((app) => (
                <div key={app.id} className="flex items-center justify-between gap-4 rounded-lg border border-slate-100 p-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900">{app.job?.title || "Role"}</p>
                    <p className="truncate text-xs text-slate-500">{app.job?.company}</p>
                  </div>
                  <StatusBadge status={app.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Skill Gap Insights */}
      {skillGaps && skillGaps.top_missing_skills.length > 0 && (
        <div className="card p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Top Missing Skills (Skill Gap Insights)</h2>
              <p className="text-xs text-slate-500">
                Most requested skills missing from your profile across {skillGaps.total_jobs_analyzed} matched job(s).
              </p>
            </div>
            <Link href="/dashboard/profile" className="text-xs font-medium text-indigo-600 hover:underline">
              Update skills
            </Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {skillGaps.top_missing_skills.map((item) => (
              <div key={item.skill} className="rounded-lg border border-amber-200 bg-amber-50/50 p-3">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-900">
                  <span>{item.skill}</span>
                  <span className="text-amber-800">{item.percentage}%</span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-amber-100">
                  <div className="h-full rounded-full bg-amber-500" style={{ width: `${Math.min(100, item.percentage)}%` }} />
                </div>
                <p className="mt-1 text-[11px] text-slate-500">Requested in {item.count} role(s)</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
