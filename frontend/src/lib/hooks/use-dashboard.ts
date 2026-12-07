"use client";

import { useQuery } from "@tanstack/react-query";

import { dashboardKeys, getDashboardKpis } from "@/lib/api/dashboard";
import { useAuthStore } from "@/lib/stores/auth-store";

export function useDashboardKpis() {
  const accessToken = useAuthStore((state) => state.accessToken);
  return useQuery({
    queryKey: dashboardKeys.kpis(),
    queryFn: () => getDashboardKpis(accessToken ?? ""),
    enabled: Boolean(accessToken),
  });
}
