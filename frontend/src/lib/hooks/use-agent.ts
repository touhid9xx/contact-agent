"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { agentKeys, decideChannel, listDecisions } from "@/lib/api/agent";
import { ApiError } from "@/lib/api/client";
import type { ReminderTemplate } from "@/lib/schemas/agent";
import { useAuthStore } from "@/lib/stores/auth-store";

export function useAgentDecisions(limit = 100) {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: agentKeys.decisions(limit),
    queryFn: () => listDecisions(limit, accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
}

export function useDecideChannel() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: (input: { contractId: string; template: ReminderTemplate }) =>
      decideChannel(input.contractId, input.template, accessToken ?? ""),
    onSuccess: () => {
      toast.success("Agent decision recorded");
      void queryClient.invalidateQueries({ queryKey: ["agent", "decisions"] });
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Decision failed"),
  });
}
