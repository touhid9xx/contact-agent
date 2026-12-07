"use client";

import { useQuery } from "@tanstack/react-query";

import { contractKeys, getContract, listContracts } from "@/lib/api/contracts";
import type { ContractStatusFilter } from "@/lib/schemas/contracts";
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
