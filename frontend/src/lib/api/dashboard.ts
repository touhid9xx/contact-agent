import { ApiError, apiRequest } from "@/lib/api/client";
import { dashboardKpisSchema, type DashboardKpis } from "@/lib/schemas/dashboard";

export const dashboardKeys = {
  kpis: () => ["dashboard", "kpis"] as const,
};

function invalidResponse(): ApiError {
  return new ApiError(0, "INVALID_RESPONSE", "API response failed validation", null);
}

export async function getDashboardKpis(token: string): Promise<DashboardKpis> {
  const data = await apiRequest<unknown>("/api/v1/dashboard/kpis", {
    method: "GET",
    token,
  });
  const parsed = dashboardKpisSchema.safeParse(data);
  if (!parsed.success) throw invalidResponse();
  return parsed.data;
}
