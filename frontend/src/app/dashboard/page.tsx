export default function DashboardPage() {
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
      <p className="max-w-2xl text-sm text-muted-foreground">
        You are signed in. KPI cards and charts arrive with the dashboard stage (F11);
        contracts, the review queue, notifications, escalations, and agent decisions
        land in their own stages via the sidebar.
      </p>
    </div>
  );
}
