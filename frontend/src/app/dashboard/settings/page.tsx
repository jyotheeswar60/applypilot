"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Save, Trash2 } from "lucide-react";
import { api, setStoredToken } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";
import type { ConnectorStatus, UserSettings } from "@/lib/types";

export default function SettingsPage() {
  const router = useRouter();
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [connectors, setConnectors] = useState<ConnectorStatus[]>([]);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.getSettings(), api.getConnectors()])
      .then(([s, c]) => {
        setSettings(s);
        setConnectors(c);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load settings."));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      const updated = await api.updateSettings({
        job_search_frequency_hours: settings.job_search_frequency_hours,
        minimum_match_score: settings.minimum_match_score,
        email_notifications_enabled: settings.email_notifications_enabled,
        auto_prepare_applications: settings.auto_prepare_applications,
        require_approval_always: true, // Always enforced for safety
        enabled_sources: settings.enabled_sources,
      });
      setSettings(updated);
      setMessage("Settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteAccount = async () => {
    const confirmed = window.confirm(
      "Permanently delete your account, resumes, profiles, and all application history? This cannot be undone."
    );
    if (!confirmed) return;
    try {
      await api.deleteAccount();
      setStoredToken(null);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete account.");
    }
  };

  if (!settings) {
    return <p className="text-sm text-slate-500">Loading settings...</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Settings &amp; Integrations</h1>
        <p className="mt-1 text-sm text-slate-600">
          Configure job search frequency, notification thresholds, and inspect honest connector authorization status.
        </p>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {message && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div>}

      <form onSubmit={handleSave} className="card p-6 space-y-5">
        <h2 className="text-base font-semibold text-slate-900">Automation &amp; Notification Preferences</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label-text">Scheduled Search Frequency (Hours)</label>
            <input
              type="number"
              min={1}
              max={168}
              className="input-field"
              value={settings.job_search_frequency_hours}
              onChange={(e) => setSettings({ ...settings, job_search_frequency_hours: Number(e.target.value) })}
            />
          </div>
          <div>
            <label className="label-text">Minimum Match Score for Alerts (%)</label>
            <input
              type="number"
              min={0}
              max={100}
              className="input-field"
              value={settings.minimum_match_score}
              onChange={(e) => setSettings({ ...settings, minimum_match_score: Number(e.target.value) })}
            />
          </div>
        </div>

        <div className="space-y-2.5 text-sm text-slate-700">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={settings.email_notifications_enabled}
              onChange={(e) => setSettings({ ...settings, email_notifications_enabled: e.target.checked })}
            />
            Enable email notifications for high-match jobs and status changes
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={settings.auto_prepare_applications}
              onChange={(e) => setSettings({ ...settings, auto_prepare_applications: e.target.checked })}
            />
            Auto-prepare draft applications for strong matches (still waits for approval)
          </label>
          <label className="flex items-center gap-2 text-slate-500">
            <input type="checkbox" checked readOnly />
            Always require explicit user approval before submission (mandatory safety policy)
          </label>
        </div>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="btn-primary">
            <Save className="h-4 w-4" />
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>

      {/* Connector Status Grid */}
      <div className="card p-6 space-y-4">
        <h2 className="text-base font-semibold text-slate-900">Connected Job Platforms &amp; ATS Integrations</h2>
        <div className="grid gap-4 md:grid-cols-2">
          {connectors.map((c) => (
            <div key={c.platform} className="rounded-lg border border-slate-200 p-4 space-y-2">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-semibold text-slate-900">{c.display_name}</p>
                  <p className="text-[11px] uppercase tracking-wide text-slate-400">{c.category}</p>
                </div>
                <StatusBadge status={c.status} />
              </div>
              <p className="text-xs text-slate-600">{c.automation_policy}</p>
              <p className="rounded bg-slate-50 p-2 text-[11px] text-slate-500">{c.setup_instructions}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Danger Zone */}
      <div className="card border-red-200 p-6">
        <h2 className="text-base font-semibold text-red-700">Danger Zone</h2>
        <p className="mt-1 text-xs text-slate-600">
          Permanently delete your account and erase all stored resumes, profiles, matches, and application records.
        </p>
        <button type="button" onClick={handleDeleteAccount} className="btn-danger mt-4">
          <Trash2 className="h-4 w-4" /> Delete My Account
        </button>
      </div>
    </div>
  );
}
