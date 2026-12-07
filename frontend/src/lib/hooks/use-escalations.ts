"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/client";
import {
  escalationKeys,
  listEscalations,
  resolveEscalation,
  runEscalationScan,
} from "@/lib/api/escalations";
import type { EscalationStatusFilter } from "@/lib/schemas/escalations";
import { useAuthStore } from "@/lib/stores/auth-store";

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export function useEscalations(status: EscalationStatusFilter, page: number, pageSize = 10) {
  const accessToken = useAuthStore((state) => state.accessToken);
  const offset = (page - 1) * pageSize;
  return useQuery({
    queryKey: escalationKeys.list({ status, limit: pageSize, offset }),
    queryFn: () => listEscalations({ status, limit: pageSize, offset }, accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
}

export function useRunEscalationScan() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: () => runEscalationScan(accessToken ?? ""),
    onSuccess: () => {
      toast.success("Escalation scan complete");
      void queryClient.invalidateQueries({ queryKey: ["escalations"] });
    },
    onError: (error) => toast.error(errorMessage(error, "Escalation scan failed")),
  });
}

export function useResolveEscalation() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: (escalationId: string) => resolveEscalation(escalationId, accessToken ?? ""),
    onSuccess: () => {
      toast.success("Escalation resolved");
      void queryClient.invalidateQueries({ queryKey: ["escalations"] });
    },
    onError: (error) => toast.error(errorMessage(error, "Resolve failed")),
  });
}
