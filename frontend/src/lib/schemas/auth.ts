import { z } from "zod";

/** Zod schemas mirroring backend Pydantic (policy messages match backend). */

// Backend (pydantic) accepts any hex UUID; zod z.uuid() also enforces the
// RFC variant nibble, which the seeded dev tenant (1111...1111) fails.
// A format regex keeps frontend/backend acceptance identical.
export const tenantIdSchema = z
  .string()
  .regex(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i, "Tenant ID must be a valid UUID");

/** Login/register tenant input: UUID string OR organization name (resolved server-side). */
export const tenantRefSchema = z
  .string()
  .trim()
  .min(1, "Tenant ID or organization name is required");

export const loginSchema = z.object({
  tenantRef: tenantRefSchema,
  email: z.email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});
export type LoginFormValues = z.infer<typeof loginSchema>;

export const registerSchema = z.object({
  tenantRef: tenantRefSchema,
  email: z.email("Enter a valid email address"),
  password: z
    .string()
    .min(12, "Password must be at least 12 characters long")
    .refine((value) => /[A-Z]/.test(value), {
      message: "Password must contain at least one uppercase letter",
    })
    .refine((value) => /[a-z]/.test(value), {
      message: "Password must contain at least one lowercase letter",
    })
    .refine((value) => /\d/.test(value), {
      message: "Password must contain at least one digit",
    })
    .refine((value) => /[^A-Za-z0-9]/.test(value), {
      message: "Password must contain at least one symbol",
    }),
});
export type RegisterFormValues = z.infer<typeof registerSchema>;
