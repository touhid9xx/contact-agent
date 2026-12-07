import { z } from "zod";

import { tenantIdSchema } from "@/lib/schemas/auth";
import { contractResponseSchema } from "@/lib/schemas/contracts";
import { extractedFieldSchema } from "@/lib/schemas/extraction";

/** Backend operator schemas mirror (B6): queue, detail, audit. */

export const queueResponseSchema = z.object({
  items: z.array(contractResponseSchema),
  total: z.number().int().nonnegative(),
  limit: z.number().int(),
  offset: z.number().int(),
});
export type QueueResponse = z.infer<typeof queueResponseSchema>;

export const operatorDetailSchema = z.object({
  contract: contractResponseSchema,
  fields: z.array(extractedFieldSchema),
});
export type OperatorDetail = z.infer<typeof operatorDetailSchema>;

export const auditLogSchema = z.object({
  id: tenantIdSchema,
  tenant_id: tenantIdSchema,
  actor: z.string(),
  action: z.string(),
  entity: z.string(),
  entity_id: tenantIdSchema,
  before: z.unknown().nullable(),
  after: z.unknown().nullable(),
  request_id: z.string(),
  timestamp: z.string(),
});
export type AuditLogEntry = z.infer<typeof auditLogSchema>;
