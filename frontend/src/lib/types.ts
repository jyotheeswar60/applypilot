export interface User {
  id: string;
  name: string;
  email: string;
  phone?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: User;
}

export interface SkillsSection {
  technical: string[];
  soft: string[];
}

export interface ResumeRecord {
  id: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  parsed_content: Record<string, unknown>;
  ai_mode: string;
  is_primary: boolean;
  created_at: string;
}

export interface CandidateProfile {
  id: string;
  user_id: string;
  full_name?: string | null;
  email?: string | null;
  phone?: string | null;
  current_city?: string | null;
  summary?: string | null;
  experience_level?: string | null;
  total_experience_years?: number | null;
  notice_period?: string | null;
  availability?: string | null;
  willing_to_relocate?: boolean | null;
  current_salary_lpa?: string | null;
  expected_salary_lpa?: string | null;
  skills: SkillsSection;
  education: Array<Record<string, unknown>>;
  experience: Array<Record<string, unknown>>;
  internships: Array<Record<string, unknown>>;
  projects: Array<Record<string, unknown>>;
  certifications: string[];
  achievements: string[];
  preferences: Record<string, unknown>;
  updated_at: string;
}

export interface JobPreferences {
  id: string;
  user_id: string;
  preferred_roles: string[];
  preferred_locations: string[];
  salary_min?: number | null;
  salary_max?: number | null;
  currency: string;
  employment_type?: string | null;
  work_mode?: string | null;
  notice_period?: string | null;
  willing_to_relocate: boolean;
  updated_at: string;
}

export interface Job {
  id: string;
  title: string;
  company: string;
  location: string;
  description: string;
  salary?: string | null;
  salary_min?: number | null;
  salary_max?: number | null;
  experience?: string | null;
  employment_type?: string | null;
  work_mode?: string | null;
  required_skills: string[];
  source: string;
  job_url: string;
  apply_url?: string | null;
  supports_api_apply: boolean;
  is_active: boolean;
  posted_at?: string | null;
  created_at: string;
}

export interface JobMatch {
  id: string;
  job_id: string;
  match_score: number;
  component_scores: Record<string, number>;
  matching_skills: string[];
  missing_skills: string[];
  experience_match: boolean;
  location_match: boolean;
  recommendation: string;
  explanation: string;
  ai_mode: string;
  job: Job;
  updated_at: string;
}

export interface SourceStatusReport {
  source: string;
  status: string;
  jobs_found: number;
  jobs_added: number;
  duplicates_skipped: number;
  message: string;
  discovery_url?: string | null;
}

export interface JobSearchResponse {
  total_found: number;
  new_jobs_added: number;
  duplicates_skipped: number;
  matches_computed: number;
  source_reports: SourceStatusReport[];
  jobs: Job[];
}

export interface ScreeningAnswerItem {
  question: string;
  answer: string | null;
  verified: boolean;
  needs_user_input: boolean;
  reason?: string | null;
}

export interface ApplicationDocument {
  id: string;
  document_type: string;
  version: number;
  content_hash: string;
  created_at: string;
}

export interface ApplicationApproval {
  id: string;
  approved: boolean;
  approved_at?: string | null;
  content_hash: string;
  invalidated: boolean;
  invalidation_reason?: string | null;
  reviewer_note?: string | null;
  created_at: string;
}

export interface Application {
  id: string;
  user_id: string;
  job_id: string;
  status: string;
  resume_version_id?: string | null;
  cover_letter_id?: string | null;
  tailored_resume_data: Record<string, unknown>;
  cover_letter_text: string;
  screening_answers: { items?: ScreeningAnswerItem[] };
  current_content_hash: string;
  submission_channel?: string | null;
  submission_reference?: string | null;
  submission_error?: string | null;
  ai_mode: string;
  notes?: string | null;
  submitted_at?: string | null;
  created_at: string;
  updated_at: string;
  job?: Job | null;
  match_score?: number | null;
  matching_skills: string[];
  missing_skills: string[];
  latest_approval?: ApplicationApproval | null;
  documents: ApplicationDocument[];
  has_unverified_answers: boolean;
}

export interface SubmissionResult {
  application_id: string;
  status: string;
  channel: string;
  submitted: boolean;
  submission_reference?: string | null;
  manual_apply_url?: string | null;
  message: string;
}

export interface BatchPrepareResponse {
  location: string;
  total_matching_jobs: number;
  prepared_count: number;
  skipped_existing_count: number;
  applications: Application[];
}

export interface BatchApproveItemResult {
  application_id: string;
  job_title: string;
  company: string;
  location: string;
  source: string;
  status: string;
  channel: string;
  submitted: boolean;
  submission_reference?: string | null;
  manual_apply_url?: string | null;
  message: string;
}

export interface BatchApproveResponse {
  total_requested: number;
  submitted_count: number;
  manual_action_count: number;
  failed_count: number;
  skipped_count: number;
  results: BatchApproveItemResult[];
}

export interface ApplicationSummary {
  total_applications: number;
  submitted_count: number;
  manual_action_count: number;
  waiting_for_approval_count: number;
  approved_count: number;
  failed_count: number;
  interview_count: number;
  offer_count: number;
  rejected_count: number;
  withdrawn_count: number;
  by_source: Record<string, number>;
  by_location: Record<string, number>;
}

export interface NotificationItem {
  id: string;
  message: string;
  notification_type: string;
  metadata_json: Record<string, unknown>;
  read: boolean;
  created_at: string;
}

export interface UserSettings {
  job_search_frequency_hours: number;
  minimum_match_score: number;
  email_notifications_enabled: boolean;
  auto_prepare_applications: boolean;
  require_approval_always: boolean;
  enabled_sources: string[];
  updated_at: string;
}

export interface SkillGapItem {
  skill: string;
  count: number;
  percentage: number;
}

export interface SkillGapResponse {
  total_jobs_analyzed: number;
  top_missing_skills: SkillGapItem[];
}

export interface ConnectorStatus {
  platform: string;
  display_name: string;
  category: string;
  supports_discovery: boolean;
  supports_api_apply: boolean;
  credentials_configured: boolean;
  is_enabled: boolean;
  saved_config: {
    boards?: string[];
    companies?: string[];
    feed_urls?: string[];
    [key: string]: unknown;
  };
  automation_policy: string;
  setup_instructions: string;
  status: string;
}
