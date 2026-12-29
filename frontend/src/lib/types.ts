export type TabId =
  | "dashboard"
  | "connect"
  | "queue"
  | "schedule"
  | "clips"
  | "history"
  | "settings"
  | "help";

export interface AuthStatus {
  needs_setup: boolean;
  authenticated: boolean;
  username: string | null;
}

export interface ConnectionInfo {
  provider: "kaggle" | "google" | "groq" | "gemini";
  status: "connected" | "disconnected" | "pending_test" | "pending_oauth" | "error";
  masked_summary: string;
  account_label: string;
  avatar_url: string;
  selected_model: string;
  extra: Record<string, any>;
  last_tested_at: string | null;
  last_error_hinglish: string;
  updated_at: string | null;
  has_credentials: boolean;
  redirect_uri?: string;
}

export interface QuotaSnapshot {
  gpu_week_bucket: string;
  gpu_minutes_used: number;
  gpu_minutes_limit: number;
  gpu_minutes_remaining: number;
  gpu_percent: number;
  kaggle_free_estimate_min: number;
  gpu_warning: boolean;
  gpu_exhausted: boolean;
  yt_day_bucket: string;
  yt_uploads_used: number;
  yt_uploads_limit: number;
  yt_uploads_remaining: number;
  yt_units_used: number;
  yt_units_limit: number;
}

export interface ScheduleInfo {
  enabled: boolean;
  next_run_ist: string | null;
  next_run_label: string;
}

export interface AppSettingsData {
  daily_run_enabled: boolean;
  daily_run_time_ist: string;
  max_duration_min: number;
  max_shorts_per_day: number;
  weekly_gpu_budget_min: number;
  caption_style: "bold_yellow" | "clean_white" | "neon_pop";
  clip_min_sec: number;
  clip_max_sec: number;
  language: "hinglish" | "hindi" | "english";
  upload_mode: "private_approve" | "auto_public" | "auto_unlisted" | "scheduled";
  scheduled_publish_time_ist: string;
  default_ai_disclosure: boolean;
  default_made_for_kids: boolean;
  drive_input_folder_id: string;
  drive_input_folder_name: string;
  drive_output_folder_id: string;
  drive_output_folder_name: string;
  ai_provider_order: string;
  demo_mode: boolean;
}

export interface SourceItem {
  id: number;
  source_type: "url" | "drive" | "upload";
  source_ref: string;
  canonical_hash: string;
  title: string;
  status: "waiting" | "processing" | "done" | "failed";
  rights_confirmed: boolean;
  retry_count: number;
  error_hinglish: string;
  is_demo: boolean;
  created_at: string | null;
}

export interface PipelineRun {
  id: number;
  trigger_type: "scheduled" | "manual";
  status: string;
  started_at: string | null;
  ended_at: string | null;
  duration_limit_min: number;
  gpu_minutes_used: number;
  clips_created: number;
  clips_skipped_resume: number;
  kaggle_kernel_slug: string;
  kaggle_status: string;
  summary_hinglish: string;
  error_detail: string;
  is_demo: boolean;
}

export interface ClipItem {
  id: number;
  source_id: number | null;
  run_id: number | null;
  content_hash: string;
  title: string;
  description: string;
  hashtags: string[];
  pinned_comment: string;
  hook_text: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  viral_score: number;
  score_reason: string;
  has_video: boolean;
  has_thumbnail: boolean;
  video_url: string;
  thumbnail_url: string;
  drive_video_id: string;
  ai_disclosure: boolean;
  made_for_kids: boolean;
  status: string;
  upload_mode_used: string;
  scheduled_publish_at: string;
  youtube_video_id: string;
  youtube_url: string;
  thumbnail_applied: boolean;
  thumbnail_warning: string;
  upload_attempts: number;
  error_hinglish: string;
  is_demo: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface AppLogEntry {
  id: number;
  level: string;
  category: string;
  message_hinglish: string;
  detail_redacted: string;
  run_id: number | null;
  clip_id: number | null;
  created_at: string | null;
}

export interface DashboardData {
  latest_run: PipelineRun | null;
  clips_ready: number;
  sources_waiting: number;
  uploaded_total: number;
  uploaded_today: number;
  demo_items_present: boolean;
  demo_mode: boolean;
  upload_mode: string;
  quota: QuotaSnapshot;
  schedule: ScheduleInfo;
  connections: ConnectionInfo[];
  settings: AppSettingsData;
}
