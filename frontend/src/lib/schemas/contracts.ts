import { z } from "zod";

import { tenantIdSchema } from "@/lib/schemas/auth";

/** Contract status vocabulary mirrors backend domain ContractStatus. */
export const CONTRACT_STATUSES = [
  "uploaded",
  "extracting",
  "needs_review",
  "scheduled",
  "notified",
  "responded",
  "escalated",
  "expired",
  "deleted",
] as const;
export type ContractStatus = (typeof CONTRACT_STATUSES)[number];
export type ContractStatusFilter = "all" | ContractStatus;

export const CONTRACT_STATUS_FILTERS: readonly ContractStatusFilter[] = [
  "all",
  ...CONTRACT_STATUSES,
];

export function parseContractStatusFilter(value: string | null): ContractStatusFilter {
  if (value !== null && (CONTRACT_STATUS_FILTERS as readonly string[]).includes(value)) {
    return value as ContractStatusFilter;
  }
  return "all";
}

export const STATUS_LABELS: Record<ContractStatus, string> = {
  uploaded: "Uploaded",
  extracting: "Extracting",
  needs_review: "Needs review",
  scheduled: "Scheduled",
  notified: "Notified",
  responded: "Responded",
  escalated: "Escalated",
  expired: "Expired",
  deleted: "Deleted",
};

/** JSON ingest form (backend POST /api/v1/contracts/ingest lands in B4). */
export const ingestSchema = z
  .object({
    tenantId: tenantIdSchema,
    contractReference: z.string().trim().min(1, "Contract reference is required"),
    startDate: z.string().optional(),
    endDate: z.string().optional(),
  })
  .refine((value) => !value.startDate || !value.endDate || value.endDate >= value.startDate, {
    message: "End date must be on or after start date",
    path: ["endDate"],
  });
export type IngestFormValues = z.infer<typeof ingestSchema>;
