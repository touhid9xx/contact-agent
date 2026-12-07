"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  useEscalations,
  useResolveEscalation,
  useRunEscalationScan,
} from "@/lib/hooks/use-escalations";
import {
  ESCALATION_STATUSES,
  ESCALATION_STATUS_LABELS,
  SLA_RESOLUTION_HOURS,
  escalationAgeHours,
  formatAge,
  parseEscalationStatusFilter,
  slaState,
  type Escalation,
  type EscalationStatus,
} from "@/lib/schemas/escalations";
import { useAuthStore } from "@/lib/stores/auth-store";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 10;

const STATUS_BADGE_CLASSES: Record<EscalationStatus, string> = {
  open: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
  resolved: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
};

function SlaBadge({ escalation, nowMs }: { escalation: Escalation; nowMs: number }) {
  const state = slaState(escalation, nowMs);
  const age = formatAge(escalationAgeHours(escalation, nowMs));
  if (state === "breached") {
    return (
      <Badge
        variant="outline"
        data-testid="escalation-sla-badge"
        className="bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200"
      >
        SLA breached · {age} open
      </Badge>
    );
  }
  if (state === "within") {
    return (
      <Badge
        variant="outline"
        data-testid="escalation-sla-badge"
        className="bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
      >
        Within SLA · {age} open
      </Badge>
    );
  }
  return (
    <Badge
      variant="outline"
      data-testid="escalation-sla-badge"
      className="bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200"
    >
      Resolved in {age}
    </Badge>
  );
}

function EscalationsExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const accessToken = useAuthStore((state) => state.accessToken);
  const status = parseEscalationStatusFilter(searchParams.get("status"));
  const [page, setPage] = useState(1);
  const [resolveTarget, setResolveTarget] = useState<Escalation | null>(null);

  // Reset to page 1 when the filter changes (adjust-state-during-render
  // pattern — avoids an effect purely for state synchronization).
  const [prevStatus, setPrevStatus] = useState(status);
  if (status !== prevStatus) {
    setPrevStatus(status);
    setPage(1);
  }

  const { data, isPending, isError } = useEscalations(status, page, PAGE_SIZE);
  const summary = useEscalations("all", 1, 100);
  const scan = useRunEscalationScan();
  const resolve = useResolveEscalation();

  // Snapshot "now" once at mount for SLA age math (renders stay pure;
  // ages refresh on navigation/refetch mounts, which is fine at this stage).
  const [nowMs] = useState(() => Date.now());
  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);

  const summaryItems = summary.data?.items ?? [];
  const openItems = summaryItems.filter((item) => item.status === "open");
  const breachedCount = openItems.filter((item) => slaState(item, nowMs) === "breached").length;
  const resolvedCount = summaryItems.length - openItems.length;
  const oldestOpen = openItems.reduce<number | null>(
    (oldest, item) =>
      oldest === null ? escalationAgeHours(item, nowMs) : Math.max(oldest, escalationAgeHours(item, nowMs)),
    null,
  );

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

  function confirmResolve() {
    if (!resolveTarget) return;
    const targetId = resolveTarget.id;
    resolve.mutate(targetId, {
      onSuccess: () => setResolveTarget(null),
    });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">Escalations</h1>
        <Button
          type="button"
          variant="outline"
          size="sm"
          data-testid="escalations-scan"
          disabled={scan.isPending || !accessToken}
          onClick={() => scan.mutate()}
        >
          {scan.isPending ? "Scanning…" : "Run scan"}
        </Button>
      </div>

      <div
        data-testid="escalations-sla-summary"
        className="grid gap-3 sm:grid-cols-3"
      >
        <div className="rounded-xl border bg-card p-4">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Open now</p>
          <p className="mt-1 text-xl font-semibold">{openItems.length}</p>
          <p className="text-xs text-muted-foreground">
            Oldest open: {oldestOpen === null ? "—" : `${formatAge(oldestOpen)} ago`}
          </p>
        </div>
        <div className="rounded-xl border bg-card p-4">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">SLA breached</p>
          <p className="mt-1 text-xl font-semibold">{breachedCount}</p>
          <p className="text-xs text-muted-foreground">Open longer than {SLA_RESOLUTION_HOURS}h</p>
        </div>
        <div className="rounded-xl border bg-card p-4">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Resolved</p>
          <p className="mt-1 text-xl font-semibold">{resolvedCount}</p>
          <p className="text-xs text-muted-foreground">All escalations in this tenant</p>
        </div>
      </div>

      {scan.data ? (
        <p data-testid="escalations-scan-result" className="text-sm text-muted-foreground">
          Scanned {scan.data.scanned} · created {scan.data.created} · already open{" "}
          {scan.data.already_open}
        </p>
      ) : null}

      <div className="flex items-center gap-2">
        <Label htmlFor="escalations-filter-status">Status</Label>
        <select
          id="escalations-filter-status"
          data-testid="escalations-filter-status"
          value={status}
          onChange={(event) => onStatusChange(event.target.value)}
          className="h-9 rounded-lg border border-input bg-background px-2 text-sm shadow-xs focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <option value="all">All statuses</option>
          {ESCALATION_STATUSES.map((option) => (
            <option key={option} value={option}>
              {ESCALATION_STATUS_LABELS[option]}
            </option>
          ))}
        </select>
      </div>

      {!accessToken ? (
        <p className="text-sm text-muted-foreground">
          <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
            Sign in
          </Link>{" "}
          to view escalations.
        </p>
      ) : isPending ? (
        <p className="text-sm text-muted-foreground">Loading escalations…</p>
      ) : isError ? (
        <p role="alert" className="text-sm text-destructive">
          Failed to load escalations.
        </p>
      ) : items.length === 0 ? (
        <p className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">
          No escalations with this status yet.
        </p>
      ) : (
        <div data-testid="escalations-table" className="space-y-3">
          <div className="overflow-hidden rounded-xl border bg-card">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Contract</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead>Triggered</TableHead>
                  <TableHead>SLA</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((escalation) => (
                  <TableRow key={escalation.id}>
                    <TableCell>
                      <Link
                        href={`/dashboard/contracts/${escalation.contract_id}`}
                        className="font-medium text-primary underline-offset-4 hover:underline"
                      >
                        {escalation.contract_id.slice(0, 8)}
                      </Link>
                    </TableCell>
                    <TableCell className="max-w-xs">
                      <span className="block truncate" title={escalation.reason}>
                        {escalation.reason}
                      </span>
                    </TableCell>
                    <TableCell>{escalation.triggered_at.slice(0, 16).replace("T", " ")}</TableCell>
                    <TableCell>
                      <SlaBadge escalation={escalation} nowMs={nowMs} />
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className={cn(STATUS_BADGE_CLASSES[escalation.status])}>
                        {ESCALATION_STATUS_LABELS[escalation.status]}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      {escalation.status === "open" ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          data-testid="escalation-resolve"
                          onClick={() => setResolveTarget(escalation)}
                        >
                          Resolve
                        </Button>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="flex items-center justify-between">
            <p className="text-sm text-muted-foreground">
              Page {safePage} of {totalPages} · {total} escalations
            </p>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-testid="escalations-prev"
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
                data-testid="escalations-next"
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

      <AlertDialog
        open={resolveTarget !== null}
        onOpenChange={(open) => {
          if (!open) setResolveTarget(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Resolve escalation?</AlertDialogTitle>
            <AlertDialogDescription>
              This marks the escalation for contract {resolveTarget?.contract_id.slice(0, 8)} as
              resolved. {resolveTarget?.reason}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <Button
              type="button"
              data-testid="escalation-resolve-confirm"
              disabled={resolve.isPending}
              onClick={confirmResolve}
            >
              {resolve.isPending ? "Resolving…" : "Resolve"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

export default function EscalationsPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Loading escalations…</p>}>
      <EscalationsExplorer />
    </Suspense>
  );
}
