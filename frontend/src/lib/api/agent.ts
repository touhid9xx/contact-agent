import { ApiError, apiRequest } from "@/lib/api/client";
import {
  agentDecisionListSchema,
  agentDecisionSchema,
  type AgentDecision,
  type AgentDecisionList,
  type ReminderTemplate,
} from "@/lib/schemas/agent";

export const agentKeys = {
  decisions: (limit: number) => ["agent", "decisions", limit] as const,
};

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export async function listDecisions(limit: number, token: string): Promise<AgentDecisionList> {
  const data = await apiRequest<unknown>(`/api/v1/agent/decisions?limit=${limit}`, {
    method: "GET",
    token,
  });
  const parsed = agentDecisionListSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function decideChannel(
  contractId: string,
  template: ReminderTemplate,
  token: string,
): Promise<AgentDecision> {
  const data = await apiRequest<unknown>("/api/v1/agent/decide", {
    method: "POST",
    token,
    body: { contract_id: contractId, template },
  });
  const parsed = agentDecisionSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
