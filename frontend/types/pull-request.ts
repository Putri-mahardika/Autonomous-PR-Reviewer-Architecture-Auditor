export type PullRequestState = "open" | "closed" | "merged";

export interface PullRequest {
  id: string;
  repository_id: string;
  github_pr_number: number;
  title: string;
  author: string;
  state: PullRequestState | string;
  base_branch: string;
  head_branch: string;
  head_sha: string;
  created_at: string;
  updated_at: string;
}

export interface PullRequestListResponse {
  data: PullRequest[];
  total: number;
}
