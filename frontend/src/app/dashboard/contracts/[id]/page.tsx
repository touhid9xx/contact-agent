"use client";

import { ChevronLeft, Loader2, Pencil, Sparkles } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useState } from "react";

import { ConfidenceBadge } from "@/components/common/confidence-badge";
import { StatusBadge } from "@/components/contracts/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useContract, useContractFields, usePatchField, useRunExtraction } from "@/lib/hooks/use-contracts";
import { fieldLabel, type ExtractedField } from "@/lib/schemas/extraction";

function FieldCard({ field }: { field: ExtractedField }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(field.value);
  const patch = usePatchField(field.contract_id);
  const label = fieldLabel(field.field_name);

  function startEdit() {
    setDraft(field.value);
    setEditing(true);
  }

  function save() {
    patch.mutate(
      { fieldId: field.id, value: draft, version: field.version },
      {
        onSuccess: () => setEditing(false),
        onError: () => setEditing(false),
      },
    );
  }

  return (
    <Card data-testid="field-card">
      <CardContent className="space-y-2 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold">{label}</span>
          <ConfidenceBadge confidence={field.confidence} />
          {field.needs_review ? (
            <Badge variant="outline" className="bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200">
              Needs review
            </Badge>
          ) : null}
          <span className="ml-auto text-xs text-muted-foreground">
            {field.method} · v{field.version}
          </span>
        </div>
        {editing ? (
          <div className="flex gap-2">
            <Input
              data-testid="field-edit-input"
              value={draft}
              aria-label={`Edit ${label}`}
              onChange={(event) => setDraft(event.target.value)}
              className="flex-1"
            />
            <Button
              type="button"
              size="sm"
              data-testid="field-save"
              disabled={patch.isPending}
              onClick={save}
            >
              {patch.isPending ? "Saving…" : "Save"}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setEditing(false)}
              disabled={patch.isPending}
            >
              Cancel
            </Button>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <p className="flex-1 text-sm break-words">{field.value}</p>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label={`Edit ${label}`}
              onClick={startEdit}
            >
              <Pencil aria-hidden="true" />
              Edit
            </Button>
          </div>
        )}
        <p className="text-xs text-muted-foreground">Source: {field.source_span}</p>
      </CardContent>
    </Card>
  );
}

function ContractDetailContent() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const { data: contract, isPending: contractPending, isError: contractError } = useContract(id);
  const { data: fields, isPending: fieldsPending, isError: fieldsError } = useContractFields(id);
  const run = useRunExtraction(id);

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
        {contractPending ? <p className="text-sm text-muted-foreground">Loading contract…</p> : null}
        {contractError ? (
          <p role="alert" className="text-sm text-destructive">
            Failed to load this contract.
          </p>
        ) : null}
      </div>

      <section aria-label="Extracted fields" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold tracking-tight">Extracted fields</h2>
          <Button
            type="button"
            size="sm"
            data-testid="extraction-run-button"
            disabled={run.isPending}
            onClick={() => run.mutate()}
          >
            {run.isPending ? (
              <Loader2 aria-hidden="true" className="animate-spin" />
            ) : (
              <Sparkles aria-hidden="true" />
            )}
            {run.isPending ? "Extracting…" : "Run extraction"}
          </Button>
        </div>

        {run.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Extracting fields from the contract PDF…
          </p>
        ) : null}
        {fieldsPending ? (
          <div className="space-y-3" aria-hidden="true">
            {[0, 1, 2].map((index) => (
              <div key={index} className="animate-pulse space-y-2 rounded-xl border p-4">
                <div className="h-4 w-32 rounded bg-muted" />
                <div className="h-4 w-64 max-w-full rounded bg-muted" />
              </div>
            ))}
          </div>
        ) : fieldsError ? (
          <p role="alert" className="text-sm text-destructive">
            Failed to load extracted fields.
          </p>
        ) : fields && fields.length > 0 ? (
          fields.map((field) => <FieldCard key={field.id} field={field} />)
        ) : (
          <p className="text-sm text-muted-foreground">
            No fields extracted yet. Run extraction to inspect this contract.
          </p>
        )}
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
