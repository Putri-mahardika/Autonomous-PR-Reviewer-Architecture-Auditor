export interface User {
  id: string;
  github_user_id: number;
  github_username: string;
  email: string | null;
  avatar_url: string | null;
  created_at: string;
}

export interface GitHubStatus {
  connected: boolean;
  github_username: string | null;
  token_configured: boolean;
  github_app_configured?: boolean;
  github_app_install_url?: string | null;
}

export interface Repository {
  id: string;
  github_repo_id: number;
  github_installation_id?: number | null;
  full_name: string;
  default_branch: string;
  private: boolean;
  is_active: boolean;
  webhook_configured: boolean;
  created_at: string;
}

export interface RepositoryListResponse {
  data: Repository[];
  total: number;
}
