"use client";

import { useQuery } from "@tanstack/react-query";

import type { ContractStatus, ContractStatusFilter } from "@/lib/schemas/contracts";

export interface MockContract {
  id: string;
  tenantId: string;
  status: ContractStatus;
  fileName: string;
  startDate: string;
  endDate: string;
  createdAt: string;
}

const DEV_TENANT_ID = "11111111-1111-1111-1111-111111111111";

const MOCK_CONTRACTS: MockContract[] = [
  {
    id: "0d7b9fe2-6d63-4d22-8a62-1d26c660e582",
    tenantId: DEV_TENANT_ID,
    status: "uploaded",
    fileName: "acme-services-2025.pdf",
    startDate: "2025-03-01",
    endDate: "2027-03-01",
    createdAt: "2026-11-02",
  },
  {
    id: "1e8c0af3-7e74-5e33-9b73-2e37d771f693",
    tenantId: DEV_TENANT_ID,
    status: "uploaded",
    fileName: "globex-warehouse-lease.pdf",
    startDate: "2025-01-15",
    endDate: "2027-01-15",
    createdAt: "2026-11-20",
  },
  {
    id: "2f9d1ba4-8f85-6f44-8c84-3f48e8820704",
    tenantId: DEV_TENANT_ID,
    status: "needs_review",
    fileName: "initech-master-services.pdf",
    startDate: "2024-12-30",
    endDate: "2026-12-30",
    createdAt: "2026-11-28",
  },
  {
    id: "3a0e2cb5-9086-7055-9d95-4059f993815e",
    tenantId: DEV_TENANT_ID,
    status: "needs_review",
    fileName: "umbrella-supply-agreement.pdf",
    startDate: "2025-02-11",
    endDate: "2027-02-11",
    createdAt: "2026-12-01",
  },
  {
    id: "4b1f3dc6-0197-8166-8ea6-516a0aa42692",
    tenantId: DEV_TENANT_ID,
    status: "scheduled",
    fileName: "soylent-distribution.pdf",
    startDate: "2025-04-01",
    endDate: "2027-04-01",
    createdAt: "2026-10-14",
  },
  {
    id: "5c204ed7-12a8-9277-9fb7-627b1bb53703",
    tenantId: DEV_TENANT_ID,
    status: "notified",
    fileName: "hooli-cloud-credits.pdf",
    startDate: "2025-06-01",
    endDate: "2026-12-31",
    createdAt: "2026-09-03",
  },
  {
    id: "6d315fe8-23b9-0388-8ac8-738c2cc64814",
    tenantId: DEV_TENANT_ID,
    status: "responded",
    fileName: "stark-procurement.pdf",
    startDate: "2025-08-19",
    endDate: "2026-12-20",
    createdAt: "2026-08-19",
  },
];

/** TanStack key factory (§46): one factory per resource. */
export const contractKeys = {
  list: (status: ContractStatusFilter) => ["contracts", { status }] as const,
};

/** MOCK data hook for F3; replaced by the real API hook in F4. */
export function useContractsMock(status: ContractStatusFilter) {
  return useQuery({
    queryKey: contractKeys.list(status),
    queryFn: async (): Promise<MockContract[]> => {
      await new Promise((resolve) => setTimeout(resolve, 150));
      return MOCK_CONTRACTS.filter((contract) => status === "all" || contract.status === status);
    },
  });
}
