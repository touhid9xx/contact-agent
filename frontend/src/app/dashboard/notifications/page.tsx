"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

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
import { useDailyStats, useNotifications, useResendNotification } from "@/lib/hooks/use-notifications";
import {
  NOTIFICATION_STATUSES,
  STATUS_LABELS,
  parseStatusFilter,
  type Notification,
  type NotificationStatus,
} from "@/lib/schemas/notifications";
import { useAuthStore } from "@/lib/stores/auth-store";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 10;

const STATUS_BADGE_CLASSES: Record<NotificationStatus, string> = {
  scheduled: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200",
  sent: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  failed: "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200",
  skipped: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
};

function NotificationsExplorer() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const accessToken = useAuthStore((state) => state.accessToken);
  const status = parseStatusFilter(searchParams.get("status"));
  const [page, setPage] = useState(1);
  const [resendTarget, setResendTarget] = useState<Notification | null>(null);

  // Reset to page 1 when the filter changes (adjust-state-during-render
  // pattern; see escalations page).
  const [prevStatus, setPrevStatus] = useState(status);
  if (status !== prevStatus) {
    setPrevStatus(status);
    setPage(1);
  }

  const { data, isPending, isError } = useNotifications(status, page, PAGE_SIZE);
  const stats = useDailyStats(30);
  const resend = useResendNotification();

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const chartData = (stats.data ?? []).map((row) => ({
    date: row.date.slice(5),
    sent: row.sent,
    failed: row.failed,
  }));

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

  function confirmResend() {
    if (!resendTarget) return;
    const targetId = resendTarget.id;
    resend.mutate(targetId, {
      onSuccess: () => setResendTarget(null),
    });
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Notifications</h1>

      <div data-testid="notifications-trend-chart" className="h-64 w-full rounded-xl border bg-card p-3">
        {stats.isPending ? (
          <p className="text-sm text-muted-foreground">Loading trend…</p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="date" tick={{ fill: "var(--muted-foreground)", fontSize: 11 }} tickLine={false} axisLine={{ stroke: "var(--border)" }} />
              <YAxis
                allowDecimals={false}
                tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: "var(--border)" }}
                width={28}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "var(--popover)",
                  borderColor: "var(--border)",
                  color: "var(--popover-foreground)",
                  borderRadius: 8,
                }}
              />
              <Area type="monotone" dataKey="sent" name="Sent" stroke="var(--chart-2)" fill="var(--chart-2)" fillOpacity={0.25} strokeWidth={2} />
              <Area type="monotone" dataKey="failed" name="Failed" stroke="var(--destructive)" fill="var(--destructive)" fillOpacity={0.18} strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>

      <div className="flex items-center gap-2">
        <Label htmlFor="notifications-filter-status">Status</Label>
        <select
          id="notifications-filter-status"
          data-testid="notifications-filter-status"
          value={status}
          onChange={(event) => onStatusChange(event.target.value)}
          className="h-9 rounded-lg border border-input bg-background px-2 text-sm shadow-xs focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <option value="all">All statuses</option>
          {NOTIFICATION_STATUSES.map((option) => (
            <option key={option} value={option}>
              {STATUS_LABELS[option]}
            </option>
          ))}
        </select>
      </div>

      {!accessToken ? (
        <p className="text-sm text-muted-foreground">
          <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
            Sign in
          </Link>{" "}
          to view notifications.
        </p>
      ) : isPending ? (
        <p className="text-sm text-muted-foreground">Loading notifications…</p>
      ) : isError ? (
        <p role="alert" className="text-sm text-destructive">
          Failed to load notifications.
        </p>
      ) : items.length === 0 ? (
        <p className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">
          No notifications with this status yet.
        </p>
      ) : (
        <div data-testid="notifications-table" className="space-y-3">
          <div className="overflow-hidden rounded-xl border bg-card">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Contract</TableHead>
                  <TableHead>Channel</TableHead>
                  <TableHead>Scheduled</TableHead>
                  <TableHead>Sent</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((notification) => (
                  <TableRow key={notification.id}>
                    <TableCell>
                      <Link
                        href={`/dashboard/contracts/${notification.contract_id}`}
                        className="font-medium text-primary underline-offset-4 hover:underline"
                      >
                        {notification.contract_id.slice(0, 8)}
                      </Link>
                      <div className="text-xs text-muted-foreground">{notification.template}</div>
                    </TableCell>
                    <TableCell className="capitalize">{notification.channel}</TableCell>
                    <TableCell>{notification.scheduled_date}</TableCell>
                    <TableCell>{notification.sent_at ? notification.sent_at.slice(0, 16).replace("T", " ") : "—"}</TableCell>
                    <TableCell>
                      <Badge variant="outline" className={cn(STATUS_BADGE_CLASSES[notification.status])}>
                        {STATUS_LABELS[notification.status]}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      {notification.status === "failed" || notification.status === "skipped" ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          data-testid="notification-resend"
                          onClick={() => setResendTarget(notification)}
                        >
                          Resend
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
              Page {safePage} of {totalPages} · {total} notifications
            </p>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-testid="notifications-prev"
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
                data-testid="notifications-next"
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
        open={resendTarget !== null}
        onOpenChange={(open) => {
          if (!open) setResendTarget(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Resend notification?</AlertDialogTitle>
            <AlertDialogDescription>
              This sends the {resendTarget?.channel} reminder ({resendTarget?.template}) for
              contract {resendTarget?.contract_id.slice(0, 8)} again.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <Button
              type="button"
              data-testid="notification-resend-confirm"
              disabled={resend.isPending}
              onClick={confirmResend}
            >
              {resend.isPending ? "Sending…" : "Resend"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

export default function NotificationsPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted-foreground">Loading notifications…</p>}>
      <NotificationsExplorer />
    </Suspense>
  );
}
