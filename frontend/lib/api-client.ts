// URL backend FastAPI; tidak boleh menyimpan token GitHub atau API key LLM di frontend
const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

/** Error khusus untuk kegagalan HTTP dari backend FastAPI. */
export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

/**
 * Helper fetch standar ke REST API backend.
 * Menggunakan credentials: "include" agar cookie session HTTP-only ikut terkirim.
 */
export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    ...options,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
  });

  if (!response.ok) {
    let errorMessage = `Request failed with status ${response.status}`;
    let errorCode: string | undefined;
    try {
      const data = await response.json();
      if (data?.error?.message) {
        errorMessage = data.error.message;
        errorCode = data.error.code;
      } else if (data?.detail) {
        errorMessage = String(data.detail);
      }
    } catch {
      // Abaikan jika respons error bukan JSON
    }
    throw new ApiError(errorMessage, response.status, errorCode);
  }

  // Untuk HTTP 204 No Content (misal DELETE), kembalikan undefined tanpa parse JSON
  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
