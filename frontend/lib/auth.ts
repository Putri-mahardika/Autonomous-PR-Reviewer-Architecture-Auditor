import { apiRequest } from "@/lib/api-client";
import type { User } from "@/types/repository";

/** Mengambil profil user aktif dari cookie session yang dikelola backend. */
export async function fetchCurrentUser(): Promise<User> {
  return apiRequest<User>("/auth/me");
}

/** Memulai flow GitHub OAuth dengan mengambil authorization_url dari backend. */
export async function startGitHubLogin(): Promise<string> {
  const res = await apiRequest<{ authorization_url: string }>("/auth/github", {
    method: "POST",
  });
  return res.authorization_url;
}

/** Mengakhiri session HTTP-only di backend. */
export async function logoutSession(): Promise<void> {
  await apiRequest<{ message: string }>("/auth/logout", {
    method: "POST",
  });
}
