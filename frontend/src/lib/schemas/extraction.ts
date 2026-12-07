import { z } from "zod";

import { tenantIdSchema } from "@/lib/schemas/auth";

/** Backend extraction schemas mirror (B5): field responses + run summary. */

export const extractedFieldSchema = z.object({
  id: tenantIdSchema,
  contract_id: tenantIdSchema,
  field_name: z.string(),
  value: z.string(),
  confidence: z.number(),
  method: z.string(),
  source_span: z.string(),
  needs_review: z.boolean(),
  version: z.number().int(),
  created_at: z.string(),
});
export type ExtractedField = z.infer<typeof extractedFieldSchema>;

export const extractionRunResponseSchema = z.object({
  contract_id: tenantIdSchema,
  fields_extracted: z.number().int().nonnegative(),
  needs_review_count: z.number().int().nonnegative(),
});
export type ExtractionRunResponse = z.infer<typeof extractionRunResponseSchema>;

export const FIELD_LABELS: Record<string, string> = {
  email: "Email",
  phone: "Phone",
  address: "Address",
  dob: "Date of birth",
  start_date: "Start date",
  end_date: "End date",
};

export function fieldLabel(fieldName: string): string {
  return FIELD_LABELS[fieldName] ?? fieldName;
}
