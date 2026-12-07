"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/client";
import { listVoiceCalls, placeVoiceCall, voiceKeys } from "@/lib/api/voice";
import type { ReminderTemplate } from "@/lib/schemas/voice";
import { useAuthStore } from "@/lib/stores/auth-store";

export function useVoiceCalls(contractId: string | null) {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: voiceKeys.calls(contractId),
    queryFn: () => listVoiceCalls(contractId ?? "", accessToken ?? ""),
    enabled: Boolean(accessToken && contractId),
  });
}

export function usePlaceVoiceCall() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: (input: { contractId: string; template: ReminderTemplate }) =>
      placeVoiceCall(input.contractId, input.template, accessToken ?? ""),
    onSuccess: (_data, input) => {
      toast.success("Voice call placed");
      void queryClient.invalidateQueries({
        queryKey: voiceKeys.calls(input.contractId),
      });
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Voice call failed"),
  });
}
