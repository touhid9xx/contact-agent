"use client";

import {
  BellRing,
  Bot,
  ClipboardCheck,
  FileText,
  LayoutDashboard,
  LogOut,
  PhoneCall,
  Siren,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, type ReactNode } from "react";

import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/lib/hooks/use-auth";
import { cn } from "@/lib/utils";

interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
}

/** Sidebar destinations ship across F3–F11; links are live route targets. */
const NAV_ITEMS: NavItem[] = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard },
  { label: "Contracts", href: "/dashboard/contracts", icon: FileText },
  { label: "Review queue", href: "/dashboard/review", icon: ClipboardCheck },
  { label: "Notifications", href: "/dashboard/notifications", icon: BellRing },
  { label: "Voice calls", href: "/dashboard/voice", icon: PhoneCall },
  { label: "Escalations", href: "/dashboard/escalations", icon: Siren },
  { label: "Agent decisions", href: "/dashboard/agent", icon: Bot },
];

function DashboardNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Dashboard" className="flex-1 space-y-1 p-3">
      {NAV_ITEMS.map(({ label, href, icon: Icon }) => {
        const isActive = href === "/dashboard" ? pathname === href : pathname.startsWith(href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={isActive ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              "hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
              isActive ? "bg-muted text-foreground" : "text-muted-foreground",
            )}
          >
            <Icon aria-hidden="true" className="size-4" />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

export default function DashboardLayout({ children }: Readonly<{ children: ReactNode }>) {
  const { user, signOut } = useAuth();

  return (
    <div data-testid="dashboard-shell" className="flex min-h-screen bg-background">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r bg-card md:flex">
        <div className="flex items-center gap-2 border-b px-5 py-4">
          <span className="inline-flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <FileText aria-hidden="true" className="size-4" />
          </span>
          <span className="text-sm font-semibold tracking-tight">Contract Agent</span>
        </div>
        <Suspense fallback={<nav aria-label="Dashboard" className="flex-1 p-3" />}>
          <DashboardNav />
        </Suspense>
        <p className="border-t px-5 py-3 text-xs text-muted-foreground">
          Signed in as {user?.email ?? "…"}
        </p>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b px-4 py-3 sm:px-6">
          <span className="inline-flex items-center gap-2 text-sm font-semibold md:hidden">
            <FileText aria-hidden="true" className="size-4" />
            Contract Agent
          </span>
          <span className="hidden text-sm text-muted-foreground md:inline">
            {user ? user.email : "Loading session…"}
          </span>
          <div className="flex items-center gap-1.5">
            <ThemeToggle testId="mode-toggle" />
            <Button
              type="button"
              variant="outline"
              size="sm"
              data-testid="logout-button"
              onClick={() => void signOut()}
            >
              <LogOut aria-hidden="true" />
              Log out
            </Button>
          </div>
        </header>
        <main className="flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
