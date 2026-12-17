import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import { TokenResponse } from "../types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

// Keep short-lived JWT strictly in memory (never localStorage/sessionStorage).
let inMemoryAccessToken: string | null = null;
let refreshInFlight: Promise<string | null> | null = null;
let onSessionInvalidated: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function registerSessionInvalidatedCallback(cb: () => void): void {
  onSessionInvalidated = cb;
}

export function readCookie(name: string): string | null {
  const prefix = `${encodeURIComponent(name)}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (inMemoryAccessToken) {
    config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }
  const csrf = readCookie("upi_csrf_token");
  if (csrf) {
    config.headers["X-CSRF-Token"] = csrf;
  }
  return config;
});

async function attemptTokenRefresh(): Promise<string | null> {
  const csrf = readCookie("upi_csrf_token");
  if (!csrf) {
    return null;
  }
  try {
    const resp = await axios.post<TokenResponse>(
      `${API_BASE_URL}/auth/refresh`,
      {},
      {
        withCredentials: true,
        headers: { "X-CSRF-Token": csrf },
      }
    );
    inMemoryAccessToken = resp.data.access_token;
    return resp.data.access_token;
  } catch {
    inMemoryAccessToken = null;
    if (onSessionInvalidated) {
      onSessionInvalidated();
    }
    return null;
  }
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    const isAuthPath =
      originalRequest?.url?.includes("/auth/login") ||
      originalRequest?.url?.includes("/auth/refresh") ||
      originalRequest?.url?.includes("/auth/register");

    if (error.response?.status === 401 && originalRequest && !originalRequest._retry && !isAuthPath) {
      originalRequest._retry = true;
      if (!refreshInFlight) {
        refreshInFlight = attemptTokenRefresh().finally(() => {
          refreshInFlight = null;
        });
      }
      const nextToken = await refreshInFlight;
      if (nextToken) {
        originalRequest.headers.Authorization = `Bearer ${nextToken}`;
        return api(originalRequest);
      }
    }
    return Promise.reject(error);
  }
);

export function formatINR(paise: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
  }).format(paise / 100);
}

export function extractApiError(err: unknown, fallback = "Something went wrong"): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      return detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
    }
  }
  if (err instanceof Error) return err.message;
  return fallback;
}
