import { ApiError, apiRequest } from "@/lib/api/client";
import {
  contractListResponseSchema,
  contractResponseSchema,
  type Contract,
  type ContractList,
  type ContractStatusFilter,
} from "@/lib/schemas/contracts";

/** TanStack key factory (§46) — moved here from the F3 mock hook. */
export const contractKeys = {
  list: (filters: { status: ContractStatusFilter; limit: number; offset: number }) =>
    ["contracts", filters] as const,
  detail: (id: string) => ["contracts", "detail", id] as const,
};

export interface ListContractsParams {
  status: ContractStatusFilter;
  limit: number;
  offset: number;
}

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export async function listContracts(
  params: ListContractsParams,
  token: string,
): Promise<ContractList> {
  const query = new URLSearchParams({
    limit: String(params.limit),
    offset: String(params.offset),
  });
  if (params.status !== "all") {
    query.set("status", params.status);
  }
  const data = await apiRequest<unknown>(`/api/v1/contracts?${query.toString()}`, {
    method: "GET",
    token,
  });
  const parsed = contractListResponseSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function getContract(id: string, token: string): Promise<Contract> {
  const data = await apiRequest<unknown>(`/api/v1/contracts/${id}`, {
    method: "GET",
    token,
  });
  const parsed = contractResponseSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
