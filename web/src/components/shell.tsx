"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { ThemeToggle } from "@/components/theme-toggle";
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

  const dots: Record<ApiState, string> = {
    checking: "bg-muted",
    ok: "bg-ok",
    degraded: "bg-warn",
    down: "bg-bad",
  };
  const labels: Record<ApiState, string> = {
    checking: "API…",
    ok: "API connectée",
    degraded: "API sans base",
    down: "API injoignable",
  };

  return (
    <span
      className="flex h-9 w-9 items-center justify-center rounded-xl border border-ink/[0.08] bg-ink/[0.03]"
      title={`${labels[state]} — lue via le proxy Next.js`}
    >
      <span className={`h-2 w-2 rounded-full ${dots[state]}`} />
      <span className="sr-only">{labels[state]}</span>
    </span>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="flex h-screen overflow-hidden">
      <nav
        aria-label="Navigation principale"
        className="flex w-[4.25rem] shrink-0 flex-col items-center gap-2 border-r border-ink/[0.08] bg-surface/80 py-4"
      >
        <Link
          href="/"
          className="mb-4 flex h-9 w-9 items-center justify-center rounded-xl bg-ink text-canvas transition-transform hover:scale-105"
          title="Onda · analyse de données"
          aria-label="Onda, accueil"
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.9"
            strokeLinecap="round"
            className="h-[18px] w-[18px]"
            aria-hidden="true"
          >
            <path d="M3 14c2.2 0 3-5 5.2-5s3 9 5.2 9 3-9 5.2-9c.7 0 1.3.4 1.9 1.1" />
          </svg>
        </Link>
        {NAV.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              title={`${item.label} — ${item.hint}`}
              aria-current={active ? "page" : undefined}
              className={`relative flex h-10 w-10 items-center justify-center rounded-xl transition-colors duration-200 ${
                active
                  ? "bg-ink/[0.08] text-ink"
                  : "text-muted hover:bg-ink/[0.05] hover:text-ink"
              }`}
            >
              {active ? (
                <span className="absolute left-[-0.65rem] h-5 w-[2px] rounded-full bg-ink" />
              ) : null}
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-[18px] w-[18px]"
                aria-hidden="true"
              >
                {item.icon}
              </svg>
              <span className="sr-only">{item.label}</span>
            </Link>
          );
        })}

        <div className="mt-auto flex flex-col items-center gap-2">
          <ThemeToggle />
          <ApiStatus />
          <a
            href={API_DOCS_URL}
            target="_blank"
            rel="noreferrer"
            title="Documentation de l'API"
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-ink/[0.08] font-mono text-[10px] text-muted transition-colors hover:text-ink"
          >
            API
          </a>
        </div>
      </nav>

      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full w-full max-w-[1800px] flex-col p-3 sm:p-4">
          {children}
        </div>
      </main>
    </div>
  );
}
