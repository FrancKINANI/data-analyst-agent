import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";

export function Card({
  className = "",
  ...props
}: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={`relative rounded-2xl border border-white/[0.06] bg-gradient-to-b from-white/[0.035] to-transparent bg-surface/90 p-5 shadow-[0_1px_0_0_rgba(255,255,255,0.04)_inset,0_18px_40px_-24px_rgba(0,0,0,0.9)] backdrop-blur-sm ${className}`}
      {...props}
    />
  );
}

export function Pill({
  children,
  variant = "neutral",
}: {
  children: ReactNode;
  variant?: "neutral" | "ok" | "warn" | "bad" | "accent";
}) {
  const tones = {
    neutral: "border-white/10 bg-white/[0.03] text-muted",
    ok: "border-emerald-400/30 bg-emerald-400/10 text-emerald-300 shadow-[0_0_18px_-8px_rgba(52,211,153,0.7)]",
    warn: "border-amber-400/30 bg-amber-400/10 text-amber-300",
    bad: "border-rose-400/30 bg-rose-400/10 text-rose-300",
    accent:
      "border-sky-400/30 bg-sky-400/10 text-sky-300 shadow-[0_0_18px_-8px_rgba(56,189,248,0.7)]",
  } as const;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide ${tones[variant]}`}
    >
      {children}
    </span>
  );
}

export function Button({
  className = "",
  variant = "primary",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost";
}) {
  const tones = {
    primary:
      "bg-gradient-to-b from-sky-400 to-sky-600 text-slate-950 shadow-[0_1px_0_0_rgba(255,255,255,0.35)_inset,0_8px_24px_-10px_rgba(14,165,233,0.8)] hover:from-sky-300 hover:to-sky-500 disabled:from-slate-700 disabled:to-slate-800 disabled:text-slate-400 disabled:shadow-none",
    ghost:
      "border border-white/10 bg-white/[0.02] text-ink hover:border-white/20 hover:bg-white/[0.06] disabled:opacity-50",
  } as const;
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-all duration-200 active:translate-y-px disabled:cursor-not-allowed ${tones[variant]} ${className}`}
      {...props}
    />
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1.5 text-sm">
      <span className="font-medium text-ink">{label}</span>
      {children}
      {hint ? <span className="text-xs text-muted">{hint}</span> : null}
    </label>
  );
}

export const inputClass =
  "w-full rounded-xl border border-white/10 bg-canvas/80 px-3 py-2 text-sm text-ink outline-none transition-all placeholder:text-muted/60 focus:border-sky-400/60 focus:bg-canvas focus:shadow-[0_0_0_3px_rgba(56,189,248,0.12)]";

export function Spinner({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-3 text-sm text-muted" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-edge border-t-sky-400" />
      {label}
    </div>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <div
      className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200"
      role="alert"
    >
      <p className="font-semibold">La demande n&apos;a pas abouti</p>
      <p className="mt-1 whitespace-pre-wrap break-words">{message}</p>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-edge p-6 text-center text-sm text-muted">
      {children}
    </div>
  );
}

/** ADR-006 : un résultat partiel doit être visible, jamais silencieux. */
export function TruncatedNotice() {
  return (
    <div
      role="status"
      className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200"
    >
      <span className="font-semibold">Résultat tronqué.</span> Une requête a
      atteint le plafond de lignes : la réponse porte sur les lignes lues, pas
      sur la totalité.
    </div>
  );
}
