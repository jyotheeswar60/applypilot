"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Link2, PlugZap, Save, Trash2, Unlink } from "lucide-react";
import { api, setStoredToken } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";
import type { ConnectorStatus, UserSettings } from "@/lib/types";

interface ConnectorDraft {
  is_enabled: boolean;
  boards: string;
  companies: string;
  feed_urls: string;
  api_key: string;
}

export default function SettingsPage() {
  const router = useRouter();
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [connectors, setConnectors] = useState<ConnectorStatus[]>([]);
  const [drafts, setDrafts] = useState<Record<string, ConnectorDraft>>({});
  const [busyPlatform, setBusyPlatform] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const syncDrafts = (list: ConnectorStatus[]) => {
    const map: Record<string, ConnectorDraft> = {};
    for (const c of list) {
      map[c.platform] = {
        is_enabled: c.is_enabled,
        boards: (c.saved_config?.boards || []).join(", "),
        companies: (c.saved_config?.companies || []).join(", "),
        feed_urls: (c.saved_config?.feed_urls || []).join(", "),
        api_key: "",
      };
    }
    setDrafts(map);
  };

  useEffect(() => {
    Promise.all([api.getSettings(), api.getConnectors()])
      .then(([s, c]) => {
        setSettings(s);
        setConnectors(c);
        syncDrafts(c);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load settings."));
  }, []);

  const updateDraft = (platform: string, patch: Partial<ConnectorDraft>) => {
    setDrafts((prev) => ({
      ...prev,
      [platform]: { ...prev[platform], ...patch },
    }));
  };

  const handleSaveConnector = async (c: ConnectorStatus) => {
    const d = drafts[c.platform];
    if (!d) return;
    setBusyPlatform(c.platform);
    setError("");
    setMessage("");
    try {
      const updated = await api.configureConnector(c.platform, {
        is_enabled: d.is_enabled,
        api_key: d.api_key.trim() || undefined,
        boards:
          c.platform === "greenhouse"
            ? d.boards.split(",").map((s) => s.trim()).filter(Boolean)
            : undefined,
        companies:
          c.platform === "lever"
            ? d.companies.split(",").map((s) => s.trim()).filter(Boolean)
            : undefined,
        feed_urls:
          c.platform === "company_career"
            ? d.feed_urls.split(",").map((s) => s.trim()).filter(Boolean)
            : undefined,
      });
      setConnectors((prev) => prev.map((item) => (item.platform === c.platform ? updated : item)));
      updateDraft(c.platform, { api_key: "" });
      setMessage(`${c.display_name} configuration saved securely.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to save ${c.display_name}.`);
    } finally {
      setBusyPlatform(null);
    }
  };

  const handleDisconnectConnector = async (c: ConnectorStatus) => {
    setBusyPlatform(c.platform);
    setError("");
    setMessage("");
    try {
      await api.disconnectConnector(c.platform);
      const fresh = await api.getConnectors();
      setConnectors(fresh);
      syncDrafts(fresh);
      setMessage(`Disconnected saved settings for ${c.display_name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to disconnect ${c.display_name}.`);
    } finally {
      setBusyPlatform(null);
    }
  };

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
        require_approval_always: true,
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
        <h1 className="text-2xl font-bold text-slate-900">Settings &amp; Job Platform Connections</h1>
        <p className="mt-1 text-sm text-slate-600">
          Connect official ATS APIs, free public job feeds, and company career URLs. API keys are encrypted at rest and never exposed back to the browser.
        </p>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {message && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div>}

      {/* Connector Setup Grid */}
      <div className="card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <PlugZap className="h-5 w-5 text-indigo-600" />
            <h2 className="text-base font-semibold text-slate-900">
              All Job Platforms &amp; ATS Integrations ({connectors.length})
            </h2>
          </div>
          <span className="text-xs text-slate-500">
            Remotive &amp; Arbeitnow work immediately with zero API key
          </span>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          {connectors.map((c) => {
            const draft = drafts[c.platform];
            const isBusy = busyPlatform === c.platform;
            const hasSavedConfig =
              c.credentials_configured ||
              (c.saved_config?.boards?.length || 0) > 0 ||
              (c.saved_config?.companies?.length || 0) > 0 ||
              (c.saved_config?.feed_urls?.length || 0) > 0;

            return (
              <div key={c.platform} className="rounded-xl border border-slate-200 p-4 space-y-3 bg-white">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">{c.display_name}</p>
                    <p className="text-[11px] uppercase tracking-wide text-slate-400">
                      {c.category.replace("_", " ")} •{" "}
                      {c.supports_discovery ? "Live Discovery" : "Discovery Links Only"} •{" "}
                      {c.supports_api_apply ? "API Apply Ready" : "Manual Apply"}
                    </p>
                  </div>
                  <StatusBadge status={c.status} />
                </div>

                <p className="text-xs text-slate-600">{c.automation_policy}</p>
                <p className="rounded bg-slate-50 p-2 text-[11px] text-slate-500">{c.setup_instructions}</p>

                {draft && (
                  <div className="space-y-2.5 border-t border-slate-100 pt-3">
                    <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                      <input
                        type="checkbox"
                        checked={draft.is_enabled}
                        onChange={(e) => updateDraft(c.platform, { is_enabled: e.target.checked })}
                      />
                      Enable {c.display_name} during searches
                    </label>

                    {c.platform === "greenhouse" && (
                      <div>
                        <label className="label-text text-[11px]">Board Tokens (comma-separated)</label>
                        <input
                          className="input-field py-1.5 text-xs"
                          placeholder="e.g. razorpay, postman, chargebee"
                          value={draft.boards}
                          onChange={(e) => updateDraft(c.platform, { boards: e.target.value })}
                        />
                      </div>
                    )}

                    {c.platform === "lever" && (
                      <div>
                        <label className="label-text text-[11px]">Company Slugs (comma-separated)</label>
                        <input
                          className="input-field py-1.5 text-xs"
                          placeholder="e.g. company-a, company-b"
                          value={draft.companies}
                          onChange={(e) => updateDraft(c.platform, { companies: e.target.value })}
                        />
                      </div>
                    )}

                    {c.platform === "company_career" && (
                      <div>
                        <label className="label-text text-[11px]">Career RSS / JSON-LD Feed URLs (comma-separated)</label>
                        <input
                          className="input-field py-1.5 text-xs"
                          placeholder="https://company.com/careers/feed.xml"
                          value={draft.feed_urls}
                          onChange={(e) => updateDraft(c.platform, { feed_urls: e.target.value })}
                        />
                      </div>
                    )}

                    {["greenhouse", "lever", "linkedin", "naukri", "indeed"].includes(c.platform) && (
                      <div>
                        <label className="label-text text-[11px]">
                          Authorized API Key {c.credentials_configured && (
                            <span className="ml-1 inline-flex items-center gap-0.5 text-emerald-700 normal-case">
                              <Check className="h-3 w-3" /> Configured
                            </span>
                          )}
                        </label>
                        <input
                          type="password"
                          className="input-field py-1.5 text-xs"
                          placeholder={c.credentials_configured ? "•••••••• (leave blank to keep)" : "Paste authorized API key (optional)"}
                          value={draft.api_key}
                          onChange={(e) => updateDraft(c.platform, { api_key: e.target.value })}
                        />
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleSaveConnector(c)}
                        className="btn-primary px-3 py-1.5 text-xs"
                      >
                        <Link2 className="h-3.5 w-3.5" />
                        {isBusy ? "Saving..." : "Save Connection"}
                      </button>
                      {hasSavedConfig && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleDisconnectConnector(c)}
                          className="btn-secondary px-3 py-1.5 text-xs text-rose-700 border-rose-200 hover:bg-rose-50"
                        >
                          <Unlink className="h-3.5 w-3.5" /> Disconnect
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Automation & Notification Preferences */}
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
