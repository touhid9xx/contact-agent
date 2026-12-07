import { z } from "zod";

/** Backend dashboard KPI schema mirror (B11 routes_dashboard). */

const countMap = z.record(z.string(), z.number().int().nonnegative());

export const dashboardKpisSchema = z.object({
  contracts_by_status: countMap,
  notifications_by_status: countMap,
  notifications_by_channel: countMap,
  escalations_by_status: countMap,
  agent_decisions_total: z.number().int().nonnegative(),
  agent_decisions_llm: z.number().int().nonnegative(),
  agent_decisions_fallback: z.number().int().nonnegative(),
  voice_calls_by_amd: countMap,
  fields_needs_review: z.number().int().nonnegative(),
});
export type DashboardKpis = z.infer<typeof dashboardKpisSchema>;
