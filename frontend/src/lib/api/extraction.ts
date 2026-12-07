import { ApiError, apiRequest } from "@/lib/api/client";
import {
  extractionRunResponseSchema,
  extractedFieldSchema,
  type ExtractedField,
  type ExtractionRunResponse,
} from "@/lib/schemas/extraction";
import { z } from "zod";

/** TanStack key factory for fields (§46: fieldKeys.byContract). */
export const fieldKeys = {
  byContract: (contractId: string) => ["contracts", "fields", contractId] as const,
};

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export async function listFields(contractId: string, token: string): Promise<ExtractedField[]> {
  const data = await apiRequest<unknown>(
    `/api/v1/extraction/fields?contract_id=${encodeURIComponent(contractId)}`,
    { method: "GET", token },
  );
  const parsed = z.array(extractedFieldSchema).safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function runExtraction(
  contractId: string,
  token: string,
): Promise<ExtractionRunResponse> {
  const data = await apiRequest<unknown>("/api/v1/extraction/run", {
    method: "POST",
    token,
    body: { contract_id: contractId },
  });
  const parsed = extractionRunResponseSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}

export async function patchField(
  fieldId: string,
  input: { value: string; version: number },
  token: string,
): Promise<ExtractedField> {
  const data = await apiRequest<unknown>(`/api/v1/extraction/fields/${fieldId}`, {
    method: "PATCH",
    token,
    body: input,
  });
  const parsed = extractedFieldSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
