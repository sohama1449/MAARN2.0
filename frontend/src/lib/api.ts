import axios, { AxiosError, AxiosRequestConfig } from "axios";

/**
 * Axios client.
 * - Auth uses HttpOnly cookies set by the backend (no tokens in JS storage).
 * - The CSRF token is read from the non-HttpOnly `agrimind_csrf` cookie and sent as X-CSRF-Token.
 * - A 401 triggers one silent refresh-token rotation, then the request is retried.
 */
export const api = axios.create({ baseURL: "/api", withCredentials: true, timeout: 120000 });

function readCookie(name: string): string | null {
  const m = document.cookie.match(new RegExp("(?:^|; )" + name.replace(/([.$?*|{}()[\]\\/+^])/g, "\\$1") + "=([^;]*)"));
  return m ? decodeURIComponent(m[1]) : null;
}

api.interceptors.request.use((config) => {
  const method = (config.method || "get").toUpperCase();
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const token = readCookie("agrimind_csrf");
    if (token) config.headers.set("X-CSRF-Token", token);
  }
  return config;
});

let refreshing: Promise<boolean> | null = null;
const NO_RETRY = ["/auth/login", "/auth/refresh", "/auth/logout", "/auth/register", "/auth/me"];

function tryRefresh(): Promise<boolean> {
  // Concurrent 401s share a single refresh request.
  const pending: Promise<boolean> =
    refreshing ??
    api
      .post("/auth/refresh")
      .then(() => true)
      .catch(() => false)
      .finally(() => {
        setTimeout(() => {
          refreshing = null;
        }, 0);
      });
  refreshing = pending;
  return pending;
}

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as (AxiosRequestConfig & { _retried?: boolean }) | undefined;
    const url = original?.url || "";
    if (error.response?.status === 401 && original && !original._retried && !NO_RETRY.some((p) => url.startsWith(p))) {
      original._retried = true;
      if (await tryRefresh()) return api(original);
      window.dispatchEvent(new CustomEvent("agrimind:session-expired"));
    }
    return Promise.reject(error);
  },
);

/** Same as /auth/me but attempts one refresh first (used on app load). */
export async function loadSession() {
  try {
    return (await api.get("/auth/me")).data;
  } catch (e) {
    const err = e as AxiosError;
    if (err.response?.status === 401 && (await tryRefresh())) {
      return (await api.get("/auth/me")).data;
    }
    return null;
  }
}

export interface FieldError {
  field: string;
  message: string;
}

/** Extract a human-readable message from any API error. */
export function errorMessage(e: unknown): string {
  const err = e as AxiosError<any>;
  if (!err?.response) return err?.message === "Network Error" ? "Cannot reach the AgriMind server. Check your connection and retry." : "Something went wrong. Please retry.";
  const d = err.response.data?.detail;
  if (typeof d === "string") return d;
  if (d && typeof d === "object" && "message" in d) return String(d.message);
  return `Request failed (${err.response.status})`;
}

export function fieldErrors(e: unknown): FieldError[] {
  const err = e as AxiosError<any>;
  return (err?.response?.data?.errors as FieldError[]) || [];
}

export function errorCode(e: unknown): string | null {
  const d = (e as AxiosError<any>)?.response?.data?.detail;
  return d && typeof d === "object" && "code" in d ? String(d.code) : null;
}

export const fileUrl = (id: number) => `/api/files/${id}`;
