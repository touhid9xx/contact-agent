"use client";

import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { useDashboardKpis } from "@/lib/hooks/use-dashboard";
import { useAuthStore } from "@/lib/stores/auth-store";

interface KpiCard {
  testId: string;
  label: string;
  value: string;
  hint: string;
}

function toChartData(counts: Record<string, number>): { name: string; count: number }[] {
  return Object.entries(counts)
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count);
}

export default function DashboardPage() {
  const accessToken = useAuthStore((state) => state.accessToken);
  const { data, isPending, isError } = useDashboardKpis();

  const contractsTotal = data
    ? Object.values(data.contracts_by_status).reduce((sum, n) => sum + n, 0)
    : 0;
  const llmPct =
    data && data.agent_decisions_total > 0
      ? Math.round((data.agent_decisions_llm / data.agent_decisions_total) * 100)
      : 0;

  const cards: KpiCard[] = data
    ? [
        {
          testId: "dashboard-kpi-total",
          label: "Total contracts",
          value: String(contractsTotal),
          hint: "Across all statuses",
        },
        {
          testId: "dashboard-kpi-review",
          label: "Fields needing review",
          value: String(data.fields_needs_review),
          hint: "Below the 0.8 confidence threshold",
        },
        {
          testId: "dashboard-kpi-escalations",
          label: "Open escalations",
          value: String(data.escalations_by_status["open"] ?? 0),
          hint: `${data.escalations_by_status["resolved"] ?? 0} resolved all-time`,
        },
        {
          testId: "dashboard-kpi-agent",
          label: "Agent LLM decisions",
          value:
            data.agent_decisions_total > 0
              ? `${data.agent_decisions_llm} (${llmPct}%)`
              : "—",
          hint: `${data.agent_decisions_fallback} fell back to the rule-based policy`,
        },
      ]
    : [];

  const contractsChart = data ? toChartData(data.contracts_by_status) : [];
  const notificationsChart = data ? toChartData(data.notifications_by_channel) : [];

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>

      {!accessToken ? (
        <p className="text-sm text-muted-foreground">
          <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
            Sign in
          </Link>{" "}
          to view dashboard KPIs.
        </p>
      ) : isPending ? (
        <p className="text-sm text-muted-foreground">Loading dashboard…</p>
      ) : isError || !data ? (
        <p role="alert" className="text-sm text-destructive">
          Failed to load dashboard KPIs.
        </p>
      ) : (
        <>
          <div data-testid="dashboard-kpis" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {cards.map((card) => (
              <div
                key={card.testId}
                data-testid={card.testId}
                className="rounded-xl border bg-card p-4"
              >
                <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
                  {card.label}
                </p>
                <p className="mt-1 text-xl font-semibold">{card.value}</p>
                <p className="text-xs text-muted-foreground">{card.hint}</p>
              </div>
            ))}
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <div
              data-testid="dashboard-contracts-chart"
              className="h-64 w-full rounded-xl border bg-card p-3"
            >
              <p className="pb-2 text-sm font-medium">Contracts by status</p>
              <ResponsiveContainer width="100%" height="88%">
                <BarChart data={contractsChart} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                    tickLine={false}
                    axisLine={{ stroke: "var(--border)" }}
                  />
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
                      borderRadius: 8,
                    }}
                  />
                  <Bar dataKey="count" name="Contracts" fill="var(--chart-1)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div
              data-testid="dashboard-notifications-chart"
              className="h-64 w-full rounded-xl border bg-card p-3"
            >
              <p className="pb-2 text-sm font-medium">Notifications by channel</p>
              <ResponsiveContainer width="100%" height="88%">
                <BarChart
                  data={notificationsChart}
                  margin={{ top: 8, right: 12, bottom: 0, left: 0 }}
                >
                  <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                    tickLine={false}
                    axisLine={{ stroke: "var(--border)" }}
                  />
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
                      borderRadius: 8,
                    }}
                  />
                  <Bar dataKey="count" name="Notifications" fill="var(--chart-2)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <ul data-testid="dashboard-breakdown" className="space-y-1 text-sm text-muted-foreground">
            <li>
              Sent notifications: {data.notifications_by_status["sent"] ?? 0} · Failed:{" "}
              {data.notifications_by_status["failed"] ?? 0} · Skipped:{" "}
              {data.notifications_by_status["skipped"] ?? 0}
            </li>
            <li>
              Escalations resolved: {data.escalations_by_status["resolved"] ?? 0} · Agent fallback
              decisions: {data.agent_decisions_fallback}
            </li>
            <li>
              Voice calls — HUMAN: {data.voice_calls_by_amd["HUMAN"] ?? 0} · VOICEMAIL:{" "}
              {data.voice_calls_by_amd["VOICEMAIL"] ?? 0} · IVR:{" "}
              {data.voice_calls_by_amd["IVR"] ?? 0}
            </li>
          </ul>
        </>
      )}
    </div>
  );
}
