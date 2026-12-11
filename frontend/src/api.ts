import {
  ClimbStateResponse,
  DailyConfigResponse,
  DailyRuleConfig,
  MetricsOverviewResponse,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";
const DEVICE_KEY = "karman_device_id_v2";

export function getOrCreateDeviceId(): string {
  // Erase legacy session keys from earlier runs
  localStorage.removeItem("karman_device_id");
  let id = localStorage.getItem(DEVICE_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(DEVICE_KEY, id);
  }
  return id;
}

export function resetDeviceSession(): string {
  localStorage.removeItem("karman_device_id");
  localStorage.removeItem(DEVICE_KEY);
  const id = crypto.randomUUID();
  localStorage.setItem(DEVICE_KEY, id);
  return id;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getTodayClimb: (deviceId: string, dayDate?: string) => {
    const q = new URLSearchParams({ device_id: deviceId });
    if (dayDate) q.set("day_date", dayDate);
    return request<ClimbStateResponse>(`/api/game/climb/today?${q.toString()}`);
  },

  startClimb: (deviceId: string, dayDate?: string) =>
    request<ClimbStateResponse>("/api/game/climb/start", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, day_date: dayDate ?? null }),
    }),

  submitAnswer: (deviceId: string, answer: string, dayDate?: string) =>
    request<ClimbStateResponse>("/api/game/climb/answer", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, answer, day_date: dayDate ?? null }),
    }),

  linkAccount: (deviceId: string, handle: string, email: string | null, pin: string) =>
    request("/api/game/account/link", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, handle, email: email || null, pin }),
    }),

  recoverAccount: (deviceId: string, handle: string, pin: string) =>
    request("/api/game/account/recover", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, handle, pin }),
    }),

  getMetrics: () => request<MetricsOverviewResponse>("/api/metrics/overview"),

  getAdminConfig: (dayDate: string, adminKey: string) =>
    request<DailyConfigResponse>(`/api/admin/configs/${dayDate}`, {
      headers: { "X-Admin-Key": adminKey },
    }),

  saveAdminConfig: (
    dayDate: string,
    title: string,
    scoringVersion: string,
    config: DailyRuleConfig,
    adminKey: string
  ) =>
    request<DailyConfigResponse>(`/api/admin/configs/${dayDate}`, {
      method: "PUT",
      headers: { "X-Admin-Key": adminKey },
      body: JSON.stringify({
        day_date: dayDate,
        title,
        scoring_version: scoringVersion,
        config,
      }),
    }),

  replayDay: (dayDate: string, scoringVersion: string, adminKey: string) =>
    request<{ day_date: string; scoring_version: string; climbs_rescored: number; steps_rescored: number }>(
      "/api/admin/replay",
      {
        method: "POST",
        headers: { "X-Admin-Key": adminKey },
        body: JSON.stringify({ day_date: dayDate, scoring_version: scoringVersion }),
      }
    ),

  runMidnightBonus: (dayDate: string, adminKey: string) =>
    request<{ day_date: string; climbs_awarded: number; total_bonus_km: number }>(
      `/api/admin/midnight-bonus/${dayDate}`,
      {
        method: "POST",
        headers: { "X-Admin-Key": adminKey },
      }
    ),
};
