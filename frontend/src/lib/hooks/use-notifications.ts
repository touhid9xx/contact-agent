"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/client";
import {
  getDailyStats,
  listNotifications,
  notificationKeys,
  resendNotification,
} from "@/lib/api/notifications";
import type { NotificationStatusFilter } from "@/lib/schemas/notifications";
import { useAuthStore } from "@/lib/stores/auth-store";

export function useNotifications(status: NotificationStatusFilter, page: number, pageSize = 10) {
  const accessToken = useAuthStore((state) => state.accessToken);
  const offset = (page - 1) * pageSize;
  return useQuery({
    queryKey: notificationKeys.list({ status, limit: pageSize, offset }),
    queryFn: () => listNotifications({ status, limit: pageSize, offset }, accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
}

export function useDailyStats(days = 30) {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: notificationKeys.stats(days),
    queryFn: () => getDailyStats(days, accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
}

export function useResendNotification() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: (notificationId: string) => resendNotification(notificationId, accessToken ?? ""),
    onSuccess: () => {
      toast.success("Notification sent");
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Resend failed"),
  });
}
