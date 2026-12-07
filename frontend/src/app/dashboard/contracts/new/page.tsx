"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { FileUp, X } from "lucide-react";
import { useState } from "react";
import { useDropzone, type FileRejection } from "react-dropzone";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ingestSchema, type IngestFormValues } from "@/lib/schemas/contracts";
import { cn } from "@/lib/utils";

const MAX_PDF_BYTES = 10 * 1024 * 1024;

export default function NewContractPage() {
  const [file, setFile] = useState<File | null>(null);
  const [rejection, setRejection] = useState<FileRejection | null>(null);
  const [submittedName, setSubmittedName] = useState<string | null>(null);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: { "application/pdf": [".pdf"] },
    maxFiles: 1,
    maxSize: MAX_PDF_BYTES,
    multiple: false,
    onDrop: (accepted, rejections) => {
      setFile(accepted[0] ?? null);
      setRejection(rejections[0] ?? null);
      setSubmittedName(null);
    },
  });

  const uploadMutation = useMutation({
    mutationFn: async (selected: File) => {
      await new Promise((resolve) => setTimeout(resolve, 300));
      return { fileName: selected.name };
    },
    onSuccess: (result) => {
      setSubmittedName(result.fileName);
      toast.success("Contract received (mock upload)");
    },
  });

  const ingestMutation = useMutation({
    mutationFn: async (values: IngestFormValues) => {
      await new Promise((resolve) => setTimeout(resolve, 300));
      return values.contractReference;
    },
    onSuccess: (reference) => {
      toast.success(`Ingested ${reference} (mock)`);
    },
  });

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<IngestFormValues>({
    resolver: zodResolver(ingestSchema),
    defaultValues: { tenantId: "", contractReference: "", startDate: "", endDate: "" },
  });

  const onIngest = (values: IngestFormValues) => {
    ingestMutation.mutate(values);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">New contract</h1>

      <Card>
        <CardHeader>
          <CardTitle>Upload contract PDF</CardTitle>
          <CardDescription>
            Extraction runs automatically after upload (backend stage B5); low-confidence
            fields will wait for human review.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            {...getRootProps()}
            data-testid="contracts-upload-dropzone"
            className={cn(
              "grid cursor-pointer place-items-center gap-2 rounded-xl border-2 border-dashed px-4 py-10 text-center transition-colors",
              "hover:border-primary/60 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
              isDragActive ? "border-primary bg-primary/5" : "border-muted-foreground/30",
            )}
          >
            <input {...getInputProps()} />
            <FileUp aria-hidden="true" className="size-8 text-muted-foreground" />
            <p className="font-medium">
              {isDragActive ? "Drop the PDF here" : "Drag a PDF here, or click to browse"}
            </p>
            <p className="text-sm text-muted-foreground">PDF only · max 10 MB · one file</p>
          </div>

          {rejection ? (
            <p role="alert" className="text-sm text-destructive">
              {rejection.errors[0]?.message ?? "File rejected."}
            </p>
          ) : null}

          {file ? (
            <div className="flex items-center justify-between rounded-lg border px-3 py-2 text-sm">
              <span>
                <span className="font-medium">{file.name}</span>{" "}
                <span className="text-muted-foreground">
                  ({(file.size / 1024).toFixed(1)} KB)
                </span>
              </span>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Remove selected file"
                onClick={() => {
                  setFile(null);
                  setSubmittedName(null);
                }}
              >
                <X aria-hidden="true" />
              </Button>
            </div>
          ) : null}

          <Button
            type="button"
            data-testid="contracts-upload-submit"
            disabled={!file || uploadMutation.isPending}
            onClick={() => {
              if (file) uploadMutation.mutate(file);
            }}
          >
            {uploadMutation.isPending ? "Uploading…" : "Upload contract"}
          </Button>

          {submittedName ? (
            <p data-testid="contracts-upload-success" role="status" className="text-sm text-emerald-600 dark:text-emerald-400">
              Received {submittedName}. It will appear in the contracts list once the real
              upload API lands (B4).
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Or ingest from your system</CardTitle>
          <CardDescription>
            Register contract metadata without a PDF (JSON ingest, backend stage B4).
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onIngest)} noValidate className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="ingest-tenant">Tenant ID</Label>
              <Input
                id="ingest-tenant"
                data-testid="contracts-ingest-tenant"
                placeholder="11111111-1111-1111-1111-111111111111"
                aria-invalid={Boolean(errors.tenantId)}
                {...register("tenantId")}
              />
              {errors.tenantId ? (
                <p role="alert" className="text-sm text-destructive">
                  {errors.tenantId.message}
                </p>
              ) : null}
            </div>
            <div className="space-y-2">
              <Label htmlFor="ingest-reference">Contract reference</Label>
              <Input
                id="ingest-reference"
                data-testid="contracts-ingest-reference"
                placeholder="EXT-2026-001"
                aria-invalid={Boolean(errors.contractReference)}
                {...register("contractReference")}
              />
              {errors.contractReference ? (
                <p role="alert" className="text-sm text-destructive">
                  {errors.contractReference.message}
                </p>
              ) : null}
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="ingest-start">Start date</Label>
                <Input id="ingest-start" type="date" {...register("startDate")} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="ingest-end">End date</Label>
                <Input
                  id="ingest-end"
                  type="date"
                  aria-invalid={Boolean(errors.endDate)}
                  {...register("endDate")}
                />
                {errors.endDate ? (
                  <p role="alert" className="text-sm text-destructive">
                    {errors.endDate.message}
                  </p>
                ) : null}
              </div>
            </div>
            <Button type="submit" data-testid="contracts-ingest-submit" disabled={ingestMutation.isPending}>
              {ingestMutation.isPending ? "Ingesting…" : "Ingest contract"}
            </Button>
            {ingestMutation.isSuccess ? (
              <p data-testid="contracts-ingest-success" role="status" className="text-sm text-emerald-600 dark:text-emerald-400">
                Ingested {ingestMutation.data} (mock).
              </p>
            ) : null}
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
