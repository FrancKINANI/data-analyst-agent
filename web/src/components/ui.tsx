import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";

export function PageHeading({
  title,
  hint,
  actions,
}: {
  title: string;
  hint?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3 px-1">
      <div>
        <h1 className="text-[15px] font-medium text-ink">{title}</h1>
        {hint ? <p className="text-[11px] text-muted">{hint}</p> : null}
      </div>
      {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function Card({
  className = "",
  ...props
}: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={`relative rounded-xl border border-ink/[0.09] bg-surface/80 p-4 shadow-[var(--shadow-card)] ${className}`}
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
    neutral: "border-ink/10 bg-ink/[0.04] text-muted",
    ok: "border-ok/25 bg-ok/[0.08] text-ok",
    warn: "border-warn/25 bg-warn/[0.08] text-warn",
    bad: "border-bad/25 bg-bad/[0.08] text-bad",
    accent: "border-accent/25 bg-accent/[0.08] text-accent",
  } as const;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10.5px] font-medium tracking-wide ${tones[variant]}`}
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
      "bg-ink text-canvas hover:opacity-90 disabled:bg-ink/10 disabled:text-muted",
    ghost:
      "border border-ink/10 bg-ink/[0.03] text-ink hover:border-ink/20 hover:bg-ink/[0.07] disabled:opacity-50",
  } as const;
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-[12.5px] font-medium transition-all duration-200 active:translate-y-px disabled:cursor-not-allowed ${tones[variant]} ${className}`}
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
  "w-full rounded-lg border border-ink/10 bg-canvas/80 px-3 py-2 text-sm text-ink outline-none transition-colors placeholder:text-muted/60 focus:border-ink/25 focus:bg-canvas";

export function Spinner({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-3 text-sm text-muted" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-edge border-t-ink" />
      {label}
    </div>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return (
    <div
      className="rounded-lg border border-bad/40 bg-bad/10 p-4 text-sm text-bad"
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
      className="rounded-lg border border-warn/40 bg-warn/10 p-3 text-xs text-warn"
    >
      <span className="font-semibold">Résultat tronqué.</span> Une requête a
      atteint le plafond de lignes : la réponse porte sur les lignes lues, pas
      sur la totalité.
    </div>
  );
}
