"use client";

import { ChevronLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense } from "react";

import { StatusBadge } from "@/components/contracts/status-badge";
import { useContract } from "@/lib/hooks/use-contracts";

function ContractDetailContent() {
  const params = useParams<{ id: string }>();
  const { data: contract, isPending, isError } = useContract(params.id);

  const fileName = contract
    ? contract.pdf_path.split(/[\\/]/).pop() || "Ingested contract"
    : "Contract details";

  return (
    <div data-testid="contracts-detail" className="mx-auto max-w-4xl space-y-6">
      <Link
        href="/dashboard/contracts"
        className="inline-flex items-center gap-1 text-sm font-medium text-muted-foreground hover:text-foreground"
      >
        <ChevronLeft aria-hidden="true" className="size-4" />
        Back to contracts
      </Link>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">{fileName}</h1>
          {contract ? <StatusBadge status={contract.status} /> : null}
        </div>
        {contract ? (
          <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">Start date</dt>
              <dd className="font-medium">{contract.start_date ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">End date</dt>
              <dd className="font-medium">{contract.end_date ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Created</dt>
              <dd className="font-medium">{contract.created_at.slice(0, 10)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Version</dt>
              <dd className="font-medium">{contract.version}</dd>
            </div>
          </dl>
        ) : null}
        {isPending ? <p className="text-sm text-muted-foreground">Loading contract…</p> : null}
        {isError ? (
          <p role="alert" className="text-sm text-destructive">
            Failed to load this contract.
          </p>
        ) : null}
      </div>

      <section aria-label="Extracted fields" data-testid="contracts-detail-skeleton" className="space-y-3">
        <h2 className="text-lg font-semibold tracking-tight">Extracted fields</h2>
        <p className="text-sm text-muted-foreground">
          Extraction runs in the next backend stage (B5). Low-confidence fields will
          appear here for human review before anything is scheduled.
        </p>
        {[0, 1, 2].map((index) => (
          <div
            key={index}
            aria-hidden="true"
            className="animate-pulse space-y-2 rounded-xl border p-4"
          >
            <div className="h-4 w-32 rounded bg-muted" />
            <div className="h-4 w-64 max-w-full rounded bg-muted" />
          </div>
        ))}
      </section>
    </div>
  );
}

export default function ContractDetailPage() {
  return (
    <Suspense
      fallback={
        <div data-testid="contracts-detail" className="mx-auto max-w-4xl">
          <p className="text-sm text-muted-foreground">Loading contract…</p>
        </div>
      }
    >
      <ContractDetailContent />
    </Suspense>
  );
}
