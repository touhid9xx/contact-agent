"use client";

import { ChevronLeft, ChevronRight, FileSearch, FileUp } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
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
import { useContractsMock } from "@/lib/hooks/use-contracts-mock";
import {
  CONTRACT_STATUSES,
  STATUS_LABELS,
  parseContractStatusFilter,
  type ContractStatus,
} from "@/lib/schemas/contracts";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 5;

const STATUS_BADGE_CLASSES: Record<ContractStatus, string> = {
  uploaded: "bg-indigo-100 text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200",
  extracting: "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-200",
  needs_review: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
  scheduled: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  notified: "bg-sky-600 text-white dark:bg-sky-600 dark:text-white",
  responded: "bg-emerald-600 text-white dark:bg-emerald-600 dark:text-white",
  escalated: "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200",
  expired: "bg-muted text-muted-foreground",
  deleted: "bg-muted text-muted-foreground line-through",
};

function ContractsExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const status = parseContractStatusFilter(searchParams.get("status"));
  const [page, setPage] = useState(1);

  useEffect(() => {
    setPage(1);
  }, [status]);

  const { data, isPending, isError } = useContractsMock(status);
  const contracts = data ?? [];
  const totalPages = Math.max(1, Math.ceil(contracts.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageRows = contracts.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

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

      {isPending ? (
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
                {pageRows.map((contract) => (
                  <TableRow key={contract.id}>
                    <TableCell>
                      <div className="font-medium">{contract.fileName}</div>
                      <div className="text-xs text-muted-foreground">{contract.id.slice(0, 8)}</div>
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className={STATUS_BADGE_CLASSES[contract.status]}>
                        {STATUS_LABELS[contract.status]}
                      </Badge>
                    </TableCell>
                    <TableCell>{contract.endDate}</TableCell>
                    <TableCell>{contract.createdAt}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <div className={cn("flex items-center justify-between")}>
            <p className="text-sm text-muted-foreground">
              Page {safePage} of {totalPages} · {contracts.length} contracts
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
