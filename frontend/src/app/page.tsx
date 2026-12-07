import { FileText } from "lucide-react";

import { Hero } from "@/components/hero";
import { ThemeToggle } from "@/components/theme-toggle";

export default function HomePage() {
  return (
    <main
      data-testid="hero"
      className="relative flex min-h-screen flex-col overflow-hidden bg-indigo-50 text-indigo-950 transition-colors dark:bg-indigo-950 dark:text-white"
    >
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-linear-to-br from-indigo-200 via-violet-200 to-fuchsia-200 dark:from-indigo-700 dark:via-violet-800 dark:to-fuchsia-600"
      />
      <div
        aria-hidden="true"
        className="absolute -top-32 -left-32 size-96 rounded-full bg-fuchsia-300/40 blur-3xl dark:bg-fuchsia-400/30"
      />
      <div
        aria-hidden="true"
        className="absolute -right-32 -bottom-32 size-96 rounded-full bg-sky-300/40 blur-3xl dark:bg-sky-400/30"
      />
      <header className="relative z-10 flex items-center justify-between px-4 py-4 sm:px-6">
        <span className="inline-flex items-center gap-2 text-sm font-semibold tracking-tight">
          <span className="inline-flex size-8 items-center justify-center rounded-lg border border-indigo-900/10 bg-white/50 backdrop-blur dark:border-white/25 dark:bg-white/15">
            <FileText aria-hidden="true" className="size-4" />
          </span>
          Contract Agent
        </span>
        <ThemeToggle />
      </header>
      <div className="relative z-10 flex flex-1 flex-col">
        <Hero />
      </div>
    </main>
  );
}
