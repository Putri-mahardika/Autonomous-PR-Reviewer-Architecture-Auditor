export type ReviewStatus =
  | "received"
  | "queued"
  | "analyzing"
  | "validating"
  | "publishing"
  | "completed"
  | "failed";

export interface PassSummary {
  previous_findings: number;
  current_findings: number;
  resolved_issues: number;
}

export interface Review {
  pass_summary?: PassSummary | null;
  id: string;
  pull_request_id: string;
  head_sha: string;
  trigger_action: string;
  status: ReviewStatus | string;
  model_name: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  error_message: string | null;
}

export interface ReviewListResponse {
  data: Review[];
  total: number;
}

export interface ReviewStatusResponse {
  id: string;
  pull_request_id: string;
  head_sha: string;
  status: ReviewStatus | string;
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
}

export interface ReviewCreateResponse {
  review_id: string;
  status: ReviewStatus | string;
  message: string;
}
