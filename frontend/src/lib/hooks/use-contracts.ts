"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/client";
import { contractKeys, getContract, listContracts } from "@/lib/api/contracts";
import { fieldKeys, listFields, patchField, runExtraction } from "@/lib/api/extraction";
import type { ContractStatusFilter } from "@/lib/schemas/contracts";
import type { ExtractedField } from "@/lib/schemas/extraction";
import { useAuthStore } from "@/lib/stores/auth-store";

export function useContracts(status: ContractStatusFilter, page: number, pageSize = 5) {
  const accessToken = useAuthStore((state) => state.accessToken);
  const offset = (page - 1) * pageSize;
  return useQuery({
    queryKey: contractKeys.list({ status, limit: pageSize, offset }),
    queryFn: () => listContracts({ status, limit: pageSize, offset }, accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
}

export function useContract(id: string | undefined) {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: contractKeys.detail(id ?? ""),
    queryFn: () => getContract(id ?? "", accessToken ?? ""),
    enabled: Boolean(accessToken && id),
  });
}

export function useContractFields(contractId: string | undefined) {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: fieldKeys.byContract(contractId ?? ""),
    queryFn: () => listFields(contractId ?? "", accessToken ?? ""),
    enabled: Boolean(accessToken && contractId),
  });
}

export function useRunExtraction(contractId: string) {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  return useMutation({
    mutationFn: () => runExtraction(contractId, accessToken ?? ""),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: fieldKeys.byContract(contractId) });
      void queryClient.invalidateQueries({ queryKey: contractKeys.detail(contractId) });
    },
  });
}

interface PatchFieldInput {
  fieldId: string;
  value: string;
  version: number;
}

/**
 * Optimistic field edit: cache updates instantly, rolls back on any error
 * (e.g. 409 version conflict) with the snapshot taken in onMutate.
 */
export function usePatchField(contractId: string) {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((state) => state.accessToken);
  const key = fieldKeys.byContract(contractId);

  return useMutation({
    mutationFn: (input: PatchFieldInput) =>
      patchField(input.fieldId, { value: input.value, version: input.version }, accessToken ?? ""),
    onMutate: async (input) => {
      await queryClient.cancelQueries({ queryKey: key });
      const previous = queryClient.getQueryData<ExtractedField[]>(key);
      if (previous) {
        queryClient.setQueryData<ExtractedField[]>(
          key,
          previous.map((field) =>
            field.id === input.fieldId
              ? { ...field, value: input.value, needs_review: false }
              : field,
          ),
        );
      }
      return { previous };
    },
    onError: (error, _input, context) => {
      if (context?.previous) {
        queryClient.setQueryData(key, context.previous);
      }
      toast.error(error instanceof ApiError ? error.message : "Save failed");
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: key });
    },
  });
}
