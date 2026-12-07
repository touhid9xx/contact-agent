import { ApiError, apiRequest } from "@/lib/api/client";
import type { Contract } from "@/lib/schemas/contracts";
import {
  auditLogSchema,
  operatorDetailSchema,
  queueResponseSchema,
  type AuditLogEntry,
  type OperatorDetail,
  type QueueResponse,
} from "@/lib/schemas/operator";
import { contractResponseSchema } from "@/lib/schemas/contracts";
import { z } from "zod";

export const operatorKeys = {
  queue: () => ["operator", "queue"] as const,
  detail: (contractId: string) => ["operator", "detail", contractId] as const,
  audit: (contractId: string) => ["operator", "audit", contractId] as const,
};

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export async function listQueue(token: string): Promise<QueueResponse> {
  const data = await apiRequest<unknown>("/api/v1/operator/queue?limit=100&offset=0", {
    method: "GET",
    token,
  });
  const parsed = queueResponseSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function getOperatorDetail(
  contractId: string,
  token: string,
): Promise<OperatorDetail> {
  const data = await apiRequest<unknown>(`/api/v1/operator/contracts/${contractId}`, {
    method: "GET",
    token,
  });
  const parsed = operatorDetailSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function listContractAudit(
  contractId: string,
  token: string,
): Promise<AuditLogEntry[]> {
  const data = await apiRequest<unknown>(`/api/v1/operator/contracts/${contractId}/audit`, {
    method: "GET",
    token,
  });
  const parsed = z.array(auditLogSchema).safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function claimContract(
  contractId: string,
  version: number,
  token: string,
): Promise<Contract> {
  const data = await apiRequest<unknown>("/api/v1/operator/queue/claim", {
    method: "POST",
    token,
    body: { contract_id: contractId, version },
  });
  const parsed = contractResponseSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function approveContract(
  contractId: string,
  version: number,
  token: string,
): Promise<Contract> {
  const data = await apiRequest<unknown>(`/api/v1/operator/contracts/${contractId}/approve`, {
    method: "PATCH",
    token,
    body: { version },
  });
  const parsed = contractResponseSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function rejectContract(
  contractId: string,
  version: number,
  reason: string | null,
  token: string,
): Promise<Contract> {
  const data = await apiRequest<unknown>(`/api/v1/operator/contracts/${contractId}/reject`, {
    method: "PATCH",
    token,
    body: { version, reason },
  });
  const parsed = contractResponseSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
