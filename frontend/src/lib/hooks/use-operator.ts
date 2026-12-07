"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/client";
import {
  approveContract,
  claimContract,
  getOperatorDetail,
  listContractAudit,
  listQueue,
  operatorKeys,
  rejectContract,
} from "@/lib/api/operator";
import { fieldKeys } from "@/lib/api/extraction";
import { contractKeys } from "@/lib/api/contracts";
import { useAuthStore } from "@/lib/stores/auth-store";

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Request failed";
}

export function useOperatorQueue() {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: operatorKeys.queue(),
    queryFn: () => listQueue(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
}

export function useOperatorDetail(contractId: string | null) {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: operatorKeys.detail(contractId ?? ""),
    queryFn: () => getOperatorDetail(contractId ?? "", accessToken ?? ""),
    enabled: Boolean(accessToken && contractId),
  });
}

export function useContractAudit(contractId: string | null) {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: operatorKeys.audit(contractId ?? ""),
    queryFn: () => listContractAudit(contractId ?? "", accessToken ?? ""),
    enabled: Boolean(accessToken && contractId),
  });
}

export function useClaimContract() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: (input: { contractId: string; version: number }) =>
      claimContract(input.contractId, input.version, accessToken ?? ""),
    onSuccess: (_data, input) => {
      void queryClient.invalidateQueries({ queryKey: operatorKeys.queue() });
      void queryClient.invalidateQueries({ queryKey: operatorKeys.detail(input.contractId) });
      void queryClient.invalidateQueries({ queryKey: fieldKeys.byContract(input.contractId) });
      void queryClient.invalidateQueries({ queryKey: contractKeys.detail(input.contractId) });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
}

export function useApproveContract() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: (input: { contractId: string; version: number }) =>
      approveContract(input.contractId, input.version, accessToken ?? ""),
    onSuccess: (_data, input) => {
      toast.success("Contract approved and scheduled");
      void queryClient.invalidateQueries({ queryKey: operatorKeys.queue() });
      void queryClient.invalidateQueries({ queryKey: operatorKeys.detail(input.contractId) });
      void queryClient.invalidateQueries({ queryKey: operatorKeys.audit(input.contractId) });
      void queryClient.invalidateQueries({ queryKey: contractKeys.detail(input.contractId) });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
}

export function useRejectContract() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: (input: { contractId: string; version: number; reason: string | null }) =>
      rejectContract(input.contractId, input.version, input.reason, accessToken ?? ""),
    onSuccess: (_data, input) => {
      toast.success("Contract rejected back to review");
      void queryClient.invalidateQueries({ queryKey: operatorKeys.queue() });
      void queryClient.invalidateQueries({ queryKey: operatorKeys.detail(input.contractId) });
      void queryClient.invalidateQueries({ queryKey: operatorKeys.audit(input.contractId) });
      void queryClient.invalidateQueries({ queryKey: fieldKeys.byContract(input.contractId) });
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
}
