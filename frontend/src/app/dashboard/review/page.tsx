"use client";

import { FileText } from "lucide-react";
import { useEffect, useState } from "react";

import { ConfidenceBadge } from "@/components/common/confidence-badge";
import { StatusBadge } from "@/components/contracts/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import {
  useApproveContract,
  useClaimContract,
  useContractAudit,
  useOperatorDetail,
  useOperatorQueue,
  useRejectContract,
} from "@/lib/hooks/use-operator";
import type { Contract } from "@/lib/schemas/contracts";
import { fieldLabel } from "@/lib/schemas/extraction";
import { cn } from "@/lib/utils";

function fileNameOf(contract: Contract): string {
  return contract.pdf_path.split(/[\\/]/).pop() || "Ingested contract";
}

export default function ReviewPage() {
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);

  const queue = useOperatorQueue();
  const detail = useOperatorDetail(openId);
  const audit = useContractAudit(openId);
  const claim = useClaimContract();
  const approve = useApproveContract();
  const reject = useRejectContract();

  const items = queue.data?.items ?? [];
  const safeIndex = items.length > 0 ? Math.min(selectedIndex, items.length - 1) : 0;

  function openContract(contract: Contract) {
    setOpenId(contract.id);
    claim.mutate({ contractId: contract.id, version: contract.version });
  }

  function approveOpen() {
    if (!openId || !detail.data) return;
    approve.mutate(
      { contractId: openId, version: detail.data.contract.version },
      { onSuccess: () => setOpenId(null) },
    );
  }

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target?.isContentEditable) {
        return;
      }
      if (event.key === "j" && !openId) {
        setSelectedIndex((current) => Math.min(current + 1, Math.max(0, items.length - 1)));
      } else if (event.key === "k" && !openId) {
        setSelectedIndex((current) => Math.max(0, current - 1));
      } else if (event.key === "Enter") {
        if (openId) {
          // Drawer open: Enter always approves (never fall through to the
          // focused Close/button native activation).
          event.preventDefault();
          approveOpen();
        } else if (tag !== "BUTTON") {
          // Drawer closed + focus on a row button: native click opens it.
          const contract = items[safeIndex];
          if (contract) openContract(contract);
        }
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items, openId, safeIndex, detail.data]);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Operator review queue</h1>

      {queue.isPending ? (
        <p className="text-sm text-muted-foreground">Loading queue…</p>
      ) : queue.isError ? (
        <p role="alert" className="text-sm text-destructive">
          Failed to load the review queue.
        </p>
      ) : items.length === 0 ? (
        <p className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">
          Queue is empty — nothing is awaiting review.
        </p>
      ) : (
        <ul data-testid="operator-queue" aria-label="Review queue" className="divide-y rounded-xl border bg-card">
          {items.map((contract, index) => (
            <li key={contract.id}>
              <button
                type="button"
                data-testid="operator-row"
                data-selected={index === safeIndex}
                aria-current={index === safeIndex || undefined}
                onClick={() => {
                  setSelectedIndex(index);
                  openContract(contract);
                }}
                className={cn(
                  "flex w-full items-center gap-3 px-4 py-3 text-left transition-colors hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
                  index === safeIndex && "bg-muted",
                )}
              >
                <FileText aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{fileNameOf(contract)}</span>
                  <span className="block text-xs text-muted-foreground">
                    {contract.id.slice(0, 8)} · ends {contract.end_date ?? "—"}
                  </span>
                </span>
                <StatusBadge status={contract.status} />
              </button>
            </li>
          ))}
        </ul>
      )}

      <p className="text-xs text-muted-foreground">
        Shortcuts: <kbd>j</kbd>/<kbd>k</kbd> move · <kbd>Enter</kbd> open / approve · <kbd>Esc</kbd> close
      </p>

      <Sheet
        open={openId !== null}
        onOpenChange={(open) => {
          if (!open) setOpenId(null);
        }}
      >
        <SheetContent data-testid="operator-detail-drawer" side="right" className="overflow-y-auto">
          <SheetHeader>
            <SheetTitle>{detail.data ? fileNameOf(detail.data.contract) : "Contract"}</SheetTitle>
            <SheetDescription>
              Review extracted fields, then approve to schedule reminders or reject back to review.
            </SheetDescription>
          </SheetHeader>

          {detail.isPending ? (
            <p className="text-sm text-muted-foreground">Loading contract…</p>
          ) : detail.isError || !detail.data ? (
            <p role="alert" className="text-sm text-destructive">
              Failed to load contract details.
            </p>
          ) : (
            <div className="space-y-5 px-4 pb-6">
              <div className="flex items-center gap-2">
                <StatusBadge status={detail.data.contract.status} />
                <span className="text-xs text-muted-foreground">
                  v{detail.data.contract.version} · ends {detail.data.contract.end_date ?? "—"}
                </span>
              </div>

              <section aria-label="Extracted fields" className="space-y-2">
                <h3 className="text-sm font-semibold">Extracted fields</h3>
                {detail.data.fields.map((field) => (
                  <div key={field.id} className="rounded-lg border p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium">{fieldLabel(field.field_name)}</span>
                      <ConfidenceBadge confidence={field.confidence} />
                      {field.needs_review ? (
                        <Badge variant="outline" className="bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200">
                          Needs review
                        </Badge>
                      ) : null}
                    </div>
                    <p className="mt-1 text-sm break-words">{field.value}</p>
                  </div>
                ))}
              </section>

              <section aria-label="Audit trail" data-testid="operator-audit" className="space-y-2">
                <h3 className="text-sm font-semibold">Audit trail</h3>
                {audit.isPending ? (
                  <p className="text-sm text-muted-foreground">Loading audit…</p>
                ) : audit.data && audit.data.length > 0 ? (
                  <ul className="space-y-1 text-sm">
                    {audit.data.map((entry) => (
                      <li key={entry.id} className="rounded-lg border px-3 py-2">
                        <span className="font-medium">{entry.action}</span>{" "}
                        <span className="text-muted-foreground">
                          by {entry.actor} · {entry.timestamp.slice(0, 19).replace("T", " ")}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-muted-foreground">No audit entries yet.</p>
                )}
              </section>

              <div className="flex gap-2 pt-1">
                <Button
                  type="button"
                  data-testid="operator-approve"
                  disabled={approve.isPending}
                  onClick={approveOpen}
                >
                  {approve.isPending ? "Approving…" : "Approve"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  data-testid="operator-reject"
                  disabled={reject.isPending}
                  onClick={() =>
                    reject.mutate(
                      {
                        contractId: detail.data!.contract.id,
                        version: detail.data!.contract.version,
                        reason: null,
                      },
                      { onSuccess: () => setOpenId(null) },
                    )
                  }
                >
                  {reject.isPending ? "Rejecting…" : "Reject"}
                </Button>
              </div>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
}
