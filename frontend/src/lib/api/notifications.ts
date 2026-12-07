import { z } from "zod";

import { ApiError, apiRequest } from "@/lib/api/client";
import {
  dailyStatsSchema,
  notificationListSchema,
  notificationSchema,
  type DailyStats,
  type Notification,
  type NotificationList,
  type NotificationStatusFilter,
} from "@/lib/schemas/notifications";

export const notificationKeys = {
  list: (filters: { status: NotificationStatusFilter; limit: number; offset: number }) =>
    ["notifications", filters] as const,
  stats: (days: number) => ["notifications", "stats", days] as const,
};

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export interface ListNotificationsParams {
  status: NotificationStatusFilter;
  limit: number;
  offset: number;
}

export async function listNotifications(
  params: ListNotificationsParams,
  token: string,
): Promise<NotificationList> {
  const query = new URLSearchParams({
    limit: String(params.limit),
    offset: String(params.offset),
  });
  if (params.status !== "all") {
    query.set("status", params.status);
  }
  const data = await apiRequest<unknown>(`/api/v1/notifications?${query.toString()}`, {
    method: "GET",
    token,
  });
  const parsed = notificationListSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function getDailyStats(days: number, token: string): Promise<DailyStats[]> {
  const data = await apiRequest<unknown>(`/api/v1/notifications/stats/daily?days=${days}`, {
    method: "GET",
    token,
  });
  const parsed = z.array(dailyStatsSchema).safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function resendNotification(
  notificationId: string,
  token: string,
): Promise<Notification> {
  const data = await apiRequest<unknown>(`/api/v1/notifications/${notificationId}/send`, {
    method: "POST",
    token,
  });
  const parsed = notificationSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
