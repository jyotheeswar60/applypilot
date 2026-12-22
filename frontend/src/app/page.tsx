"use client";

import Link from "next/link";
import {
  ArrowRight,
  Bot,
  Briefcase,
  CheckCircle2,
  FileCheck2,
  FileText,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Bot className="h-5 w-5" />
            </div>
            <span className="text-lg font-bold tracking-tight">AI Job Application Agent</span>
          </div>
          <nav className="flex items-center gap-3">
            <Link
              href="/login"
              className="rounded-lg px-4 py-2 text-sm font-medium text-slate-300 transition hover:text-white"
            >
              Log in
            </Link>
            <Link
              href="/register"
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500"
            >
              Get Started <ArrowRight className="h-4 w-4" />
            </Link>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-7xl px-6 py-24 text-center">
        <div className="mx-auto mb-6 inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-4 py-1.5 text-xs font-semibold text-indigo-300">
          <Sparkles className="h-3.5 w-3.5" /> Built for India&apos;s Job Market • Human-in-the-Loop Safety
        </div>
        <h1 className="mx-auto max-w-4xl text-4xl font-extrabold tracking-tight text-white sm:text-6xl">
          Your Autonomous AI Career Copilot —{" "}
          <span className="bg-gradient-to-r from-indigo-400 to-cyan-400 bg-clip-text text-transparent">
            With Mandatory Approval
          </span>
        </h1>
        <p className="mx-auto mt-6 max-w-2xl text-lg text-slate-400">
          Upload your PDF or DOCX resume once. Nine specialized AI agents extract your verified profile,
          discover roles across authorized ATS feeds and Indian job boards, score compatibility (0–100%),
          tailor ATS-friendly resumes &amp; cover letters, and never submit without your explicit approval.
        </p>
        <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
          <Link
            href="/register"
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3.5 text-base font-semibold text-white shadow-lg shadow-indigo-600/25 transition hover:bg-indigo-500"
          >
            Create Free Account <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            href="/login"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-6 py-3.5 text-base font-semibold text-slate-200 transition hover:border-slate-500"
          >
            Sign in to Dashboard
          </Link>
        </div>

        {/* Metrics bar */}
        <div className="mx-auto mt-16 grid max-w-4xl grid-cols-2 gap-6 rounded-2xl border border-slate-800 bg-slate-900/60 p-6 sm:grid-cols-4">
          <div>
            <p className="text-2xl font-bold text-white">9 Agents</p>
            <p className="text-xs text-slate-400">Specialized AI Pipeline</p>
          </div>
          <div>
            <p className="text-2xl font-bold text-white">0–100%</p>
            <p className="text-xs text-slate-400">Explainable Match Formula</p>
          </div>
          <div>
            <p className="text-2xl font-bold text-white">SHA-256</p>
            <p className="text-xs text-slate-400">Approval Content Lock</p>
          </div>
          <div>
            <p className="text-2xl font-bold text-white">Zero</p>
            <p className="text-xs text-slate-400">Fabricated Credentials</p>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="border-t border-slate-800 bg-slate-900/40 py-20">
        <div className="mx-auto max-w-7xl px-6">
          <h2 className="text-center text-3xl font-bold text-white">Everything You Need to Land Your Next Role</h2>
          <p className="mx-auto mt-3 max-w-2xl text-center text-slate-400">
            Compliant with platform terms of service. Uses official Greenhouse &amp; Lever APIs,
            permitted RSS/JSON-LD career feeds, and safe manual handoffs where automation is restricted.
          </p>
          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {[
              {
                icon: FileText,
                title: "Resume Intelligence",
                desc: "Upload PDF or DOCX. PyMuPDF, python-docx, and AI extract skills, projects, education, and experience into editable structured JSON.",
              },
              {
                icon: Briefcase,
                title: "Smart Job Discovery",
                desc: "Search Greenhouse, Lever, company career feeds, plus direct discovery links & manual import for LinkedIn, Naukri, Indeed, Wellfound, and Internshala.",
              },
              {
                icon: TrendingUp,
                title: "Explainable Matching",
                desc: "Transparent weighted scoring: Skills 35%, Experience 20%, Title 15%, Location 10%, Education 10%, and Salary/Preferences 10%.",
              },
              {
                icon: Sparkles,
                title: "Grounded Tailoring",
                desc: "Generates ATS-friendly PDF & DOCX resumes and personalized cover letters using strictly verified candidate facts.",
              },
              {
                icon: ShieldCheck,
                title: "Mandatory Approval Gate",
                desc: "Review every resume, cover letter, and screening answer. Any edit automatically invalidates approval and requires fresh sign-off.",
              },
              {
                icon: FileCheck2,
                title: "Full Lifecycle Tracker",
                desc: "Track prepared, approved, submitted, manual-action, interview invitations, rejections, and offers with live notifications.",
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.title} className="rounded-xl border border-slate-800 bg-slate-900 p-6">
                  <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-600/20 text-indigo-400">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">{item.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section className="mx-auto max-w-5xl px-6 py-20">
        <h2 className="text-center text-3xl font-bold text-white">How It Works</h2>
        <div className="mt-10 grid gap-6 sm:grid-cols-2">
          {[
            "1. Register & upload your PDF/DOCX resume for structured AI extraction.",
            "2. Review your profile and set target roles, Indian cities, salary (INR LPA), and work mode.",
            "3. Discover suitable roles and inspect your weighted 0–100% compatibility breakdown.",
            "4. Prepare customized ATS resumes, cover letters, and verified screening answers.",
            "5. Approve individual applications — locked with a cryptographic SHA-256 content hash.",
            "6. Submit via authorized ATS APIs or complete manual handoff, then track every update.",
          ].map((step) => (
            <div key={step} className="flex items-start gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
              <p className="text-sm text-slate-300">{step}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="border-t border-slate-800 py-8 text-center text-xs text-slate-500">
        AI Job Application Agent • Built with FastAPI, PostgreSQL, Celery, OpenAI &amp; Next.js
      </footer>
    </div>
  );
}
