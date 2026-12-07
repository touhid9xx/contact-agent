import { z } from "zod";

import { tenantIdSchema } from "@/lib/schemas/auth";

/** Backend agent schemas mirror (B9 routes_agent). */

export const REMINDER_TEMPLATES = ["T-60", "T-30", "T-14"] as const;
export type ReminderTemplate = (typeof REMINDER_TEMPLATES)[number];

export const agentDecisionSchema = z.object({
  id: tenantIdSchema,
  contract_id: tenantIdSchema,
  chosen_channel: z.enum(["email", "sms", "voice"]),
  reasoning: z.string(),
  tool_calls: z.array(z.record(z.string(), z.unknown())),
  outcome: z.enum(["llm", "fallback"]),
  prompt_version: z.string(),
  llm_model: z.string(),
  temperature: z.number(),
  llm_base_url: z.string(),
  mlflow_run_id: z.string(),
  created_at: z.string(),
});
export type AgentDecision = z.infer<typeof agentDecisionSchema>;

export const agentDecisionListSchema = z.object({
  items: z.array(agentDecisionSchema),
  limit: z.number().int(),
});
export type AgentDecisionList = z.infer<typeof agentDecisionListSchema>;

export const AGENT_OUTCOME_LABELS: Record<AgentDecision["outcome"], string> = {
  llm: "LLM",
  fallback: "Fallback",
};
