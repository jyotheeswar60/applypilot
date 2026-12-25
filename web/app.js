/* ApplyPilot — Pure Vanilla JS Frontend (Zero Build Step) */
(() => {
  "use strict";

  const metaApiUrl = document.querySelector('meta[name="applypilot-api-url"]')?.content?.trim();
  const isLocalHost =
    window.location.protocol === "file:" ||
    window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1";
  const isServedByLocalFastApi = isLocalHost && window.location.port === "8000";
  const API_HOST = isLocalHost
    ? isServedByLocalFastApi
      ? window.location.origin
      : "http://localhost:8000"
    : metaApiUrl
    ? metaApiUrl.replace(/\/+$/, "")
    : window.location.origin;
  const API_BASE = `${API_HOST}/api/v1`;
  const TOKEN_KEY = "applypilot_token";

  const state = {
    token: localStorage.getItem(TOKEN_KEY) || null,
    user: null,
    route: "overview",
    authMode: "login",
    resetToken: "",
    selectedAppId: null,
    selectedBatchIds: new Set(),
    lastSearchReports: [],
    lastBatchResult: null,
    notifications: [],
    previewMode: false,
    usage: null,
  };

  /* ---------------- Browser Preview Store (ONLY when backend API is unreachable on GitHub Pages) ---------------- */
  const DEMO_KEY = "applypilot_preview_data";
  function loadDemo() {
    try {
      const raw = localStorage.getItem(DEMO_KEY);
      if (raw) return JSON.parse(raw);
    } catch (_) {}
    return {
      user: { id: "preview-user", name: "Preview User", email: "demo@applypilot.online" },
      profile: {
        full_name: "",
        email: "",
        phone: "",
        current_city: "",
        summary: "",
        experience_level: "",
        total_experience_years: null,
        notice_period: "",
        expected_salary_lpa: "",
        willing_to_relocate: true,
        skills: { technical: [], soft: [] },
      },
      preferences: {
        preferred_roles: ["Backend Engineer", "Python Developer"],
        preferred_locations: ["Bengaluru", "Remote"],
        salary_min: 12,
        salary_max: 24,
        employment_type: "full-time",
        work_mode: "hybrid",
        willing_to_relocate: true,
      },
      resumes: [],
      matches: [
        {
          id: "m-1",
          match_score: 88,
          matching_skills: ["Python", "SQL", "FastAPI"],
          missing_skills: ["Docker"],
          explanation: "Strong match (88/100): sample preview role — connect api.applypilot.online for live matching.",
          job: {
            id: "j-1",
            title: "Python Backend Engineer",
            company: "Sample FinTech India",
            location: "Bengaluru (Hybrid)",
            source: "greenhouse",
            work_mode: "hybrid",
            salary: "14–22 LPA",
            job_url: "https://boards.greenhouse.io/",
            description: "Build scalable APIs using Python, FastAPI, SQL, and Docker.",
          },
        },
        {
          id: "m-2",
          match_score: 76,
          matching_skills: ["Python", "JavaScript", "Git"],
          missing_skills: ["Kubernetes", "AWS"],
          explanation: "Good match (76/100): sample preview role — connect api.applypilot.online for live matching.",
          job: {
            id: "j-2",
            title: "Full-Stack Developer",
            company: "Sample Cloud Corp",
            location: "Remote India",
            source: "remotive",
            work_mode: "remote",
            salary: "12–18 LPA",
            job_url: "https://remotive.com/remote-jobs",
            description: "Work on Python APIs and modern JS web dashboards.",
          },
        },
      ],
      applications: [],
      notifications: [
        {
          id: "n-1",
          message: "Preview Mode active: deploy the FastAPI backend on Render to enable real accounts, PDF parsing & live emails.",
          read: false,
          created_at: new Date().toISOString(),
        },
      ],
      settings: {
        job_search_frequency_hours: 6,
        minimum_match_score: 65,
        email_notifications_enabled: true,
        auto_prepare_applications: false,
        require_approval_always: true,
      },
      connectors: [
        { platform: "remotive", display_name: "Remotive (Public API)", category: "job_board", supports_discovery: true, supports_api_apply: false, credentials_configured: true, is_enabled: true, saved_config: {}, automation_policy: "Free official public remote jobs API.", setup_instructions: "Works out of the box when backend is connected.", status: "public_discovery_only" },
        { platform: "arbeitnow", display_name: "Arbeitnow (Public API)", category: "job_board", supports_discovery: true, supports_api_apply: false, credentials_configured: true, is_enabled: true, saved_config: {}, automation_policy: "Free official public jobs API.", setup_instructions: "Works out of the box when backend is connected.", status: "public_discovery_only" },
        { platform: "greenhouse", display_name: "Greenhouse ATS", category: "ats", supports_discovery: true, supports_api_apply: true, credentials_configured: false, is_enabled: true, saved_config: {}, automation_policy: "Official Greenhouse Job Board API.", setup_instructions: "Add board tokens & optional API key.", status: "requires_credentials" },
        { platform: "lever", display_name: "Lever ATS", category: "ats", supports_discovery: true, supports_api_apply: true, credentials_configured: false, is_enabled: true, saved_config: {}, automation_policy: "Official Lever Postings API.", setup_instructions: "Add company slugs & optional API key.", status: "requires_credentials" },
        { platform: "linkedin", display_name: "LinkedIn", category: "job_board", supports_discovery: false, supports_api_apply: false, credentials_configured: false, is_enabled: true, saved_config: {}, automation_policy: "Discovery links & manual import (no scraping).", setup_instructions: "Partner API required for automated access.", status: "manual_workflow" },
        { platform: "naukri", display_name: "Naukri.com", category: "job_board", supports_discovery: false, supports_api_apply: false, credentials_configured: false, is_enabled: true, saved_config: {}, automation_policy: "Discovery links & manual import (no scraping).", setup_instructions: "Enterprise license required for API.", status: "manual_workflow" },
      ],
    };
  }
  function saveDemo(d) {
    try { localStorage.setItem(DEMO_KEY, JSON.stringify(d)); } catch (_) {}
  }
  function showPreviewBanner() {
    if (document.getElementById("preview-mode-banner")) return;
    const bar = document.createElement("div");
    bar.id = "preview-mode-banner";
    bar.style.cssText = "background:#fffbeb;color:#92400e;border-bottom:1px solid #fde68a;padding:8px 16px;font-size:12px;text-align:center;";
    bar.innerHTML = `<strong>Interactive Preview Mode (Browser Only)</strong> — Live backend at <code>${esc(API_HOST)}</code> is not deployed yet. Deploy the FastAPI backend on Render to enable real logins, PDF parsing &amp; live emails.`;
    document.body.prepend(bar);
  }
  async function demoApi(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const body = options.body && typeof options.body === "string" ? JSON.parse(options.body) : {};
    const d = loadDemo();

    if (path === "/auth/login" || path === "/auth/register") {
      d.user = {
        id: "preview-user",
        name: body.name || (body.email || "Preview User").split("@")[0],
        email: body.email || "demo@applypilot.online",
      };
      d.profile.full_name = d.user.name;
      d.profile.email = d.user.email;
      saveDemo(d);
      return { access_token: "preview-token", user: d.user };
    }
    if (path === "/auth/me") return d.user;
    if (path === "/auth/logout") return { message: "Signed out of preview." };
    if (path === "/resume/profile") {
      if (method === "PUT") { Object.assign(d.profile, body); saveDemo(d); }
      return d.profile;
    }
    if (path.startsWith("/resume/") && method === "DELETE") {
      const id = path.split("/")[2];
      d.resumes = (d.resumes || []).filter((r) => r.id !== id);
      saveDemo(d);
      return { message: "Resume deleted." };
    }
    if (path === "/resume/templates") {
      return {
        templates: [
          { id: "modern_indigo", name: "Modern Executive", tagline: "Bold indigo header band", best_for: "Software & Product", accent: "#312E81" },
          { id: "classic_ats", name: "Classic ATS", tagline: "Minimal monochrome layout", best_for: "MNCs & Finance", accent: "#111827" },
          { id: "minimal_slate", name: "Minimal Slate", tagline: "Airy teal-accented layout", best_for: "Startups & Remote", accent: "#0F766E" },
          { id: "two_column_pro", name: "Two-Column Pro", tagline: "Dark sidebar + main column", best_for: "Portfolios & Email", accent: "#1E293B" },
          { id: "fresher_campus", name: "Fresher & Campus", tagline: "Education & projects first", best_for: "Graduates & Interns", accent: "#047857" },
        ],
      };
    }
    if (path === "/resume/list") return d.resumes;
    if (path === "/preferences") {
      if (method === "PUT") { Object.assign(d.preferences, body); saveDemo(d); }
      return d.preferences;
    }
    if (path.startsWith("/jobs/matches")) return d.matches;
    if (path === "/jobs/skill-gaps?limit=8" || path.startsWith("/jobs/skill-gaps")) {
      return {
        total_jobs_analyzed: d.matches.length,
        top_missing_skills: [
          { skill: "Docker", count: 1, percentage: 50 },
          { skill: "AWS", count: 1, percentage: 50 },
          { skill: "Kubernetes", count: 1, percentage: 50 },
        ],
      };
    }
    if (path.startsWith("/jobs/walk-ins")) {
      return {
        location: "India",
        query: "",
        days: 30,
        total_walkins: 0,
        walk_ins: [],
        platform_links: [
          { platform: "Naukri Walk-In Drives", url: "https://www.naukri.com/walkin-jobs-in-india?jobAge=30", note: "Last 30 days on Naukri." },
          { platform: "Indeed Walk-In Jobs", url: "https://in.indeed.com/jobs?q=walk+in&l=India&fromage=30", note: "Last 30 days on Indeed India." },
          { platform: "LinkedIn Walk-In Posts", url: "https://www.linkedin.com/jobs/search/?keywords=walk-in&location=India&f_TPR=r2592000", note: "Past month on LinkedIn." },
          { platform: "Freshersworld Walk-Ins", url: "https://www.freshersworld.com/jobs/jobsearch/walkin-jobs-in-india", note: "Walk-in drives across India." },
        ],
        note: "Preview mode: connect live backend to save & filter walk-in drives.",
      };
    }
    if (path === "/jobs/daily-check") {
      return { message: "Daily check preview completed (0 new roles in browser preview)." };
    }
    if (path === "/jobs/search") {
      return {
        total_found: d.matches.length,
        new_jobs_added: 0,
        duplicates_skipped: d.matches.length,
        matches_computed: d.matches.length,
        source_reports: [
          { source: "remotive", status: "manual_only", message: "Preview mode: connect api.applypilot.online to fetch live jobs.", discovery_url: "https://remotive.com/remote-jobs" },
          { source: "linkedin", status: "manual_only", message: "Open discovery link and use Import Job Manually.", discovery_url: `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(body.query || "")}&location=${encodeURIComponent(body.location || "India")}` },
          { source: "naukri", status: "manual_only", message: "Open discovery link to browse Naukri manually.", discovery_url: "https://www.naukri.com/" },
        ],
      };
    }
    if (path === "/jobs/import") {
      const m = {
        id: `m-${Date.now()}`,
        match_score: 78,
        matching_skills: ["Python", "SQL"],
        missing_skills: ["Docker"],
        explanation: "Preview match stored locally in your browser.",
        job: { id: `j-${Date.now()}`, ...body },
      };
      d.matches.unshift(m);
      saveDemo(d);
      return m;
    }
    if (path === "/applications/prepare") {
      const match = d.matches.find((m) => m.job.id === body.job_id) || d.matches[0];
      const existing = d.applications.find((a) => a.job_id === match.job.id);
      if (existing) return existing;
      const appObj = {
        id: `app-${Date.now()}`,
        job_id: match.job.id,
        status: "waiting_for_approval",
        match_score: match.match_score,
        job: match.job,
        tailored_resume_data: { ...d.profile },
        cover_letter_text: `Dear ${match.job.company} Hiring Team,\n\nI am excited to apply for the ${match.job.title} role.\n\nSincerely,\n${d.profile.full_name}`,
        screening_answers: { items: [{ question: "What is your notice period?", answer: d.profile.notice_period, verified: true, needs_user_input: false }] },
        current_content_hash: "previewhash0000000000",
        documents: [],
      };
      d.applications.unshift(appObj);
      saveDemo(d);
      return appObj;
    }
    if (path === "/applications/autopilot") {
      return {
        query: body.query || "Python",
        location: body.location || "India",
        min_score: body.min_score ?? 60,
        jobs_discovered: d.matches.length,
        new_jobs_added: 0,
        jobs_matched: d.matches.length,
        applications_prepared: d.matches.length,
        submitted_count: 0,
        manual_ready_count: d.matches.length,
        waiting_approval_count: body.auto_apply_approved ? 0 : d.matches.length,
        failed_count: 0,
        results: d.matches.map((m) => ({
          application_id: m.job.id,
          job_title: m.job.title,
          company: m.job.company,
          location: m.job.location,
          source: m.job.source,
          status: body.auto_apply_approved ? "manual_action_required" : "waiting_for_approval",
          manual_apply_url: m.job.job_url,
          message: "Preview mode: connect live backend for real discovery and ATS auto-apply.",
        })),
        message: "Auto-Pilot preview finished! Deploy/connect your live backend for real job searches and API auto-apply.",
      };
    }
    if (path === "/applications/prepare-batch") {
      return { location: body.location || "All", total_matching_jobs: d.matches.length, prepared_count: d.matches.length, skipped_existing_count: 0, applications: d.applications };
    }
    if (path === "/applications/pending") return d.applications.filter((a) => a.status === "waiting_for_approval");
    if (path.startsWith("/applications/tracking")) return d.applications;
    if (path === "/applications/summary") {
      const count = (s) => d.applications.filter((a) => a.status === s).length;
      return {
        total_applications: d.applications.length,
        submitted_count: count("submitted"),
        manual_action_count: count("manual_action_required"),
        waiting_for_approval_count: count("waiting_for_approval"),
        approved_count: count("approved"),
        failed_count: 0,
        interview_count: count("interview_invitation"),
        offer_count: count("offer_received"),
      };
    }
    if (path === "/applications/approve-batch") {
      const ids = body.application_ids || [];
      const results = [];
      d.applications.forEach((a) => {
        if (ids.includes(a.id)) {
          a.status = "manual_action_required";
          results.push({ application_id: a.id, job_title: a.job.title, company: a.job.company, location: a.job.location, source: a.job.source, status: a.status, manual_apply_url: a.job.job_url, message: "Ready for manual apply (preview mode)." });
        }
      });
      saveDemo(d);
      return { total_requested: results.length, submitted_count: 0, manual_action_count: results.length, failed_count: 0, skipped_count: 0, results };
    }
    if (path.endsWith("/approve")) {
      const id = path.split("/")[2];
      const a = d.applications.find((x) => x.id === id);
      if (a) { a.status = "manual_action_required"; saveDemo(d); }
      return { status: "manual_action_required", manual_apply_url: a?.job?.job_url, message: "Preview mode: open the original apply link (connect backend for API auto-submit)." };
    }
    if (path.endsWith("/reject")) {
      const id = path.split("/")[2];
      const a = d.applications.find((x) => x.id === id);
      if (a) { a.status = "rejected"; saveDemo(d); }
      return a || {};
    }
    if (path.endsWith("/send-email")) {
      throw new Error("Real email sending requires the FastAPI backend deployed at api.applypilot.online.");
    }
    if (path === "/settings") {
      if (method === "PUT") { Object.assign(d.settings, body); saveDemo(d); }
      return d.settings;
    }
    if (path === "/settings/connectors") return d.connectors;
    if (path === "/settings/email") return { configured: false, source: "none", smtp_host: "smtp.gmail.com", smtp_port: 587, use_tls: true, has_password: false };
    if (path === "/notifications") return d.notifications;
    if (path === "/notifications/read-all") { d.notifications.forEach((n) => (n.read = true)); saveDemo(d); return { marked_read: d.notifications.length }; }
    return {};
  }

  /* ---------------- Helpers ---------------- */
  const $ = (sel) => document.querySelector(sel);
  const esc = (val) =>
    String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");

  const setToken = (tok) => {
    state.token = tok;
    if (tok) localStorage.setItem(TOKEN_KEY, tok);
    else localStorage.removeItem(TOKEN_KEY);
  };

  async function api(path, options = {}) {
    if (state.previewMode) {
      return demoApi(path, options);
    }
    const headers = new Headers(options.headers || {});
    if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (state.token) {
      headers.set("X-Session-Token", state.token);
      headers.set("Authorization", `Bearer ${state.token}`);
    }
    let res;
    try {
      res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    } catch (_) {
      // On GitHub Pages / static domain without live API deployed yet, degrade gracefully to Preview Mode
      if (!isLocalHost) {
        state.previewMode = true;
        showPreviewBanner();
        return demoApi(path, options);
      }
      throw new Error(
        `Cannot reach ApplyPilot backend at ${API_HOST}. Start it with: uvicorn app.main:app --reload --port 8000`
      );
    }
    if (res.status === 405 && !isLocalHost) {
      state.previewMode = true;
      showPreviewBanner();
      return demoApi(path, options);
    }
    function friendlyError(status, detail) {
      if (Array.isArray(detail) && detail.length > 0) {
        const lines = detail.map((d) => {
          const field = Array.isArray(d.loc) ? d.loc.filter((x) => x !== "body").join(" ") : "";
          const msg = d.msg || "Invalid value";
          return field ? `${field.charAt(0).toUpperCase() + field.slice(1)}: ${msg}` : msg;
        });
        return lines.join(" • ");
      }
      if (typeof detail === "string" && detail.trim() && detail.length < 240) {
        return detail;
      }
      const map = {
        400: "Please double-check the information you entered and try again.",
        401: "Your anonymous session expired or was cleared. Starting a fresh workspace automatically.",
        403: "You don't have permission to perform this action.",
        404: "We couldn't find that item or API endpoint. Please refresh the page and try again.",
        405: `This page couldn't reach the live ApplyPilot backend server. Make sure your API is running and connected at ${API_HOST}.`,
        409: "This action conflicts with the latest saved data. Please refresh and try again.",
        413: "That file is too large. Please upload a PDF or DOCX smaller than 10 MB.",
        429: "Too many requests right now. Please wait a moment and try again.",
        500: "Something went wrong on our server. Please try again shortly.",
        502: "The external service didn't respond properly. Please try again in a moment.",
        503: "The service is temporarily unavailable. Please try again in a minute.",
      };
      return map[status] || `Something went wrong (error ${status}). Please try again.`;
    }

    if (!res.ok) {
      let detail = null;
      try {
        const data = await res.json();
        detail = data?.detail ?? null;
      } catch (_) {}
      throw new Error(friendlyError(res.status, detail));
    }
    if (res.status === 204) return null;
    return res.json();
  }

  async function downloadFile(path, filename) {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: state.token ? { "X-Session-Token": state.token, Authorization: `Bearer ${state.token}` } : {},
    });
    if (!res.ok) throw new Error("Download failed.");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function alertHtml(type, text) {
    if (!text) return "";
    return `<div class="alert alert-${type}">${esc(text)}</div>`;
  }

  function badgeHtml(status) {
    const s = String(status || "").toLowerCase();
    return `<span class="badge badge-${esc(s)}">${esc(s.replace(/_/g, " "))}</span>`;
  }

  function scoreRingHtml(score) {
    const n = Math.max(0, Math.min(100, Number(score) || 0));
    const color = n >= 80 ? "#16a34a" : n >= 65 ? "#4f46e5" : n >= 45 ? "#d97706" : "#dc2626";
    return `<div class="score-ring" style="background:conic-gradient(${color} ${n * 3.6}deg,#e2e8f0 0deg)"><span>${n}%</span></div>`;
  }

  function showView(name) {
    $("#view-landing").classList.toggle("hidden", name !== "landing");
    $("#view-app").classList.toggle("hidden", name !== "app");
  }

  async function ensureAnonymousSession() {
    if (state.token === "preview-token") setToken(null);
    try {
      const headers = { "Content-Type": "application/json" };
      if (state.token) headers["X-Session-Token"] = state.token;
      const res = await fetch(`${API_BASE}/session/init`, { method: "POST", headers });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (data.session_token) setToken(data.session_token);
      state.user = {
        id: data.session_id,
        name: data.display_name || "Anonymous Session",
        email: "Private · No sign-up required",
        retention_days: data.retention_days || 30,
        retention_notice: data.retention_notice || "",
      };
      state.previewMode = false;
      return state.user;
    } catch (_) {
      if (!isLocalHost) {
        state.previewMode = true;
        showPreviewBanner();
      }
      state.user = {
        id: "local-session",
        name: "Anonymous Session",
        email: "Browser-local mode",
        retention_days: 30,
        retention_notice: "No sign-up required. Start using ApplyPilot immediately.",
      };
      return state.user;
    }
  }

  async function exportMyData() {
    const dump = await api("/settings/export");
    const url = URL.createObjectURL(new Blob([JSON.stringify(dump, null, 2)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `applypilot-my-data-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async function clearAllMyData() {
    if (!confirm("Permanently clear ALL your resumes, matches, applications, and session data?")) return;
    try {
      if (!state.previewMode && state.token) {
        await api("/session/clear", { method: "DELETE" });
      }
    } catch (_) {}
    setToken(null);
    localStorage.removeItem(DEMO_KEY);
    localStorage.removeItem("applypilot_custom_companies");
    state.user = null;
    state.selectedAppId = null;
    state.selectedBatchIds.clear();
    await ensureAnonymousSession();
    enterApp("overview");
  }

  /* ---------------- Notifications ---------------- */
  async function loadNotifications() {
    try {
      const list = await api("/notifications");
      state.notifications = list || [];
      const unread = state.notifications.filter((n) => !n.read).length;
      const badge = $("#notif-badge");
      badge.textContent = String(unread);
      badge.classList.toggle("hidden", unread === 0);
      const container = $("#notif-list");
      container.innerHTML = state.notifications.length
        ? state.notifications
            .slice(0, 15)
            .map(
              (n) =>
                `<div class="notif-item ${n.read ? "" : "unread"}">${esc(n.message)}<small>${esc(new Date(n.created_at).toLocaleString())}</small></div>`
            )
            .join("")
        : `<div style="padding:18px;text-align:center;font-size:12px;color:#64748b;">No notifications yet.</div>`;
    } catch (_) {}
  }

  async function refreshUsage() {
    try {
      const u = await api("/session/usage");
      state.usage = u;
      const isGuest = Boolean(u?.is_guest);
      if (state.user) {
        state.user.is_guest = isGuest;
        state.user.tier = u?.tier || (isGuest ? "guest" : "registered");
      }
      const pill = $("#sidebar-usage-pill");
      if (pill && u?.remaining && u?.limits) {
        pill.textContent = isGuest
          ? `Guest today: ${u.remaining.resume_analyses_today}/${u.limits.resume_analyses_per_day} ATS · ${u.remaining.cover_letters_today}/${u.limits.cover_letters_per_day} CL`
          : `Free Account: ${u.remaining.resume_analyses_today}/${u.limits.resume_analyses_per_day} ATS · ${u.remaining.cover_letters_today}/${u.limits.cover_letters_per_day} CL`;
      }
      const authBtn = $("#sidebar-auth-btn");
      if (authBtn) {
        authBtn.textContent = isGuest ? "Sign Up / Login" : "Sign out";
        authBtn.className = isGuest ? "btn btn-primary btn-sm" : "btn btn-ghost-dark btn-sm";
      }
      $("#sidebar-user-name").textContent = isGuest ? "Guest Workspace" : (state.user?.name || "Registered User");
      $("#sidebar-user-email").textContent = isGuest
        ? `Temporary · ${state.user?.retention_days || 30}d retention`
        : (state.user?.email || "Free Account");
      // Visual indicators on registered-only nav items
      ["skillgaps", "interview", "approvals", "tracker"].forEach((routeKey) => {
        const navBtn = document.querySelector(`.nav-item[data-route="${routeKey}"]`);
        if (!navBtn) return;
        const old = navBtn.querySelector(".nav-lock");
        if (isGuest && !old) {
          const sp = document.createElement("span");
          sp.className = "nav-lock";
          sp.textContent = "Free";
          navBtn.appendChild(sp);
        } else if (!isGuest && old) {
          old.remove();
        }
      });
    } catch (_) {}
  }

  function openUpgradeModal(featureLabel = "") {
    const existing = document.getElementById("jd-modal-backdrop");
    if (existing) existing.remove();
    const backdrop = document.createElement("div");
    backdrop.id = "jd-modal-backdrop";
    backdrop.className = "jd-modal-backdrop";
    backdrop.innerHTML = `
      <div class="jd-modal" style="max-width:480px;" role="dialog" aria-modal="true">
        <div class="jd-modal-head">
          <div>
            <span class="badge badge-connected" style="margin-bottom:6px;">Free Account Feature</span>
            <h2 style="font-size:19px;margin:0;">Unlock your full job search experience!</h2>
          </div>
          <button type="button" id="upg-close" class="btn btn-secondary btn-sm">✕</button>
        </div>
        <div class="jd-modal-body" style="font-size:13px;line-height:1.6;color:#334155;">
          ${featureLabel ? `<p style="font-weight:600;color:#312e81;margin:0;">${esc(featureLabel)}</p>` : ""}
          <p style="margin:0;">Create a free ApplyPilot account to access advanced AI tools, save your jobs, customize resumes and track applications.</p>
          <ul class="jd-req-list" style="margin-top:4px;">
            <li>Up to 10 stored resumes &amp; 30 ATS analyses/day</li>
            <li>Skill Gap Roadmap &amp; AI Interview Preparation</li>
            <li>Approval Queue, Tracker &amp; cross-device sync</li>
            <li>One-click transfer of your current guest progress</li>
          </ul>
        </div>
        <div class="jd-modal-foot">
          <button type="button" id="upg-later" class="btn btn-secondary btn-sm">Maybe Later</button>
          <button type="button" id="upg-create" class="btn btn-primary btn-sm">Create Free Account</button>
        </div>
      </div>
    `;
    const close = () => backdrop.remove();
    backdrop.onclick = (e) => { if (e.target === backdrop) close(); };
    backdrop.querySelector("#upg-close").onclick = close;
    backdrop.querySelector("#upg-later").onclick = close;
    backdrop.querySelector("#upg-create").onclick = () => {
      close();
      openAuthModal("register");
    };
    document.body.appendChild(backdrop);
  }

  function openAuthModal(mode = "login") {
    const existing = document.getElementById("jd-modal-backdrop");
    if (existing) existing.remove();
    const isGuestNow = Boolean(!state.user || state.user.is_guest);
    let currentMode = mode;

    const backdrop = document.createElement("div");
    backdrop.id = "jd-modal-backdrop";
    backdrop.className = "jd-modal-backdrop";
    document.body.appendChild(backdrop);

    const draw = () => {
      const isReg = currentMode === "register";
      const isForgot = currentMode === "forgot";
      const isReset = currentMode === "reset";
      backdrop.innerHTML = `
        <div class="jd-modal" style="max-width:440px;" role="dialog" aria-modal="true">
          <div class="jd-modal-head">
            <div>
              <h2 style="font-size:19px;margin:0;">${isReset ? "Set New Password" : isForgot ? "Reset Password" : isReg ? "Create Free Account" : "Sign In to ApplyPilot"}</h2>
              <p style="font-size:12px;color:#64748b;margin-top:2px;">${isReset ? "Choose a strong new password for your account." : isForgot ? "Enter your registered email to receive a reset link." : isReg ? "Always free — unlock all AI tools & persistent storage." : "Access your saved resumes, matches & tracker."}</p>
            </div>
            <button type="button" id="am-close" class="btn btn-secondary btn-sm">✕</button>
          </div>
          <form id="am-form" class="jd-modal-body stack" style="gap:12px;">
            <div id="am-msg"></div>
            ${isReg ? `<div><label class="field-label" for="am-name">Full Name *</label><input id="am-name" class="input" required minlength="2" placeholder="Your full name" autocomplete="name" /></div>` : ""}
            ${!isReset ? `<div><label class="field-label" for="am-email">Email Address *</label><input id="am-email" type="email" class="input" required placeholder="you@example.com" autocomplete="email" /></div>` : ""}
            ${!isForgot ? `<div>
              <label class="field-label" for="am-pass">${isReset ? "New Password *" : "Password *"}</label>
              <div style="display:flex;gap:6px;">
                <input id="am-pass" type="password" class="input" style="flex:1;" required ${isReg || isReset ? 'minlength="8"' : ""} placeholder="${isReg || isReset ? "Minimum 8 characters" : "Your password"}" autocomplete="${isReg || isReset ? "new-password" : "current-password"}" />
                <button type="button" id="am-toggle-pass" class="btn btn-secondary btn-sm" aria-label="Show password">👁</button>
              </div>
              ${isReg || isReset ? `<div style="margin-top:6px;"><div class="prog-track" style="height:6px;margin:0;"><div id="am-strength-bar" style="height:100%;width:0%;border-radius:999px;background:#ef4444;transition:width .2s;"></div></div><small id="am-strength-txt" style="color:#64748b;font-size:11px;"></small></div>` : ""}
            </div>` : ""}
            ${isReg || isReset ? `<div>
              <label class="field-label" for="am-confirm">${isReset ? "Confirm New Password *" : "Confirm Password *"}</label>
              <input id="am-confirm" type="password" class="input" required minlength="8" placeholder="Re-enter your password" autocomplete="new-password" />
            </div>` : ""}
            ${isReg && isGuestNow ? `<label style="display:flex;align-items:flex-start;gap:8px;font-size:12px;color:#334155;cursor:pointer;"><input id="am-migrate" type="checkbox" checked style="margin-top:2px;" />Transfer my current guest resume, matches &amp; progress to this account</label>` : ""}
            <button type="submit" id="am-submit" class="btn btn-primary" style="width:100%;justify-content:center;">${isReset ? "Update Password" : isForgot ? "Send Reset Link" : isReg ? "Create Free Account" : "Sign In"}</button>
            <div style="text-align:center;font-size:12px;color:#64748b;">
              ${
                isForgot || isReset
                  ? `<a href="#" id="am-to-login">Back to Sign In</a> · <a href="#" id="am-to-forgot">Request New Link</a>`
                  : isReg
                    ? `Already have an account? <a href="#" id="am-to-login">Sign in</a>`
                    : `New here? <a href="#" id="am-to-reg">Create free account</a> · <a href="#" id="am-to-forgot">Forgot password?</a>`
              }
            </div>
          </form>
        </div>
      `;
      const close = () => backdrop.remove();
      backdrop.onclick = (e) => { if (e.target === backdrop) close(); };
      backdrop.querySelector("#am-close").onclick = close;
      backdrop.querySelector("#am-to-login")?.addEventListener("click", (e) => { e.preventDefault(); currentMode = "login"; draw(); });
      backdrop.querySelector("#am-to-reg")?.addEventListener("click", (e) => { e.preventDefault(); currentMode = "register"; draw(); });
      backdrop.querySelector("#am-to-forgot")?.addEventListener("click", (e) => { e.preventDefault(); currentMode = "forgot"; draw(); });

      backdrop.querySelector("#am-toggle-pass")?.addEventListener("click", () => {
        const p = backdrop.querySelector("#am-pass");
        const c = backdrop.querySelector("#am-confirm");
        const show = p.type === "password";
        p.type = show ? "text" : "password";
        if (c) c.type = show ? "text" : "password";
      });

      const passInput = backdrop.querySelector("#am-pass");
      const sBar = backdrop.querySelector("#am-strength-bar");
      const sTxt = backdrop.querySelector("#am-strength-txt");
      if (passInput && sBar && sTxt) {
        passInput.addEventListener("input", () => {
          const v = passInput.value;
          let pts = 0;
          if (v.length >= 8) pts++;
          if (/[A-Z]/.test(v) && /[a-z]/.test(v)) pts++;
          if (/\d/.test(v)) pts++;
          if (/[^A-Za-z0-9]/.test(v)) pts++;
          const labels = ["", "Weak", "Fair", "Strong", "Very Strong"];
          const colors = ["#ef4444", "#ef4444", "#f59e0b", "#10b981", "#047857"];
          sBar.style.width = `${v ? Math.max(20, pts * 25) : 0}%`;
          sBar.style.background = colors[pts] || "#ef4444";
          sTxt.textContent = v ? `Strength: ${labels[pts] || "Weak"}` : "";
        });
      }

      // Pre-validate token when opening Reset Password from email link
      if (isReset) {
        const msg = backdrop.querySelector("#am-msg");
        const submitBtn = backdrop.querySelector("#am-submit");
        if (!state.resetToken) {
          msg.innerHTML = alertHtml("error", "Missing reset token. Please use the link from your email or request a new one.");
          submitBtn.disabled = true;
        } else {
          submitBtn.disabled = true;
          fetch(`${API_BASE}/auth/password-reset/validate?token=${encodeURIComponent(state.resetToken)}`)
            .then(async (r) => {
              const d = await r.json().catch(() => ({}));
              if (!r.ok) {
                msg.innerHTML = alertHtml("error", d?.detail || "This reset link is invalid or expired.");
                submitBtn.disabled = true;
              } else {
                submitBtn.disabled = false;
              }
            })
            .catch(() => {
              msg.innerHTML = alertHtml("error", `Cannot reach ApplyPilot server at ${API_HOST}. Please try again shortly.`);
              submitBtn.disabled = true;
            });
        }
      }

      backdrop.querySelector("#am-form").onsubmit = async (e) => {
        e.preventDefault();
        const btn = backdrop.querySelector("#am-submit");
        const msg = backdrop.querySelector("#am-msg");
        btn.disabled = true;
        msg.innerHTML = "";
        const formatAuthErr = (detail, status) => {
          if (Array.isArray(detail) && detail.length) {
            return detail
              .map((d) => {
                const field = Array.isArray(d.loc) ? d.loc.filter((x) => x !== "body").join(" ") : "";
                const text = String(d.msg || "Invalid value").replace(/^Value error,\s*/i, "");
                return field ? `${field.charAt(0).toUpperCase() + field.slice(1)}: ${text}` : text;
              })
              .join(" • ");
          }
          if (typeof detail === "string" && detail.trim()) return detail;
          if (status === 409) return "An account with this email already exists. Try signing in instead.";
          if (status === 401) return "Invalid email or password.";
          if (status === 429) return "Too many attempts right now. Please wait a minute and try again.";
          return `Could not complete request (error ${status}). Please check your details and try again.`;
        };
        try {
          if (isReset) {
            const newPass = backdrop.querySelector("#am-pass").value;
            const confPass = backdrop.querySelector("#am-confirm").value;
            if (newPass.length < 8) throw new Error("New password must be at least 8 characters long.");
            if (newPass !== confPass) throw new Error("New Password and Confirm Password do not match.");
            let res;
            try {
              res = await fetch(`${API_BASE}/auth/password-reset/confirm`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ token: state.resetToken, new_password: newPass }),
              });
            } catch (_) {
              throw new Error(`Cannot reach ApplyPilot server at ${API_HOST}. Please try again shortly.`);
            }
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(formatAuthErr(data?.detail, res.status));
            state.resetToken = "";
            setToken(null);
            state.user = null;
            msg.innerHTML = alertHtml("success", data.message || "Password updated! Redirecting to Sign In...");
            setTimeout(() => { currentMode = "login"; draw(); }, 1400);
            return;
          }

          const emailVal = backdrop.querySelector("#am-email").value.trim().toLowerCase();
          if (isForgot) {
            let res;
            try {
              res = await fetch(`${API_BASE}/auth/password-reset/request`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email: emailVal }),
              });
            } catch (_) {
              throw new Error(`Cannot reach ApplyPilot server at ${API_HOST}. Please try again shortly.`);
            }
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(formatAuthErr(data?.detail, res.status));
            if (data.reset_token) {
              // Local dev mode without SMTP — advance straight to Reset Password form
              state.resetToken = data.reset_token;
              currentMode = "reset";
              draw();
              return;
            }
            msg.innerHTML = alertHtml("success", data.message || "If that email is registered, a reset link has been sent.");
            btn.disabled = false;
            return;
          }

          const passVal = backdrop.querySelector("#am-pass").value;
          if (isReg) {
            const nameVal = backdrop.querySelector("#am-name").value.trim();
            const confirmVal = backdrop.querySelector("#am-confirm")?.value || "";
            if (nameVal.length < 2) throw new Error("Please enter your full name (at least 2 characters).");
            if (passVal.length < 8) throw new Error("Password must be at least 8 characters long.");
            if (confirmVal !== passVal) throw new Error("Password and Confirm Password do not match.");
          }
          const endpoint = isReg ? "/auth/register" : "/auth/login";
          const payload = isReg
            ? {
                name: backdrop.querySelector("#am-name").value.trim(),
                email: emailVal,
                password: passVal,
                migrate_guest_data: Boolean(backdrop.querySelector("#am-migrate")?.checked),
              }
            : { email: emailVal, password: passVal };
          const headers = { "Content-Type": "application/json" };
          if (isReg && state.token) headers["X-Session-Token"] = state.token;
          let res;
          try {
            res = await fetch(`${API_BASE}${endpoint}`, {
              method: "POST",
              headers,
              body: JSON.stringify(payload),
            });
          } catch (_) {
            throw new Error(`Cannot reach ApplyPilot server at ${API_HOST}. Check your internet connection and try again.`);
          }
          const data = await res.json().catch(() => ({}));
          if (!res.ok) throw new Error(formatAuthErr(data?.detail, res.status));
          state.previewMode = false;
          setToken(data.access_token);
          state.user = data.user;
          close();
          await enterApp(state.route || "overview");
        } catch (err) {
          msg.innerHTML = alertHtml("error", err.message);
          btn.disabled = false;
        }
      };
    };
    draw();
  }

  /* ---------------- Navigation ---------------- */
  async function enterApp(route = "overview") {
    if (!state.user) {
      await ensureAnonymousSession();
    }
    showView("app");
    await refreshUsage();
    navigate(route);
  }

  async function navigate(route) {
    const registeredOnlyRoutes = new Set(["skillgaps", "interview", "approvals", "tracker"]);
    if (registeredOnlyRoutes.has(route) && state.user?.is_guest) {
      openUpgradeModal(`Create a free account to unlock ${route === "skillgaps" ? "Skill Gap Roadmap" : route === "interview" ? "AI Interview Preparation" : route === "approvals" ? "Approval Queue" : "Application Tracker"}.`);
      return;
    }
    state.route = route;
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.route === route);
    });
    $("#sidebar").classList.remove("open");
    loadNotifications();

    const root = $("#page-root");
    root.innerHTML = `<p style="font-size:13px;color:#64748b;">Loading...</p>`;
    try {
      if (route === "overview") await renderOverview(root);
      else if (route === "profile") await renderProfile(root);
      else if (route === "resumemaker") await renderResumeMaker(root);
      else if (route === "jobs") await renderJobs(root);
      else if (route === "walkins") await renderWalkIns(root);
      else if (route === "companies") await renderCompanyPlatforms(root);
      else if (route === "skillgaps") await renderSkillGaps(root);
      else if (route === "interview") await renderInterviewPrep(root);
      else if (route === "approvals") await renderApprovals(root);
      else if (route === "tracker") await renderTracker(root);
      else if (route === "settings") await renderSettings(root);
      refreshUsage();
    } catch (err) {
      const msg = String(err?.message || "");
      if (/free applypilot account required|daily limit reached/i.test(msg)) {
        openUpgradeModal(msg);
        root.innerHTML = alertHtml("info", msg);
      } else {
        root.innerHTML = alertHtml("error", msg);
      }
    }
  }

  /* ---------------- Page 1: Overview ---------------- */
  async function renderOverview(root) {
    const [profile, matches, summary, tracked, gaps, notifs] = await Promise.all([
      api("/resume/profile").catch(() => null),
      api("/jobs/matches?limit=5").catch(() => []),
      api("/applications/summary").catch(() => null),
      api("/applications/tracking").catch(() => []),
      api("/jobs/skill-gaps?limit=8").catch(() => null),
      api("/notifications").catch(() => []),
    ]);

    const skillCount = (profile?.skills?.technical?.length || 0) + (profile?.skills?.soft?.length || 0);
    const compChecks = [
      Boolean(profile?.full_name),
      Boolean(profile?.email),
      Boolean(profile?.phone),
      Boolean(profile?.current_city),
      Boolean(profile?.summary && profile.summary.length >= 20),
      skillCount >= 3,
      Boolean((profile?.experience || []).length || (profile?.projects || []).length),
      Boolean((profile?.education || []).length),
    ];
    const profilePct = Math.round((compChecks.filter(Boolean).length / compChecks.length) * 100);
    const reminders = (notifs || []).filter((n) => n.notification_type === "reminder");
    const submitted = summary?.submitted_count ?? 0;
    const manual = summary?.manual_action_count ?? 0;
    const pending = summary?.waiting_for_approval_count ?? 0;
    const interviews = summary?.interview_count ?? 0;

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Dashboard Overview</h1><p>Welcome back${state.user?.name ? `, <strong>${esc(state.user.name)}</strong>` : ""}. Track matched roles, approvals, reminders, and application counts.</p></div>
        <div class="card" style="padding:10px 14px;min-width:210px;">
          <div style="display:flex;justify-content:space-between;font-size:11px;font-weight:700;color:#475569;">
            <span>Profile Completion</span><span style="color:#4338ca;">${profilePct}%</span>
          </div>
          <div class="prog-track"><div class="prog-fill" style="width:${profilePct}%;"></div></div>
        </div>
      </div>

      <div class="section-gap">
        <div class="grid-4">
          <div class="card"><div class="kpi-label">Extracted Skills</div><div class="kpi-val">${skillCount}</div>
            <a href="#" data-nav="profile" style="font-size:12px;font-weight:600;">Manage profile →</a></div>
          <div class="card"><div class="kpi-label">Matched Jobs</div><div class="kpi-val">${matches.length}</div>
            <a href="#" data-nav="jobs" style="font-size:12px;font-weight:600;">Discover more →</a></div>
          <div class="card"><div class="kpi-label">Awaiting Approval</div><div class="kpi-val">${pending}</div>
            <a href="#" data-nav="approvals" style="font-size:12px;font-weight:600;">Review &amp; batch apply →</a></div>
          <div class="card"><div class="kpi-label">Total Applied</div><div class="kpi-val" style="color:#059669;">${submitted}</div>
            <div style="font-size:12px;color:#64748b;">${manual} manual ready · ${interviews} interview(s)</div></div>
        </div>

        ${
          skillCount === 0
            ? `<div class="alert alert-info" style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin:0;">
                <div><strong>Start by uploading your resume</strong> — Upload a PDF or DOCX so ApplyPilot extracts your skills and experience.</div>
                <button class="btn btn-primary btn-sm" data-nav="profile">Upload Resume</button>
              </div>`
            : ""
        }

        <!-- Quick Cover Letter Generator (Available to Guests & Free Accounts) -->
        <form id="sample-cl-form" class="card stack">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
            <div>
              <h3>Quick Cover Letter Generator</h3>
              <p style="font-size:12px;color:#64748b;">Grounded in your saved resume/profile skills. Guests get 2 free samples/day; free accounts get 25/day.</p>
            </div>
            <span class="badge ${state.user?.is_guest ? "badge-prepared" : "badge-connected"}">${state.user?.is_guest ? "Guest Friendly" : "Free Account"}</span>
          </div>
          <div class="grid-3">
            <div><label class="field-label" for="scl-title">Job Title *</label><input id="scl-title" class="input" required placeholder="e.g. Python Developer" /></div>
            <div><label class="field-label" for="scl-comp">Company *</label><input id="scl-comp" class="input" required placeholder="e.g. Razorpay" /></div>
            <div>
              <label class="field-label" for="scl-tone">Writing Style</label>
              <select id="scl-tone" class="input">
                <option value="professional">Professional</option>
                <option value="concise">Concise</option>
                <option value="enthusiastic">Enthusiastic</option>
                <option value="entry_level">Entry-Level</option>
                <option value="experienced">Experienced</option>
              </select>
            </div>
          </div>
          <div style="display:flex;justify-content:flex-end;">
            <button type="submit" id="scl-btn" class="btn btn-secondary btn-sm">Generate Cover Letter</button>
          </div>
          <div id="scl-out"></div>
        </form>

        <!-- One-Click Auto-Pilot Card -->
        <form id="autopilot-form" class="card stack" style="border-color:#c7d2fe;background:linear-gradient(135deg,#ffffff 0%,#eef2ff 100%);">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
            <div>
              <h3 style="color:#1e1b4b;">One-Click Auto-Pilot</h3>
              <p style="font-size:12px;color:#475569;">Automatically discovers live jobs, scores matches, tailors PDF/DOCX resumes &amp; cover letters, and applies via authorized APIs (when you check the box below).</p>
            </div>
            <span class="badge badge-approved">Safe Automation</span>
          </div>
          <div class="grid-3">
            <div><label class="field-label">Target Role / Keyword</label><input id="ap-query" class="input" placeholder="e.g. Python, Backend" value="Python" /></div>
            <div><label class="field-label">Location</label><input id="ap-loc" class="input" placeholder="Bengaluru / India / Remote" value="India" /></div>
            <div><label class="field-label">Minimum Match Score (%)</label><input id="ap-min" type="number" min="0" max="100" class="input" value="60" /></div>
          </div>
          <label style="display:flex;align-items:flex-start;gap:8px;font-size:12px;font-weight:600;color:#1e293b;cursor:pointer;">
            <input id="ap-auth" type="checkbox" style="margin-top:2px;" />
            I explicitly authorize Auto-Pilot to approve &amp; submit matched jobs above this score via authorized ATS APIs (Greenhouse/Lever with API keys). Other platforms are prepared with direct links for quick manual apply.
          </label>
          <div style="display:flex;justify-content:flex-end;">
            <button type="submit" id="ap-run-btn" class="btn btn-primary">Run Auto-Pilot →</button>
          </div>
          <div id="ap-output"></div>
        </form>

        <div class="grid-2">
          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
              <h3>Top Job Matches</h3><a href="#" data-nav="jobs" style="font-size:12px;">View all</a>
            </div>
            ${
              matches.length === 0
                ? `<p style="font-size:13px;color:#64748b;padding:18px 0;text-align:center;">No matches yet. Search in Job Discovery.</p>`
                : `<div class="stack" style="gap:10px;">${matches
                    .map(
                      (m) => `
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px;border:1px solid #f1f5f9;border-radius:8px;">
                    <div style="min-width:0;"><strong style="font-size:13px;">${esc(m.job.title)}</strong>
                      <div style="font-size:12px;color:#64748b;">${esc(m.job.company)} · ${esc(m.job.location)} · ${esc(m.job.source)}</div></div>
                    ${scoreRingHtml(m.match_score)}
                  </div>`
                    )
                    .join("")}</div>`
            }
          </div>

          <div class="card">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
              <h3>Recent Applications</h3><a href="#" data-nav="tracker" style="font-size:12px;">View all</a>
            </div>
            ${
              tracked.length === 0
                ? `<p style="font-size:13px;color:#64748b;padding:18px 0;text-align:center;">No applications prepared yet.</p>`
                : `<div class="stack" style="gap:10px;">${tracked
                    .slice(0, 5)
                    .map(
                      (a) => `
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px;border:1px solid #f1f5f9;border-radius:8px;">
                    <div style="min-width:0;"><strong style="font-size:13px;">${esc(a.job?.title || "Role")}</strong>
                      <div style="font-size:12px;color:#64748b;">${esc(a.job?.company || "")}</div></div>
                    ${badgeHtml(a.status)}
                  </div>`
                    )
                    .join("")}</div>`
            }
          </div>
        </div>

        ${
          gaps?.top_missing_skills?.length
            ? `<div class="card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:8px;">
                  <div><h3>Top Missing Skills (Skill Gap Insights)</h3>
                  <p style="font-size:12px;color:#64748b;">Most requested skills missing across ${gaps.total_jobs_analyzed} matched job(s).</p></div>
                  <a href="#" data-nav="profile" style="font-size:12px;font-weight:600;">Update skills</a>
                </div>
                <div class="grid-4">
                  ${gaps.top_missing_skills
                    .map(
                      (g) => `
                    <div style="border:1px solid #fde68a;background:#fffbeb;border-radius:8px;padding:12px;">
                      <div style="display:flex;justify-content:space-between;font-size:12px;font-weight:700;">
                        <span>${esc(g.skill)}</span><span style="color:#b45309;">${g.percentage}%</span>
                      </div>
                      <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, g.percentage)}%"></div></div>
                      <small style="color:#64748b;">Requested in ${g.count} role(s)</small>
                    </div>`
                    )
                    .join("")}
                </div>
              </div>`
            : ""
        }
        <!-- Upcoming Reminders -->
        <div class="card stack">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <div>
              <h3>Upcoming Reminders (${reminders.length})</h3>
              <p style="font-size:12px;color:#64748b;">Track interviews, assessments, and follow-up dates.</p>
            </div>
          </div>
          <form id="rem-form" style="display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;">
            <input id="rem-msg" class="input" required style="flex:2;min-width:200px;" placeholder="e.g. Follow up with HR at Infosys" />
            <input id="rem-date" type="date" class="input" style="width:auto;" />
            <button type="submit" class="btn btn-primary btn-sm">＋ Add Reminder</button>
          </form>
          ${
            reminders.length === 0
              ? `<p style="font-size:12px;color:#64748b;">No reminders set yet.</p>`
              : `<div class="stack" style="gap:6px;">${reminders
                  .map(
                    (r) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;">
                      <div style="font-size:13px;"><strong>${esc(r.message)}</strong>${r.metadata_json?.due_date ? ` <span class="badge badge-waiting_for_approval">${esc(r.metadata_json.due_date)}</span>` : ""}</div>
                      <button type="button" class="btn btn-danger btn-sm" style="padding:3px 8px;" data-del-rem="${esc(r.id)}">✕</button>
                    </div>`
                  )
                  .join("")}</div>`
          }
        </div>
      </div>
    `;

    $("#rem-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/notifications/reminders", {
          method: "POST",
          body: JSON.stringify({
            message: $("#rem-msg").value.trim(),
            due_date: $("#rem-date").value || undefined,
          }),
        });
        renderOverview(root);
        loadNotifications();
      } catch (err) {
        alert(err.message);
      }
    });
    root.querySelectorAll("[data-del-rem]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          await api(`/notifications/${btn.dataset.delRem}`, { method: "DELETE" });
          renderOverview(root);
          loadNotifications();
        } catch (err) {
          alert(err.message);
        }
      };
    });

    root.querySelectorAll("[data-nav]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.preventDefault();
        navigate(el.dataset.nav);
      });
    });

    $("#sample-cl-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = $("#scl-btn");
      const out = $("#scl-out");
      btn.disabled = true;
      btn.textContent = "Generating...";
      try {
        const res = await api("/session/sample-cover-letter", {
          method: "POST",
          body: JSON.stringify({
            job_title: $("#scl-title").value.trim(),
            company: $("#scl-comp").value.trim(),
            tone: $("#scl-tone").value,
          }),
        });
        out.innerHTML = `<textarea rows="7" class="input" readonly style="margin-top:6px;">${esc(res.cover_letter)}</textarea>`;
        refreshUsage();
      } catch (err) {
        const msg = String(err?.message || "");
        if (/daily limit reached/i.test(msg)) openUpgradeModal(msg);
        out.innerHTML = alertHtml("error", msg);
      } finally {
        btn.disabled = false;
        btn.textContent = "Generate Cover Letter";
      }
    });

    $("#autopilot-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (state.user?.is_guest) {
        openUpgradeModal("Auto-Pilot application preparation & submission require a free ApplyPilot account.");
        return;
      }
      const btn = $("#ap-run-btn");
      const out = $("#ap-output");
      btn.disabled = true;
      btn.textContent = "Running Auto-Pilot...";
      out.innerHTML = alertHtml("info", "Discovering jobs, matching skills, and preparing tailored applications…");
      try {
        const res = await api("/applications/autopilot", {
          method: "POST",
          body: JSON.stringify({
            query: $("#ap-query").value.trim(),
            location: $("#ap-loc").value.trim(),
            min_score: Number($("#ap-min").value || 60),
            max_applications: 15,
            auto_apply_approved: $("#ap-auth").checked,
          }),
        });
        out.innerHTML = `
          <div class="alert alert-success" style="margin:8px 0 0;">
            <strong>${esc(res.message)}</strong>
            <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">
              <span class="badge badge-approved">Discovered: ${res.jobs_discovered}</span>
              <span class="badge badge-approved">Matched: ${res.jobs_matched}</span>
              <span class="badge badge-approved">Prepared: ${res.applications_prepared}</span>
              <span class="badge badge-submitted">Auto-Applied: ${res.submitted_count}</span>
              <span class="badge badge-manual_action_required">Manual Ready: ${res.manual_ready_count}</span>
              <span class="badge badge-waiting_for_approval">Waiting Approval: ${res.waiting_approval_count}</span>
            </div>
            ${
              res.results?.length
                ? `<div style="margin-top:10px;background:#fff;border:1px solid #d1fae5;border-radius:8px;overflow:hidden;">
                    ${res.results
                      .map(
                        (r) => `<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;padding:7px 10px;border-bottom:1px solid #f1f5f9;font-size:12px;color:#0f172a;">
                          <div><strong>${esc(r.job_title)}</strong> — ${esc(r.company)} (${esc(r.location)})</div>
                          <div style="display:flex;gap:8px;align-items:center;">
                            ${badgeHtml(r.status)}
                            ${r.manual_apply_url ? `<a href="${esc(r.manual_apply_url)}" target="_blank" rel="noreferrer">Apply ↗</a>` : ""}
                          </div>
                        </div>`
                      )
                      .join("")}
                  </div>`
                : ""
            }
          </div>
        `;
      } catch (err) {
        out.innerHTML = alertHtml("error", err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "Run Auto-Pilot →";
      }
    });
  }

  /* ---------------- Page 2: Candidate Profile ---------------- */
  async function renderProfile(root, flash = "") {
    const [p, prefs, resumes] = await Promise.all([
      api("/resume/profile"),
      api("/preferences"),
      api("/resume/list"),
    ]);

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Candidate Profile &amp; Resume</h1><p>Upload your PDF or DOCX resume. Review and edit extracted facts anytime.</p></div>
      </div>
      <div id="prof-msg">${flash}</div>

      <div class="section-gap">
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div><h3>Upload Resume (PDF or DOCX)</h3><p style="font-size:12px;color:#64748b;">Max 10 MB. Original file is preserved separately from tailored versions.</p></div>
            <label class="btn btn-primary" style="cursor:pointer;">
              ⬆ Upload Resume
              <input id="resume-file" type="file" accept=".pdf,.docx" class="hidden" />
            </label>
          </div>
          ${
            resumes.length
              ? `<div style="margin-top:14px;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">
                ${resumes
                  .map(
                    (r) => `<div style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;border-bottom:1px solid #f1f5f9;font-size:13px;">
                      <div><strong>${esc(r.filename)}</strong> <span style="color:#64748b;font-size:12px;">${(r.file_size_bytes / 1024).toFixed(1)} KB · ${esc(r.ai_mode)}${r.is_primary ? " · Primary" : ""}</span></div>
                      <div style="display:flex;gap:8px;">
                        <button class="btn btn-secondary btn-sm" data-dl-resume="${esc(r.id)}" data-dl-name="${esc(r.filename)}">⬇ Download</button>
                        <button class="btn btn-danger btn-sm" data-del-resume="${esc(r.id)}" data-del-name="${esc(r.filename)}">🗑 Delete</button>
                      </div>
                    </div>`
                  )
                  .join("")}
              </div>`
              : ""
          }
        </div>

        <form id="profile-form" class="section-gap">
          <div class="card stack">
            <h3>Personal &amp; Contact Information</h3>
            <div class="grid-3">
              <div><label class="field-label">Full Name</label><input id="p-name" class="input" value="${esc(p.full_name)}" /></div>
              <div><label class="field-label">Email</label><input id="p-email" type="email" class="input" value="${esc(p.email)}" /></div>
              <div><label class="field-label">Phone</label><input id="p-phone" type="tel" maxlength="20" class="input" placeholder="+91 XXXXX XXXXX" value="${esc(p.phone)}" /></div>
              <div><label class="field-label">Current City</label><input id="p-city" class="input" placeholder="Bengaluru" value="${esc(p.current_city)}" /></div>
              <div><label class="field-label">Experience Level</label>
                <select id="p-level" class="input">
                  <option value="">Select level</option>
                  ${["fresher", "junior", "mid", "senior", "lead"]
                    .map((lvl) => `<option value="${lvl}" ${p.experience_level === lvl ? "selected" : ""}>${lvl}</option>`)
                    .join("")}
                </select>
              </div>
              <div><label class="field-label">Total Experience (Years)</label><input id="p-years" type="number" step="0.5" min="0" class="input" value="${esc(p.total_experience_years)}" /></div>
              <div><label class="field-label">Notice Period</label><input id="p-notice" class="input" placeholder="30 days / Immediate" value="${esc(p.notice_period)}" /></div>
              <div><label class="field-label">Current Salary (INR LPA)</label><input id="p-csal" class="input" value="${esc(p.current_salary_lpa)}" /></div>
              <div><label class="field-label">Expected Salary (INR LPA)</label><input id="p-esal" class="input" value="${esc(p.expected_salary_lpa)}" /></div>
            </div>
            <div><label class="field-label">Professional Summary</label><textarea id="p-summary" rows="3" class="input">${esc(p.summary)}</textarea></div>
    <div class="grid-2">
              <div><label class="field-label">Technical Skills (comma-separated)</label><textarea id="p-tech" rows="2" class="input">${esc((p.skills?.technical || []).join(", "))}</textarea></div>
              <div><label class="field-label">Soft Skills (comma-separated)</label><textarea id="p-soft" rows="2" class="input">${esc((p.skills?.soft || []).join(", "))}</textarea></div>
            </div>
            <label style="display:flex;align-items:center;gap:8px;font-size:13px;">
              <input id="p-reloc" type="checkbox" ${p.willing_to_relocate ? "checked" : ""} /> Willing to relocate within India
            </label>
          </div>

          <div class="card stack">
            <h3>Job Preferences</h3>
    <div class="grid-2">
              <div><label class="field-label">Preferred Roles (comma-separated)</label><input id="pr-roles" class="input" value="${esc((prefs.preferred_roles || []).join(", "))}" placeholder="Backend Engineer, Python Developer" /></div>
              <div><label class="field-label">Preferred Locations (comma-separated)</label><input id="pr-locs" class="input" value="${esc((prefs.preferred_locations || []).join(", "))}" placeholder="Bengaluru, Hyderabad, Remote" /></div>
              <div><label class="field-label">Min Salary (INR LPA)</label><input id="pr-smin" type="number" class="input" value="${esc(prefs.salary_min)}" /></div>
              <div><label class="field-label">Max Salary (INR LPA)</label><input id="pr-smax" type="number" class="input" value="${esc(prefs.salary_max)}" /></div>
              <div><label class="field-label">Employment Type</label>
                <select id="pr-emp" class="input">
                  <option value="">Any</option>
                  ${["full-time", "internship", "contract"]
                    .map((t) => `<option value="${t}" ${prefs.employment_type === t ? "selected" : ""}>${t}</option>`)
                    .join("")}
                </select>
              </div>
              <div><label class="field-label">Work Mode</label>
                <select id="pr-mode" class="input">
                  ${["any", "remote", "hybrid", "onsite"]
                    .map((m) => `<option value="${m}" ${prefs.work_mode === m ? "selected" : ""}>${m}</option>`)
                    .join("")}
                </select>
              </div>
            </div>
          </div>

          <div style="display:flex;justify-content:flex-end;">
            <button type="submit" class="btn btn-primary">💾 Save Profile &amp; Preferences</button>
          </div>
        </form>
      </div>
    `;

    $("#resume-file").onchange = async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("file", file);
      try {
        const rec = await api("/resume/upload", { method: "POST", body: fd });
        renderProfile(root, alertHtml("success", `Uploaded & parsed "${rec.filename}" (${rec.ai_mode}).`));
      } catch (err) {
        $("#prof-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    root.querySelectorAll("[data-dl-resume]").forEach((btn) => {
      btn.onclick = () =>
        downloadFile(`/resume/${btn.dataset.dlResume}/download`, btn.dataset.dlName).catch((err) => {
          $("#prof-msg").innerHTML = alertHtml("error", err.message);
        });
    });

    root.querySelectorAll("[data-del-resume]").forEach((btn) => {
      btn.onclick = async () => {
        const name = btn.dataset.delName;
        if (!confirm(`Delete resume "${name}" permanently?`)) return;
        try {
          const res = await api(`/resume/${btn.dataset.delResume}`, { method: "DELETE" });
          renderProfile(root, alertHtml("success", res.message || `Deleted "${name}".`));
        } catch (err) {
          $("#prof-msg").innerHTML = alertHtml("error", err.message);
        }
      };
    });

    $("#profile-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api("/resume/profile", {
          method: "PUT",
          body: JSON.stringify({
            full_name: $("#p-name").value.trim() || null,
            email: $("#p-email").value.trim() || null,
            phone: $("#p-phone").value.trim() || null,
            current_city: $("#p-city").value.trim() || null,
            experience_level: $("#p-level").value || null,
            total_experience_years: $("#p-years").value ? Number($("#p-years").value) : null,
            notice_period: $("#p-notice").value.trim() || null,
            current_salary_lpa: $("#p-csal").value.trim() || null,
            expected_salary_lpa: $("#p-esal").value.trim() || null,
            summary: $("#p-summary").value.trim() || null,
            willing_to_relocate: $("#p-reloc").checked,
            skills: {
              technical: $("#p-tech").value.split(",").map((s) => s.trim()).filter(Boolean),
              soft: $("#p-soft").value.split(",").map((s) => s.trim()).filter(Boolean),
            },
          }),
        });
        await api("/preferences", {
          method: "PUT",
          body: JSON.stringify({
            preferred_roles: $("#pr-roles").value.split(",").map((s) => s.trim()).filter(Boolean),
            preferred_locations: $("#pr-locs").value.split(",").map((s) => s.trim()).filter(Boolean),
            salary_min: $("#pr-smin").value ? Number($("#pr-smin").value) : null,
            salary_max: $("#pr-smax").value ? Number($("#pr-smax").value) : null,
            employment_type: $("#pr-emp").value || null,
            work_mode: $("#pr-mode").value || null,
            willing_to_relocate: $("#p-reloc").checked,
          }),
        });
        $("#prof-msg").innerHTML = alertHtml("success", "Candidate profile and preferences saved.");
      } catch (err) {
        $("#prof-msg").innerHTML = alertHtml("error", err.message);
      }
    };
  }

  /* ---------------- Page 2b: Resume Maker (5 Live Templates) ---------------- */
  async function renderResumeMaker(root, flash = "") {
    const [profile, tplRes] = await Promise.all([
      api("/resume/profile").catch(() => ({})),
      api("/resume/templates").catch(() => ({
        templates: [
          { id: "modern_indigo", name: "Modern Executive", tagline: "Bold indigo header band", best_for: "Software & Product", accent: "#312E81" },
          { id: "classic_ats", name: "Classic ATS", tagline: "Minimal monochrome layout", best_for: "MNCs & Finance", accent: "#111827" },
          { id: "minimal_slate", name: "Minimal Slate", tagline: "Airy teal-accented layout", best_for: "Startups & Remote", accent: "#0F766E" },
          { id: "two_column_pro", name: "Two-Column Pro", tagline: "Dark sidebar + main column", best_for: "Portfolios & Email", accent: "#1E293B" },
          { id: "fresher_campus", name: "Fresher & Campus", tagline: "Education & projects first", best_for: "Graduates & Interns", accent: "#047857" },
        ],
      })),
    ]);
    const templates = tplRes.templates || [];
    let activeTpl = "modern_indigo";
    let targetTitle = state.pendingAtsJob?.title || "";
    let targetJd = state.pendingAtsJob?.description || "";
    state.pendingAtsJob = null;
    const draft = {
      full_name: profile.full_name || state.user?.name || "",
      email: profile.email || state.user?.email || "",
      phone: profile.phone || "",
      current_city: profile.current_city || "",
      summary: profile.summary || "",
      skills: {
        technical: [...(profile.skills?.technical || [])],
        soft: [...(profile.skills?.soft || [])],
      },
      experience: JSON.parse(JSON.stringify(profile.experience || [])),
      projects: JSON.parse(JSON.stringify(profile.projects || [])),
      education: JSON.parse(JSON.stringify(profile.education || [])),
      certifications: [...(profile.certifications || [])],
      achievements: [...(profile.achievements || [])],
    };

    const TPL_ATS = {
      classic_ats: [10, "Single-column monochrome layout — maximum compatibility with strict ATS parsers."],
      modern_indigo: [9, "Single-column structured layout with clear section headings — strong ATS compatibility."],
      minimal_slate: [9, "Clean single-column typography with standard headings — strong ATS compatibility."],
      fresher_campus: [9, "Single-column layout highlighting education & projects — strong ATS compatibility."],
      two_column_pro: [7, "Two-column sidebar looks sharp for recruiter emails; older ATS portals may prefer Classic ATS."],
    };
    const ROLE_TAX = [
      ["Python Backend Developer", ["python", "sql", "fastapi", "django", "flask", "rest api", "postgresql"], ["docker", "redis", "celery", "aws", "git", "linux", "microservices"], ["backend", "api", "python", "server", "database"]],
      ["Full Stack Developer", ["javascript", "typescript", "react", "node.js", "html", "css", "sql"], ["next.js", "python", "mongodb", "postgresql", "docker", "git", "tailwind", "rest api"], ["full stack", "fullstack", "web", "frontend", "backend"]],
      ["Frontend Developer", ["html", "css", "javascript", "react", "typescript"], ["next.js", "tailwind", "redux", "vue", "angular", "figma", "git", "responsive"], ["frontend", "ui", "web", "browser", "spa"]],
      ["Java Backend Developer", ["java", "spring", "spring boot", "sql", "rest api"], ["microservices", "hibernate", "maven", "kafka", "docker", "aws", "git", "kubernetes"], ["java", "spring", "enterprise", "backend"]],
      ["Data Analyst", ["sql", "excel", "python", "power bi", "tableau"], ["pandas", "numpy", "statistics", "data visualization", "looker", "etl", "r"], ["analyst", "analytics", "dashboard", "reporting", "kpi"]],
      ["Data Scientist / ML Engineer", ["python", "machine learning", "sql", "pandas", "numpy"], ["scikit-learn", "tensorflow", "pytorch", "nlp", "deep learning", "aws", "docker", "statistics"], ["ml", "model", "ai", "prediction", "data science"]],
      ["AI / LLM Engineer", ["python", "openai", "llm", "langchain", "fastapi"], ["rag", "vector", "pytorch", "transformers", "docker", "prompt", "embeddings", "sql"], ["ai", "agent", "llm", "generative", "nlp", "genai"]],
      ["DevOps / Cloud Engineer", ["docker", "kubernetes", "aws", "linux", "ci/cd"], ["terraform", "azure", "gcp", "jenkins", "github actions", "python", "bash", "nginx"], ["devops", "cloud", "infrastructure", "deployment", "sre"]],
      ["QA / Test Automation Engineer", ["selenium", "testing", "pytest", "cypress", "postman"], ["java", "python", "playwright", "api testing", "jira", "sql", "ci/cd"], ["qa", "quality", "automation", "test", "bug"]],
      ["Mobile App Developer", ["flutter", "react native", "android", "kotlin", "swift"], ["dart", "firebase", "rest api", "git", "ios", "java", "typescript"], ["mobile", "app", "android", "ios"]],
      ["Software Engineer (SDE)", ["python", "java", "c++", "javascript", "data structures", "algorithms", "sql"], ["git", "rest api", "docker", "system design", "aws", "react", "linux"], ["software", "engineer", "sde", "developer"]],
      ["Business Analyst", ["sql", "excel", "requirements", "stakeholder", "power bi"], ["jira", "agile", "scrum", "tableau", "communication", "documentation"], ["business", "requirement", "process", "client"]],
      ["Product Manager", ["product", "roadmap", "agile", "analytics", "sql"], ["jira", "figma", "stakeholder", "user research", "kpi", "communication"], ["product", "feature", "launch", "strategy"]],
      ["UI/UX Designer", ["figma", "ui", "ux", "wireframing", "prototyping"], ["adobe xd", "sketch", "user research", "css", "html", "design system"], ["design", "designer", "usability", "prototype"]],
      ["Cybersecurity Analyst", ["security", "linux", "networking", "siem", "vulnerability"], ["python", "owasp", "firewall", "penetration testing", "wireshark"], ["cyber", "security", "soc", "incident"]],
      ["Technical Support / Cloud Support", ["linux", "sql", "troubleshooting", "communication", "networking"], ["aws", "jira", "python", "customer support", "itil", "ticketing"], ["support", "troubleshoot", "incident", "ticket"]],
      ["Graduate Trainee / Software Intern", ["python", "java", "c", "c++", "javascript", "html", "sql"], ["git", "react", "communication", "problem solving", "data structures", "oop"], ["intern", "fresher", "graduate", "trainee", "campus"]],
    ];
    const ACTION_VERBS = ["built", "developed", "designed", "created", "implemented", "led", "managed", "improved", "reduced", "increased", "optimized", "deployed", "automated", "launched", "analyzed", "delivered", "architected", "engineered", "streamlined", "migrated", "integrated", "tested", "resolved"];
    const STOP_WORDS = new Set(["the", "and", "for", "with", "that", "this", "from", "will", "have", "has", "are", "was", "were", "your", "you", "our", "about", "into", "over", "more", "than", "such", "also", "able", "work", "working", "team", "years", "year", "experience", "role", "job", "using", "strong", "good", "knowledge", "skills", "skill", "ability", "required", "preferred", "plus", "must", "should", "need", "needs", "looking", "candidate", "candidates", "company", "responsibilities", "requirements", "qualifications", "degree", "bachelor", "master", "india", "remote", "hybrid", "onsite", "full", "time", "part", "build", "make", "help"]);

    const hasTerm = (blob, skillSet, term) => {
      const t = term.toLowerCase().trim();
      if (!t) return false;
      if (skillSet.has(t)) return true;
      if (/[+#./]/.test(t)) return blob.includes(t);
      return new RegExp(`(?<![a-z0-9])${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![a-z0-9])`).test(blob);
    };
    const fmtSkill = (s) => (s.length <= 3 ? s.toUpperCase() : s.replace(/\b\w/g, (c) => c.toUpperCase()));

    const analyzeLocal = () => {
      const tech = draft.skills.technical.map((s) => s.trim()).filter(Boolean);
      const soft = draft.skills.soft.map((s) => s.trim()).filter(Boolean);
      const skillSet = new Set([...tech, ...soft].map((s) => s.toLowerCase()));
      const bulletSources = [
        ...draft.experience.map((e) => `${e.title || ""} ${e.company || ""} ${e.description || ""}`),
        ...draft.projects.map((p) => `${p.name || ""} ${(p.technologies || []).join(" ")} ${p.description || ""}`),
      ];
      const blob = [draft.full_name, draft.summary, ...tech, ...soft, ...bulletSources, ...draft.education.map((e) => `${e.degree || ""} ${e.institution || ""}`), ...draft.certifications, ...draft.achievements].join(" ").toLowerCase();

      const contactFlags = [["name", !!draft.full_name.trim()], ["email", !!draft.email.trim()], ["phone", !!draft.phone.trim()], ["city", !!draft.current_city.trim()]];
      const contactOk = contactFlags.filter(([, ok]) => ok).length;
      const contactPts = Math.round((contactOk / 4) * 15);

      const hasSum = draft.summary.trim().length >= 25;
      const hasSk = tech.length + soft.length >= 1;
      const hasEP = draft.experience.length > 0 || draft.projects.length > 0;
      const hasEdu = draft.education.length > 0;
      const secCnt = [hasSum, hasSk, hasEP, hasEdu].filter(Boolean).length;
      const secPts = secCnt * 5;

      const skTotal = tech.length + soft.length;
      const skPts = skTotal >= 10 ? 20 : Math.min(20, skTotal * 2);

      const bBlob = bulletSources.join(" ").toLowerCase();
      const numHits = (bBlob.match(/\b\d+(?:\.\d+)?%?\+?\b/g) || []).length;
      const verbHits = ACTION_VERBS.filter((v) => new RegExp(`\\b${v}\\b`).test(bBlob)).length;
      const impactPts = Math.min(8, numHits * 2) + Math.min(7, verbHits * 2);

      const [tplPts, tplNote] = TPL_ATS[activeTpl] || TPL_ATS.modern_indigo;

      // Target job / JD keyword matching
      const combined = `${targetTitle} ${targetJd}`.toLowerCase();
      let targetKws = [];
      if (combined.trim()) {
        const known = new Set();
        ROLE_TAX.forEach(([, c, b]) => { c.forEach((x) => known.add(x)); b.forEach((x) => known.add(x)); });
        const matchedKnown = [...known].filter((k) => hasTerm(combined, new Set(), k)).sort();
        const freq = {};
        (combined.match(/[a-z][a-z0-9+#.-]{2,}/g) || []).forEach((tok) => {
          if (!STOP_WORDS.has(tok) && !/^\d+$/.test(tok)) freq[tok] = (freq[tok] || 0) + 1;
        });
        const extra = Object.entries(freq)
          .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
          .filter(([tok, cnt]) => (cnt >= 2 || targetTitle.toLowerCase().includes(tok)) && !matchedKnown.includes(tok))
          .slice(0, 10)
          .map(([tok]) => tok);
        targetKws = [...new Set([...matchedKnown, ...extra])].slice(0, 20);
      }
      const matchedKw = [];
      const missingKw = [];
      let alignPts = 0;
      let alignDetail = "Paste a target job title or JD to score exact keyword alignment.";
      if (targetKws.length) {
        targetKws.forEach((kw) => (hasTerm(blob, skillSet, kw) ? matchedKw.push(kw) : missingKw.push(kw)));
        alignPts = Math.round((matchedKw.length / targetKws.length) * 20);
        alignDetail = `Matched ${matchedKw.length} of ${targetKws.length} keywords from target role/JD.`;
      } else {
        const extras = (draft.experience.length ? 1 : 0) + (draft.projects.length ? 1 : 0) + (draft.certifications.length ? 1 : 0) + (draft.achievements.length ? 1 : 0);
        alignPts = extras * 5;
      }

      const ats_score = Math.max(0, Math.min(100, contactPts + secPts + skPts + impactPts + tplPts + alignPts));
      const ats_grade = ats_score >= 80 ? "Strong ATS Ready" : ats_score >= 65 ? "Good" : ats_score >= 45 ? "Needs Work" : "Incomplete";

      const roles = ROLE_TAX.map(([title, core, bonus, kws]) => {
        const mc = core.filter((s) => hasTerm(blob, skillSet, s));
        const mb = bonus.filter((s) => hasTerm(blob, skillSet, s));
        const kh = kws.filter((k) => hasTerm(blob, skillSet, k));
        let fit = Math.round((mc.length / core.length) * 65 + (mb.length / bonus.length) * 25 + (kh.length / kws.length) * 10);
        if (title === "Graduate Trainee / Software Intern" && !draft.experience.length && hasEdu) fit = Math.min(98, fit + 12);
        fit = Math.max(0, Math.min(98, fit));
        const allM = [...new Set([...mc, ...mb])];
        return {
          title,
          fit_score: fit,
          matched_skills: allM.slice(0, 6).map(fmtSkill),
          missing_skills: core.filter((s) => !mc.includes(s)).slice(0, 4).map(fmtSkill),
          reason: allM.length ? `Matches ${allM.slice(0, 4).map(fmtSkill).join(", ")}.` : "Add relevant skills to improve fit for this role.",
        };
      }).sort((a, b) => b.fit_score - a.fit_score || a.title.localeCompare(b.title));
      const best_roles = roles.filter((r) => r.fit_score > 0).slice(0, 5);

      const tips = [];
      const missC = contactFlags.filter(([, ok]) => !ok).map(([n]) => n);
      if (missC.length) tips.push(`Add missing contact details: ${missC.join(", ")}.`);
      if (!hasSum) tips.push("Write a concise 2–3 line Professional Summary.");
      if (skTotal < 6) tips.push("List at least 6–10 verified technical & soft skills.");
      if (!hasEP) tips.push("Add at least one experience role or project.");
      if (hasEP && numHits === 0) tips.push("Add real measurable numbers where known (users, %, hours saved).");
      if (activeTpl === "two_column_pro") tips.push("For strict MNC/portal ATS uploads, also export using Classic ATS (10/10).");
      if (missingKw.length) tips.push(`Target JD keywords missing (only add if accurate): ${missingKw.slice(0, 5).join(", ")}.`);

      return {
        ats_score,
        ats_grade,
        template_ats_score: tplPts,
        template_note: tplNote,
        breakdown: [
          { label: "Contact Info", score: contactPts, max_score: 15 },
          { label: "Section Coverage", score: secPts, max_score: 20 },
          { label: "Skills & Keywords", score: skPts, max_score: 20 },
          { label: "Impact & Action Verbs", score: impactPts, max_score: 15 },
          { label: "Template Readability", score: tplPts, max_score: 10 },
          { label: "Role / JD Alignment", score: alignPts, max_score: 20, detail: alignDetail },
        ],
        best_roles: best_roles.length ? best_roles : roles.slice(0, 3),
        matched_keywords: matchedKw,
        missing_keywords: missingKw,
        tips: tips.slice(0, 5),
      };
    };

    const renderAtsPanel = (report) => {
      const box = $("#rm-ats-panel");
      if (!box) return;
      const ringCls = report.ats_score >= 75 ? "good" : report.ats_score >= 50 ? "mid" : "low";
      const badgeCls = report.ats_score >= 75 ? "badge-approved" : report.ats_score >= 50 ? "badge-waiting_for_approval" : "badge-rejected";
      box.innerHTML = `
        <div class="rm-ats-grid">
          <div class="rm-ats-score-box">
            <div class="rm-ats-ring ${ringCls}">${report.ats_score}</div>
            <div><span class="badge ${badgeCls}">${esc(report.ats_grade)}</span></div>
            <div style="font-size:11px;color:#475569;margin-top:8px;">
              <strong>Template ATS: ${report.template_ats_score}/10</strong><br/>
              <span style="color:#64748b;">${esc(report.template_note)}</span>
            </div>
          </div>

          <div>
            <div style="font-size:12px;font-weight:800;text-transform:uppercase;color:#312e81;margin-bottom:8px;">Best-Suited Job Titles for Your Resume</div>
            ${(report.best_roles || [])
              .map(
                (r) => `<div class="rm-role-row">
                  <div style="min-width:0;">
                    <strong style="font-size:13px;color:#0f172a;">${esc(r.title)}</strong>
                    <div style="font-size:11px;color:#64748b;margin-top:1px;">${esc(r.reason)}</div>
                  </div>
                  <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
                    <span class="badge ${r.fit_score >= 60 ? "badge-approved" : r.fit_score >= 30 ? "badge-waiting_for_approval" : "badge-prepared"}">${r.fit_score}% Fit</span>
                    <button type="button" class="btn btn-secondary btn-sm" style="padding:3px 7px;font-size:10px;" data-use-role="${esc(r.title)}">Target</button>
                  </div>
                </div>`
              )
              .join("")}
          </div>

          <div>
            <div style="font-size:12px;font-weight:800;text-transform:uppercase;color:#312e81;margin-bottom:8px;">ATS Score Breakdown</div>
            ${(report.breakdown || [])
              .map(
                (b) => `<div class="rm-bar-row">
                  <span>${esc(b.label)}</span>
                  <div class="rm-bar-track"><div class="rm-bar-fill" style="width:${Math.round((b.score / b.max_score) * 100)}%;"></div></div>
                  <strong style="text-align:right;">${b.score}/${b.max_score}</strong>
                </div>`
              )
              .join("")}
            ${
              (report.matched_keywords || []).length || (report.missing_keywords || []).length
                ? `<div style="margin-top:8px;font-size:11px;">
                    ${(report.matched_keywords || []).length ? `<div><strong>Matched JD:</strong> ${report.matched_keywords.slice(0, 8).map((k) => `<span class="rm-kw-chip rm-kw-hit">${esc(k)}</span>`).join("")}</div>` : ""}
                    ${(report.missing_keywords || []).length ? `<div style="margin-top:4px;"><strong>Missing JD:</strong> ${report.missing_keywords.slice(0, 8).map((k) => `<span class="rm-kw-chip rm-kw-miss">${esc(k)}</span>`).join("")}</div>` : ""}
                  </div>`
                : ""
            }
            ${
              (report.tips || []).length
                ? `<ul style="margin:8px 0 0 15px;font-size:11px;color:#475569;line-height:1.45;">${report.tips.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>`
                : ""
            }
          </div>
        </div>
      `;
      box.querySelectorAll("[data-use-role]").forEach((btn) => {
        btn.onclick = () => {
          targetTitle = btn.dataset.useRole;
          const inp = $("#rm-target-title");
          if (inp) inp.value = targetTitle;
          renderAtsPanel(analyzeLocal());
        };
      });
    };

    const renderSheet = () => {
      const box = $("#rm-sheet");
      if (!box) return;
      const contact = [draft.email, draft.phone, draft.current_city].filter(Boolean).join(" · ");
      const expHtml = draft.experience.length
        ? `<h4>Experience</h4>${draft.experience
            .map((e) => `<div style="margin-bottom:6px;"><strong>${esc(e.title || "Role")}</strong>${e.company ? ` — ${esc(e.company)}` : ""}${e.start_date || e.end_date ? ` <span style="color:#64748b;">(${esc([e.start_date, e.end_date].filter(Boolean).join(" - "))})</span>` : ""}${e.description ? `<p>${esc(e.description)}</p>` : ""}</div>`)
            .join("")}`
        : "";
      const projHtml = draft.projects.length
        ? `<h4>Projects</h4>${draft.projects
            .map((p) => `<div style="margin-bottom:6px;"><strong>${esc(p.name || "Project")}</strong>${p.technologies?.length ? ` <span style="color:#64748b;">[${esc(p.technologies.join(", "))}]</span>` : ""}${p.description ? `<p>${esc(p.description)}</p>` : ""}</div>`)
            .join("")}`
        : "";
      const eduHtml = draft.education.length
        ? `<h4>Education</h4>${draft.education
            .map((e) => `<p><strong>${esc(e.degree || "Degree")}</strong>${e.institution ? `, ${esc(e.institution)}` : ""}${e.end_year ? ` (${esc(e.end_year)})` : ""}${e.grade ? ` — ${esc(e.grade)}` : ""}</p>`)
            .join("")}`
        : "";
      const skillsHtml =
        draft.skills.technical.length || draft.skills.soft.length
          ? `<h4>Skills</h4>${draft.skills.technical.length ? `<p><strong>Technical:</strong> ${esc(draft.skills.technical.join(", "))}</p>` : ""}${draft.skills.soft.length ? `<p><strong>Soft:</strong> ${esc(draft.skills.soft.join(", "))}</p>` : ""}`
          : "";
      const certHtml = draft.certifications.length
        ? `<h4>Certifications</h4><ul>${draft.certifications.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>`
        : "";
      const achHtml = draft.achievements.length
        ? `<h4>Achievements</h4><ul>${draft.achievements.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>`
        : "";
      const sumHtml = draft.summary ? `<h4>Professional Summary</h4><p>${esc(draft.summary)}</p>` : "";

      box.className = `rm-sheet rm-tpl-${activeTpl}`;
      if (activeTpl === "two_column_pro") {
        box.innerHTML = `
          <div class="rm-side">
            <h2>${esc(draft.full_name || "Your Name")}</h2>
            ${[draft.email, draft.phone, draft.current_city].filter(Boolean).map((x) => `<p style="font-size:10px;opacity:0.9;">${esc(x)}</p>`).join("")}
            ${draft.skills.technical.length ? `<h4>Technical Skills</h4><ul>${draft.skills.technical.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}
            ${draft.skills.soft.length ? `<h4>Soft Skills</h4><ul>${draft.skills.soft.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}
            ${draft.certifications.length ? `<h4>Certifications</h4><ul>${draft.certifications.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}
          </div>
          <div class="rm-main">${sumHtml}${expHtml}${projHtml}${eduHtml}${achHtml}</div>
        `;
      } else {
        const bodyOrder =
          activeTpl === "fresher_campus"
            ? `${sumHtml}${eduHtml}${projHtml}${skillsHtml}${expHtml}${certHtml}${achHtml}`
            : `${sumHtml}${skillsHtml}${expHtml}${projHtml}${eduHtml}${certHtml}${achHtml}`;
        box.innerHTML = `
          <div class="rm-hdr">
            <h2 style="font-size:20px;font-weight:800;margin:0;">${esc(draft.full_name || "Your Name")}</h2>
            ${contact ? `<small style="font-size:10.5px;opacity:0.9;">${esc(contact)}</small>` : ""}
          </div>
          <div class="rm-body">${bodyOrder}</div>
        `;
      }
      renderAtsPanel(analyzeLocal());
    };

    root.innerHTML = `
      <div class="page-head">
        <div>
          <h1>Resume Maker</h1>
          <p>Choose from 5 ATS-friendly templates, edit live side-by-side, and export crisp PDF or DOCX resumes.</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button id="rm-save-prof" class="btn btn-secondary btn-sm">💾 Save to Profile</button>
          <button id="rm-dl-docx" class="btn btn-secondary btn-sm">⬇ Download DOCX</button>
          <button id="rm-dl-pdf" class="btn btn-primary btn-sm">⬇ Download PDF</button>
        </div>
      </div>
      <div id="rm-msg">${flash}</div>

      <div class="section-gap">
        <!-- 5 Template Picker -->
        <div class="card">
          <label class="field-label" style="margin-bottom:8px;">Select Resume Template (5 Designs)</label>
          <div class="tpl-grid">
            ${templates
              .map(
                (t) => `<button type="button" class="tpl-card ${t.id === activeTpl ? "active" : ""}" data-tpl="${esc(t.id)}">
                  <div class="tpl-swatch" style="background:${esc(t.accent)};"></div>
                  <strong>${esc(t.name)}</strong>
                  <small>${esc(t.best_for)}</small>
                </button>`
              )
              .join("")}
          </div>
        </div>

        <!-- Live ATS Score & Best-Suited Job Titles -->
        <div class="card rm-ats-card stack">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
            <div>
              <h3 style="font-size:16px;margin:0;">ATS Score &amp; Suited Job Titles</h3>
              <p style="font-size:12px;color:#475569;margin-top:2px;">Updates live as you edit your resume or switch templates. Optionally paste a job description to score exact keyword match.</p>
            </div>
            <button type="button" id="rm-analyze-btn" class="btn btn-primary btn-sm">Check ATS for Job</button>
          </div>
          <div class="grid-2" style="gap:10px;">
            <div>
              <label class="field-label" for="rm-target-title">Target Job Title (optional)</label>
              <input id="rm-target-title" class="input" placeholder="e.g. Python Backend Developer" value="${esc(targetTitle)}" />
            </div>
            <div>
              <label class="field-label" for="rm-target-jd">Paste Job Description (optional)</label>
              <input id="rm-target-jd" class="input" placeholder="Paste key JD requirements to check keyword match..." value="${esc(targetJd)}" />
            </div>
          </div>
          <div id="rm-ats-panel"></div>
        </div>

        <!-- Split Editor + Live Preview -->
        <div class="rm-layout">
          <div class="stack">
            <div class="card stack">
              <h3>Header &amp; Summary</h3>
              <div class="grid-2">
                <div><label class="field-label">Full Name</label><input id="rm-name" class="input" value="${esc(draft.full_name)}" /></div>
                <div><label class="field-label">Email</label><input id="rm-email" class="input" value="${esc(draft.email)}" /></div>
                <div><label class="field-label">Phone</label><input id="rm-phone" type="tel" class="input" placeholder="+91 XXXXX XXXXX" value="${esc(draft.phone)}" /></div>
                <div><label class="field-label">City</label><input id="rm-city" class="input" placeholder="Bengaluru" value="${esc(draft.current_city)}" /></div>
              </div>
              <div><label class="field-label">Professional Summary</label><textarea id="rm-summary" rows="3" class="input" placeholder="Concise 2–3 line summary...">${esc(draft.summary)}</textarea></div>
              <div><label class="field-label">Technical Skills (comma-separated)</label><input id="rm-tech" class="input" placeholder="Python, SQL, React, Docker" value="${esc(draft.skills.technical.join(", "))}" /></div>
              <div><label class="field-label">Soft Skills (comma-separated)</label><input id="rm-soft" class="input" placeholder="Communication, Leadership" value="${esc(draft.skills.soft.join(", "))}" /></div>
            </div>

            <div class="card stack">
              <div style="display:flex;justify-content:space-between;align-items:center;"><h3>Experience</h3><button type="button" id="rm-add-exp" class="btn btn-secondary btn-sm">＋ Add Role</button></div>
              <div id="rm-exp-list" class="stack"></div>
            </div>

            <div class="card stack">
              <div style="display:flex;justify-content:space-between;align-items:center;"><h3>Projects</h3><button type="button" id="rm-add-proj" class="btn btn-secondary btn-sm">＋ Add Project</button></div>
              <div id="rm-proj-list" class="stack"></div>
            </div>

            <div class="card stack">
              <div style="display:flex;justify-content:space-between;align-items:center;"><h3>Education</h3><button type="button" id="rm-add-edu" class="btn btn-secondary btn-sm">＋ Add Education</button></div>
              <div id="rm-edu-list" class="stack"></div>
            </div>

            <div class="card stack">
              <h3>Certifications &amp; Achievements</h3>
              <div><label class="field-label">Certifications (one per line)</label><textarea id="rm-certs" rows="2" class="input" placeholder="AWS Cloud Practitioner">${esc(draft.certifications.join("\n"))}</textarea></div>
              <div><label class="field-label">Achievements (one per line)</label><textarea id="rm-achs" rows="2" class="input" placeholder="Winner, Smart India Hackathon">${esc(draft.achievements.join("\n"))}</textarea></div>
            </div>
          </div>

          <div class="rm-preview-wrap">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;font-size:11px;font-weight:700;text-transform:uppercase;color:#475569;">
              <span>Live A4 Preview</span>
              <span id="rm-tpl-label">Modern Executive</span>
            </div>
            <div id="rm-sheet" class="rm-sheet rm-tpl-modern_indigo"></div>
          </div>
        </div>
      </div>
    `;

    const renderDynamicLists = () => {
      $("#rm-exp-list").innerHTML = draft.experience
        .map(
          (e, i) => `<div style="border:1px solid #e2e8f0;border-radius:8px;padding:10px;" class="stack">
            <div class="grid-2">
              <input class="input" placeholder="Job Title" data-exp-f="title" data-i="${i}" value="${esc(e.title)}" />
              <input class="input" placeholder="Company" data-exp-f="company" data-i="${i}" value="${esc(e.company)}" />
              <input class="input" placeholder="Start (e.g. Jan 2023)" data-exp-f="start_date" data-i="${i}" value="${esc(e.start_date)}" />
              <input class="input" placeholder="End (e.g. Present)" data-exp-f="end_date" data-i="${i}" value="${esc(e.end_date)}" />
            </div>
            <textarea rows="2" class="input" placeholder="Key impact & responsibilities..." data-exp-f="description" data-i="${i}">${esc(e.description)}</textarea>
            <div style="text-align:right;"><button type="button" class="btn btn-danger btn-sm" data-rm-exp="${i}">Remove</button></div>
          </div>`
        )
        .join("") || `<small style="color:#64748b;">No experience added yet.</small>`;

      $("#rm-proj-list").innerHTML = draft.projects
        .map(
          (p, i) => `<div style="border:1px solid #e2e8f0;border-radius:8px;padding:10px;" class="stack">
            <div class="grid-2">
              <input class="input" placeholder="Project Name" data-proj-f="name" data-i="${i}" value="${esc(p.name)}" />
              <input class="input" placeholder="Tech (comma-separated)" data-proj-f="technologies" data-i="${i}" value="${esc((p.technologies || []).join(", "))}" />
            </div>
            <textarea rows="2" class="input" placeholder="What you built & results..." data-proj-f="description" data-i="${i}">${esc(p.description)}</textarea>
            <div style="text-align:right;"><button type="button" class="btn btn-danger btn-sm" data-rm-proj="${i}">Remove</button></div>
          </div>`
        )
        .join("") || `<small style="color:#64748b;">No projects added yet.</small>`;

      $("#rm-edu-list").innerHTML = draft.education
        .map(
          (e, i) => `<div style="border:1px solid #e2e8f0;border-radius:8px;padding:10px;" class="stack">
            <div class="grid-2">
              <input class="input" placeholder="Degree (e.g. B.Tech CSE)" data-edu-f="degree" data-i="${i}" value="${esc(e.degree)}" />
              <input class="input" placeholder="Institution" data-edu-f="institution" data-i="${i}" value="${esc(e.institution)}" />
              <input class="input" placeholder="Graduation Year" data-edu-f="end_year" data-i="${i}" value="${esc(e.end_year)}" />
              <input class="input" placeholder="CGPA / %" data-edu-f="grade" data-i="${i}" value="${esc(e.grade)}" />
            </div>
            <div style="text-align:right;"><button type="button" class="btn btn-danger btn-sm" data-rm-edu="${i}">Remove</button></div>
          </div>`
        )
        .join("") || `<small style="color:#64748b;">No education added yet.</small>`;

      root.querySelectorAll("[data-exp-f]").forEach((el) => {
        el.oninput = () => { draft.experience[el.dataset.i][el.dataset.expF] = el.value; renderSheet(); };
      });
      root.querySelectorAll("[data-proj-f]").forEach((el) => {
        el.oninput = () => {
          const f = el.dataset.projF;
          draft.projects[el.dataset.i][f] = f === "technologies" ? el.value.split(",").map((s) => s.trim()).filter(Boolean) : el.value;
          renderSheet();
        };
      });
      root.querySelectorAll("[data-edu-f]").forEach((el) => {
        el.oninput = () => { draft.education[el.dataset.i][el.dataset.eduF] = el.value; renderSheet(); };
      });
      root.querySelectorAll("[data-rm-exp]").forEach((b) => { b.onclick = () => { draft.experience.splice(Number(b.dataset.rmExp), 1); renderDynamicLists(); renderSheet(); }; });
      root.querySelectorAll("[data-rm-proj]").forEach((b) => { b.onclick = () => { draft.projects.splice(Number(b.dataset.rmProj), 1); renderDynamicLists(); renderSheet(); }; });
      root.querySelectorAll("[data-rm-edu]").forEach((b) => { b.onclick = () => { draft.education.splice(Number(b.dataset.rmEdu), 1); renderDynamicLists(); renderSheet(); }; });
    };

    // Wire template picker
    root.querySelectorAll("[data-tpl]").forEach((btn) => {
      btn.onclick = () => {
        activeTpl = btn.dataset.tpl;
        root.querySelectorAll("[data-tpl]").forEach((c) => c.classList.toggle("active", c.dataset.tpl === activeTpl));
        const found = templates.find((t) => t.id === activeTpl);
        $("#rm-tpl-label").textContent = found ? found.name : activeTpl;
        renderSheet();
      };
    });

    // Wire top inputs live
    [["rm-name", "full_name"], ["rm-email", "email"], ["rm-phone", "phone"], ["rm-city", "current_city"], ["rm-summary", "summary"]].forEach(([id, key]) => {
      $(`#${id}`).oninput = (e) => { draft[key] = e.target.value; renderSheet(); };
    });
    $("#rm-tech").oninput = (e) => { draft.skills.technical = e.target.value.split(",").map((s) => s.trim()).filter(Boolean); renderSheet(); };
    $("#rm-soft").oninput = (e) => { draft.skills.soft = e.target.value.split(",").map((s) => s.trim()).filter(Boolean); renderSheet(); };
    $("#rm-certs").oninput = (e) => { draft.certifications = e.target.value.split("\n").map((s) => s.trim()).filter(Boolean); renderSheet(); };
    $("#rm-achs").oninput = (e) => { draft.achievements = e.target.value.split("\n").map((s) => s.trim()).filter(Boolean); renderSheet(); };

    // Wire live Target Job / JD ATS check
    $("#rm-target-title").oninput = (e) => { targetTitle = e.target.value; renderAtsPanel(analyzeLocal()); };
    $("#rm-target-jd").oninput = (e) => { targetJd = e.target.value; renderAtsPanel(analyzeLocal()); };
    $("#rm-analyze-btn").onclick = async () => {
      const btn = $("#rm-analyze-btn");
      btn.disabled = true;
      btn.textContent = "Scoring...";
      try {
        if (state.previewMode) {
          renderAtsPanel(analyzeLocal());
        } else {
          const report = await api("/resume/analyze", {
            method: "POST",
            body: JSON.stringify({
              template: activeTpl,
              resume_data: draft,
              target_job_title: targetTitle.trim(),
              job_description: targetJd.trim(),
            }),
          });
          renderAtsPanel(report);
        }
      } catch (_err) {
        renderAtsPanel(analyzeLocal());
      } finally {
        btn.disabled = false;
        btn.textContent = "Check ATS for Job";
      }
    };

    $("#rm-add-exp").onclick = () => { draft.experience.push({ title: "", company: "", start_date: "", end_date: "", description: "" }); renderDynamicLists(); renderSheet(); };
    $("#rm-add-proj").onclick = () => { draft.projects.push({ name: "", technologies: [], description: "" }); renderDynamicLists(); renderSheet(); };
    $("#rm-add-edu").onclick = () => { draft.education.push({ degree: "", institution: "", end_year: "", grade: "" }); renderDynamicLists(); renderSheet(); };

    $("#rm-save-prof").onclick = async () => {
      try {
        await api("/resume/profile", { method: "PUT", body: JSON.stringify(draft) });
        $("#rm-msg").innerHTML = alertHtml("success", "Resume details saved to your Candidate Profile!");
      } catch (err) {
        $("#rm-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    const doDownload = async (fmt) => {
      if (state.previewMode) {
        $("#rm-msg").innerHTML = alertHtml("info", "PDF/DOCX export requires your live backend connected.");
        return;
      }
      const btn = fmt === "pdf" ? $("#rm-dl-pdf") : $("#rm-dl-docx");
      btn.disabled = true;
      try {
        const res = await fetch(`${API_BASE}/resume/build`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}),
          },
          body: JSON.stringify({ template: activeTpl, format: fmt, resume_data: draft }),
        });
        if (!res.ok) throw new Error("Failed to generate resume file.");
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        const safe = (draft.full_name || "Resume").trim().replace(/\s+/g, "_");
        a.href = url;
        a.download = `${safe}_${activeTpl}.${fmt}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        $("#rm-msg").innerHTML = alertHtml("success", `Downloaded ${safe}_${activeTpl}.${fmt}!`);
      } catch (err) {
        $("#rm-msg").innerHTML = alertHtml("error", err.message);
      } finally {
        btn.disabled = false;
      }
    };
    $("#rm-dl-pdf").onclick = () => doDownload("pdf");
    $("#rm-dl-docx").onclick = () => doDownload("docx");

    renderDynamicLists();
    renderSheet();
  }

  /* ---------------- Reusable Job Details Modal (Full JD, Requirements & Skills) ---------------- */
  function extractJobRequirements(description) {
    const raw = String(description || "").trim();
    if (!raw) return [];
    const lines = raw.split(/\r?\n+/).map((l) => l.trim()).filter(Boolean);
    const reqItems = [];
    let inReqSection = false;
    const headingRe = /^(requirements?|qualifications?|what we['’]?re looking for|must[- ]have|skills?( required)?|eligibility|key responsibilities|responsibilities|what you['’]?ll do|you have|preferred)\b[:\s-]*$/i;
    const otherHeadingRe = /^(about us|about the company|benefits?|perks|compensation|how to apply|who we are)\b[:\s-]*$/i;
    const bulletRe = /^([•●▪◦\-*+]|\d+[.)])\s+/;

    for (const line of lines) {
      if (headingRe.test(line)) { inReqSection = true; continue; }
      if (otherHeadingRe.test(line)) { inReqSection = false; continue; }
      if (bulletRe.test(line)) {
        const cleaned = line.replace(bulletRe, "").trim();
        if (cleaned.length >= 4) reqItems.push(cleaned);
      } else if (inReqSection && line.length >= 8 && line.length <= 260) {
        reqItems.push(line);
      }
    }
    if (reqItems.length === 0) {
      const sentences = raw.split(/(?<=[.!?])\s+/);
      for (const s of sentences) {
        const st = s.trim();
        if (st.length >= 16 && st.length <= 260 && /(experience|required|proficient|knowledge|degree|b\.tech|familiar|strong|must|skills?|years?|build|design|develop)/i.test(st)) {
          reqItems.push(st);
        }
      }
    }
    return [...new Set(reqItems)].slice(0, 15);
  }

  function renderJobSkillChips(requiredSkills, matchedSkills, missingSkills) {
    const matched = matchedSkills || [];
    const missing = missingSkills || [];
    const required = requiredSkills || [];
    const seen = new Set([...matched, ...missing].map((s) => String(s).toLowerCase()));
    const extraReq = required.filter((s) => !seen.has(String(s).toLowerCase()));

    const chips = [
      ...matched.map((s) => `<span class="chip chip-ok">✓ ${esc(s)}</span>`),
      ...missing.map((s) => `<span class="chip chip-miss">Missing: ${esc(s)}</span>`),
      ...extraReq.map((s) => `<span class="badge badge-prepared" style="margin:2px 4px 2px 0;">${esc(s)}</span>`),
    ];
    return chips.length ? chips.join("") : `<span style="font-size:12px;color:#64748b;">No structured skills extracted — review full description below.</span>`;
  }

  function openJobDetailsModal(job, matchMeta = {}, onPrepare = null) {
    const existing = document.getElementById("jd-modal-backdrop");
    if (existing) existing.remove();

    const desc = String(job.description || "").trim() || "No detailed job description provided by source.";
    const reqs = extractJobRequirements(desc);
    const matched = matchMeta.matching_skills || [];
    const missing = matchMeta.missing_skills || [];
    const required = job.required_skills || [];
    const driveMeta = [job.walkin_date, job.walkin_time, job.venue].filter(Boolean).join(" · ");

    const backdrop = document.createElement("div");
    backdrop.id = "jd-modal-backdrop";
    backdrop.className = "jd-modal-backdrop";
    backdrop.innerHTML = `
      <div class="jd-modal" role="dialog" aria-modal="true" aria-label="Job Details">
        <div class="jd-modal-head">
          <div style="min-width:0;flex:1;">
            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
              <h2 style="font-size:19px;margin:0;color:#0f172a;">${esc(job.title)}</h2>
              ${job.source ? badgeHtml(job.source) : ""}
              ${job.employment_type === "walk-in" || job.is_walkin ? `<span class="badge badge-interview_invitation">Walk-In</span>` : ""}
            </div>
            <p style="font-size:13px;font-weight:600;color:#334155;margin-top:4px;">${esc(job.company)} · ${esc(job.location)}</p>
            <div class="jd-meta-row" style="margin-top:8px;">
              ${job.salary ? `<span class="jd-meta-pill" style="color:#047857;">💰 ${esc(job.salary)}</span>` : ""}
              ${job.experience ? `<span class="jd-meta-pill">🧭 ${esc(job.experience)}</span>` : ""}
              ${job.work_mode ? `<span class="jd-meta-pill">🏢 ${esc(job.work_mode)}</span>` : ""}
              ${job.employment_type ? `<span class="jd-meta-pill">💼 ${esc(job.employment_type)}</span>` : ""}
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;flex-shrink:0;">
            ${matchMeta.match_score != null ? scoreRingHtml(matchMeta.match_score) : ""}
            <button type="button" id="jd-modal-close" class="btn btn-secondary btn-sm" aria-label="Close">✕</button>
          </div>
        </div>

        <div class="jd-modal-body">
          ${driveMeta ? `<div class="jd-section-box" style="background:#eef2ff;border-color:#c7d2fe;"><h4>Walk-In Drive Details</h4><p style="font-size:13px;color:#312e81;font-weight:600;">${esc(driveMeta)}</p></div>` : ""}
          ${matchMeta.explanation ? `<div class="jd-section-box"><h4>Match Summary</h4><p style="font-size:13px;color:#334155;">${esc(matchMeta.explanation)}</p></div>` : ""}

          <div class="jd-section-box">
            <h4>All Required Skills (${Math.max(required.length, matched.length + missing.length)})</h4>
            <div style="line-height:1.8;">${renderJobSkillChips(required, matched, missing)}</div>
          </div>

          ${reqs.length ? `
            <div class="jd-section-box">
              <h4>Key Requirements &amp; Qualifications (${reqs.length})</h4>
              <ul class="jd-req-list">${reqs.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
            </div>` : ""}

          <div class="jd-section-box">
            <h4>Full Job Description</h4>
            <div class="jd-desc-text">${esc(desc)}</div>
          </div>
        </div>

        <div class="jd-modal-foot">
          ${job.job_url ? `<a href="${esc(job.job_url)}" target="_blank" rel="noreferrer" class="btn btn-secondary btn-sm">Open Source Posting ↗</a>` : ""}
          <button type="button" id="jd-modal-ats" class="btn btn-secondary btn-sm">Check ATS in Resume Maker</button>
          ${onPrepare ? `<button type="button" id="jd-modal-prep" class="btn btn-primary btn-sm">✨ Prepare Application</button>` : ""}
          <button type="button" id="jd-modal-done" class="btn btn-secondary btn-sm">Close</button>
        </div>
      </div>
    `;

    const closeModal = () => backdrop.remove();
    backdrop.onclick = (e) => { if (e.target === backdrop) closeModal(); };
    backdrop.querySelector("#jd-modal-close").onclick = closeModal;
    backdrop.querySelector("#jd-modal-done").onclick = closeModal;
    backdrop.querySelector("#jd-modal-ats").onclick = () => {
      state.pendingAtsJob = { title: job.title || "", description: desc };
      closeModal();
      navigate("resumemaker");
    };
    const prepBtn = backdrop.querySelector("#jd-modal-prep");
    if (prepBtn && onPrepare) {
      prepBtn.onclick = async () => {
        prepBtn.disabled = true;
        prepBtn.textContent = "Preparing...";
        closeModal();
        await onPrepare();
      };
    }
    document.body.appendChild(backdrop);
  }

  /* ---------------- Page 3: Job Discovery ---------------- */
  async function renderJobs(root, flash = "", opts = {}) {
    const queryVal = opts.query ?? "Python";
    const locVal = opts.location ?? "India";
    const minScoreVal = opts.minScore ?? 0;
    const modeVal = opts.workMode ?? "";

    const qs = new URLSearchParams();
    qs.set("min_score", String(minScoreVal));
    if (locVal.trim()) qs.set("location", locVal.trim());
    if (modeVal) qs.set("work_mode", modeVal);
    const matches = await api(`/jobs/matches?${qs.toString()}`);

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Job Discovery &amp; Matching</h1><p>Searches Remotive, Arbeitnow, saved Greenhouse/Lever boards, and provides links for Indian job boards.</p></div>
        <button id="toggle-import" class="btn btn-secondary">＋ Import Job Manually</button>
      </div>
      <div id="jobs-msg">${flash}</div>

      <div class="section-gap">
        <form id="import-form" class="card stack hidden">
          <h3>Import Job from Any Platform</h3>
          <p style="font-size:12px;color:#64748b;">Paste any posting from LinkedIn, Naukri, Indeed, Wellfound, or Internshala to score it and tailor your application.</p>
          <div class="grid-3">
            <input id="imp-title" class="input" required placeholder="Job Title" />
            <input id="imp-company" class="input" required placeholder="Company" />
            <input id="imp-loc" class="input" required placeholder="Location" value="Bengaluru" />
            <select id="imp-src" class="input">
              <option value="linkedin">LinkedIn</option><option value="naukri">Naukri</option>
              <option value="indeed">Indeed</option><option value="wellfound">Wellfound</option>
              <option value="internshala">Internshala</option><option value="company_career">Company Career Site</option>
            </select>
            <input id="imp-url" type="url" class="input" required placeholder="Original Job URL (https://...)" />
            <input id="imp-sal" class="input" placeholder="Salary (e.g. 15–22 LPA)" />
          </div>
          <textarea id="imp-desc" rows="3" minlength="10" class="input" required placeholder="Paste the full job description..."></textarea>
          <div style="display:flex;justify-content:flex-end;gap:8px;">
            <button type="button" id="cancel-import" class="btn btn-secondary">Cancel</button>
            <button type="submit" class="btn btn-primary">Import &amp; Match</button>
          </div>
        </form>

        <form id="search-form" class="card stack">
          <div class="grid-4">
            <div><label class="field-label">Role / Keyword</label><input id="s-query" class="input" value="${esc(queryVal)}" placeholder="Python" /></div>
            <div><label class="field-label">Location</label><input id="s-loc" class="input" value="${esc(locVal)}" placeholder="Bengaluru / India" /></div>
            <div><label class="field-label">Extra Greenhouse Boards</label><input id="s-gh" class="input" placeholder="razorpay, postman" /></div>
            <div><label class="field-label">Extra Lever Companies</label><input id="s-lv" class="input" placeholder="company-slug" /></div>
          </div>
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;">
            <div style="display:flex;gap:12px;align-items:center;font-size:12px;color:#475569;">
              <label>Min Score:
                <select id="s-min" class="input" style="width:auto;display:inline-block;padding:4px 8px;">
                  ${[0, 50, 65, 80].map((v) => `<option value="${v}" ${Number(minScoreVal) === v ? "selected" : ""}>${v}%+</option>`).join("")}
                </select>
              </label>
              <label>Work Mode:
                <select id="s-mode" class="input" style="width:auto;display:inline-block;padding:4px 8px;">
                  ${["", "remote", "hybrid", "onsite"].map((m) => `<option value="${m}" ${modeVal === m ? "selected" : ""}>${m || "Any"}</option>`).join("")}
                </select>
              </label>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;">
              ${
                matches.length
                  ? `<button type="button" id="batch-prep-btn" class="btn btn-secondary" style="border-color:#c7d2fe;background:#eef2ff;color:#4338ca;">✨ Prepare All in ${esc(locVal || "All")} (${matches.length})</button>`
                  : ""
              }
              <button type="submit" id="search-btn" class="btn btn-primary">🔍 Search Jobs</button>
            </div>
          </div>
        </form>

        ${
          state.lastSearchReports.length
            ? `<div class="card">
                <h3 style="margin-bottom:10px;font-size:14px;">Source Connector Results</h3>
                <div class="grid-3">
                  ${state.lastSearchReports
                    .map(
                      (r) => `<div style="border:1px solid #e2e8f0;border-radius:8px;padding:10px;font-size:12px;">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                          <strong style="text-transform:capitalize;">${esc(r.source.replace(/_/g, " "))}</strong>
                          ${badgeHtml(r.status)}
                        </div>
                        <p style="margin-top:6px;color:#475569;">${esc(r.message)}</p>
                        ${r.discovery_url ? `<a href="${esc(r.discovery_url)}" target="_blank" rel="noreferrer" style="display:inline-block;margin-top:6px;font-weight:600;">Open discovery page ↗</a>` : ""}
                      </div>`
                    )
                    .join("")}
                </div>
              </div>`
            : ""
        }

        <div class="stack">
          ${
            matches.length === 0
              ? `<div class="card" style="text-align:center;color:#64748b;padding:36px;">No matched jobs yet for this filter. Click <strong>Search Jobs</strong> or import a job manually.</div>`
              : matches
                  .map(
                    (m) => `
                <div class="card" style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:16px;">
                  <div style="flex:1;min-width:260px;">
                    <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;">
                      <h3 style="font-size:17px;">${esc(m.job.title)}</h3>
                      ${badgeHtml(m.job.source)}
                      ${m.job.work_mode ? `<span class="badge badge-approved">${esc(m.job.work_mode)}</span>` : ""}
                    </div>
                    <p style="font-size:13px;font-weight:600;color:#334155;margin-top:4px;">
                      ${esc(m.job.company)} · <span style="color:#64748b;font-weight:400;">${esc(m.job.location)}</span>
                      ${m.job.experience ? `<span style="color:#475569;font-weight:400;"> · ${esc(m.job.experience)}</span>` : ""}
                      ${m.job.salary ? `<span style="color:#059669;"> · ${esc(m.job.salary)}</span>` : ""}
                    </p>
                    <p style="font-size:12px;color:#64748b;margin-top:6px;">${esc(m.explanation)}</p>
                    ${m.job.description ? `<p style="font-size:12px;color:#475569;margin-top:6px;line-height:1.45;">${esc(m.job.description.slice(0, 220))}${m.job.description.length > 220 ? "…" : ""}</p>` : ""}
                    <div style="margin-top:8px;">
                      ${renderJobSkillChips(m.job.required_skills, m.matching_skills, m.missing_skills)}
                    </div>
                  </div>
                  <div style="display:flex;flex-direction:column;align-items:flex-end;justify-content:space-between;gap:10px;">
                    ${scoreRingHtml(m.match_score)}
                    <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;">
                      <button class="btn btn-secondary btn-sm" data-view-job="${esc(m.job.id)}">📄 Job Details</button>
                      <a href="${esc(m.job.job_url)}" target="_blank" rel="noreferrer" class="btn btn-secondary btn-sm">Source ↗</a>
                      <button class="btn btn-primary btn-sm" data-prep="${esc(m.job.id)}">✨ Prepare</button>
                    </div>
                  </div>
                </div>`
                  )
                  .join("")
          }
        </div>
      </div>
    `;

    $("#toggle-import").onclick = () => $("#import-form").classList.toggle("hidden");
    $("#cancel-import").onclick = () => $("#import-form").classList.add("hidden");

    $("#import-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const m = await api("/jobs/import", {
          method: "POST",
          body: JSON.stringify({
            title: $("#imp-title").value.trim(),
            company: $("#imp-company").value.trim(),
            location: $("#imp-loc").value.trim(),
            source: $("#imp-src").value,
            job_url: $("#imp-url").value.trim(),
            salary: $("#imp-sal").value.trim() || undefined,
            description: $("#imp-desc").value.trim(),
          }),
        });
        renderJobs(root, alertHtml("success", `Imported "${m.job.title}" — Match Score: ${m.match_score}%`), {
          query: $("#s-query").value, location: $("#s-loc").value, minScore: $("#s-min").value, workMode: $("#s-mode").value,
        });
      } catch (err) {
        $("#jobs-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    $("#search-form").onsubmit = async (e) => {
      e.preventDefault();
      const btn = $("#search-btn");
      btn.disabled = true;
      btn.textContent = "Searching...";
      try {
        const res = await api("/jobs/search", {
          method: "POST",
          body: JSON.stringify({
            query: $("#s-query").value.trim(),
            location: $("#s-loc").value.trim(),
            greenhouse_boards: $("#s-gh").value.split(",").map((x) => x.trim()).filter(Boolean),
            lever_companies: $("#s-lv").value.split(",").map((x) => x.trim()).filter(Boolean),
          }),
        });
        state.lastSearchReports = res.source_reports || [];
        renderJobs(
          root,
          alertHtml("success", `Found ${res.total_found} role(s): ${res.new_jobs_added} new, ${res.duplicates_skipped} duplicate(s) skipped.`),
          { query: $("#s-query").value, location: $("#s-loc").value, minScore: $("#s-min").value, workMode: $("#s-mode").value }
        );
      } catch (err) {
        btn.disabled = false;
        btn.textContent = "🔍 Search Jobs";
        $("#jobs-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    $("#s-min").onchange = () =>
      renderJobs(root, "", { query: $("#s-query").value, location: $("#s-loc").value, minScore: $("#s-min").value, workMode: $("#s-mode").value });
    $("#s-mode").onchange = () =>
      renderJobs(root, "", { query: $("#s-query").value, location: $("#s-loc").value, minScore: $("#s-min").value, workMode: $("#s-mode").value });

    $("#batch-prep-btn")?.addEventListener("click", async () => {
      try {
        await api("/applications/prepare-batch", {
          method: "POST",
          body: JSON.stringify({ location: $("#s-loc").value.trim() || undefined, min_score: Number($("#s-min").value) }),
        });
        navigate("approvals");
      } catch (err) {
        $("#jobs-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    root.querySelectorAll("[data-view-job]").forEach((btn) => {
      btn.onclick = () => {
        const matchObj = matches.find((m) => m.job.id === btn.dataset.viewJob);
        if (!matchObj) return;
        openJobDetailsModal(
          matchObj.job,
          { match_score: matchObj.match_score, matching_skills: matchObj.matching_skills, missing_skills: matchObj.missing_skills, explanation: matchObj.explanation },
          async () => {
            try {
              await api("/applications/prepare", { method: "POST", body: JSON.stringify({ job_id: matchObj.job.id }) });
              navigate("approvals");
            } catch (err) {
              $("#jobs-msg").innerHTML = alertHtml("error", err.message);
            }
          }
        );
      };
    });

    root.querySelectorAll("[data-prep]").forEach((btn) => {
      btn.onclick = async () => {
        btn.disabled = true;
        btn.textContent = "Preparing...";
        try {
          await api("/applications/prepare", { method: "POST", body: JSON.stringify({ job_id: btn.dataset.prep }) });
          navigate("approvals");
        } catch (err) {
          btn.disabled = false;
          btn.textContent = "✨ Prepare";
          $("#jobs-msg").innerHTML = alertHtml("error", err.message);
        }
      };
    });
  }

  /* ---------------- Page 3b: Walk-In Drives (Last 30 Days) ---------------- */
  async function renderWalkIns(root, flash = "", locVal = "Bengaluru", daysVal = 30, titleVal = "") {
    const qs = new URLSearchParams({ location: locVal, days: String(daysVal) });
    if (titleVal.trim()) qs.set("query", titleVal.trim());
    const data = await api(`/jobs/walk-ins?${qs.toString()}`);

    root.innerHTML = `
      <div class="page-head">
        <div>
          <h1>Walk-In Drives (Monthly)</h1>
          <p>Search walk-in interview drives by <strong>job title</strong> and <strong>location</strong> for the past ${data.days} days, plus 30-day links across Indian job boards.</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button id="wi-daily-btn" class="btn btn-secondary">🔄 Run Daily Check</button>
          <button id="wi-toggle-add" class="btn btn-primary">＋ Add Walk-In Drive</button>
        </div>
      </div>
      <div id="wi-msg">${flash}</div>

      <div class="section-gap">
        <!-- Filter Bar -->
        <form id="wi-filter-form" class="card" style="display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;padding:16px;">
          <div style="flex:1;min-width:200px;">
            <label class="field-label" for="wi-title">Job Title / Role</label>
            <input id="wi-title" class="input" list="walkin-roles" value="${esc(titleVal)}" placeholder="Python Developer, QA, Data Analyst..." />
            <datalist id="walkin-roles">
              <option value="Software Engineer"></option><option value="Python Developer"></option><option value="Java Developer"></option>
              <option value="Full Stack Developer"></option><option value="Frontend Developer"></option><option value="Backend Developer"></option>
              <option value="Data Analyst"></option><option value="QA Engineer"></option><option value="DevOps Engineer"></option>
              <option value="Support Engineer"></option><option value="Business Analyst"></option><option value="Intern"></option>
            </datalist>
          </div>
          <div style="flex:1;min-width:190px;">
            <label class="field-label" for="wi-loc">City / Location</label>
            <input id="wi-loc" class="input" list="india-cities" value="${esc(locVal)}" placeholder="Bengaluru, Hyderabad, Chennai..." />
            <datalist id="india-cities">
              <option value="Bengaluru"></option><option value="Hyderabad"></option><option value="Pune"></option>
              <option value="Mumbai"></option><option value="Chennai"></option><option value="Delhi"></option>
              <option value="Gurugram"></option><option value="Noida"></option><option value="Kolkata"></option><option value="Tirupati"></option><option value="India"></option>
            </datalist>
          </div>
          <div>
            <label class="field-label" for="wi-days">Time Window</label>
            <select id="wi-days" class="input" style="width:auto;">
              <option value="7" ${Number(daysVal) === 7 ? "selected" : ""}>Last 7 Days</option>
              <option value="15" ${Number(daysVal) === 15 ? "selected" : ""}>Last 15 Days</option>
              <option value="30" ${Number(daysVal) === 30 ? "selected" : ""}>Last 30 Days (1 Month)</option>
              <option value="60" ${Number(daysVal) === 60 ? "selected" : ""}>Last 60 Days</option>
            </select>
          </div>
          <button type="submit" class="btn btn-primary">Show Walk-Ins</button>
        </form>

        <!-- Add Walk-In Form -->
        <form id="wi-add-form" class="card stack hidden">
          <h3>Save a Walk-In Interview Drive</h3>
          <div class="grid-3">
            <div>
              <label class="field-label" for="wa-title">Job Title *</label>
              <input id="wa-title" class="input" list="walkin-roles" required value="${esc(titleVal)}" placeholder="e.g. Software Engineer" />
            </div>
            <div>
              <label class="field-label" for="wa-comp">Company Name *</label>
              <input id="wa-comp" class="input" required placeholder="e.g. Infosys" />
            </div>
            <div>
              <label class="field-label" for="wa-loc">Location / City *</label>
              <input id="wa-loc" class="input" list="india-cities" required value="${esc(locVal)}" placeholder="e.g. Bengaluru" />
            </div>
            <div>
              <label class="field-label" for="wa-venue">Venue / Office Address</label>
              <input id="wa-venue" class="input" placeholder="Building, tech park, landmark" />
            </div>
            <div>
              <label class="field-label" for="wa-date">Walk-In Date</label>
              <input id="wa-date" type="date" class="input" />
            </div>
            <div>
              <label class="field-label" for="wa-time">Timing</label>
              <input id="wa-time" class="input" placeholder="e.g. 9:30 AM – 2:00 PM" />
            </div>
            <div>
              <label class="field-label" for="wa-sal">Salary Package</label>
              <input id="wa-sal" class="input" placeholder="e.g. 4–8 LPA" />
            </div>
            <div>
              <label class="field-label" for="wa-exp">Experience</label>
              <input id="wa-exp" class="input" placeholder="e.g. 0–2 yrs" />
            </div>
            <div>
              <label class="field-label" for="wa-url">Source / Registration URL *</label>
              <input id="wa-url" type="url" class="input" required placeholder="https://..." />
            </div>
          </div>
          <div>
            <label class="field-label" for="wa-desc">Eligibility &amp; Interview Details</label>
            <textarea id="wa-desc" rows="2" class="input" placeholder="Eligibility, documents to carry, interview rounds..."></textarea>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;">
            <button type="button" id="wa-cancel" class="btn btn-secondary">Cancel</button>
            <button type="submit" class="btn btn-primary">Save &amp; Match Walk-In</button>
          </div>
        </form>

        <!-- Direct 30-Day Platform Walk-In Links -->
        <div class="card">
          <h3 style="font-size:15px;margin-bottom:4px;">All ${data.query ? `${esc(data.query)} ` : ""}Walk-In Listings in ${esc(data.location)} (Past ${data.days} Days)</h3>
          <p style="font-size:12px;color:#64748b;margin-bottom:12px;">${esc(data.note)}</p>
          <div class="grid-2">
            ${(data.platform_links || [])
              .map(
                (l) => `<a href="${esc(l.url)}" target="_blank" rel="noreferrer" class="card" style="padding:14px;display:flex;justify-content:space-between;align-items:center;gap:10px;text-decoration:none;border-color:#c7d2fe;">
                  <div><strong style="color:#0f172a;font-size:14px;">${esc(l.platform)}</strong>
                  <div style="font-size:12px;color:#64748b;">${esc(l.note)}</div></div>
                  <span class="badge badge-approved">Open ↗</span>
                </a>`
              )
              .join("")}
          </div>
        </div>

        <!-- Saved / Discovered Walk-Ins List -->
        <div class="stack">
          <h3 style="font-size:16px;">Tracked Walk-In Drives (${data.total_walkins})${data.query ? ` — "${esc(data.query)}"` : ""} in ${esc(data.location)}</h3>
          ${
            data.walk_ins.length === 0
              ? `<div class="card" style="text-align:center;color:#64748b;padding:34px;">No walk-in drives saved${data.query ? ` for <strong>${esc(data.query)}</strong>` : ""} in <strong>${esc(data.location)}</strong> for the last ${data.days} days yet. Click <strong>Run Daily Check</strong> or open one of the 30-day links above and click <strong>Add Walk-In Drive</strong>!</div>`
              : data.walk_ins
                  .map(
                    (w) => `<div class="card" style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:14px;">
                      <div style="flex:1;min-width:260px;">
                        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
                          <h3 style="font-size:16px;">${esc(w.title)}</h3>
                          <span class="badge badge-interview_invitation">Walk-In</span>
                          ${badgeHtml(w.source)}
                        </div>
                        <p style="font-size:13px;font-weight:600;color:#334155;margin-top:4px;"><strong>Company:</strong> ${esc(w.company)} · <strong>Location:</strong> ${esc(w.location)}${w.experience ? ` · ${esc(w.experience)}` : ""}${w.salary ? ` · <span style="color:#059669;">${esc(w.salary)}</span>` : ""}</p>
                        ${w.venue || w.walkin_date || w.walkin_time ? `<p style="font-size:12px;color:#4338ca;margin-top:4px;"><strong>Drive Details:</strong> ${esc([w.walkin_date, w.walkin_time, w.venue].filter(Boolean).join(" · "))}</p>` : ""}
                        <p style="font-size:12px;color:#64748b;margin-top:6px;">${esc((w.description || "").slice(0, 260))}${(w.description || "").length > 260 ? "…" : ""}</p>
                        ${(w.required_skills || []).length || (w.matching_skills || []).length || (w.missing_skills || []).length ? `<div style="margin-top:8px;">${renderJobSkillChips(w.required_skills, w.matching_skills, w.missing_skills)}</div>` : ""}
                      </div>
                      <div style="display:flex;flex-direction:column;align-items:flex-end;gap:8px;">
                        ${w.match_score != null ? scoreRingHtml(w.match_score) : ""}
                        <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;">
                          <button class="btn btn-secondary btn-sm" data-wi-view="${esc(w.id)}">📄 Job Details</button>
                          <a href="${esc(w.job_url)}" target="_blank" rel="noreferrer" class="btn btn-secondary btn-sm">Source ↗</a>
                          <button class="btn btn-primary btn-sm" data-wi-prep="${esc(w.id)}">Prepare Resume</button>
                        </div>
                      </div>
                    </div>`
                  )
                  .join("")
          }
        </div>
      </div>
    `;

    $("#wi-toggle-add").onclick = () => $("#wi-add-form").classList.toggle("hidden");
    $("#wa-cancel").onclick = () => $("#wi-add-form").classList.add("hidden");

    $("#wi-filter-form").onsubmit = (e) => {
      e.preventDefault();
      renderWalkIns(
        root,
        "",
        $("#wi-loc").value.trim() || "India",
        Number($("#wi-days").value),
        $("#wi-title").value.trim()
      );
    };

    $("#wi-daily-btn").onclick = async () => {
      const btn = $("#wi-daily-btn");
      btn.disabled = true;
      btn.textContent = "Checking...";
      try {
        const res = await api("/jobs/daily-check", { method: "POST" });
        renderWalkIns(
          root,
          alertHtml("success", res.message),
          $("#wi-loc").value.trim() || "India",
          Number($("#wi-days").value),
          $("#wi-title").value.trim()
        );
      } catch (err) {
        btn.disabled = false;
        btn.textContent = "🔄 Run Daily Check";
        $("#wi-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    $("#wi-add-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api("/jobs/walk-ins/add", {
          method: "POST",
          body: JSON.stringify({
            title: $("#wa-title").value.trim(),
            company: $("#wa-comp").value.trim(),
            location: $("#wa-loc").value.trim(),
            venue: $("#wa-venue").value.trim(),
            walkin_date: $("#wa-date").value,
            walkin_time: $("#wa-time").value.trim(),
            salary: $("#wa-sal").value.trim() || undefined,
            experience: $("#wa-exp").value.trim() || undefined,
            job_url: $("#wa-url").value.trim(),
            description: $("#wa-desc").value.trim(),
          }),
        });
        renderWalkIns(
          root,
          alertHtml("success", "Walk-in drive saved and matched!"),
          $("#wa-loc").value.trim(),
          Number($("#wi-days").value),
          $("#wi-title").value.trim()
        );
      } catch (err) {
        $("#wi-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    root.querySelectorAll("[data-wi-view]").forEach((btn) => {
      btn.onclick = () => {
        const w = (data.walk_ins || []).find((item) => item.id === btn.dataset.wiView);
        if (!w) return;
        openJobDetailsModal(
          { ...w, is_walkin: true },
          { match_score: w.match_score, matching_skills: w.matching_skills, missing_skills: w.missing_skills },
          async () => {
            try {
              await api("/applications/prepare", { method: "POST", body: JSON.stringify({ job_id: w.id }) });
              navigate("approvals");
            } catch (err) {
              $("#wi-msg").innerHTML = alertHtml("error", err.message);
            }
          }
        );
      };
    });

    root.querySelectorAll("[data-wi-prep]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          await api("/applications/prepare", { method: "POST", body: JSON.stringify({ job_id: btn.dataset.wiPrep }) });
          navigate("approvals");
        } catch (err) {
          $("#wi-msg").innerHTML = alertHtml("error", err.message);
        }
      };
    });
  }

  /* ---------------- Page 3c: Company Platforms Directory ---------------- */
  const COMPANY_DIRECTORY = [
    // IT Services & Consulting
    { name: "TCS", category: "IT Services", locations: "Bengaluru, Hyderabad, Chennai, Pune, Mumbai", url: "https://www.tcs.com/careers", type: "Direct Portal" },
    { name: "Infosys", category: "IT Services", locations: "Bengaluru, Hyderabad, Pune, Mysuru, Chennai", url: "https://www.infosys.com/careers/", type: "Direct Portal" },
    { name: "Wipro", category: "IT Services", locations: "Bengaluru, Hyderabad, Pune, Chennai, Noida", url: "https://careers.wipro.com/", type: "Direct Portal" },
    { name: "HCLTech", category: "IT Services", locations: "Noida, Bengaluru, Chennai, Hyderabad, Pune", url: "https://www.hcltech.com/careers", type: "Direct Portal" },
    { name: "Tech Mahindra", category: "IT Services", locations: "Pune, Hyderabad, Bengaluru, Noida, Chennai", url: "https://careers.techmahindra.com/", type: "Direct Portal" },
    { name: "Cognizant", category: "IT Services", locations: "Chennai, Bengaluru, Hyderabad, Pune, Kolkata", url: "https://careers.cognizant.com/", type: "Direct Portal" },
    { name: "Accenture", category: "IT Services", locations: "Bengaluru, Hyderabad, Mumbai, Pune, Gurugram", url: "https://www.accenture.com/in-en/careers", type: "Direct Portal" },
    { name: "Capgemini", category: "IT Services", locations: "Mumbai, Bengaluru, Pune, Hyderabad, Noida", url: "https://www.capgemini.com/in-en/careers/", type: "Direct Portal" },
    { name: "LTIMindtree", category: "IT Services", locations: "Bengaluru, Mumbai, Pune, Hyderabad, Chennai", url: "https://www.ltimindtree.com/careers/", type: "Direct Portal" },
    { name: "Mphasis", category: "IT Services", locations: "Bengaluru, Pune, Chennai, Hyderabad", url: "https://careers.mphasis.com/", type: "Direct Portal" },
    { name: "Persistent Systems", category: "IT Services", locations: "Pune, Bengaluru, Hyderabad, Nagpur", url: "https://careers.persistent.com/", type: "Direct Portal" },
    { name: "Deloitte India", category: "IT Services", locations: "Hyderabad, Bengaluru, Mumbai, Gurugram, Pune", url: "https://www2.deloitte.com/in/en/careers.html", type: "Direct Portal" },
    { name: "EY India", category: "IT Services", locations: "Bengaluru, Gurugram, Mumbai, Hyderabad, Kochi", url: "https://www.ey.com/en_in/careers", type: "Direct Portal" },
    { name: "PwC India", category: "IT Services", locations: "Bengaluru, Hyderabad, Kolkata, Mumbai, Gurugram", url: "https://www.pwc.in/careers.html", type: "Direct Portal" },
    { name: "KPMG India", category: "IT Services", locations: "Bengaluru, Gurugram, Mumbai, Pune, Hyderabad", url: "https://kpmg.com/in/en/home/careers.html", type: "Direct Portal" },

    // Big Tech & Global Product
    { name: "Google", category: "Big Tech", locations: "Bengaluru, Hyderabad, Pune, Gurugram", url: "https://www.google.com/about/careers/applications/", type: "Direct Portal" },
    { name: "Microsoft", category: "Big Tech", locations: "Hyderabad, Bengaluru, Noida", url: "https://careers.microsoft.com/", type: "Direct Portal" },
    { name: "Amazon", category: "Big Tech", locations: "Bengaluru, Hyderabad, Chennai, Pune, Gurugram", url: "https://www.amazon.jobs/", type: "Direct Portal" },
    { name: "Meta", category: "Big Tech", locations: "Bengaluru, Gurugram, Mumbai", url: "https://www.metacareers.com/", type: "Direct Portal" },
    { name: "Apple", category: "Big Tech", locations: "Hyderabad, Bengaluru, Mumbai", url: "https://jobs.apple.com/en-in/search", type: "Direct Portal" },
    { name: "Adobe", category: "Big Tech", locations: "Noida, Bengaluru", url: "https://careers.adobe.com/", type: "Direct Portal" },
    { name: "Oracle", category: "Big Tech", locations: "Bengaluru, Hyderabad, Mumbai, Noida, Pune", url: "https://www.oracle.com/in/careers/", type: "Direct Portal" },
    { name: "IBM", category: "Big Tech", locations: "Bengaluru, Hyderabad, Pune, Kochi, Gurugram", url: "https://www.ibm.com/in-en/careers", type: "Direct Portal" },
    { name: "Cisco", category: "Big Tech", locations: "Bengaluru, Pune, Hyderabad, Chennai", url: "https://jobs.cisco.com/", type: "Direct Portal" },
    { name: "SAP", category: "Big Tech", locations: "Bengaluru, Gurugram, Pune, Mumbai", url: "https://jobs.sap.com/", type: "Direct Portal" },
    { name: "Salesforce", category: "Big Tech", locations: "Hyderabad, Bengaluru, Mumbai, Gurugram", url: "https://careers.salesforce.com/", type: "Direct Portal" },
    { name: "Intel", category: "Big Tech", locations: "Bengaluru, Hyderabad", url: "https://jobs.intel.com/", type: "Direct Portal" },
    { name: "NVIDIA", category: "Big Tech", locations: "Bengaluru, Pune, Hyderabad", url: "https://www.nvidia.com/en-in/about-nvidia/careers/", type: "Direct Portal" },
    { name: "Qualcomm", category: "Big Tech", locations: "Hyderabad, Bengaluru, Chennai, Noida", url: "https://careers.qualcomm.com/", type: "Direct Portal" },
    { name: "ServiceNow", category: "Big Tech", locations: "Hyderabad, Bengaluru", url: "https://careers.servicenow.com/", type: "Direct Portal" },
    { name: "Atlassian", category: "Big Tech", locations: "Bengaluru, Remote (India)", url: "https://www.atlassian.com/company/careers", type: "Direct Portal" },
    { name: "Uber", category: "Big Tech", locations: "Bengaluru, Hyderabad, Gurugram", url: "https://www.uber.com/in/en/careers/", type: "Direct Portal" },
    { name: "Stripe", category: "Big Tech", locations: "Bengaluru", url: "https://stripe.com/jobs", type: "ATS Supported", ats: "Greenhouse" },
    { name: "PayPal", category: "Big Tech", locations: "Chennai, Bengaluru, Hyderabad", url: "https://careers.pypl.com/", type: "Direct Portal" },

    // Indian Product, Fintech & Startups
    { name: "Flipkart", category: "Indian Startups & Product", locations: "Bengaluru, Hyderabad, Gurugram", url: "https://www.flipkartcareers.com/", type: "Direct Portal" },
    { name: "Razorpay", category: "Indian Startups & Product", locations: "Bengaluru", url: "https://razorpay.com/jobs/", type: "ATS Supported", ats: "Greenhouse" },
    { name: "Postman", category: "Indian Startups & Product", locations: "Bengaluru, Remote", url: "https://www.postman.com/company/careers/", type: "ATS Supported", ats: "Greenhouse" },
    { name: "Zoho", category: "Indian Startups & Product", locations: "Chennai, Tenkasi, Coimbatore, Madurai", url: "https://www.zoho.com/careers/", type: "Direct Portal" },
    { name: "Freshworks", category: "Indian Startups & Product", locations: "Chennai, Bengaluru, Hyderabad", url: "https://www.freshworks.com/company/careers/", type: "Direct Portal" },
    { name: "Swiggy", category: "Indian Startups & Product", locations: "Bengaluru, Hyderabad, Gurugram", url: "https://careers.swiggy.com/", type: "Direct Portal" },
    { name: "Zomato", category: "Indian Startups & Product", locations: "Gurugram, Bengaluru, Mumbai", url: "https://www.zomato.com/careers", type: "Direct Portal" },
    { name: "PhonePe", category: "Indian Startups & Product", locations: "Bengaluru, Pune", url: "https://www.phonepe.com/careers/", type: "Direct Portal" },
    { name: "Paytm", category: "Indian Startups & Product", locations: "Noida, Bengaluru, Mumbai", url: "https://jobs.lever.co/paytm", type: "ATS Supported", ats: "Lever" },
    { name: "CRED", category: "Indian Startups & Product", locations: "Bengaluru", url: "https://careers.cred.club/", type: "ATS Supported", ats: "Lever" },
    { name: "Meesho", category: "Indian Startups & Product", locations: "Bengaluru", url: "https://www.meesho.io/jobs", type: "ATS Supported", ats: "Lever" },
    { name: "BrowserStack", category: "Indian Startups & Product", locations: "Mumbai, Remote", url: "https://www.browserstack.com/careers", type: "Direct Portal" },
    { name: "Chargebee", category: "Indian Startups & Product", locations: "Chennai, Remote", url: "https://www.chargebee.com/careers/", type: "Direct Portal" },
    { name: "Zerodha", category: "Indian Startups & Product", locations: "Bengaluru", url: "https://careers.zerodha.com/", type: "Direct Portal" },
    { name: "Groww", category: "Indian Startups & Product", locations: "Bengaluru", url: "https://groww.in/careers", type: "Direct Portal" },
    { name: "Delhivery", category: "Indian Startups & Product", locations: "Gurugram, Bengaluru, Hyderabad", url: "https://www.delhivery.com/careers/", type: "Direct Portal" },
    { name: "Nykaa", category: "Indian Startups & Product", locations: "Mumbai, Gurugram, Bengaluru", url: "https://www.nykaa.com/careers", type: "Direct Portal" },
    { name: "MakeMyTrip", category: "Indian Startups & Product", locations: "Gurugram, Bengaluru", url: "https://careers.makemytrip.com/", type: "Direct Portal" },
    { name: "InMobi", category: "Indian Startups & Product", locations: "Bengaluru", url: "https://www.inmobi.com/company/careers/", type: "Direct Portal" },
    { name: "Ola", category: "Indian Startups & Product", locations: "Bengaluru", url: "https://www.olacabs.com/careers", type: "Direct Portal" },

    // Banking, Global Tech & Engineering
    { name: "Walmart Global Tech", category: "Banking & Global", locations: "Bengaluru, Chennai", url: "https://careers.walmart.com/", type: "Direct Portal" },
    { name: "JPMorgan Chase", category: "Banking & Global", locations: "Bengaluru, Mumbai, Hyderabad", url: "https://careers.jpmorgan.com/", type: "Direct Portal" },
    { name: "Goldman Sachs", category: "Banking & Global", locations: "Bengaluru, Hyderabad", url: "https://www.goldmansachs.com/careers/", type: "Direct Portal" },
    { name: "Morgan Stanley", category: "Banking & Global", locations: "Mumbai, Bengaluru", url: "https://www.morganstanley.com/people-opportunities", type: "Direct Portal" },
    { name: "Barclays", category: "Banking & Global", locations: "Pune, Noida, Chennai, Mumbai", url: "https://search.jobs.barclays/", type: "Direct Portal" },
    { name: "Citi", category: "Banking & Global", locations: "Pune, Chennai, Mumbai, Bengaluru", url: "https://jobs.citi.com/", type: "Direct Portal" },
    { name: "Deutsche Bank", category: "Banking & Global", locations: "Pune, Bengaluru, Mumbai", url: "https://careers.db.com/", type: "Direct Portal" },
    { name: "American Express", category: "Banking & Global", locations: "Gurugram, Bengaluru, Chennai", url: "https://www.americanexpress.com/en-us/careers/", type: "Direct Portal" },
    { name: "Texas Instruments", category: "Banking & Global", locations: "Bengaluru", url: "https://careers.ti.com/", type: "Direct Portal" },
    { name: "Samsung R&D", category: "Banking & Global", locations: "Bengaluru, Noida, Delhi", url: "https://www.samsung.com/in/about-us/careers/", type: "Direct Portal" },
    { name: "Bosch India", category: "Banking & Global", locations: "Bengaluru, Coimbatore, Hyderabad, Pune", url: "https://www.bosch.in/careers/", type: "Direct Portal" },
    { name: "Honeywell", category: "Banking & Global", locations: "Bengaluru, Hyderabad, Madurai, Pune", url: "https://careers.honeywell.com/", type: "Direct Portal" },

    // Major Job Boards (India)
    { name: "LinkedIn Jobs", category: "Job Boards", locations: "All India & Remote", url: "https://www.linkedin.com/jobs/", type: "Job Board" },
    { name: "Naukri", category: "Job Boards", locations: "All India", url: "https://www.naukri.com/", type: "Job Board" },
    { name: "Indeed India", category: "Job Boards", locations: "All India & Remote", url: "https://in.indeed.com/", type: "Job Board" },
    { name: "Wellfound", category: "Job Boards", locations: "Startups & Remote", url: "https://wellfound.com/jobs", type: "Job Board" },
    { name: "Internshala", category: "Job Boards", locations: "Internships & Freshers (India)", url: "https://internshala.com/jobs/", type: "Job Board" },
    { name: "Foundit (Monster)", category: "Job Boards", locations: "All India", url: "https://www.foundit.in/", type: "Job Board" },
    { name: "Glassdoor India", category: "Job Boards", locations: "All India", url: "https://www.glassdoor.co.in/Job/index.htm", type: "Job Board" },
    { name: "Cutshort", category: "Job Boards", locations: "India Tech & Startups", url: "https://cutshort.io/jobs", type: "Job Board" },
    { name: "Instahyre", category: "Job Boards", locations: "India Tech & Product", url: "https://www.instahyre.com/search-jobs/", type: "Job Board" },
    { name: "Hirist", category: "Job Boards", locations: "India IT & Engineering", url: "https://www.hirist.tech/", type: "Job Board" },
    { name: "Freshersworld", category: "Job Boards", locations: "Freshers & Walk-Ins (India)", url: "https://www.freshersworld.com/", type: "Job Board" },
    { name: "Apna", category: "Job Boards", locations: "All India", url: "https://apna.co/jobs", type: "Job Board" },
  ];

  async function renderCompanyPlatforms(root) {
    const STORAGE_KEY = "applypilot_custom_companies";
    const loadCustom = () => {
      try {
        const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
        return Array.isArray(parsed) ? parsed : [];
      } catch (_) {
        return [];
      }
    };
    const saveCustom = (list) => localStorage.setItem(STORAGE_KEY, JSON.stringify(list));

    const categories = ["All", "IT Services", "Big Tech", "Indian Startups & Product", "Banking & Global", "Job Boards", "My Saved Sites"];
    let activeCat = "All";
    let searchTerm = "";

    const renderGrid = () => {
      const customList = loadCustom().map((c, idx) => ({ ...c, customIdx: idx, isCustom: true, category: c.category || "My Saved Sites" }));
      const all = [...customList, ...COMPANY_DIRECTORY];
      const q = searchTerm.trim().toLowerCase();
      const filtered = all.filter((c) => {
        if (activeCat === "My Saved Sites" && !c.isCustom) return false;
        if (activeCat !== "All" && activeCat !== "My Saved Sites" && c.category !== activeCat) return false;
        if (q) {
          const hay = `${c.name} ${c.category} ${c.locations || ""} ${c.url}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const countEl = $("#co-count");
      if (countEl) countEl.textContent = `${filtered.length} of ${all.length} websites`;

      const gridEl = $("#co-grid");
      if (!gridEl) return;
      if (filtered.length === 0) {
        gridEl.innerHTML = `<div class="card" style="grid-column:1/-1;text-align:center;color:#64748b;padding:34px;">No company websites matched your filter. Try clearing the search or click <strong>Add Company Website</strong>.</div>`;
        return;
      }

      gridEl.innerHTML = filtered
        .map((c) => {
          let host = "";
          try { host = new URL(c.url).hostname.replace(/^www\./, ""); } catch (_) { host = c.url; }
          const typeBadge = c.type === "ATS Supported"
            ? `<span class="badge badge-connected">${esc(c.ats || "ATS")} API</span>`
            : c.type === "Job Board"
              ? `<span class="badge badge-waiting_for_approval">Job Board</span>`
              : c.isCustom
                ? `<span class="badge badge-interview_invitation">Saved</span>`
                : `<span class="badge badge-prepared">Official Careers</span>`;
          return `
            <div class="card co-card">
              <div>
                <div class="co-card-top">
                  <div style="min-width:0;">
                    <h3 style="font-size:15px;margin:0;">${esc(c.name)}</h3>
                    <div class="co-host">${esc(host)}</div>
                  </div>
                  ${typeBadge}
                </div>
                <div style="font-size:11px;color:#475569;margin-top:8px;">
                  <strong>Category:</strong> ${esc(c.category)}<br/>
                  ${c.locations ? `<strong>Locations:</strong> ${esc(c.locations)}` : ""}
                </div>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:4px;">
                <a href="${esc(c.url)}" target="_blank" rel="noreferrer" class="btn btn-primary btn-sm" style="flex:1;justify-content:center;">Open Careers ↗</a>
                ${c.type === "ATS Supported" ? `<button type="button" class="btn btn-secondary btn-sm" data-co-settings="1">Connect ATS</button>` : ""}
                ${c.isCustom ? `<button type="button" class="btn btn-danger btn-sm" data-co-del="${c.customIdx}" title="Remove saved website">✕</button>` : ""}
              </div>
            </div>
          `;
        })
        .join("");

      gridEl.querySelectorAll("[data-co-settings]").forEach((b) => {
        b.onclick = () => navigate("settings");
      });
      gridEl.querySelectorAll("[data-co-del]").forEach((b) => {
        b.onclick = () => {
          const list = loadCustom();
          list.splice(Number(b.dataset.coDel), 1);
          saveCustom(list);
          renderGrid();
        };
      });
    };

    root.innerHTML = `
      <div class="page-head">
        <div>
          <h1>Company Platforms &amp; Career Websites</h1>
          <p>Browse official career portals for ${COMPANY_DIRECTORY.length} top IT services, Big Tech, Indian startups, banking firms, and job boards — all in one place.</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button type="button" id="co-goto-settings" class="btn btn-secondary">⚙ Connect Greenhouse / Lever</button>
          <button type="button" id="co-toggle-add" class="btn btn-primary">＋ Add Company Website</button>
        </div>
      </div>

      <div class="section-gap">
        <form id="co-add-form" class="card stack hidden">
          <h3>Add a Company Career Website</h3>
          <div class="grid-3">
            <div><label class="field-label" for="co-add-name">Company Name *</label><input id="co-add-name" class="input" required placeholder="e.g. Siemens India" /></div>
            <div><label class="field-label" for="co-add-url">Official Careers URL *</label><input id="co-add-url" type="url" class="input" required placeholder="https://company.com/careers" /></div>
            <div><label class="field-label" for="co-add-loc">Locations (optional)</label><input id="co-add-loc" class="input" placeholder="Bengaluru, Pune" /></div>
          </div>
          <div style="display:flex;justify-content:flex-end;gap:8px;">
            <button type="button" id="co-add-cancel" class="btn btn-secondary">Cancel</button>
            <button type="submit" class="btn btn-primary">Save Company Website</button>
          </div>
        </form>

        <div class="card stack" style="gap:12px;">
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
            <input id="co-search" class="input" style="flex:1;min-width:240px;" placeholder="Search company name, city (e.g. Hyderabad, Bengaluru), or domain..." />
            <span id="co-count" style="font-size:12px;font-weight:700;color:#64748b;"></span>
          </div>
          <div class="co-pills" id="co-pills">
            ${categories.map((cat) => `<button type="button" class="co-pill ${cat === activeCat ? "active" : ""}" data-cat="${esc(cat)}">${esc(cat)}</button>`).join("")}
          </div>
        </div>

        <div id="co-grid" class="co-grid"></div>
      </div>
    `;

    $("#co-goto-settings").onclick = () => navigate("settings");
    $("#co-toggle-add").onclick = () => $("#co-add-form").classList.toggle("hidden");
    $("#co-add-cancel").onclick = () => $("#co-add-form").classList.add("hidden");
    $("#co-search").oninput = (e) => { searchTerm = e.target.value; renderGrid(); };

    root.querySelectorAll("[data-cat]").forEach((btn) => {
      btn.onclick = () => {
        activeCat = btn.dataset.cat;
        root.querySelectorAll("[data-cat]").forEach((b) => b.classList.toggle("active", b.dataset.cat === activeCat));
        renderGrid();
      };
    });

    $("#co-add-form").onsubmit = (e) => {
      e.preventDefault();
      const name = $("#co-add-name").value.trim();
      const url = $("#co-add-url").value.trim();
      const locations = $("#co-add-loc").value.trim();
      if (!name || !/^https?:\/\//i.test(url)) return;
      const list = loadCustom();
      list.unshift({ name, url, locations, type: "Direct Portal", category: "My Saved Sites" });
      saveCustom(list);
      $("#co-add-form").reset();
      $("#co-add-form").classList.add("hidden");
      activeCat = "All";
      root.querySelectorAll("[data-cat]").forEach((b) => b.classList.toggle("active", b.dataset.cat === "All"));
      renderGrid();
    };

    renderGrid();
  }

  /* ---------------- Page 3d: Skill Gap Roadmap ---------------- */
  async function renderSkillGaps(root) {
    root.innerHTML = `
      <div class="page-head">
        <div>
          <h1>Skill Gap Analyzer &amp; Learning Roadmap</h1>
          <p>Compare your verified profile skills against any target role or job description. Get prioritized learning steps and mini-project ideas.</p>
        </div>
      </div>
      <div class="section-gap">
        <form id="sg-form" class="card stack">
          <div class="grid-2">
            <div>
              <label class="field-label" for="sg-role">Target Job Role</label>
              <input id="sg-role" class="input" list="walkin-roles" placeholder="e.g. Python Backend Developer, Data Analyst" value="Python Backend Developer" />
            </div>
            <div>
              <label class="field-label" for="sg-jd">Paste Job Description (optional)</label>
              <input id="sg-jd" class="input" placeholder="Paste key JD requirements to prioritize exact skills..." />
            </div>
          </div>
          <div style="display:flex;justify-content:flex-end;">
            <button type="submit" id="sg-run-btn" class="btn btn-primary">Analyze Skill Gaps →</button>
          </div>
        </form>
        <div id="sg-results"></div>
      </div>
    `;

    const runRoadmap = async () => {
      const btn = $("#sg-run-btn");
      btn.disabled = true;
      btn.textContent = "Analyzing...";
      try {
        const res = await api("/insights/skill-roadmap", {
          method: "POST",
          body: JSON.stringify({
            target_role: $("#sg-role").value.trim(),
            job_description: $("#sg-jd").value.trim(),
          }),
        });
        $("#sg-results").innerHTML = `
          <div class="section-gap">
            <div class="grid-2">
              <div class="card">
                <h3>Skills You Already Have (${(res.possessed_skills || []).length})</h3>
                <div style="margin-top:8px;">
                  ${(res.possessed_skills || []).length ? res.possessed_skills.map((s) => `<span class="chip chip-ok">✓ ${esc(s)}</span>`).join("") : `<small style="color:#64748b;">Upload a resume or add skills in Candidate Profile to match automatically.</small>`}
                </div>
              </div>
              <div class="card">
                <h3>Missing / Priority Skills (${(res.missing_skills || []).length})</h3>
                <div style="margin-top:8px;">
                  ${(res.missing_skills || []).length ? res.missing_skills.map((s) => `<span class="chip chip-miss">${esc(s)}</span>`).join("") : `<small style="color:#059669;font-weight:600;">No major gaps detected for this role!</small>`}
                </div>
              </div>
            </div>
            ${(res.roadmap || []).length ? `
              <div class="card stack">
                <h3>Prioritized Learning Roadmap — ${esc(res.target_role)}</h3>
                <div class="stack" style="gap:8px;">
                  ${res.roadmap.map((step) => `
                    <div style="padding:10px 12px;border:1px solid #e2e8f0;border-radius:8px;">
                      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                        <strong>${esc(step.step)}. ${esc(step.skill)}</strong>
                        <span class="badge ${step.priority === "High" ? "badge-rejected" : "badge-waiting_for_approval"}">${esc(step.priority)} Priority</span>
                      </div>
                      <p style="font-size:12px;color:#334155;margin-top:4px;"><strong>Practice Task:</strong> ${esc(step.practice_task)}</p>
                      <small style="color:#64748b;">Resource: ${esc(step.resource)}</small>
                    </div>
                  `).join("")}
                </div>
                ${(res.suggested_certifications || []).length ? `<p style="font-size:12px;color:#475569;"><strong>Optional Certifications:</strong> ${esc(res.suggested_certifications.join(", "))}</p>` : ""}
                <small style="color:#64748b;">${esc(res.note)}</small>
              </div>
            ` : ""}
          </div>
        `;
      } catch (err) {
        $("#sg-results").innerHTML = alertHtml("error", err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "Analyze Skill Gaps →";
      }
    };
    $("#sg-form").onsubmit = (e) => { e.preventDefault(); runRoadmap(); };
    runRoadmap();
  }

  /* ---------------- Page 3e: AI Interview Prep ---------------- */
  async function renderInterviewPrep(root) {
    root.innerHTML = `
      <div class="page-head">
        <div>
          <h1>Interview Preparation</h1>
          <p>Generate grounded technical, resume-based, and HR questions for any job — then practice answers and get instant STAR-structure feedback.</p>
        </div>
      </div>
      <div class="section-gap">
        <form id="ip-form" class="card stack">
          <div class="grid-3">
            <div><label class="field-label" for="ip-title">Job Title</label><input id="ip-title" class="input" placeholder="e.g. Software Engineer" value="Python Backend Developer" /></div>
            <div><label class="field-label" for="ip-comp">Company (optional)</label><input id="ip-comp" class="input" placeholder="e.g. Razorpay, Infosys" /></div>
            <div><label class="field-label" for="ip-jd">Key JD Skills / Notes (optional)</label><input id="ip-jd" class="input" placeholder="Python, FastAPI, SQL, Docker..." /></div>
          </div>
          <div style="display:flex;justify-content:flex-end;">
            <button type="submit" id="ip-gen-btn" class="btn btn-primary">Generate Questions</button>
          </div>
        </form>
        <div id="ip-questions"></div>
      </div>
    `;

    const loadQuestions = async () => {
      const btn = $("#ip-gen-btn");
      btn.disabled = true;
      btn.textContent = "Generating...";
      try {
        const res = await api("/insights/interview-prep", {
          method: "POST",
          body: JSON.stringify({
            job_title: $("#ip-title").value.trim(),
            company: $("#ip-comp").value.trim(),
            job_description: $("#ip-jd").value.trim(),
          }),
        });
        const allQs = [
          ...(res.technical_questions || []),
          ...(res.resume_questions || []),
          ...(res.hr_questions || []),
        ];
        $("#ip-questions").innerHTML = `
          <div class="stack">
            <small style="color:#64748b;">${esc(res.note)}</small>
            ${allQs.map((q, i) => `
              <div class="card stack" style="gap:8px;">
                <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                  <span class="badge ${q.category === "Technical" ? "badge-connected" : q.category === "Resume" ? "badge-approved" : "badge-interview_invitation"}">${esc(q.category)}</span>
                  <strong style="font-size:14px;">${esc(q.question)}</strong>
                </div>
                <p style="font-size:12px;color:#475569;"><strong>Tip:</strong> ${esc(q.tip)}</p>
                <textarea id="ip-ans-${i}" rows="2" class="input" placeholder="Write your practice answer using only real experiences..."></textarea>
                <div style="display:flex;justify-content:flex-end;">
                  <button type="button" class="btn btn-secondary btn-sm" data-fb-idx="${i}" data-fb-q="${esc(q.question)}">Get Answer Feedback</button>
                </div>
                <div id="ip-fb-${i}"></div>
              </div>
            `).join("")}
          </div>
        `;
        $("#ip-questions").querySelectorAll("[data-fb-idx]").forEach((fbBtn) => {
          fbBtn.onclick = async () => {
            const idx = fbBtn.dataset.fbIdx;
            const ans = $(`#ip-ans-${idx}`).value.trim();
            if (!ans) {
              $(`#ip-fb-${idx}`).innerHTML = alertHtml("error", "Write your answer first before requesting feedback.");
              return;
            }
            fbBtn.disabled = true;
            try {
              const fb = await api("/insights/interview-feedback", {
                method: "POST",
                body: JSON.stringify({
                  question: fbBtn.dataset.fbQ,
                  answer: ans,
                  target_skills: $("#ip-jd").value.split(",").map((s) => s.trim()).filter(Boolean),
                }),
              });
              $(`#ip-fb-${idx}`).innerHTML = `
                <div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:10px;font-size:12px;">
                  <strong>Structure Score: ${fb.score}/100</strong> (${fb.word_count} words)
                  ${(fb.strengths || []).length ? `<div style="color:#047857;margin-top:4px;"><strong>Strengths:</strong> ${esc(fb.strengths.join(" "))}</div>` : ""}
                  ${(fb.improvements || []).length ? `<div style="color:#b45309;margin-top:4px;"><strong>Improve:</strong> ${esc(fb.improvements.join(" "))}</div>` : ""}
                </div>
              `;
            } catch (err) {
              $(`#ip-fb-${idx}`).innerHTML = alertHtml("error", err.message);
            } finally {
              fbBtn.disabled = false;
            }
          };
        });
      } catch (err) {
        $("#ip-questions").innerHTML = alertHtml("error", err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "Generate Questions";
      }
    };
    $("#ip-form").onsubmit = (e) => { e.preventDefault(); loadQuestions(); };
    loadQuestions();
  }

  /* ---------------- Page 4: Approval Queue ---------------- */
  async function renderApprovals(root, flash = "") {
    const [items, origProfile] = await Promise.all([
      api("/applications/pending"),
      api("/resume/profile").catch(() => null),
    ]);
    if (items.length && !items.some((i) => i.id === state.selectedAppId)) {
      state.selectedAppId = items[0].id;
    }
    if (state.selectedBatchIds.size === 0) {
      items.forEach((i) => state.selectedBatchIds.add(i.id));
    } else {
      const validIds = new Set(items.map((i) => i.id));
      state.selectedBatchIds = new Set([...state.selectedBatchIds].filter((id) => validIds.has(id)));
    }
    const selected = items.find((i) => i.id === state.selectedAppId) || null;
    const answers = selected?.screening_answers?.items || [];
    const resumeObj = selected?.tailored_resume_data || {};

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Application Approval Queue</h1><p>Review, edit, and explicitly approve. Editing resets the SHA-256 approval hash automatically.</p></div>
      </div>
      <div id="app-msg">${flash}</div>

      ${
        state.lastBatchResult
          ? `<div class="card" style="margin-bottom:16px;border-color:#c7d2fe;background:#eef2ff;">
              <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
                <strong>Batch Application Summary</strong>
                <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:12px;">
                  <span class="badge badge-submitted">Applied: ${state.lastBatchResult.submitted_count}</span>
                  <span class="badge badge-manual_action_required">Manual Ready: ${state.lastBatchResult.manual_action_count}</span>
                  <span class="badge badge-submission_failed">Failed: ${state.lastBatchResult.failed_count}</span>
                </div>
              </div>
              <div style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">
                ${state.lastBatchResult.results
                  .map(
                    (r) => `<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid #f1f5f9;font-size:12px;">
                      <div><strong>${esc(r.job_title)}</strong> — ${esc(r.company)} (${esc(r.location)})</div>
                      <div style="display:flex;align-items:center;gap:8px;">
                        ${badgeHtml(r.status)}
                        ${r.manual_apply_url ? `<a href="${esc(r.manual_apply_url)}" target="_blank" rel="noreferrer">Apply Link ↗</a>` : ""}
                      </div>
                    </div>`
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      ${
        items.length === 0
          ? `<div class="card" style="text-align:center;color:#64748b;padding:42px;">No applications awaiting approval. Go to <strong>Job Discovery</strong> and prepare jobs first.</div>`
          : `
          <div class="card" style="margin-bottom:16px;padding:12px 16px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;background:#f8fafc;">
            <label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;cursor:pointer;">
              <input id="select-all-batch" type="checkbox" ${state.selectedBatchIds.size === items.length ? "checked" : ""} />
              Select All (${state.selectedBatchIds.size} of ${items.length})
            </label>
            <button id="approve-batch-btn" class="btn btn-success" ${state.selectedBatchIds.size === 0 ? "disabled" : ""}>
              ✓ Approve &amp; Apply Selected (${state.selectedBatchIds.size})
            </button>
          </div>

          <div class="approval-layout">
            <div class="stack" style="gap:10px;">
              ${items
                .map(
                  (a) => `
                <div class="approval-card-item ${a.id === selected?.id ? "selected" : ""}" data-select-app="${esc(a.id)}">
                  <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;">
                    <div style="display:flex;gap:8px;align-items:flex-start;min-width:0;">
                      <input type="checkbox" class="batch-check" data-cid="${esc(a.id)}" ${state.selectedBatchIds.has(a.id) ? "checked" : ""} style="margin-top:4px;" />
                      <div style="min-width:0;">
                        <strong style="font-size:13px;">${esc(a.job?.title)}</strong>
                        <div style="font-size:11px;color:#64748b;">${esc(a.job?.company)} · ${esc(a.job?.location)}</div>
                      </div>
                    </div>
                    ${a.match_score != null ? scoreRingHtml(a.match_score) : ""}
                  </div>
                  <div style="margin-top:8px;padding-left:22px;">${badgeHtml(a.status)} ${a.has_unverified_answers ? `<span style="font-size:11px;color:#b45309;font-weight:600;">⚠ Input needed</span>` : ""}</div>
                </div>`
                )
                .join("")}
            </div>

            ${
              selected
                ? `<div class="card stack">
                    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;">
                      <div>
                        <h2 style="font-size:20px;">${esc(selected.job?.title)}</h2>
                        <p style="font-size:13px;color:#64748b;">${esc(selected.job?.company)} · ${esc(selected.job?.location)} · ${esc(selected.job?.source)}${selected.job?.salary ? ` · ${esc(selected.job.salary)}` : ""}</p>
                        <p style="font-size:11px;font-family:monospace;color:#94a3b8;margin-top:4px;">🔒 Hash Lock: ${esc((selected.current_content_hash || "").slice(0, 16))}...</p>
                      </div>
                      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-start;">
                        <button type="button" id="approval-view-jd-btn" class="btn btn-secondary btn-sm">📄 Full Job Details</button>
                        ${selected.job?.job_url ? `<a href="${esc(selected.job.job_url)}" target="_blank" rel="noreferrer" class="btn btn-secondary btn-sm">View Posting ↗</a>` : ""}
                      </div>
                    </div>

                    <details class="jd-details-box" open>
                      <summary>Job Description, Requirements &amp; Required Skills (${(selected.job?.required_skills || []).length})</summary>
                      <div style="margin-top:10px;" class="stack">
                        <div>
                          <label class="field-label">Required Skills</label>
                          <div style="margin-top:4px;line-height:1.8;">${renderJobSkillChips(selected.job?.required_skills, selected.matching_skills, selected.missing_skills)}</div>
                        </div>
                        ${extractJobRequirements(selected.job?.description).length ? `
                          <div>
                            <label class="field-label">Key Requirements</label>
                            <ul class="jd-req-list" style="margin-top:4px;">${extractJobRequirements(selected.job?.description).map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
                          </div>` : ""}
                        <div>
                          <label class="field-label">Full Description</label>
                          <div class="jd-desc-text" style="margin-top:4px;max-height:220px;overflow-y:auto;">${esc(selected.job?.description || "No description provided.")}</div>
                        </div>
                      </div>
                    </details>

                    <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px;">
                      <label class="field-label">Generated ATS Documents</label>
                      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:6px;">
                        ${(selected.documents || [])
                          .slice(0, 4)
                          .map(
                            (d) => `<button class="btn btn-secondary btn-sm" data-dl-doc="${esc(d.id)}" data-doc-app="${esc(selected.id)}" data-doc-name="${esc(d.document_type)}_v${d.version}.${d.document_type.endsWith("_pdf") ? "pdf" : "docx"}">⬇ ${esc(d.document_type.replace(/_/g, " ").toUpperCase())} (v${d.version})</button>`
                          )
                          .join("")}
                      </div>
                    </div>

                    <div class="stack" style="border:1px solid #e2e8f0;border-radius:8px;padding:12px;">
                      <label class="field-label">Tailored Resume (Editable)</label>
                      <div><label class="field-label">Summary</label><textarea id="ed-summary" rows="2" class="input">${esc(resumeObj.summary || "")}</textarea></div>
                      <div><label class="field-label">Prioritized Technical Skills (comma-separated)</label><input id="ed-skills" class="input" value="${esc((resumeObj.skills?.technical || []).join(", "))}" /></div>
                      <details style="margin-top:4px;">
                        <summary style="cursor:pointer;font-size:12px;font-weight:700;color:#4338ca;">Compare Original vs Tailored Resume</summary>
                        <div class="cmp-grid" style="margin-top:8px;">
                          <div class="cmp-box">
                            <strong style="display:block;font-size:11px;text-transform:uppercase;color:#64748b;margin-bottom:4px;">Original Profile</strong>
                            <p style="margin-bottom:6px;">${esc(origProfile?.summary || "No summary in original profile.")}</p>
                            <div><strong>Skills:</strong> ${esc((origProfile?.skills?.technical || []).join(", ") || "—")}</div>
                          </div>
                          <div class="cmp-box" style="border-color:#c7d2fe;background:#eef2ff;">
                            <strong style="display:block;font-size:11px;text-transform:uppercase;color:#312e81;margin-bottom:4px;">Tailored for This Job</strong>
                            <p style="margin-bottom:6px;">${esc(resumeObj.summary || "—")}</p>
                            <div><strong>Skills:</strong> ${esc((resumeObj.skills?.technical || []).join(", ") || "—")}</div>
                          </div>
                        </div>
                      </details>
                    </div>

                    <div class="stack" style="gap:6px;">
                      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
                        <label class="field-label" style="margin:0;">Cover Letter (Editable)</label>
                        <div style="display:flex;gap:6px;align-items:center;">
                          <select id="cl-tone" class="input" style="width:auto;padding:4px 8px;font-size:12px;">
                            <option value="professional">Professional Tone</option>
                            <option value="concise">Concise Tone</option>
                            <option value="enthusiastic">Enthusiastic Tone</option>
                            <option value="entry_level">Entry-Level Tone</option>
                            <option value="experienced">Experienced Tone</option>
                          </select>
                          <button type="button" id="cl-regen-btn" class="btn btn-secondary btn-sm">↻ Regenerate</button>
                        </div>
                      </div>
                      <textarea id="ed-cl" rows="7" class="input">${esc(selected.cover_letter_text || "")}</textarea>
                    </div>

                    <div class="stack" style="gap:10px;">
                      <label class="field-label">Screening Question Answers</label>
                      ${answers
                        .map(
                          (ans, i) => `<div style="padding:10px;border-radius:8px;border:1px solid ${ans.needs_user_input ? "#fcd34d" : "#e2e8f0"};background:${ans.needs_user_input ? "#fffbeb" : "#fff"};">
                            <strong style="font-size:12px;">${esc(ans.question)}</strong>
                            ${ans.reason ? `<div style="font-size:11px;color:#b45309;margin:2px 0 6px;">${esc(ans.reason)}</div>` : ""}
                            <input class="input ans-input" data-idx="${i}" value="${esc(ans.answer || "")}" placeholder="Enter verified answer..." />
                          </div>`
                        )
                        .join("")}
                    </div>

                    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:10px;border-top:1px solid #f1f5f9;padding-top:14px;">
                      <button id="reject-btn" class="btn btn-danger">✕ Reject</button>
                      <div style="display:flex;gap:8px;flex-wrap:wrap;">
                        <button id="save-edits-btn" class="btn btn-secondary">Save Edits &amp; Regenerate</button>
                        <button id="approve-one-btn" class="btn btn-success">✓ Approve &amp; Submit</button>
                      </div>
                    </div>

                    <div class="stack" style="border:1px solid #c7d2fe;background:#eef2ff;border-radius:10px;padding:14px;margin-top:4px;">
                      <div>
                        <strong style="font-size:13px;color:#312e81;">Send Personal Email Directly to Recruiter</strong>
                        <p style="font-size:12px;color:#4338ca;margin-top:2px;">Uses your connected Gmail / SMTP account (configure in Settings) and attaches your tailored PDF documents.</p>
                      </div>
              <div class="grid-2">
                        <div><label class="field-label">Recruiter Email</label><input id="em-to" type="email" class="input" placeholder="hiring@company.com" /></div>
                        <div><label class="field-label">Email Subject</label><input id="em-subject" class="input" value="${esc(`Application: ${selected.job?.title || "Role"} — ${resumeObj.full_name || state.user?.name || ""}`)}" /></div>
                      </div>
                      <div><label class="field-label">Personal Email Message</label><textarea id="em-body" rows="4" class="input">${esc(selected.cover_letter_text || "")}</textarea></div>
                      <div style="display:flex;flex-wrap:wrap;gap:14px;font-size:12px;">
                        <label style="display:flex;align-items:center;gap:6px;"><input id="em-att-res" type="checkbox" checked /> Attach Tailored Resume (PDF)</label>
                        <label style="display:flex;align-items:center;gap:6px;"><input id="em-att-cl" type="checkbox" checked /> Attach Cover Letter (PDF)</label>
                      </div>
                      <label style="display:flex;align-items:center;gap:8px;font-size:12px;font-weight:600;color:#1e293b;">
                        <input id="em-confirm" type="checkbox" /> I reviewed this email and explicitly approve sending it now.
                      </label>
                      <div style="display:flex;justify-content:flex-end;">
                        <button id="send-email-btn" type="button" class="btn btn-primary btn-sm">✉ Send Personal Email</button>
                      </div>
                    </div>
                  </div>`
                : ""
            }
          </div>
      `
      }
    `;

    root.querySelectorAll("[data-select-app]").forEach((card) => {
      card.onclick = (e) => {
        if (e.target.classList.contains("batch-check")) return;
        state.selectedAppId = card.dataset.selectApp;
        renderApprovals(root);
      };
    });

    root.querySelectorAll(".batch-check").forEach((cb) => {
      cb.onchange = (e) => {
        const id = e.target.dataset.cid;
        if (e.target.checked) state.selectedBatchIds.add(id);
        else state.selectedBatchIds.delete(id);
        renderApprovals(root);
      };
    });

    $("#select-all-batch")?.addEventListener("change", (e) => {
      if (e.target.checked) items.forEach((i) => state.selectedBatchIds.add(i.id));
      else state.selectedBatchIds.clear();
      renderApprovals(root);
    });

    $("#approve-batch-btn")?.addEventListener("click", async () => {
      try {
        const res = await api("/applications/approve-batch", {
          method: "POST",
          body: JSON.stringify({ application_ids: [...state.selectedBatchIds] }),
        });
        state.lastBatchResult = res;
        state.selectedBatchIds.clear();
        renderApprovals(root, alertHtml("success", `Applied: ${res.submitted_count}, Manual Ready: ${res.manual_action_count}, Failed: ${res.failed_count}`));
      } catch (err) {
        $("#app-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    root.querySelectorAll("[data-dl-doc]").forEach((btn) => {
      btn.onclick = () =>
        downloadFile(`/applications/${btn.dataset.docApp}/documents/${btn.dataset.dlDoc}/download`, btn.dataset.docName).catch((err) => {
          $("#app-msg").innerHTML = alertHtml("error", err.message);
        });
    });

    $("#save-edits-btn")?.addEventListener("click", async () => {
      const updatedAnswers = answers.map((ans, idx) => {
        const val = root.querySelector(`.ans-input[data-idx="${idx}"]`)?.value || "";
        return { ...ans, answer: val, verified: Boolean(val.trim()), needs_user_input: !val.trim() };
      });
      const updatedResume = {
        ...resumeObj,
        summary: $("#ed-summary").value,
        skills: { ...(resumeObj.skills || {}), technical: $("#ed-skills").value.split(",").map((s) => s.trim()).filter(Boolean) },
      };
      try {
        await api(`/applications/${selected.id}`, {
          method: "PUT",
          body: JSON.stringify({
            tailored_resume_data: updatedResume,
            cover_letter_text: $("#ed-cl").value,
            screening_answers: { items: updatedAnswers },
          }),
        });
        renderApprovals(root, alertHtml("success", "Edits saved & documents regenerated. Please review and approve."));
      } catch (err) {
        $("#app-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    $("#approve-one-btn")?.addEventListener("click", async () => {
      try {
        const res = await api(`/applications/${selected.id}/approve`, {
          method: "POST",
          body: JSON.stringify({ expected_content_hash: selected.current_content_hash, auto_submit: true }),
        });
        const extra = res.manual_apply_url ? ` Open: ${res.manual_apply_url}` : "";
        renderApprovals(root, alertHtml("success", `${res.message}${extra}`));
      } catch (err) {
        $("#app-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    $("#cl-regen-btn")?.addEventListener("click", async () => {
      const btn = $("#cl-regen-btn");
      const tone = $("#cl-tone").value;
      btn.disabled = true;
      btn.textContent = "Generating...";
      try {
        await api(`/applications/${selected.id}/cover-letter/regenerate`, {
          method: "POST",
          body: JSON.stringify({ tone }),
        });
        renderApprovals(root, alertHtml("success", `Cover letter regenerated in ${tone} tone. Please review before approving.`));
      } catch (err) {
        btn.disabled = false;
        btn.textContent = "↻ Regenerate";
        $("#app-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    $("#approval-view-jd-btn")?.addEventListener("click", () => {
      if (!selected?.job) return;
      openJobDetailsModal(selected.job, {
        match_score: selected.match_score,
        matching_skills: selected.matching_skills,
        missing_skills: selected.missing_skills,
      });
    });

    $("#reject-btn")?.addEventListener("click", async () => {
      try {
        await api(`/applications/${selected.id}/reject`, {
          method: "POST",
          body: JSON.stringify({ reason: "Declined during review." }),
        });
        state.selectedAppId = null;
        renderApprovals(root, alertHtml("success", "Application rejected."));
      } catch (err) {
        $("#app-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    $("#send-email-btn")?.addEventListener("click", async () => {
      const btn = $("#send-email-btn");
      const toEmail = $("#em-to").value.trim();
      const confirmed = $("#em-confirm").checked;
      if (!toEmail) {
        $("#app-msg").innerHTML = alertHtml("error", "Please enter the recruiter email address.");
        return;
      }
      if (!confirmed) {
        $("#app-msg").innerHTML = alertHtml("error", "Check the confirmation box to approve sending this email.");
        return;
      }
      btn.disabled = true;
      btn.textContent = "Sending...";
      try {
        const res = await api(`/applications/${selected.id}/send-email`, {
          method: "POST",
          body: JSON.stringify({
            to_email: toEmail,
            subject: $("#em-subject").value.trim(),
            body: $("#em-body").value.trim(),
            attach_resume: $("#em-att-res").checked,
            attach_cover_letter: $("#em-att-cl").checked,
            confirm_send: true,
          }),
        });
        state.selectedAppId = null;
        renderApprovals(root, alertHtml("success", res.message));
      } catch (err) {
        btn.disabled = false;
        btn.textContent = "✉ Send Personal Email";
        $("#app-msg").innerHTML = alertHtml("error", err.message);
      }
    });
  }

  /* ---------------- Page 5: Tracker ---------------- */
  async function renderTracker(root, statusFilter = "", search = "") {
    const qs = new URLSearchParams();
    if (statusFilter) qs.set("status", statusFilter);
    if (search) qs.set("search", search);
    const [apps, summary] = await Promise.all([
      api(`/applications/tracking${qs.toString() ? "?" + qs.toString() : ""}`),
      api("/applications/summary"),
    ]);
    const statuses = [
      "prepared", "waiting_for_approval", "approved", "submitted",
      "manual_action_required", "submission_failed", "interview_invitation",
      "rejected", "withdrawn", "offer_received",
    ];

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Application Tracker</h1><p>Monitor every application from preparation through interviews and offers.</p></div>
        <button id="csv-btn" class="btn btn-secondary" ${apps.length ? "" : "disabled"}>⬇ Export CSV</button>
      </div>
      <div class="section-gap">
        <div class="grid-5">
          <div class="card"><div class="kpi-label">Applied (Submitted)</div><div class="kpi-val" style="color:#047857;">${summary.submitted_count}</div></div>
          <div class="card"><div class="kpi-label">Manual Ready</div><div class="kpi-val" style="color:#1d4ed8;">${summary.manual_action_count}</div></div>
          <div class="card"><div class="kpi-label">Pending Approval</div><div class="kpi-val" style="color:#b45309;">${summary.waiting_for_approval_count}</div></div>
          <div class="card"><div class="kpi-label">Interviews</div><div class="kpi-val" style="color:#7e22ce;">${summary.interview_count}</div></div>
          <div class="card"><div class="kpi-label">Offers</div><div class="kpi-val" style="color:#15803d;">${summary.offer_count}</div></div>
        </div>

        <div class="card" style="display:flex;flex-wrap:wrap;gap:10px;padding:14px;">
          <input id="trk-search" class="input" style="flex:1;min-width:200px;" placeholder="Search job title or company..." value="${esc(search)}" />
          <select id="trk-status" class="input" style="width:auto;">
            <option value="">All Statuses</option>
            ${statuses.map((s) => `<option value="${s}" ${statusFilter === s ? "selected" : ""}>${s.replace(/_/g, " ")}</option>`).join("")}
          </select>
          <button id="trk-filter-btn" class="btn btn-secondary">Filter</button>
        </div>

        <div class="card table-wrap" style="padding:0;">
          <table>
            <thead><tr><th>Role / Company</th><th>Source</th><th>Match</th><th>Status</th><th>Notes</th><th>Reference</th><th>Update</th></tr></thead>
            <tbody>
              ${
                apps.length === 0
                  ? `<tr><td colspan="7" style="text-align:center;color:#64748b;padding:30px;">No applications found.</td></tr>`
                  : apps
                      .map(
                        (a) => `<tr>
                          <td><strong>${esc(a.job?.title)}</strong><div style="font-size:11px;color:#64748b;">${esc(a.job?.company)} · ${esc(a.job?.location)}</div></td>
                          <td>${a.job?.job_url ? `<a href="${esc(a.job.job_url)}" target="_blank" rel="noreferrer">${esc(a.job.source)} ↗</a>` : esc(a.job?.source)}</td>
                          <td>${a.match_score != null ? `${a.match_score}%` : "—"}</td>
                          <td>${badgeHtml(a.status)}</td>
                          <td style="min-width:160px;">
                            <div style="display:flex;gap:4px;">
                              <input class="input trk-note" data-nid="${esc(a.id)}" value="${esc(a.notes || "")}" placeholder="Add note / interview date..." style="padding:4px 7px;font-size:11px;" />
                              <button type="button" class="btn btn-secondary btn-sm trk-save-note" data-sid="${esc(a.id)}" data-st="${esc(a.status)}" style="padding:4px 7px;font-size:11px;">Save</button>
                            </div>
                          </td>
                          <td style="font-family:monospace;font-size:11px;color:#64748b;">${esc(a.submission_reference || "—")}</td>
                          <td><select class="input trk-upd" data-aid="${esc(a.id)}" style="width:auto;padding:4px 8px;font-size:12px;">
                            ${statuses.map((s) => `<option value="${s}" ${a.status === s ? "selected" : ""}>${s.replace(/_/g, " ")}</option>`).join("")}
                          </select></td>
                        </tr>`
                      )
                      .join("")
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    $("#trk-filter-btn").onclick = () => renderTracker(root, $("#trk-status").value, $("#trk-search").value.trim());
    $("#trk-status").onchange = () => renderTracker(root, $("#trk-status").value, $("#trk-search").value.trim());
    $("#trk-search").onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        renderTracker(root, $("#trk-status").value, $("#trk-search").value.trim());
      }
    };

    root.querySelectorAll(".trk-upd").forEach((sel) => {
      sel.onchange = async () => {
        await api(`/applications/${sel.dataset.aid}/status`, {
          method: "PUT",
          body: JSON.stringify({ status: sel.value }),
        });
        renderTracker(root, $("#trk-status").value, $("#trk-search").value.trim());
      };
    });

    root.querySelectorAll(".trk-save-note").forEach((btn) => {
      btn.onclick = async () => {
        const noteInput = root.querySelector(`.trk-note[data-nid="${btn.dataset.sid}"]`);
        btn.disabled = true;
        btn.textContent = "Saved";
        await api(`/applications/${btn.dataset.sid}/status`, {
          method: "PUT",
          body: JSON.stringify({ status: btn.dataset.st, notes: noteInput ? noteInput.value.trim() : "" }),
        });
        setTimeout(() => { btn.disabled = false; btn.textContent = "Save"; }, 800);
      };
    });

    $("#csv-btn").onclick = () => {
      const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
      const header = ["Title", "Company", "Location", "Source", "Match %", "Status", "Reference", "URL", "Submitted At"];
      const rows = apps.map((a) => [a.job?.title, a.job?.company, a.job?.location, a.job?.source, a.match_score, a.status, a.submission_reference, a.job?.job_url, a.submitted_at]);
      const csv = [header, ...rows].map((r) => r.map(cell).join(",")).join("\r\n");
      const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8;" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `applypilot-applications-${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    };
  }

  /* ---------------- Page 6: Settings & Connections ---------------- */
  async function renderSettings(root, flash = "") {
    const [settings, connectors, emailCfg, roleInfo] = await Promise.all([
      api("/settings"),
      api("/settings/connectors"),
      api("/settings/email"),
      api("/settings/me/roles").catch(() => ({ is_admin: false })),
    ]);
    const adminOverview = roleInfo?.is_admin ? await api("/settings/admin/overview").catch(() => null) : null;

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Settings &amp; Job Platform Connections</h1><p>Manage personal Gmail/SMTP, ATS APIs, and free public job feeds.</p></div>
      </div>
      <div id="set-msg">${flash}</div>

      <div class="section-gap">
        <!-- Personal Email (Gmail / SMTP) -->
        <form id="email-cfg-form" class="card stack" style="border-color:#c7d2fe;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <div>
              <h3>Personal Email Sending (Gmail / SMTP)</h3>
              <p style="font-size:12px;color:#64748b;">Receive personal status alerts and send approved recruiter emails with your tailored resume PDF attached.</p>
            </div>
            ${emailCfg.configured ? `<span class="badge badge-connected">Connected (${esc(emailCfg.source)})</span>` : `<span class="badge badge-requires_credentials">Not configured</span>`}
          </div>
          <div style="font-size:12px;color:#3730a3;background:#eef2ff;padding:10px 12px;border-radius:8px;">
            <strong>Gmail Setup:</strong> Host <code>smtp.gmail.com</code> · Port <code>587</code> · TLS ON · Use a 16-character <strong>Google App Password</strong> (Google Account → Security → 2-Step Verification → App passwords), never your regular password.
          </div>
          <div class="grid-3">
            <div><label class="field-label">SMTP Host</label><input id="em-host" class="input" required placeholder="smtp.gmail.com" value="${esc(emailCfg.smtp_host || "smtp.gmail.com")}" /></div>
            <div><label class="field-label">SMTP Port</label><input id="em-port" type="number" class="input" required value="${esc(emailCfg.smtp_port || 587)}" /></div>
            <div><label class="field-label">Your Email / Username</label><input id="em-user" type="email" class="input" required placeholder="you@gmail.com" value="${esc(emailCfg.smtp_user || state.user?.email || "")}" /></div>
          </div>
  <div class="grid-2">
            <div><label class="field-label">From Email (Optional)</label><input id="em-from" type="email" class="input" placeholder="you@gmail.com" value="${esc(emailCfg.from_email || "")}" /></div>
            <div><label class="field-label">App Password ${emailCfg.has_password ? '<span style="color:#059669;">(Saved)</span>' : ""}</label><input id="em-pass" type="password" class="input" placeholder="${emailCfg.has_password ? "Leave blank to keep saved password" : "16-character Gmail App Password"}" /></div>
          </div>
          <label style="display:flex;align-items:center;gap:8px;font-size:12px;font-weight:600;">
            <input id="em-tls" type="checkbox" ${emailCfg.use_tls !== false ? "checked" : ""} /> Use STARTTLS encryption (recommended for port 587)
          </label>
          <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;">
            <div>
              ${emailCfg.configured ? `<button type="button" id="em-disc-btn" class="btn btn-danger btn-sm">Disconnect Email</button>` : ""}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;">
              <button type="button" id="em-test-btn" class="btn btn-secondary btn-sm">✉ Send Test Email to Me</button>
              <button type="submit" class="btn btn-primary btn-sm">💾 Save Email Settings</button>
            </div>
          </div>
        </form>
        <div class="card stack">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
            <h3>All Job Platforms &amp; ATS Integrations (${connectors.length})</h3>
            <span style="font-size:12px;color:#64748b;">Remotive &amp; Arbeitnow work immediately with zero API key</span>
          </div>
  <div class="grid-2">
            ${connectors
              .map(
                (c) => `
              <div class="card stack" style="padding:16px;gap:10px;" data-conn-card="${esc(c.platform)}">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                  <div><strong>${esc(c.display_name)}</strong>
                    <div style="font-size:11px;color:#64748b;text-transform:uppercase;">${esc(c.category.replace(/_/g, " "))} · ${c.supports_discovery ? "Live Discovery" : "Links Only"} · ${c.supports_api_apply ? "API Apply" : "Manual Apply"}</div></div>
                  ${badgeHtml(c.status)}
                </div>
                <p style="font-size:12px;color:#475569;">${esc(c.automation_policy)}</p>
                <div style="font-size:11px;color:#64748b;background:#f8fafc;padding:8px;border-radius:6px;">${esc(c.setup_instructions)}</div>
                <label style="display:flex;align-items:center;gap:8px;font-size:12px;font-weight:600;">
                  <input type="checkbox" class="c-enabled" ${c.is_enabled ? "checked" : ""} /> Enable in searches
                </label>
                ${c.platform === "greenhouse" ? `<div><label class="field-label">Board Tokens</label><input class="input c-boards" value="${esc((c.saved_config?.boards || []).join(", "))}" placeholder="razorpay, postman" /></div>` : ""}
                ${c.platform === "lever" ? `<div><label class="field-label">Company Slugs</label><input class="input c-companies" value="${esc((c.saved_config?.companies || []).join(", "))}" placeholder="company-slug" /></div>` : ""}
                ${c.platform === "company_career" ? `<div><label class="field-label">RSS / JSON-LD Feed URLs</label><input class="input c-feeds" value="${esc((c.saved_config?.feed_urls || []).join(", "))}" placeholder="https://company.com/careers/feed.xml" /></div>` : ""}
                ${["greenhouse", "lever", "linkedin", "naukri", "indeed"].includes(c.platform) ? `<div><label class="field-label">Authorized API Key ${c.credentials_configured ? '<span style="color:#059669;">(Configured)</span>' : ""}</label><input type="password" class="input c-key" placeholder="${c.credentials_configured ? "Leave blank to keep existing" : "Optional authorized API key"}" /></div>` : ""}
                <div style="display:flex;gap:8px;">
                  <button class="btn btn-primary btn-sm" data-save-conn="${esc(c.platform)}">🔗 Save Connection</button>
                  <button class="btn btn-danger btn-sm" data-del-conn="${esc(c.platform)}">Disconnect</button>
                </div>
              </div>`
              )
              .join("")}
          </div>
        </div>

        <form id="prefs-set-form" class="card stack">
          <h3>Automation &amp; Notification Preferences</h3>
  <div class="grid-2">
            <div><label class="field-label">Search Frequency (Hours)</label><input id="st-freq" type="number" min="1" max="168" class="input" value="${settings.job_search_frequency_hours}" /></div>
            <div><label class="field-label">Minimum Match Score Alert (%)</label><input id="st-min" type="number" min="0" max="100" class="input" value="${settings.minimum_match_score}" /></div>
          </div>
          <label style="display:flex;align-items:center;gap:8px;font-size:13px;"><input id="st-email" type="checkbox" ${settings.email_notifications_enabled ? "checked" : ""} /> Enable email notifications</label>
          <label style="display:flex;align-items:center;gap:8px;font-size:13px;"><input id="st-auto" type="checkbox" ${settings.auto_prepare_applications ? "checked" : ""} /> Auto-prepare drafts for strong matches</label>
          <label style="display:flex;align-items:center;gap:8px;font-size:13px;color:#64748b;"><input type="checkbox" checked disabled /> Always require explicit user approval before submission</label>
          <div style="display:flex;justify-content:flex-end;"><button type="submit" class="btn btn-primary">💾 Save Settings</button></div>
        </form>

        ${
          adminOverview
            ? `<div class="card stack" style="border-color:#c7d2fe;">
                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
                  <h3>Admin System Overview (Aggregate, Non-PII)</h3>
                  <span class="badge badge-connected">${esc(adminOverview.environment)} · ${esc(adminOverview.ai_mode)}</span>
                </div>
                <div class="grid-4">
                  <div class="card" style="padding:12px;"><div class="kpi-label">Total Users</div><div class="kpi-val">${adminOverview.total_users}</div></div>
                  <div class="card" style="padding:12px;"><div class="kpi-label">Active Jobs</div><div class="kpi-val">${adminOverview.active_jobs}</div></div>
                  <div class="card" style="padding:12px;"><div class="kpi-label">Total Applications</div><div class="kpi-val">${adminOverview.total_applications}</div></div>
                  <div class="card" style="padding:12px;"><div class="kpi-label">Failed Submissions</div><div class="kpi-val" style="color:${adminOverview.failed_submissions ? "#dc2626" : "#059669"};">${adminOverview.failed_submissions}</div></div>
                </div>
              </div>`
            : ""
        }

        <div class="card stack">
          <h3>Anonymous Session, Privacy &amp; Data Export</h3>
          <p style="font-size:12px;color:#64748b;">${esc(state.user?.retention_notice || "No sign-up required. Your data stays isolated in this anonymous session. Download or clear everything anytime.")}</p>
          <div style="display:flex;flex-wrap:wrap;gap:8px;">
            <button type="button" id="export-data-btn" class="btn btn-secondary btn-sm">⬇ Download My Data (JSON)</button>
            <button type="button" class="btn btn-secondary btn-sm" data-legal="privacy">Privacy Policy</button>
            <button type="button" class="btn btn-secondary btn-sm" data-legal="terms">Terms of Service</button>
          </div>
        </div>

        <div class="card" style="border-color:#fecaca;">
          <h3 style="color:#dc2626;">Clear All My Data</h3>
          <p style="font-size:12px;color:#64748b;margin:4px 0 12px;">Permanently delete your uploaded resumes, matches, prepared applications, and anonymous session.</p>
          <button id="del-acct-btn" class="btn btn-danger">🗑 Clear All My Data</button>
        </div>
      </div>
    `;

    $("#email-cfg-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api("/settings/email", {
          method: "PUT",
          body: JSON.stringify({
            smtp_host: $("#em-host").value.trim(),
            smtp_port: Number($("#em-port").value),
            smtp_user: $("#em-user").value.trim(),
            from_email: $("#em-from").value.trim() || undefined,
            password: $("#em-pass").value.trim() || undefined,
            use_tls: $("#em-tls").checked,
          }),
        });
        renderSettings(root, alertHtml("success", "Personal email settings saved securely."));
      } catch (err) {
        $("#set-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    $("#em-test-btn").onclick = async () => {
      const btn = $("#em-test-btn");
      btn.disabled = true;
      btn.textContent = "Sending test...";
      try {
        const res = await api("/settings/email/test", { method: "POST", body: JSON.stringify({}) });
        $("#set-msg").innerHTML = alertHtml("success", res.message);
      } catch (err) {
        $("#set-msg").innerHTML = alertHtml("error", err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = "✉ Send Test Email to Me";
      }
    };

    $("#em-disc-btn")?.addEventListener("click", async () => {
      try {
        await api("/settings/email", { method: "DELETE" });
        renderSettings(root, alertHtml("success", "Personal email account disconnected."));
      } catch (err) {
        $("#set-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    root.querySelectorAll("[data-save-conn]").forEach((btn) => {
      btn.onclick = async () => {
        const p = btn.dataset.saveConn;
        const card = root.querySelector(`[data-conn-card="${p}"]`);
        const body = {
          is_enabled: card.querySelector(".c-enabled").checked,
          api_key: card.querySelector(".c-key")?.value?.trim() || undefined,
        };
        const boardsEl = card.querySelector(".c-boards");
        const compEl = card.querySelector(".c-companies");
        const feedEl = card.querySelector(".c-feeds");
        if (boardsEl) body.boards = boardsEl.value.split(",").map((x) => x.trim()).filter(Boolean);
        if (compEl) body.companies = compEl.value.split(",").map((x) => x.trim()).filter(Boolean);
        if (feedEl) body.feed_urls = feedEl.value.split(",").map((x) => x.trim()).filter(Boolean);
        try {
          await api(`/settings/connectors/${p}`, { method: "PUT", body: JSON.stringify(body) });
          renderSettings(root, alertHtml("success", `Saved connection for ${p}.`));
        } catch (err) {
          $("#set-msg").innerHTML = alertHtml("error", err.message);
        }
      };
    });

    root.querySelectorAll("[data-del-conn]").forEach((btn) => {
      btn.onclick = async () => {
        try {
          await api(`/settings/connectors/${btn.dataset.delConn}`, { method: "DELETE" });
          renderSettings(root, alertHtml("success", `Disconnected ${btn.dataset.delConn}.`));
        } catch (err) {
          $("#set-msg").innerHTML = alertHtml("error", err.message);
        }
      };
    });

    $("#prefs-set-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        await api("/settings", {
          method: "PUT",
          body: JSON.stringify({
            job_search_frequency_hours: Number($("#st-freq").value),
            minimum_match_score: Number($("#st-min").value),
            email_notifications_enabled: $("#st-email").checked,
            auto_prepare_applications: $("#st-auto").checked,
            require_approval_always: true,
          }),
        });
        $("#set-msg").innerHTML = alertHtml("success", "Settings saved.");
      } catch (err) {
        $("#set-msg").innerHTML = alertHtml("error", err.message);
      }
    };

    root.querySelectorAll("[data-legal]").forEach((btn) => {
      btn.onclick = (e) => { e.preventDefault(); openLegalModal(btn.dataset.legal); };
    });

    $("#export-data-btn")?.addEventListener("click", async () => {
      try {
        const dump = await api("/settings/export");
        const url = URL.createObjectURL(new Blob([JSON.stringify(dump, null, 2)], { type: "application/json" }));
        const a = document.createElement("a");
        a.href = url;
        a.download = `applypilot-my-data-${new Date().toISOString().slice(0, 10)}.json`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        $("#set-msg").innerHTML = alertHtml("success", "Exported your account data JSON (secrets excluded).");
      } catch (err) {
        $("#set-msg").innerHTML = alertHtml("error", err.message);
      }
    });

    $("#logout-all-btn")?.addEventListener("click", async () => {
      if (!confirm("Revoke all active sessions on every device and sign out now?")) return;
      try {
        await api("/auth/logout-all", { method: "POST" });
      } catch (_) {}
      setToken(null);
      state.user = null;
      showView("landing");
    });

    $("#del-acct-btn").onclick = async () => {
      await clearAllMyData();
    };
  }

  function openLegalModal(kind) {
    const existing = document.getElementById("jd-modal-backdrop");
    if (existing) existing.remove();
    const isPrivacy = kind !== "terms";
    const title = isPrivacy ? "Privacy Policy" : "Terms of Service";
    const bodyHtml = isPrivacy
      ? `<p>ApplyPilot stores only the information you provide (account details, uploaded resumes, job preferences, applications, and activity logs) to match jobs and prepare applications.</p>
         <ul class="jd-req-list">
           <li><strong>Passwords &amp; Sessions:</strong> Passwords are hashed with <code>bcrypt</code>. Signing out or clicking "Log Out All Devices" revokes JWT tokens server-side.</li>
           <li><strong>Sensitive Credentials:</strong> Optional saved API keys, Gmail App Passwords, and phone fields are encrypted at rest with Fernet when <code>ENCRYPTION_KEY</code> is configured on the server.</li>
           <li><strong>Data Control:</strong> You can delete individual resumes, export your data as JSON, or permanently delete your entire account at any time from Settings.</li>
           <li><strong>User Isolation:</strong> All protected API routes scope database queries to the authenticated user account.</li>
         </ul>`
      : `<p>By using ApplyPilot, you agree to use the platform responsibly and honestly:</p>
         <ul class="jd-req-list">
           <li><strong>Human Approval Required:</strong> ApplyPilot never submits applications or sends recruiter emails without your explicit approval or confirmation.</li>
           <li><strong>Truthful Candidate Data:</strong> You remain responsible for verifying that all resume details, tailored documents, and screening answers are accurate before approving.</li>
           <li><strong>Platform Compliance:</strong> Third-party job boards (LinkedIn, Naukri, Indeed, Wellfound, Internshala) are linked for manual application unless official authorized API access is configured.</li>
           <li><strong>No Guarantee:</strong> ATS scores and match percentages are transparent guidance tools and do not guarantee interviews or job offers.</li>
         </ul>`;
    const backdrop = document.createElement("div");
    backdrop.id = "jd-modal-backdrop";
    backdrop.className = "jd-modal-backdrop";
    backdrop.innerHTML = `<div class="jd-modal" style="max-width:620px;" role="dialog" aria-modal="true">
      <div class="jd-modal-head"><h2 style="font-size:18px;margin:0;">${title}</h2><button type="button" id="legal-close" class="btn btn-secondary btn-sm">✕</button></div>
      <div class="jd-modal-body" style="font-size:13px;line-height:1.6;color:#334155;">${bodyHtml}</div>
      <div class="jd-modal-foot"><button type="button" id="legal-ok" class="btn btn-primary btn-sm">Close</button></div>
    </div>`;
    const close = () => backdrop.remove();
    backdrop.onclick = (e) => { if (e.target === backdrop) close(); };
    backdrop.querySelector("#legal-close").onclick = close;
    backdrop.querySelector("#legal-ok").onclick = close;
    document.body.appendChild(backdrop);
  }

  /* ---------------- Bootstrap ---------------- */
  function bindShellEvents() {
    const appShell = $("#view-app");
    const themeBtn = $("#theme-toggle-btn");
    const applyTheme = (mode) => {
      if (appShell) appShell.dataset.theme = mode;
      if (themeBtn) themeBtn.textContent = mode === "dark" ? "☀️" : "🌙";
    };
    applyTheme(localStorage.getItem("applypilot_theme") || "light");
    themeBtn?.addEventListener("click", () => {
      const next = (appShell?.dataset.theme === "dark") ? "light" : "dark";
      localStorage.setItem("applypilot_theme", next);
      applyTheme(next);
    });
    document.querySelectorAll("[data-legal]").forEach((link) => {
      link.addEventListener("click", (e) => {
        e.preventDefault();
        openLegalModal(link.dataset.legal);
      });
    });
    document.querySelectorAll("[data-backend-path]").forEach((link) => {
      link.setAttribute("href", `${API_HOST}${link.dataset.backendPath}`);
    });
    document.querySelectorAll("[data-open-auth]").forEach((btn) => {
      btn.onclick = () => openAuthModal(btn.dataset.openAuth || "login");
    });
    $("#sidebar-auth-btn")?.addEventListener("click", async () => {
      if (!state.user || state.user.is_guest) {
        openAuthModal("register");
      } else {
        try { await api("/auth/logout", { method: "POST" }); } catch (_) {}
        setToken(null);
        state.user = null;
        await ensureAnonymousSession();
        enterApp("overview");
      }
    });
    document.querySelectorAll("[data-start-app]").forEach((btn) => {
      btn.onclick = async () => {
        btn.disabled = true;
        try {
          await enterApp(btn.dataset.startApp || "overview");
        } finally {
          btn.disabled = false;
        }
      };
    });
    $("#sidebar-export-btn")?.addEventListener("click", async () => {
      try { await exportMyData(); } catch (err) { alert(err.message); }
    });
    $("#sidebar-clear-btn")?.addEventListener("click", () => clearAllMyData());
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.onclick = () => navigate(btn.dataset.route);
    });
    $("#menu-btn").onclick = () => $("#sidebar").classList.toggle("open");
    $("#close-sidebar")?.addEventListener("click", () => $("#sidebar").classList.remove("open"));
    $("#notif-btn").onclick = (e) => {
      e.stopPropagation();
      $("#notif-panel").classList.toggle("hidden");
    };
    document.addEventListener("click", (e) => {
      const wrap = document.querySelector(".notif-wrap");
      if (wrap && !wrap.contains(e.target)) {
        $("#notif-panel").classList.add("hidden");
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        $("#notif-panel").classList.add("hidden");
        $("#sidebar").classList.remove("open");
      }
    });
    $("#notif-read-all").onclick = async () => {
      await api("/notifications/read-all", { method: "PUT" });
      loadNotifications();
    };
  }

  async function init() {
    bindShellEvents();
    if (state.token === "preview-token") setToken(null);
    // Detect password reset link (?reset_token=...), scrub it from URL bar, and open Reset modal
    const urlParams = new URLSearchParams(window.location.search);
    const resetTok = urlParams.get("reset_token");
    if (resetTok) {
      state.resetToken = resetTok.trim();
      urlParams.delete("reset_token");
      const cleanQs = urlParams.toString();
      window.history.replaceState({}, document.title, window.location.pathname + (cleanQs ? `?${cleanQs}` : "") + window.location.hash);
      showView("landing");
      openAuthModal("reset");
      return;
    }
    if (state.token) {
      try {
        const me = await api("/auth/me");
        state.user = me;
        enterApp("overview");
        return;
      } catch (_) {
        setToken(null);
      }
    }
    showView("landing");
  }

  init();
})();
