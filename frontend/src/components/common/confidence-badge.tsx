import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

function tier(confidence: number): "high" | "medium" | "low" {
  if (confidence >= 0.9) return "high";
  if (confidence >= 0.8) return "medium";
  return "low";
}

const TIER_CLASSES = {
  high: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  medium: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
  low: "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200",
} as const;

const TIER_LABELS = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
} as const;

/** Confidence chip: icon + percent (never color alone, §8.4). */
export function ConfidenceBadge({ confidence }: { confidence: number }) {
  const level = tier(confidence);
  const Icon = level === "high" ? CheckCircle2 : level === "medium" ? AlertTriangle : XCircle;
  return (
    <span data-testid="field-confidence-badge" className="inline-flex">
      <Badge variant="outline" className={cn(TIER_CLASSES[level])}>
        <Icon aria-hidden="true" />
        {TIER_LABELS[level]} · {Math.round(confidence * 100)}%
      </Badge>
    </span>
  );
}
