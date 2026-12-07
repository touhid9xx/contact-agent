import { z } from "zod";

import { tenantIdSchema } from "@/lib/schemas/auth";

/** Backend voice schemas mirror (B10 routes_voice). */

export const REMINDER_TEMPLATES = ["T-60", "T-30", "T-14"] as const;
export type ReminderTemplate = (typeof REMINDER_TEMPLATES)[number];

export const AMD_RESULTS = ["HUMAN", "VOICEMAIL", "IVR", "ANSWERING_MACHINE"] as const;
export type AmdResult = (typeof AMD_RESULTS)[number];

export const voiceCallSchema = z.object({
  id: tenantIdSchema,
  contract_id: tenantIdSchema,
  call_id: z.string(),
  amd_result: z.enum(AMD_RESULTS),
  tts_used: z.boolean(),
  duration_seconds: z.number().int().nonnegative(),
  recording_path: z.string(),
  dnc_checked: z.boolean(),
  consent_checked: z.boolean(),
  created_at: z.string(),
});
export type VoiceCall = z.infer<typeof voiceCallSchema>;

export const voiceCallListSchema = z.object({
  items: z.array(voiceCallSchema),
});
export type VoiceCallList = z.infer<typeof voiceCallListSchema>;
