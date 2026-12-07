import { z } from "zod";

import { tenantIdSchema } from "@/lib/schemas/auth";

/** Backend notification schemas mirror (B7 + F7 list/stats amendment). */

export const NOTIFICATION_STATUSES = ["scheduled", "sent", "failed", "skipped"] as const;
export type NotificationStatus = (typeof NOTIFICATION_STATUSES)[number];
export type NotificationStatusFilter = "all" | NotificationStatus;

export const NOTIFICATION_STATUS_FILTERS: readonly NotificationStatusFilter[] = [
  "all",
  ...NOTIFICATION_STATUSES,
];

export function parseStatusFilter(value: string | null): NotificationStatusFilter {
  if (value !== null && (NOTIFICATION_STATUS_FILTERS as readonly string[]).includes(value)) {
    return value as NotificationStatusFilter;
  }
  return "all";
}

export const STATUS_LABELS: Record<NotificationStatus, string> = {
  scheduled: "Scheduled",
  sent: "Sent",
  failed: "Failed",
  skipped: "Skipped",
};

export const notificationSchema = z.object({
  id: tenantIdSchema,
  contract_id: tenantIdSchema,
  template: z.string(),
  channel: z.enum(["email", "sms", "voice"]),
  scheduled_date: z.string(),
  status: z.enum(NOTIFICATION_STATUSES),
  sent_at: z.string().nullable(),
  version: z.number().int(),
});
export type Notification = z.infer<typeof notificationSchema>;

export const notificationListSchema = z.object({
  items: z.array(notificationSchema),
  total: z.number().int().nonnegative(),
  limit: z.number().int(),
  offset: z.number().int(),
});
export type NotificationList = z.infer<typeof notificationListSchema>;

export const dailyStatsSchema = z.object({
  date: z.string(),
  sent: z.number().int().nonnegative(),
  failed: z.number().int().nonnegative(),
  skipped: z.number().int().nonnegative(),
});
export type DailyStats = z.infer<typeof dailyStatsSchema>;
