"use client";

import { useEffect, useState } from "react";
import { Download, FileUp, Save } from "lucide-react";
import { api, downloadProtectedFile } from "@/lib/api";
import type { CandidateProfile, JobPreferences, ResumeRecord } from "@/lib/types";

export default function ProfilePage() {
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [prefs, setPrefs] = useState<JobPreferences | null>(null);
  const [resumes, setResumes] = useState<ResumeRecord[]>([]);
  const [techSkillsText, setTechSkillsText] = useState("");
  const [softSkillsText, setSoftSkillsText] = useState("");
  const [rolesText, setRolesText] = useState("");
  const [locationsText, setLocationsText] = useState("");
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadAll = async () => {
    const [p, pr, rs] = await Promise.all([api.getProfile(), api.getPreferences(), api.listResumes()]);
    setProfile(p);
    setPrefs(pr);
    setResumes(rs);
    setTechSkillsText((p.skills?.technical || []).join(", "));
    setSoftSkillsText((p.skills?.soft || []).join(", "));
    setRolesText((pr.preferred_roles || []).join(", "));
    setLocationsText((pr.preferred_locations || []).join(", "));
  };

  useEffect(() => {
    loadAll().catch((e) => setError(e instanceof Error ? e.message : "Failed to load profile."));
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError("");
    setMessage("");
    setUploading(true);
    try {
      const rec = await api.uploadResume(file);
      setMessage(`Uploaded & parsed "${rec.filename}" (${rec.ai_mode}). Review extracted details below.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!profile) return;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      await api.updateProfile({
        full_name: profile.full_name,
        email: profile.email,
        phone: profile.phone,
        current_city: profile.current_city,
        summary: profile.summary,
        experience_level: profile.experience_level,
        total_experience_years: profile.total_experience_years,
        notice_period: profile.notice_period,
        availability: profile.availability,
        willing_to_relocate: profile.willing_to_relocate,
        current_salary_lpa: profile.current_salary_lpa,
        expected_salary_lpa: profile.expected_salary_lpa,
        skills: {
          technical: techSkillsText.split(",").map((s) => s.trim()).filter(Boolean),
          soft: softSkillsText.split(",").map((s) => s.trim()).filter(Boolean),
        },
      });
      if (prefs) {
        await api.updatePreferences({
          preferred_roles: rolesText.split(",").map((s) => s.trim()).filter(Boolean),
          preferred_locations: locationsText.split(",").map((s) => s.trim()).filter(Boolean),
          salary_min: prefs.salary_min,
          salary_max: prefs.salary_max,
          employment_type: prefs.employment_type,
          work_mode: prefs.work_mode,
          notice_period: profile.notice_period || prefs.notice_period,
          willing_to_relocate: profile.willing_to_relocate ?? prefs.willing_to_relocate,
        });
      }
      setMessage("Candidate profile and job preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  };

  if (!profile || !prefs) {
    return <p className="text-sm text-slate-500">Loading candidate profile...</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Candidate Profile &amp; Resume</h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload your PDF or DOCX resume. AI extracts verified facts only — review and edit anytime.
        </p>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {message && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div>}

      {/* Resume Upload Card */}
      <div className="card p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Upload Resume (PDF or DOCX)</h2>
            <p className="text-xs text-slate-500">Max 10 MB. Original resume is always preserved separately from tailored versions.</p>
          </div>
          <label className="btn-primary cursor-pointer">
            <FileUp className="h-4 w-4" />
            {uploading ? "Parsing..." : "Upload Resume"}
            <input type="file" accept=".pdf,.docx" className="hidden" onChange={handleUpload} disabled={uploading} />
          </label>
        </div>

        {resumes.length > 0 && (
          <div className="mt-4 divide-y divide-slate-100 rounded-lg border border-slate-200">
            {resumes.map((r) => (
              <div key={r.id} className="flex items-center justify-between px-4 py-2.5 text-sm">
                <div>
                  <span className="font-medium text-slate-900">{r.filename}</span>
                  <span className="ml-2 text-xs text-slate-500">
                    {(r.file_size_bytes / 1024).toFixed(1)} KB • {r.ai_mode}
                    {r.is_primary ? " • Primary" : ""}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => downloadProtectedFile(`/resume/${r.id}/download`, r.filename)}
                  className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline"
                >
                  <Download className="h-3.5 w-3.5" /> Download
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Editable Profile & Preferences Form */}
      <form onSubmit={handleSaveProfile} className="space-y-6">
        <div className="card p-6">
          <h2 className="mb-4 text-base font-semibold text-slate-900">Personal &amp; Contact Information</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="label-text">Full Name</label>
              <input className="input-field" value={profile.full_name || ""} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Email</label>
              <input className="input-field" type="email" value={profile.email || ""} onChange={(e) => setProfile({ ...profile, email: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Phone</label>
              <input className="input-field" value={profile.phone || ""} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Current City</label>
              <input className="input-field" placeholder="Bengaluru" value={profile.current_city || ""} onChange={(e) => setProfile({ ...profile, current_city: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Experience Level</label>
              <select className="input-field" value={profile.experience_level || ""} onChange={(e) => setProfile({ ...profile, experience_level: e.target.value })}>
                <option value="">Select level</option>
                <option value="fresher">Fresher / Entry Level</option>
                <option value="junior">Junior (1–3 yrs)</option>
                <option value="mid">Mid-Level (3–6 yrs)</option>
                <option value="senior">Senior (6+ yrs)</option>
                <option value="lead">Lead / Staff</option>
              </select>
            </div>
            <div>
              <label className="label-text">Total Experience (Years)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                className="input-field"
                value={profile.total_experience_years ?? ""}
                onChange={(e) => setProfile({ ...profile, total_experience_years: e.target.value ? Number(e.target.value) : null })}
              />
            </div>
            <div>
              <label className="label-text">Notice Period</label>
              <input className="input-field" placeholder="30 days / Immediate" value={profile.notice_period || ""} onChange={(e) => setProfile({ ...profile, notice_period: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Current Salary (INR LPA)</label>
              <input className="input-field" placeholder="e.g. 12" value={profile.current_salary_lpa || ""} onChange={(e) => setProfile({ ...profile, current_salary_lpa: e.target.value })} />
            </div>
            <div>
              <label className="label-text">Expected Salary (INR LPA)</label>
              <input className="input-field" placeholder="e.g. 18" value={profile.expected_salary_lpa || ""} onChange={(e) => setProfile({ ...profile, expected_salary_lpa: e.target.value })} />
            </div>
          </div>

          <div className="mt-4">
            <label className="label-text">Professional Summary</label>
            <textarea
              rows={3}
              className="input-field"
              value={profile.summary || ""}
              onChange={(e) => setProfile({ ...profile, summary: e.target.value })}
            />
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Technical Skills (comma-separated)</label>
              <textarea rows={2} className="input-field" value={techSkillsText} onChange={(e) => setTechSkillsText(e.target.value)} placeholder="Python, FastAPI, PostgreSQL, React, Docker" />
            </div>
            <div>
              <label className="label-text">Soft Skills (comma-separated)</label>
              <textarea rows={2} className="input-field" value={softSkillsText} onChange={(e) => setSoftSkillsText(e.target.value)} placeholder="Communication, Leadership, Problem Solving" />
            </div>
          </div>

          <label className="mt-4 inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={Boolean(profile.willing_to_relocate)}
              onChange={(e) => setProfile({ ...profile, willing_to_relocate: e.target.checked })}
              className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            Willing to relocate within India
          </label>
        </div>

        <div className="card p-6">
          <h2 className="mb-4 text-base font-semibold text-slate-900">Job Preferences</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Preferred Roles (comma-separated)</label>
              <input className="input-field" value={rolesText} onChange={(e) => setRolesText(e.target.value)} placeholder="Backend Engineer, Python Developer, AI Engineer" />
            </div>
            <div>
              <label className="label-text">Preferred Locations (comma-separated)</label>
              <input className="input-field" value={locationsText} onChange={(e) => setLocationsText(e.target.value)} placeholder="Bengaluru, Hyderabad, Pune, Remote" />
            </div>
            <div>
              <label className="label-text">Minimum Salary (INR LPA)</label>
              <input
                type="number"
                className="input-field"
                value={prefs.salary_min ?? ""}
                onChange={(e) => setPrefs({ ...prefs, salary_min: e.target.value ? Number(e.target.value) : null })}
              />
            </div>
            <div>
              <label className="label-text">Maximum Salary (INR LPA)</label>
              <input
                type="number"
                className="input-field"
                value={prefs.salary_max ?? ""}
                onChange={(e) => setPrefs({ ...prefs, salary_max: e.target.value ? Number(e.target.value) : null })}
              />
            </div>
            <div>
              <label className="label-text">Employment Type</label>
              <select className="input-field" value={prefs.employment_type || ""} onChange={(e) => setPrefs({ ...prefs, employment_type: e.target.value })}>
                <option value="">Any</option>
                <option value="full-time">Full-time</option>
                <option value="internship">Internship</option>
                <option value="contract">Contract</option>
              </select>
            </div>
            <div>
              <label className="label-text">Work Mode</label>
              <select className="input-field" value={prefs.work_mode || ""} onChange={(e) => setPrefs({ ...prefs, work_mode: e.target.value })}>
                <option value="any">Any</option>
                <option value="remote">Remote</option>
                <option value="hybrid">Hybrid</option>
                <option value="onsite">Onsite</option>
              </select>
            </div>
          </div>
        </div>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="btn-primary px-6 py-2.5">
            <Save className="h-4 w-4" />
            {saving ? "Saving..." : "Save Profile & Preferences"}
          </button>
        </div>
      </form>
    </div>
  );
}
