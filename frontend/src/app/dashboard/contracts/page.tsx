"use client";

import { ChevronLeft, ChevronRight, FileSearch, FileUp } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { StatusBadge } from "@/components/contracts/status-badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useContracts } from "@/lib/hooks/use-contracts";
import {
  CONTRACT_STATUSES,
  STATUS_LABELS,
  parseContractStatusFilter,
} from "@/lib/schemas/contracts";
import { useAuthStore } from "@/lib/stores/auth-store";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 5;

function ContractsExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const accessToken = useAuthStore((state) => state.accessToken);
  const status = parseContractStatusFilter(searchParams.get("status"));
  const [page, setPage] = useState(1);

  // Reset to page 1 when the filter changes (adjust-state-during-render
  // pattern; see escalations page).
  const [prevStatus, setPrevStatus] = useState(status);
  if (status !== prevStatus) {
    setPrevStatus(status);
    setPage(1);
  }

  const { data, isPending, isError } = useContracts(status, page, PAGE_SIZE);
  const contracts = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);

  function onStatusChange(value: string) {
    const params = new URLSearchParams(searchParams.toString());
    if (value === "all") {
      params.delete("status");
    } else {
      params.set("status", value);
    }
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">Contracts</h1>
        <Link
          href="/dashboard/contracts/new"
          className={cn(buttonVariants({ size: "sm" }), "gap-1.5")}
        >
          <FileUp aria-hidden="true" />
          Upload contract
        </Link>
      </div>

      <div className="flex items-center gap-2">
        <Label htmlFor="contracts-status-filter">Status</Label>
        <select
          id="contracts-status-filter"
          data-testid="contracts-status-filter"
          value={status}
          onChange={(event) => onStatusChange(event.target.value)}
          className="h-9 rounded-lg border border-input bg-background px-2 text-sm shadow-xs focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <option value="all">All statuses</option>
          {CONTRACT_STATUSES.map((option) => (
            <option key={option} value={option}>
              {STATUS_LABELS[option]}
            </option>
          ))}
        </select>
      </div>

      {!accessToken ? (
        <p className="text-sm text-muted-foreground">
          <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
            Sign in
          </Link>{" "}
          to view contracts.
        </p>
      ) : isPending ? (
        <p className="text-sm text-muted-foreground">Loading contracts…</p>
      ) : isError ? (
        <p role="alert" className="text-sm text-destructive">
          Failed to load contracts.
        </p>
      ) : contracts.length === 0 ? (
        <div
          data-testid="contracts-empty"
          className="grid place-items-center gap-2 rounded-xl border border-dashed px-4 py-16 text-center"
        >
          <FileSearch aria-hidden="true" className="size-8 text-muted-foreground" />
          <p className="font-medium">No contracts with this status yet.</p>
          <p className="text-sm text-muted-foreground">
            Upload a contract PDF or ingest one from your system to get started.
          </p>
          <Link
            href="/dashboard/contracts/new"
            className={cn(buttonVariants({ size: "sm" }), "mt-2")}
          >
            Upload a contract
          </Link>
        </div>
      ) : (
        <div data-testid="contracts-table" className="space-y-3">
          <div className="overflow-hidden rounded-xl border bg-card">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Contract</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>End date</TableHead>
                  <TableHead>Created</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {contracts.map((contract) => (
                  <TableRow key={contract.id} data-testid="contracts-row">
                    <TableCell>
                      <Link
                        href={`/dashboard/contracts/${contract.id}`}
                        className="font-medium text-primary underline-offset-4 hover:underline"
                      >
                        {contract.pdf_path.split(/[\\/]/).pop() || "Ingested contract"}
                      </Link>
                      <div className="text-xs text-muted-foreground">{contract.id.slice(0, 8)}</div>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={contract.status} />
                    </TableCell>
                    <TableCell>{contract.end_date ?? "—"}</TableCell>
                    <TableCell>{contract.created_at.slice(0, 10)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="flex items-center justify-between">
            <p className="text-sm text-muted-foreground">
              Page {safePage} of {totalPages} · {total} contracts
            </p>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-testid="contracts-prev"
                disabled={safePage <= 1}
                onClick={() => setPage((current) => Math.max(1, current - 1))}
              >
                <ChevronLeft aria-hidden="true" />
                Previous
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-testid="contracts-next"
                disabled={safePage >= totalPages}
                onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
              >
                Next
                <ChevronRight aria-hidden="true" />
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ContractsPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Loading contracts…</p>}>
      <ContractsExplorer />
    </Suspense>
  );
}
