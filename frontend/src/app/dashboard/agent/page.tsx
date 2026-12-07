"use client";

import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAgentDecisions, useDecideChannel } from "@/lib/hooks/use-agent";
import {
  AGENT_OUTCOME_LABELS,
  REMINDER_TEMPLATES,
  type AgentDecision,
  type ReminderTemplate,
} from "@/lib/schemas/agent";
import { tenantIdSchema } from "@/lib/schemas/auth";
import { useAuthStore } from "@/lib/stores/auth-store";
import { cn } from "@/lib/utils";

const LIST_LIMIT = 100;

const CHANNEL_BADGE_CLASSES: Record<AgentDecision["chosen_channel"], string> = {
  email: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200",
  sms: "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-200",
  voice: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
};

const OUTCOME_BADGE_CLASSES: Record<AgentDecision["outcome"], string> = {
  llm: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  fallback: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
};

export default function AgentPage() {
  const accessToken = useAuthStore((state) => state.accessToken);
  const { data, isPending, isError } = useAgentDecisions(LIST_LIMIT);
  const decide = useDecideChannel();

  const [contractId, setContractId] = useState("");
  const [template, setTemplate] = useState<ReminderTemplate>("T-14");
  const [lastDecision, setLastDecision] = useState<AgentDecision | null>(null);

  const items = data?.items ?? [];
  const llmCount = items.filter((item) => item.outcome === "llm").length;
  const fallbackCount = items.length - llmCount;
  const llmPct = items.length > 0 ? Math.round((llmCount / items.length) * 100) : 0;
  const contractIdValid = tenantIdSchema.safeParse(contractId.trim()).success;

  function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!contractIdValid || decide.isPending) return;
    decide.mutate(
      { contractId: contractId.trim(), template },
      { onSuccess: (decision) => setLastDecision(decision) },
    );
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Agent decisions</h1>

      <div data-testid="agent-summary" className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl border bg-card p-4">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            Decisions (latest {LIST_LIMIT})
          </p>
          <p className="mt-1 text-xl font-semibold">{items.length}</p>
          <p className="text-xs text-muted-foreground">Persisted AgentDecision rows</p>
        </div>
        <div className="rounded-xl border bg-card p-4">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            LLM outcome
          </p>
          <p className="mt-1 text-xl font-semibold">
            {llmCount} ({llmPct}%)
          </p>
          <p className="text-xs text-muted-foreground">Model chose a consented channel</p>
        </div>
        <div className="rounded-xl border bg-card p-4">
          <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
            Fallback outcome
          </p>
          <p className="mt-1 text-xl font-semibold">{fallbackCount}</p>
          <p className="text-xs text-muted-foreground">Deterministic rule after LLM failure</p>
        </div>
      </div>

      <form
        onSubmit={onSubmit}
        className="flex flex-wrap items-end gap-2 rounded-xl border bg-card p-4"
      >
        <div className="min-w-64 flex-1 space-y-1.5">
          <Label htmlFor="agent-decide-contract">Contract ID</Label>
          <Input
            id="agent-decide-contract"
            data-testid="agent-decide-contract"
            value={contractId}
            onChange={(event) => setContractId(event.target.value)}
            placeholder="00000000-0000-0000-0000-000000000000"
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="agent-decide-template">Template</Label>
          <select
            id="agent-decide-template"
            data-testid="agent-decide-template"
            value={template}
            onChange={(event) => setTemplate(event.target.value as ReminderTemplate)}
            className="h-9 rounded-lg border border-input bg-background px-2 text-sm shadow-xs focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            {REMINDER_TEMPLATES.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </div>
        <Button
          type="submit"
          data-testid="agent-decide-submit"
          disabled={!contractIdValid || decide.isPending || !accessToken}
        >
          {decide.isPending ? "Deciding…" : "Run decision"}
        </Button>
      </form>

      {lastDecision ? (
        <p data-testid="agent-decide-result" className="text-sm text-muted-foreground">
          Channel: {lastDecision.chosen_channel} · Outcome: {lastDecision.outcome} · Prompt:{" "}
          {lastDecision.prompt_version} · Model: {lastDecision.llm_model}
        </p>
      ) : null}

      {!accessToken ? (
        <p className="text-sm text-muted-foreground">
          <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
            Sign in
          </Link>{" "}
          to view agent decisions.
        </p>
      ) : isPending ? (
        <p className="text-sm text-muted-foreground">Loading agent decisions…</p>
      ) : isError ? (
        <p role="alert" className="text-sm text-destructive">
          Failed to load agent decisions.
        </p>
      ) : items.length === 0 ? (
        <p className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">
          No agent decisions yet. Run one above.
        </p>
      ) : (
        <div data-testid="agent-decisions-table" className="overflow-hidden rounded-xl border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Contract</TableHead>
                <TableHead>Channel</TableHead>
                <TableHead>Outcome</TableHead>
                <TableHead>Prompt</TableHead>
                <TableHead>Model</TableHead>
                <TableHead>Reasoning</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((decision) => (
                <TableRow key={decision.id}>
                  <TableCell>
                    <Link
                      href={`/dashboard/contracts/${decision.contract_id}`}
                      className="font-medium text-primary underline-offset-4 hover:underline"
                    >
                      {decision.contract_id.slice(0, 8)}
                    </Link>
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={cn(CHANNEL_BADGE_CLASSES[decision.chosen_channel])}
                    >
                      {decision.chosen_channel}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={cn(OUTCOME_BADGE_CLASSES[decision.outcome])}
                    >
                      {AGENT_OUTCOME_LABELS[decision.outcome]}
                    </Badge>
                  </TableCell>
                  <TableCell>{decision.prompt_version}</TableCell>
                  <TableCell>{decision.llm_model}</TableCell>
                  <TableCell className="max-w-xs">
                    <span className="block truncate" title={decision.reasoning}>
                      {decision.reasoning}
                    </span>
                  </TableCell>
                  <TableCell>{decision.created_at.slice(0, 16).replace("T", " ")}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
