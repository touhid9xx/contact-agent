import { ApiError, apiRequest } from "@/lib/api/client";
import {
  voiceCallListSchema,
  voiceCallSchema,
  type ReminderTemplate,
  type VoiceCall,
  type VoiceCallList,
} from "@/lib/schemas/voice";

export const voiceKeys = {
  calls: (contractId: string | null) => ["voice", "calls", contractId] as const,
};

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export async function listVoiceCalls(
  contractId: string,
  token: string,
): Promise<VoiceCallList> {
  const data = await apiRequest<unknown>(
    `/api/v1/voice/calls?contract_id=${encodeURIComponent(contractId)}`,
    { method: "GET", token },
  );
  const parsed = voiceCallListSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function placeVoiceCall(
  contractId: string,
  template: ReminderTemplate,
  token: string,
): Promise<VoiceCall> {
  const data = await apiRequest<unknown>("/api/v1/voice/call", {
    method: "POST",
    token,
    body: { contract_id: contractId, template },
  });
  const parsed = voiceCallSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
