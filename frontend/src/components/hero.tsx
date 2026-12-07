"use client";

import { motion } from "framer-motion";
import { AlarmClockCheck, FileSearch, MailCheck, ShieldCheck } from "lucide-react";
import Link from "next/link";

const FEATURES = [
  { icon: FileSearch, label: "Confidence-scored extraction" },
  { icon: ShieldCheck, label: "Human review below 0.8" },
  { icon: MailCheck, label: "Email · SMS · Voice reminders" },
  { icon: AlarmClockCheck, label: "14-day escalation to operators" },
] as const;

export function Hero() {
  return (
    <motion.section
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, ease: "easeOut" }}
      className="relative mx-auto flex w-full max-w-6xl flex-1 flex-col items-center justify-center px-4 py-20 text-center sm:px-6"
    >
      <div className="rounded-3xl border border-indigo-900/10 bg-white/60 p-8 shadow-2xl backdrop-blur-xl sm:p-12 dark:border-white/20 dark:bg-white/10">
        <p className="text-xs font-semibold tracking-[0.2em] text-indigo-600 uppercase dark:text-indigo-200">
          Contract lifecycle automation
        </p>
        <h1 className="mt-4 text-4xl font-bold tracking-tight text-balance sm:text-5xl">
          Contract expiries, caught before they cost you.
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-base text-indigo-900/80 sm:text-lg dark:text-indigo-100/90">
          Upload a contract and every key field is extracted with a confidence score.
          Anything uncertain goes to human review first — then reminders fire at T-60,
          T-30, and T-14 days on the channel most likely to reach your customer.
        </p>
        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <Link
            href="/login"
            className="inline-flex h-11 items-center rounded-xl bg-indigo-600 px-6 text-sm font-semibold text-white shadow-lg transition hover:bg-indigo-500 focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:outline-none dark:bg-white dark:text-indigo-700 dark:hover:bg-indigo-50"
          >
            Sign in
          </Link>
          <Link
            href="/dashboard"
            className="inline-flex h-11 items-center rounded-xl border border-indigo-900/20 bg-white/40 px-6 text-sm font-semibold text-indigo-900 backdrop-blur transition hover:bg-white/70 focus-visible:ring-2 focus-visible:ring-indigo-400 focus-visible:outline-none dark:border-white/40 dark:bg-white/10 dark:text-white dark:hover:bg-white/20"
          >
            Open the dashboard
          </Link>
        </div>
        <ul className="mt-10 flex flex-wrap items-center justify-center gap-2" aria-label="Key features">
          {FEATURES.map(({ icon: Icon, label }) => (
            <li
              key={label}
              className="inline-flex items-center gap-1.5 rounded-full border border-indigo-900/10 bg-white/50 px-3 py-1 text-xs font-medium text-indigo-900 backdrop-blur dark:border-white/20 dark:bg-white/10 dark:text-indigo-50"
            >
              <Icon aria-hidden="true" className="size-3.5" />
              {label}
            </li>
          ))}
        </ul>
      </div>
    </motion.section>
  );
}
