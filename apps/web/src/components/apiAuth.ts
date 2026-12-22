"use client";

const STORAGE_KEY = "govconnect_api_key";

export function getStoredApiKey(): string {
  if (typeof window !== "undefined") {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (stored && stored.trim()) return stored.trim();
    } catch {
      // Ignore storage access errors in private browsing contexts
    }
  }
  return (process.env.NEXT_PUBLIC_API_KEY || "").trim();
}

export function saveStoredApiKey(key: string): void {
  if (typeof window === "undefined") return;
  try {
    const trimmed = key.trim();
    if (trimmed) {
      window.localStorage.setItem(STORAGE_KEY, trimmed);
    } else {
      window.localStorage.removeItem(STORAGE_KEY);
    }
  } catch {
    // Ignore storage access errors
  }
}

export function getApiAuthHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = { ...(extra || {}) };
  const key = getStoredApiKey();
  if (key) {
    headers["X-API-Key"] = key;
  }
  return headers;
}
