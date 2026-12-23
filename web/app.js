/* ApplyPilot — Pure Vanilla JS Frontend (Zero Build Step) */
(() => {
  "use strict";

  const isServedByFastApi =
    window.location.protocol !== "file:" &&
    (window.location.port === "8000" ||
      (window.location.hostname !== "localhost" &&
        window.location.hostname !== "127.0.0.1" &&
        !window.location.hostname.endsWith("github.io")));
  const API_HOST = isServedByFastApi ? window.location.origin : "http://localhost:8000";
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
  };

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
    const headers = new Headers(options.headers || {});
    if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (state.token) headers.set("Authorization", `Bearer ${state.token}`);
    let res;
    try {
      res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    } catch (_) {
      throw new Error(
        `Cannot reach ApplyPilot backend at ${API_HOST}. Start it with: uvicorn app.main:app --reload --port 8000`
      );
    }
    if (!res.ok) {
      let msg = `Request failed (${res.status})`;
      try {
        const data = await res.json();
        msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data);
      } catch (_) {}
      throw new Error(msg);
    }
    if (res.status === 204) return null;
    return res.json();
  }

  async function downloadFile(path, filename) {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: state.token ? { Authorization: `Bearer ${state.token}` } : {},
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
    $("#view-auth").classList.toggle("hidden", name !== "auth");
    $("#view-app").classList.toggle("hidden", name !== "app");
  }

  /* ---------------- Auth UI ---------------- */
  function openAuth(mode = "login") {
    state.authMode = mode;
    showView("auth");
    const feedback = $("#auth-feedback");
    feedback.innerHTML = "";
    const form = $("#auth-form");
    const switcher = $("#auth-switch");

    if (mode === "login") {
      $("#auth-title").textContent = "Welcome back";
      $("#auth-subtitle").textContent = "Sign in to ApplyPilot";
      form.innerHTML = `
        <div><label class="field-label">Email</label><input id="a-email" type="email" required class="input" placeholder="you@example.com" /></div>
        <div><label class="field-label">Password</label><input id="a-pass" type="password" required class="input" placeholder="••••••••" /></div>
        <button type="submit" class="btn btn-primary" style="width:100%;padding:11px;">Sign in</button>
      `;
      switcher.innerHTML = `
        <a href="#" id="go-forgot">Forgot password?</a> ·
        Don't have an account? <a href="#" id="go-reg"><strong>Create one</strong></a> ·
        <a href="#" id="go-home">Home</a>
      `;
      form.onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await api("/auth/login", {
            method: "POST",
            body: JSON.stringify({ email: $("#a-email").value.trim(), password: $("#a-pass").value }),
          });
          setToken(res.access_token);
          state.user = res.user;
          enterApp("overview");
        } catch (err) {
          feedback.innerHTML = alertHtml("error", err.message);
        }
      };
    } else if (mode === "register") {
      $("#auth-title").textContent = "Create your account";
      $("#auth-subtitle").textContent = "Start matching & tailoring applications in minutes";
      form.innerHTML = `
        <div><label class="field-label">Full Name</label><input id="a-name" required minlength="2" class="input" placeholder="Aarav Sharma" /></div>
        <div><label class="field-label">Email</label><input id="a-email" type="email" required class="input" placeholder="aarav@example.com" /></div>
        <div><label class="field-label">Phone (Optional)</label><input id="a-phone" class="input" placeholder="+91 98765 43210" /></div>
        <div><label class="field-label">Password</label><input id="a-pass" type="password" required minlength="8" class="input" placeholder="Minimum 8 characters" /></div>
        <button type="submit" class="btn btn-primary" style="width:100%;padding:11px;">Create Account</button>
      `;
      switcher.innerHTML = `Already have an account? <a href="#" id="go-login"><strong>Sign in</strong></a> · <a href="#" id="go-home">Home</a>`;
      form.onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await api("/auth/register", {
            method: "POST",
            body: JSON.stringify({
              name: $("#a-name").value.trim(),
              email: $("#a-email").value.trim(),
              phone: $("#a-phone").value.trim() || undefined,
              password: $("#a-pass").value,
            }),
          });
          setToken(res.access_token);
          state.user = res.user;
          enterApp("profile");
        } catch (err) {
          feedback.innerHTML = alertHtml("error", err.message);
        }
      };
    } else if (mode === "forgot") {
      $("#auth-title").textContent = "Reset Password";
      $("#auth-subtitle").textContent = "Request a reset token and choose a new password";
      form.innerHTML = `
        <div><label class="field-label">Email</label><input id="a-email" type="email" required class="input" placeholder="you@example.com" /></div>
        <button type="submit" class="btn btn-primary" style="width:100%;padding:11px;">Request Reset Token</button>
        <div id="reset-confirm-fields" class="stack ${state.resetToken ? "" : "hidden"}">
          <div><label class="field-label">Reset Token</label><input id="a-rtok" class="input" value="${esc(state.resetToken)}" /></div>
          <div><label class="field-label">New Password</label><input id="a-newpass" type="password" minlength="8" class="input" /></div>
          <button type="button" id="confirm-reset-btn" class="btn btn-success" style="width:100%;">Update Password</button>
        </div>
      `;
      switcher.innerHTML = `<a href="#" id="go-login"><strong>Back to Sign in</strong></a>`;
      form.onsubmit = async (e) => {
        e.preventDefault();
        try {
          const res = await api("/auth/password-reset/request", {
            method: "POST",
            body: JSON.stringify({ email: $("#a-email").value.trim() }),
          });
          feedback.innerHTML = alertHtml("success", res.message);
          $("#reset-confirm-fields").classList.remove("hidden");
          if (res.reset_token) $("#a-rtok").value = res.reset_token;
        } catch (err) {
          feedback.innerHTML = alertHtml("error", err.message);
        }
      };
      $("#confirm-reset-btn")?.addEventListener("click", async () => {
        try {
          const res = await api("/auth/password-reset/confirm", {
            method: "POST",
            body: JSON.stringify({ token: $("#a-rtok").value.trim(), new_password: $("#a-newpass").value }),
          });
          feedback.innerHTML = alertHtml("success", res.message);
        } catch (err) {
          feedback.innerHTML = alertHtml("error", err.message);
        }
      });
    }

    $("#go-reg")?.addEventListener("click", (e) => { e.preventDefault(); openAuth("register"); });
    $("#go-login")?.addEventListener("click", (e) => { e.preventDefault(); openAuth("login"); });
    $("#go-forgot")?.addEventListener("click", (e) => { e.preventDefault(); openAuth("forgot"); });
    $("#go-home")?.addEventListener("click", (e) => { e.preventDefault(); showView("landing"); });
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

  /* ---------------- Navigation ---------------- */
  async function enterApp(route = "overview") {
    showView("app");
    $("#sidebar-user-name").textContent = state.user?.name || "User";
    $("#sidebar-user-email").textContent = state.user?.email || "";
    navigate(route);
  }

  async function navigate(route) {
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
      else if (route === "jobs") await renderJobs(root);
      else if (route === "approvals") await renderApprovals(root);
      else if (route === "tracker") await renderTracker(root);
      else if (route === "settings") await renderSettings(root);
    } catch (err) {
      root.innerHTML = alertHtml("error", err.message);
    }
  }

  /* ---------------- Page 1: Overview ---------------- */
  async function renderOverview(root) {
    const [profile, matches, summary, tracked, gaps] = await Promise.all([
      api("/resume/profile").catch(() => null),
      api("/jobs/matches?limit=5").catch(() => []),
      api("/applications/summary").catch(() => null),
      api("/applications/tracking").catch(() => []),
      api("/jobs/skill-gaps?limit=8").catch(() => null),
    ]);

    const skillCount = (profile?.skills?.technical?.length || 0) + (profile?.skills?.soft?.length || 0);
    const submitted = summary?.submitted_count ?? 0;
    const manual = summary?.manual_action_count ?? 0;
    const pending = summary?.waiting_for_approval_count ?? 0;
    const interviews = summary?.interview_count ?? 0;

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Dashboard Overview</h1><p>Track matched roles in India, pending approvals, and application counts.</p></div>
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
      </div>
    `;

    root.querySelectorAll("[data-nav]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.preventDefault();
        navigate(el.dataset.nav);
      });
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
                      <button class="btn btn-secondary btn-sm" data-dl-resume="${esc(r.id)}" data-dl-name="${esc(r.filename)}">⬇ Download</button>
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
              <div><label class="field-label">Phone</label><input id="p-phone" class="input" value="${esc(p.phone)}" /></div>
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
                      ${m.job.salary ? `<span style="color:#059669;"> · ${esc(m.job.salary)}</span>` : ""}
                    </p>
                    <p style="font-size:12px;color:#64748b;margin-top:6px;">${esc(m.explanation)}</p>
                    <div style="margin-top:8px;">
                      ${(m.matching_skills || []).map((s) => `<span class="chip chip-ok">✓ ${esc(s)}</span>`).join("")}
                      ${(m.missing_skills || []).slice(0, 6).map((s) => `<span class="chip chip-miss">Missing: ${esc(s)}</span>`).join("")}
                    </div>
                  </div>
                  <div style="display:flex;flex-direction:column;align-items:flex-end;justify-content:space-between;gap:10px;">
                    ${scoreRingHtml(m.match_score)}
                    <div style="display:flex;gap:8px;">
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

  /* ---------------- Page 4: Approval Queue ---------------- */
  async function renderApprovals(root, flash = "") {
    const items = await api("/applications/pending");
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
                        <p style="font-size:13px;color:#64748b;">${esc(selected.job?.company)} · ${esc(selected.job?.location)} · ${esc(selected.job?.source)}</p>
                        <p style="font-size:11px;font-family:monospace;color:#94a3b8;margin-top:4px;">🔒 Hash Lock: ${esc((selected.current_content_hash || "").slice(0, 16))}...</p>
                      </div>
                      ${selected.job?.job_url ? `<a href="${esc(selected.job.job_url)}" target="_blank" rel="noreferrer" class="btn btn-secondary btn-sm">View Posting ↗</a>` : ""}
                    </div>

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
                    </div>

                    <div><label class="field-label">Cover Letter (Editable)</label><textarea id="ed-cl" rows="7" class="input">${esc(selected.cover_letter_text || "")}</textarea></div>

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
            <thead><tr><th>Role / Company</th><th>Source</th><th>Match</th><th>Status</th><th>Reference</th><th>Update</th></tr></thead>
            <tbody>
              ${
                apps.length === 0
                  ? `<tr><td colspan="6" style="text-align:center;color:#64748b;padding:30px;">No applications found.</td></tr>`
                  : apps
                      .map(
                        (a) => `<tr>
                          <td><strong>${esc(a.job?.title)}</strong><div style="font-size:11px;color:#64748b;">${esc(a.job?.company)} · ${esc(a.job?.location)}</div></td>
                          <td>${a.job?.job_url ? `<a href="${esc(a.job.job_url)}" target="_blank" rel="noreferrer">${esc(a.job.source)} ↗</a>` : esc(a.job?.source)}</td>
                          <td>${a.match_score != null ? `${a.match_score}%` : "—"}</td>
                          <td>${badgeHtml(a.status)}</td>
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
    const [settings, connectors] = await Promise.all([api("/settings"), api("/settings/connectors")]);

    root.innerHTML = `
      <div class="page-head">
        <div><h1>Settings &amp; Job Platform Connections</h1><p>Connect official ATS APIs, free public job feeds, and career URLs. API keys are encrypted at rest.</p></div>
      </div>
      <div id="set-msg">${flash}</div>

      <div class="section-gap">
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

        <div class="card" style="border-color:#fecaca;">
          <h3 style="color:#dc2626;">Danger Zone</h3>
          <p style="font-size:12px;color:#64748b;margin:4px 0 12px;">Permanently delete your account and all associated records.</p>
          <button id="del-acct-btn" class="btn btn-danger">🗑 Delete My Account</button>
        </div>
      </div>
    `;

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

    $("#del-acct-btn").onclick = async () => {
      if (!confirm("Permanently delete your account and ALL data?")) return;
      try {
        await api("/settings/account", { method: "DELETE" });
        setToken(null);
        state.user = null;
        showView("landing");
      } catch (err) {
        $("#set-msg").innerHTML = alertHtml("error", err.message);
      }
    };
  }

  /* ---------------- Bootstrap ---------------- */
  function bindShellEvents() {
    document.querySelectorAll("[data-backend-path]").forEach((link) => {
      link.setAttribute("href", `${API_HOST}${link.dataset.backendPath}`);
    });
    document.querySelectorAll("[data-auth-mode]").forEach((btn) => {
      btn.onclick = () => openAuth(btn.dataset.authMode);
    });
    $("#auth-brand-home")?.addEventListener("click", (e) => {
      e.preventDefault();
      showView("landing");
    });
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
    $("#logout-btn").onclick = async () => {
      try { await api("/auth/logout", { method: "POST" }); } catch (_) {}
      setToken(null);
      state.user = null;
      showView("landing");
    };
  }

  async function init() {
    bindShellEvents();
    if (!state.token) {
      showView("landing");
      return;
    }
    try {
      state.user = await api("/auth/me");
      enterApp("overview");
    } catch (_) {
      setToken(null);
      showView("landing");
    }
  }

  init();
})();
