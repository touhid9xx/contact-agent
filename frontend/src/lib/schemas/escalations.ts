import { z } from "zod";

import { tenantIdSchema } from "@/lib/schemas/auth";

/** Backend escalation schemas mirror (B8 routes_escalations). */

export const ESCALATION_STATUSES = ["open", "resolved"] as const;
export type EscalationStatus = (typeof ESCALATION_STATUSES)[number];
export type EscalationStatusFilter = "all" | EscalationStatus;

export const ESCALATION_STATUS_FILTERS: readonly EscalationStatusFilter[] = [
  "all",
  ...ESCALATION_STATUSES,
];

export function parseEscalationStatusFilter(value: string | null): EscalationStatusFilter {
  if (value !== null && (ESCALATION_STATUS_FILTERS as readonly string[]).includes(value)) {
    return value as EscalationStatusFilter;
  }
  return "all";
}

export const ESCALATION_STATUS_LABELS: Record<EscalationStatus, string> = {
  open: "Open",
  resolved: "Resolved",
};

export const escalationSchema = z.object({
  id: tenantIdSchema,
  contract_id: tenantIdSchema,
  triggered_at: z.string(),
  resolved_at: z.string().nullable(),
  resolved_by: tenantIdSchema.nullable(),
  status: z.enum(ESCALATION_STATUSES),
  reason: z.string(),
});
export type Escalation = z.infer<typeof escalationSchema>;

export const escalationListSchema = z.object({
  items: z.array(escalationSchema),
  total: z.number().int().nonnegative(),
  limit: z.number().int(),
  offset: z.number().int(),
});
export type EscalationList = z.infer<typeof escalationListSchema>;

export const escalationScanSchema = z.object({
  scanned: z.number().int().nonnegative(),
  created: z.number().int().nonnegative(),
  already_open: z.number().int().nonnegative(),
});
export type EscalationScan = z.infer<typeof escalationScanSchema>;

/**
 * SLA: an OPEN escalation should be actioned within 24h of triggering;
 * older than that it is SLA-breached (shown red). Pure client-side
 * derivation from triggered_at/resolved_at — no backend field needed.
 */
export const SLA_RESOLUTION_HOURS = 24;

export function escalationAgeHours(item: Escalation, nowMs: number): number {
  const start = Date.parse(item.triggered_at);
  const end = item.resolved_at ? Date.parse(item.resolved_at) : nowMs;
  return Math.max(0, (end - start) / 3_600_000);
}

export function formatAge(hours: number): string {
  const totalMinutes = Math.floor(hours * 60);
  if (totalMinutes < 60) return `${totalMinutes}m`;
  const wholeHours = Math.floor(totalMinutes / 60);
  const days = Math.floor(wholeHours / 24);
  const remainingHours = wholeHours % 24;
  return days > 0 ? `${days}d ${remainingHours}h` : `${wholeHours}h`;
}

export type SlaState = "breached" | "within" | "resolved";

export function slaState(item: Escalation, nowMs: number): SlaState {
  if (item.status === "resolved") return "resolved";
  return escalationAgeHours(item, nowMs) > SLA_RESOLUTION_HOURS ? "breached" : "within";
}
