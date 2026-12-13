"use client";

import { useEffect, useState } from "react";

import {
  ApiError,
  getCapabilities,
  type CapabilitiesResponse,
} from "@/lib/api";
import { Pill } from "./ui";

const KIND_LABEL: Record<string, string> = {
  analysis: "analyse",
  inspection: "introspection",
  discovery: "découverte",
  conversation: "dialogue",
};

/**
 * Catalogue fermé tel que l'API l'expose.
 *
 * Aucune liste de capacités n'est écrite ici : si une entrée disparaît côté
 * serveur, elle disparaît de l'écran, et une mesure sans outil est signalée.
 */
export function CapabilityCoverage() {
  const [data, setData] = useState<CapabilitiesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getCapabilities()
      .then((payload) => {
        if (!cancelled) setData(payload);
      })
      .catch((caught) => {
        if (!cancelled) {
          setError(
            caught instanceof ApiError
              ? caught.message
              : "Catalogue indisponible.",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <details className="w-full max-w-xl rounded-lg border border-ink/[0.09] bg-ink/[0.02] px-3 py-2 text-left">
      <summary className="cursor-pointer text-[10.5px] font-medium text-muted transition-colors hover:text-ink">
        Ce que l&apos;agent sait faire — catalogue fermé
      </summary>

      {error ? (
        <p className="mt-2 text-[11px] text-bad">{error}</p>
      ) : !data ? (
        <p className="mt-2 text-[11px] text-muted">
          Chargement du catalogue…
        </p>
      ) : (
        <div className="mt-2 space-y-3">
          <div>
            <p className="text-[10px] uppercase tracking-wide text-muted">
              Capacités sélectionnables
            </p>
            <ul className="mt-1 space-y-1">
              {data.selectable.map((capability) => (
                <li key={capability.name} className="text-[11px] leading-snug">
                  <span className="font-mono text-ink">{capability.name}</span>
                  <span className="ml-1 text-muted">
                    ({KIND_LABEL[capability.kind] ?? capability.kind})
                  </span>
                  <span className="block text-muted/80">
                    {capability.description}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <p className="text-[10px] uppercase tracking-wide text-muted">
              Mesures et outils
            </p>
            <ul className="mt-1 space-y-1">
              {data.rows.map((row) => (
                <li
                  key={row.measure}
                  className="flex flex-wrap items-center gap-2 text-[11px]"
                >
                  <span className="font-mono text-ink">{row.measure}</span>
                  {row.tools.length > 0 ? (
                    <span className="text-muted">{row.tools.join(", ")}</span>
                  ) : (
                    <Pill variant="warn">aucun outil</Pill>
                  )}
                </li>
              ))}
            </ul>
          </div>

          {data.warnings.length > 0 ? (
            <ul className="list-disc space-y-1 pl-4 text-[11px] text-warn">
              {data.warnings.map((warning, index) => (
                <li key={`${warning}-${index}`}>{warning}</li>
              ))}
            </ul>
          ) : null}
        </div>
      )}
    </details>
  );
}
