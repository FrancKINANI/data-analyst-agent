"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { API_DOCS_URL, getHealth } from "@/lib/api";

const NAV = [
  {
    href: "/",
    label: "Espace d'analyse",
    hint: "Dialogue et sorties de l'agent",
    icon: (
      <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4A2.5 2.5 0 0 1 3 13.5v-8Z" />
    ),
  },
  {
    href: "/drivers",
    label: "Décomposition",
    hint: "Contributions à la variation",
    icon: <path d="M4 20V10m5 10V4m5 16v-7m5 7V8" />,
  },
  {
    href: "/monitoring",
    label: "Monitoring",
    hint: "Runs, étapes et SQL exécuté",
    icon: <path d="M3 12h4l2.5 6 4-14L16 12h5" />,
  },
] as const;

const TABS = [
  { href: "/", label: "Vue d'ensemble" },
  { href: "/drivers", label: "Décomposition" },
  { href: "/monitoring", label: "Monitoring" },
] as const;

const TITLES: Record<string, string> = {
  "/": "Espace d'analyse",
  "/drivers": "Décomposition",
  "/monitoring": "Monitoring",
};

type ApiState = "checking" | "ok" | "degraded" | "down";

/** L'état affiché vient de `/api/health`, jamais d'une valeur supposée. */
function ApiStatus() {
  const [state, setState] = useState<ApiState>("checking");

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((health) => {
        if (!cancelled) {
          setState(health.database_configured ? "ok" : "degraded");
        }
      })
      .catch(() => {
        if (!cancelled) setState("down");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const tones: Record<ApiState, string> = {
    checking: "border-white/10 bg-white/[0.03] text-muted",
    ok: "border-emerald-400/20 bg-emerald-400/[0.06] text-emerald-300/90",
    degraded: "border-amber-400/20 bg-amber-400/[0.06] text-amber-300/90",
    down: "border-rose-400/20 bg-rose-400/[0.06] text-rose-300/90",
  };
  const labels: Record<ApiState, string> = {
    checking: "API…",
    ok: "API connectée",
    degraded: "API sans base",
    down: "API injoignable",
  };
  const dots: Record<ApiState, string> = {
    checking: "bg-slate-500",
    ok: "bg-emerald-400 animate-pulse",
    degraded: "bg-amber-400",
    down: "bg-rose-400",
  };

  return (
    <span
      className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] sm:flex ${tones[state]}`}
      title="État de l'API FastAPI, lu via le proxy Next.js"
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dots[state]}`} />
      {labels[state]}
    </span>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const title = TITLES[pathname] ?? TITLES["/"];

  return (
    <div className="flex min-h-screen">
      <nav
        aria-label="Navigation principale"
        className="sticky top-0 z-30 flex h-screen w-16 shrink-0 flex-col items-center gap-2 border-r border-white/[0.06] bg-gradient-to-b from-surface to-canvas py-4"
      >
        <span
          className="mb-3 flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 to-violet-500 font-mono text-sm font-bold text-slate-950 shadow-[0_0_24px_-6px_rgba(56,189,248,0.9)]"
          title="Enterprise Data Intelligence"
        >
          ED
        </span>
        {NAV.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              title={`${item.label} — ${item.hint}`}
              aria-current={active ? "page" : undefined}
              className={`relative flex h-10 w-10 items-center justify-center rounded-xl border transition-all duration-200 ${
                active
                  ? "border-sky-400/30 bg-sky-400/10 text-sky-300 shadow-[0_0_22px_-8px_rgba(56,189,248,0.8)]"
                  : "border-transparent text-muted hover:bg-white/[0.04] hover:text-ink"
              }`}
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-5 w-5"
                aria-hidden="true"
              >
                {item.icon}
              </svg>
              <span className="sr-only">{item.label}</span>
            </Link>
          );
        })}
        <a
          href={API_DOCS_URL}
          target="_blank"
          rel="noreferrer"
          title="Documentation de l'API"
          className="mt-auto flex h-10 w-10 items-center justify-center rounded-lg border border-edge font-mono text-[10px] text-muted hover:text-ink"
        >
          API
        </a>
      </nav>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center gap-3 border-b border-white/[0.06] bg-canvas/70 px-5 backdrop-blur-xl">
          <Link
            href="/"
            aria-label="Retour à l'espace d'analyse"
            className="flex h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-white/5 hover:text-ink"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="h-4 w-4"
              aria-hidden="true"
            >
              <path d="M15 18l-6-6 6-6" />
            </svg>
          </Link>
          <div className="min-w-0">
            <h1 className="truncate text-base font-semibold text-ink">{title}</h1>
            <p className="text-[11px] text-muted">
              Olist · revenu produit · données 2016 → 2018
            </p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <ApiStatus />
            <a
              href={API_DOCS_URL}
              target="_blank"
              rel="noreferrer"
              className="rounded-xl border border-white/10 bg-white/[0.02] px-3 py-1.5 text-xs text-muted transition-colors hover:border-white/20 hover:text-ink"
            >
              Documentation
            </a>
          </div>
        </header>

        <div className="flex h-12 shrink-0 items-center border-b border-white/[0.06] px-5">
          <div className="flex items-center gap-1 rounded-xl border border-white/[0.06] bg-surface/60 p-1">
            {TABS.map((tab) => {
              const active = pathname === tab.href;
              return (
                <Link
                  key={tab.href}
                  href={tab.href}
                  aria-current={active ? "page" : undefined}
                  className={`rounded-lg px-3 py-1.5 text-[11px] font-medium tracking-wide transition-all ${
                    active
                      ? "bg-white/[0.07] text-ink shadow-[0_1px_0_0_rgba(255,255,255,0.05)_inset]"
                      : "text-muted hover:bg-white/[0.03] hover:text-ink"
                  }`}
                >
                  {tab.label}
                </Link>
              );
            })}
          </div>
        </div>

        <main className="min-w-0 flex-1 px-5 py-5">{children}</main>
      </div>
    </div>
  );
}
