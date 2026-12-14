import type { AskDone } from "@/lib/api";
import { Pill } from "@/components/ui";

function Row({ label, value }: { label: string; value?: string | null }) {
  if (!value) return null;
  return (
    <div className="flex gap-3 py-1 text-xs">
      <dt className="w-36 shrink-0 text-muted">{label}</dt>
      <dd className="min-w-0 break-words text-ink">{value}</dd>
    </div>
  );
}

type TraceLike = {
  row_count?: number | null;
  execution_time_ms?: number | null;
};

/** Badge de preuve ADR-006 : lignes lues et durée d'exécution. */
export function TraceBadge({ trace }: { trace?: TraceLike | null }) {
  if (!trace) return null;
  const rows =
    typeof trace.row_count === "number" ? `${trace.row_count} lignes` : null;
  const ms =
    typeof trace.execution_time_ms === "number"
      ? `${Math.round(trace.execution_time_ms)} ms`
      : null;
  if (!rows && !ms) return null;
  return (
    <span className="rounded-md border border-edge px-2 py-0.5 font-mono text-[11px] text-muted">
      {[rows, ms].filter(Boolean).join(" · ")}
    </span>
  );
}

export function EvidencePanel({ payload }: { payload: AskDone }) {
  const evidence = payload.evidence ?? {};
  const filters = evidence.filters_applied ?? {};
  const limitations = [
    ...(evidence.limitations ?? []),
    ...Object.values(payload.limitations_globales ?? {}).filter(
      (value): value is string => typeof value === "string" && value.length > 0,
    ),
  ];
  const traces = payload.trace?.tools ?? [];
  const sql = evidence.sql_query;

  return (
    <details className="group rounded-xl border border-edge bg-surface">
      <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-5 py-3 text-sm">
        <span className="font-medium text-ink">
          Preuve et limites
          <span className="ml-2 text-xs font-normal text-muted">
            définition, tables, SQL exécuté
          </span>
        </span>
        <span className="flex items-center gap-2">
          {payload.evidence?.indicator ? (
            <Pill variant="accent">
              {payload.evidence.indicator} v
              {payload.evidence.indicator_version ?? "?"}
            </Pill>
          ) : null}
          <TraceBadge trace={payload.trace} />
        </span>
      </summary>

      <div className="space-y-4 border-t border-edge px-5 py-4">
        <dl>
          <Row label="Définition" value={evidence.definition ?? evidence.formula} />
          <Row label="Formule" value={evidence.formula} />
          <Row
            label="Filtre effectif"
            value={evidence.effective_calculation?.status_scope}
          />
          <Row label="Grain" value={evidence.grain} />
          <Row
            label="Tables"
            value={(evidence.tables_used ?? []).join(", ") || undefined}
          />
          <Row
            label="Colonnes"
            value={(evidence.columns_used ?? []).join(", ") || undefined}
          />
          <Row label="Périodes" value={filters.period} />
          <Row label="Statuts" value={filters.status} />
          <Row label="Région" value={filters.region} />
          <Row label="Catégorie" value={filters.category} />
        </dl>

        {limitations.length > 0 ? (
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
              Limites
            </h4>
            <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-ink">
              {limitations.map((item, index) => (
                <li key={`${item}-${index}`}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {sql ? (
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
              SQL exécuté
            </h4>
            <pre className="mt-1.5 max-h-72 overflow-auto rounded-lg border border-edge bg-canvas p-3 font-mono text-[11px] leading-relaxed text-muted">
              {sql}
            </pre>
          </div>
        ) : null}

        {traces.length > 0 ? (
          <div className="space-y-2">
            <h4 className="text-xs font-semibold uppercase tracking-wide text-muted">
              Outils appelés
            </h4>
            {traces.map((trace, index) => (
              <details
                key={`${trace.tool ?? "trace"}-${index}`}
                className="rounded-lg border border-edge bg-canvas/60 px-3 py-2"
              >
                <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-mono text-ink">
                    {trace.tool ?? "outil"}
                  </span>
                  <TraceBadge trace={trace} />
                </summary>
                {trace.sql_generated ? (
                  <pre className="mt-2 max-h-60 overflow-auto font-mono text-[11px] text-muted">
                    {trace.sql_generated}
                  </pre>
                ) : (
                  <p className="mt-2 text-[11px] text-muted">
                    Aucune requête métier : métadonnées uniquement.
                  </p>
                )}
                {trace.truncated ? (
                  <p className="mt-2">
                    <Pill variant="warn">Résultat tronqué</Pill>
                  </p>
                ) : null}
              </details>
            ))}
          </div>
        ) : null}
      </div>
    </details>
  );
}
