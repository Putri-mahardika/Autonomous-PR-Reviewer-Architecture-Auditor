export type FindingSeverity = "critical" | "high" | "medium" | "low";
export type FindingCategory = "bug" | "security" | "architecture" | "quality";
export type ValidationStatus = "valid" | "rejected" | "needs_review";
export type ResolutionStatus = "open" | "resolved" | "ignored";

export interface ReviewComment {
  id: string;
  finding_id: string;
  github_comment_id: number | null;
  published_status: "pending" | "published" | "failed" | string;
  published_at: string | null;
  error_message: string | null;
  created_at: string;
}

export interface Finding {
  id: string;
  review_id: string;
  file_path: string;
  line_number: number;
  diff_side: string | null;
  diff_line: number | null;
  diff_position: number | null;
  severity: FindingSeverity | string;
  category: FindingCategory | string;
  title: string;
  description: string;
  evidence: string;
  recommendation: string;
  confidence: number;
  validation_status: ValidationStatus | string;
  resolution_status: ResolutionStatus | string;
  source: string;
  created_at: string;
  review_comments: ReviewComment[];
}

export interface FindingListResponse {
  data: Finding[];
  total: number;
}
