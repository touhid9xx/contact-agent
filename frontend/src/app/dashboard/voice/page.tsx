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
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { usePlaceVoiceCall, useVoiceCalls } from "@/lib/hooks/use-voice";
import { ApiError } from "@/lib/api/client";
import { REMINDER_TEMPLATES, type AmdResult, type ReminderTemplate, type VoiceCall } from "@/lib/schemas/voice";
import { tenantIdSchema } from "@/lib/schemas/auth";
import { useAuthStore } from "@/lib/stores/auth-store";
import { cn } from "@/lib/utils";

const AMD_BADGE_CLASSES: Record<AmdResult, string> = {
  HUMAN: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  VOICEMAIL: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
  IVR: "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200",
  ANSWERING_MACHINE: "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200",
};

export default function VoicePage() {
  const accessToken = useAuthStore((state) => state.accessToken);
  const [contractId, setContractId] = useState("");
  const [submittedId, setSubmittedId] = useState<string | null>(null);
  const [template, setTemplate] = useState<ReminderTemplate>("T-14");
  const [lastCall, setLastCall] = useState<VoiceCall | null>(null);
  const [callError, setCallError] = useState<string | null>(null);

  const calls = useVoiceCalls(submittedId);
  const place = usePlaceVoiceCall();

  const contractIdValid = tenantIdSchema.safeParse(contractId.trim()).success;

  function onLoad(event: React.FormEvent) {
    event.preventDefault();
    if (!contractIdValid) return;
    setSubmittedId(contractId.trim());
  }

  function onPlace(event: React.FormEvent) {
    event.preventDefault();
    if (!contractIdValid || place.isPending) return;
    const targetId = contractId.trim();
    setCallError(null);
    place.mutate(
      { contractId: targetId, template },
      {
        onSuccess: (call) => {
          setLastCall(call);
          setSubmittedId(targetId);
        },
        onError: (error) => {
          setLastCall(null);
          setCallError(error instanceof ApiError ? error.message : "Voice call failed");
        },
      },
    );
  }

  const items = calls.data?.items ?? [];

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Voice calls</h1>

      <form onSubmit={onLoad} className="flex flex-wrap items-end gap-2">
        <div className="min-w-64 flex-1 space-y-1.5">
          <Label htmlFor="voice-contract-id">Contract ID</Label>
          <Input
            id="voice-contract-id"
            data-testid="voice-contract-id"
            value={contractId}
            onChange={(event) => setContractId(event.target.value)}
            placeholder="00000000-0000-0000-0000-000000000000"
          />
        </div>
        <Button type="submit" variant="outline" data-testid="voice-load" disabled={!contractIdValid}>
          Load calls
        </Button>
      </form>

      <form onSubmit={onPlace} className="flex flex-wrap items-end gap-2">
        <div className="space-y-1.5">
          <Label htmlFor="voice-template">Template</Label>
          <select
            id="voice-template"
            data-testid="voice-template"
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
          data-testid="voice-place"
          disabled={!contractIdValid || place.isPending || !accessToken}
        >
          {place.isPending ? "Calling…" : "Place voice call"}
        </Button>
        <p className="text-xs text-muted-foreground">
          Requires active voice consent. TCPA guards (consent, DNC, calling window) are enforced
          server-side.
        </p>
      </form>

      <div aria-live="polite">
        {lastCall ? (
          <p data-testid="voice-result" className="text-sm text-muted-foreground">
            Call placed · {lastCall.call_id} · AMD {lastCall.amd_result} · duration{" "}
            {lastCall.duration_seconds}s
          </p>
        ) : null}
      </div>
      {callError ? (
        <p role="alert" data-testid="voice-error" className="text-sm text-destructive">
          {callError}
        </p>
      ) : null}

      {!accessToken ? (
        <p className="text-sm text-muted-foreground">
          <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
            Sign in
          </Link>{" "}
          to view voice calls.
        </p>
      ) : submittedId === null ? (
        <p data-testid="voice-hint" className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">
          Enter a contract ID and load its voice calls.
        </p>
      ) : calls.isPending ? (
        <p className="text-sm text-muted-foreground">Loading voice calls…</p>
      ) : calls.isError ? (
        <p role="alert" className="text-sm text-destructive">
          Failed to load voice calls.
        </p>
      ) : items.length === 0 ? (
        <p className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">
          No voice calls for this contract yet.
        </p>
      ) : (
        <div data-testid="voice-calls-table" className="overflow-hidden rounded-xl border bg-card">
          <Table>
            <TableCaption className="sr-only">
              Voice call history for contract {submittedId}
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">Call ID</TableHead>
                <TableHead scope="col">AMD result</TableHead>
                <TableHead scope="col">TTS used</TableHead>
                <TableHead scope="col">Duration</TableHead>
                <TableHead scope="col">DNC checked</TableHead>
                <TableHead scope="col">Consent checked</TableHead>
                <TableHead scope="col">Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((call) => (
                <TableRow key={call.id}>
                  <TableCell>{call.call_id}</TableCell>
                  <TableCell>
                    <Badge variant="outline" className={cn(AMD_BADGE_CLASSES[call.amd_result])}>
                      {call.amd_result}
                    </Badge>
                  </TableCell>
                  <TableCell>{call.tts_used ? "Yes" : "No"}</TableCell>
                  <TableCell>{call.duration_seconds}s</TableCell>
                  <TableCell>{call.dnc_checked ? "Yes" : "No"}</TableCell>
                  <TableCell>{call.consent_checked ? "Yes" : "No"}</TableCell>
                  <TableCell>{call.created_at.slice(0, 16).replace("T", " ")}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
}
