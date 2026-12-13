"use client";

import { useEffect, useSyncExternalStore } from "react";

export type ThemeMode = "system" | "light" | "dark";

const STORAGE_KEY = "onda-theme";
const ORDER: ThemeMode[] = ["system", "light", "dark"];

const LABELS: Record<ThemeMode, string> = {
  system: "Thème système",
  light: "Thème clair",
  dark: "Thème sombre",
};

const listeners = new Set<() => void>();

function readMode(): ThemeMode {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    return stored === "light" || stored === "dark" ? stored : "system";
  } catch {
    return "system";
  }
}

function resolve(mode: ThemeMode): "light" | "dark" {
  if (mode !== "system") return mode;
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function apply(mode: ThemeMode) {
  document.documentElement.dataset.theme = resolve(mode);
}

function subscribe(onChange: () => void) {
  const query = window.matchMedia("(prefers-color-scheme: dark)");
  listeners.add(onChange);
  query.addEventListener("change", onChange);
  return () => {
    listeners.delete(onChange);
    query.removeEventListener("change", onChange);
  };
}

function setMode(mode: ThemeMode) {
  try {
    window.localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    // Stockage indisponible : le thème s'applique quand même pour la session.
  }
  apply(mode);
  for (const listener of listeners) listener();
}

export function ThemeToggle() {
  const mode = useSyncExternalStore<ThemeMode>(
    subscribe,
    readMode,
    () => "system",
  );

  useEffect(() => {
    apply(mode);
  }, [mode]);

  const next = ORDER[(ORDER.indexOf(mode) + 1) % ORDER.length];

  return (
    <button
      type="button"
      onClick={() => setMode(next)}
      title={`${LABELS[mode]} · passer à « ${LABELS[next].toLowerCase()} »`}
      aria-label={`${LABELS[mode]}, changer de thème`}
      className="flex h-9 w-9 items-center justify-center rounded-xl border border-ink/[0.08] bg-ink/[0.02] text-muted transition-colors hover:bg-ink/[0.05] hover:text-ink"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="h-[17px] w-[17px]"
        aria-hidden="true"
      >
        {mode === "light" ? (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </>
        ) : mode === "dark" ? (
          <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />
        ) : (
          <>
            <circle cx="12" cy="12" r="8" />
            <path
              d="M12 4a8 8 0 0 1 0 16Z"
              fill="currentColor"
              opacity="0.55"
            />
          </>
        )}
      </svg>
    </button>
  );
}
