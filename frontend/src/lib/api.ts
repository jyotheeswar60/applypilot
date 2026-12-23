import type {
  Application,
  ApplicationSummary,
  AuthTokenResponse,
  BatchApproveResponse,
  BatchPrepareResponse,
  CandidateProfile,
  ConnectorStatus,
  JobMatch,
  JobPreferences,
  JobSearchResponse,
  NotificationItem,
  ResumeRecord,
  SkillGapResponse,
  SubmissionResult,
  User,
  UserSettings,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
const TOKEN_KEY = "ai_job_agent_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data);
    } catch {
      // Keep default message
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export async function downloadProtectedFile(path: string, filename: string): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new ApiError(res.status, "Failed to download file.");
  }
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

export const api = {
  // Auth
  register: (body: { name: string; email: string; password: string; phone?: string }) =>
    request<AuthTokenResponse>("/auth/register", { method: "POST", body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) =>
    request<AuthTokenResponse>("/auth/login", { method: "POST", body: JSON.stringify(body) }),
  logout: () => request<{ message: string }>("/auth/logout", { method: "POST" }),
  me: () => request<User>("/auth/me"),
  requestPasswordReset: (email: string) =>
    request<{ message: string; reset_token?: string | null }>("/auth/password-reset/request", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  confirmPasswordReset: (token: string, new_password: string) =>
    request<{ message: string }>("/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({ token, new_password }),
    }),

  // Resume & Profile
  uploadResume: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ResumeRecord>("/resume/upload", { method: "POST", body: form });
  },
  listResumes: () => request<ResumeRecord[]>("/resume/list"),
  getProfile: () => request<CandidateProfile>("/resume/profile"),
  updateProfile: (body: Partial<CandidateProfile>) =>
    request<CandidateProfile>("/resume/profile", { method: "PUT", body: JSON.stringify(body) }),

  // Preferences
  getPreferences: () => request<JobPreferences>("/preferences"),
  updatePreferences: (body: Partial<JobPreferences>) =>
    request<JobPreferences>("/preferences", { method: "PUT", body: JSON.stringify(body) }),

  // Jobs & Matching
  searchJobs: (body: {
    query: string;
    location: string;
    skills?: string[];
    work_mode?: string;
    employment_type?: string;
    sources?: string[];
    greenhouse_boards?: string[];
    lever_companies?: string[];
    career_feed_urls?: string[];
  }) => request<JobSearchResponse>("/jobs/search", { method: "POST", body: JSON.stringify(body) }),
  importManualJob: (body: {
    title: string;
    company: string;
    location: string;
    description: string;
    source: string;
    job_url: string;
    salary?: string;
    work_mode?: string;
    employment_type?: string;
  }) => request<JobMatch>("/jobs/import", { method: "POST", body: JSON.stringify(body) }),
  getJobMatches: (params: Record<string, string | number | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<JobMatch[]>(`/jobs/matches${suffix}`);
  },
  getSkillGaps: (limit = 8) => request<SkillGapResponse>(`/jobs/skill-gaps?limit=${limit}`),

  // Applications & Approval
  prepareApplication: (job_id: string, additional_questions: string[] = []) =>
    request<Application>("/applications/prepare", {
      method: "POST",
      body: JSON.stringify({ job_id, additional_questions }),
    }),
  prepareApplicationsBatch: (body: { location?: string; min_score?: number; limit?: number }) =>
    request<BatchPrepareResponse>("/applications/prepare-batch", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  approveApplicationsBatch: (body: {
    application_ids?: string[];
    approve_all_pending?: boolean;
    reviewer_note?: string;
  }) =>
    request<BatchApproveResponse>("/applications/approve-batch", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getApplicationSummary: () => request<ApplicationSummary>("/applications/summary"),
  listPendingApplications: () => request<Application[]>("/applications/pending"),
  listTracking: (status?: string, search?: string) => {
    const qs = new URLSearchParams();
    if (status) qs.set("status", status);
    if (search) qs.set("search", search);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<Application[]>(`/applications/tracking${suffix}`);
  },
  updateApplicationContent: (
    id: string,
    body: {
      tailored_resume_data?: Record<string, unknown>;
      cover_letter_text?: string;
      screening_answers?: Record<string, unknown>;
      notes?: string;
    }
  ) => request<Application>(`/applications/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  approveApplication: (
    id: string,
    body: { expected_content_hash?: string; reviewer_note?: string; auto_submit?: boolean }
  ) =>
    request<SubmissionResult>(`/applications/${id}/approve`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  rejectApplication: (id: string, reason?: string) =>
    request<Application>(`/applications/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  updateApplicationStatus: (id: string, body: { status: string; notes?: string; submission_reference?: string }) =>
    request<Application>(`/applications/${id}/status`, { method: "PUT", body: JSON.stringify(body) }),

  // Notifications
  getNotifications: () => request<NotificationItem[]>("/notifications"),
  markNotificationRead: (id: string) =>
    request<NotificationItem>(`/notifications/${id}/read`, { method: "PUT" }),
  markAllNotificationsRead: () => request<{ marked_read: number }>("/notifications/read-all", { method: "PUT" }),

  // Settings
  getSettings: () => request<UserSettings>("/settings"),
  updateSettings: (body: Partial<UserSettings>) =>
    request<UserSettings>("/settings", { method: "PUT", body: JSON.stringify(body) }),
  getConnectors: () => request<ConnectorStatus[]>("/settings/connectors"),
  configureConnector: (
    platform: string,
    body: {
      is_enabled: boolean;
      api_key?: string;
      clear_credential?: boolean;
      boards?: string[];
      companies?: string[];
      feed_urls?: string[];
    }
  ) =>
    request<ConnectorStatus>(`/settings/connectors/${platform}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  disconnectConnector: (platform: string) =>
    request<{ message: string }>(`/settings/connectors/${platform}`, { method: "DELETE" }),
  deleteAccount: () => request<{ message: string }>("/settings/account", { method: "DELETE" }),
};
