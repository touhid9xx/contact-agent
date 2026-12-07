import { ApiError, apiRequest } from "@/lib/api/client";
import {
  escalationListSchema,
  escalationScanSchema,
  escalationSchema,
  type Escalation,
  type EscalationList,
  type EscalationScan,
  type EscalationStatusFilter,
} from "@/lib/schemas/escalations";

export const escalationKeys = {
  list: (filters: { status: EscalationStatusFilter; limit: number; offset: number }) =>
    ["escalations", filters] as const,
};

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export interface ListEscalationsParams {
  status: EscalationStatusFilter;
  limit: number;
  offset: number;
}

export async function listEscalations(
  params: ListEscalationsParams,
  token: string,
): Promise<EscalationList> {
  const query = new URLSearchParams({
    limit: String(params.limit),
    offset: String(params.offset),
  });
  if (params.status !== "all") {
    query.set("status", params.status);
  }
  const data = await apiRequest<unknown>(`/api/v1/escalations?${query.toString()}`, {
    method: "GET",
    token,
  });
  const parsed = escalationListSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function runEscalationScan(token: string): Promise<EscalationScan> {
  const data = await apiRequest<unknown>("/api/v1/escalations/scan", {
    method: "POST",
    token,
  });
  const parsed = escalationScanSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function resolveEscalation(
  escalationId: string,
  token: string,
): Promise<Escalation> {
  const data = await apiRequest<unknown>(`/api/v1/escalations/${escalationId}/resolve`, {
    method: "PATCH",
    token,
  });
  const parsed = escalationSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
