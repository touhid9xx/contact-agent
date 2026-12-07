import { Badge } from "@/components/ui/badge";
import { STATUS_LABELS, type ContractStatus } from "@/lib/schemas/contracts";
import { cn } from "@/lib/utils";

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

export function StatusBadge({ status }: { status: ContractStatus }) {
  return (
    <Badge variant="outline" className={cn(STATUS_BADGE_CLASSES[status])}>
      {STATUS_LABELS[status]}
    </Badge>
  );
}
