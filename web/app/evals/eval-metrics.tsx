"use client";

import { useEffect, useState } from "react";
import {
  formatCost,
  formatLatency,
  formatScore,
  parseEvalReport,
  type EvalReport,
} from "@/lib/eval-report";

type LoadState =
  | { kind: "loading" }
  | { kind: "empty" }
  | { kind: "ready"; report: EvalReport };

type MetricCard = {
  label: string;
  value: string;
};

function primaryCards(report: EvalReport): MetricCard[] {
  const cards: MetricCard[] = [];
  if (report.routingMacroF1 !== null) {
    cards.push({
      label: "Routing macro-F1",
      value: formatScore(report.routingMacroF1),
    });
  }
  if (report.citationExistence !== null) {
    cards.push({
      label: "Citation existence",
      value: formatScore(report.citationExistence),
    });
  }
  cards.push(
    {
      label: "Guardrail catch rate",
      value: formatScore(report.guardrailCatchRate),
    },
    {
      label: "p95 latency (ms)",
      value: formatLatency(report.p95LatencyMs),
    },
    {
      label: "Average cost (USD)",
      value: formatCost(report.avgCostUsd),
    },
  );
  return cards;
}

function secondaryCards(report: EvalReport): MetricCard[] {
  const cards: MetricCard[] = [
    {
      label: "Routing accuracy",
      value: formatScore(report.routingAccuracy),
    },
    {
      label: "Groundedness",
      value: formatScore(report.groundedness),
    },
  ];
  if (report.schemaValidity !== null) {
    cards.push({
      label: "Schema validity",
      value: formatScore(report.schemaValidity),
    });
  }
  return cards;
}

function MetricGrid({ cards }: { cards: MetricCard[] }) {
  return (
    <dl className="meta-grid metric-grid">
      {cards.map((card) => (
        <div key={card.label}>
          <dt>{card.label}</dt>
          <dd className="metric-figure">{card.value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function EvalMetrics() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    async function loadReport() {
      try {
        const response = await fetch("/evals/latest.json", { cache: "no-store" });
        if (!response.ok) {
          if (!cancelled) {
            setState({ kind: "empty" });
          }
          return;
        }
        const payload: unknown = await response.json();
        const report = parseEvalReport(payload);
        if (!cancelled) {
          setState(report ? { kind: "ready", report } : { kind: "empty" });
        }
      } catch {
        if (!cancelled) {
          setState({ kind: "empty" });
        }
      }
    }

    void loadReport();
    return () => {
      cancelled = true;
    };
  }, []);

  const report = state.kind === "ready" ? state.report : null;

  return (
    <div className="page">
      <header className="hero">
        <p className="eyebrow">Eval metrics</p>
        <div className="card-head">
          <h1>Eval metrics</h1>
          {report ? (
            <p
              className={report.passed ? "gate-badge gate-badge-pass" : "gate-badge gate-badge-fail"}
              role="status"
            >
              {report.passed ? "Pass" : "Fail"}
            </p>
          ) : null}
        </div>
        <p className="lede">
          Latest golden-run scores from the eval harness, including the regression-gate pass flag
          and per-case routing results.
        </p>
      </header>

      {state.kind === "loading" ? (
        <div className="pending" role="status" aria-busy="true">
          Loading the latest eval report.
        </div>
      ) : null}

      {state.kind === "empty" ? (
        <section className="panel empty-state">
          <h2>No run available</h2>
          <p>No eval run is available. Open Ticket Desk to submit a ticket.</p>
        </section>
      ) : null}

      {report ? (
        <>
          <section className="panel eval-summary" aria-labelledby="eval-summary-heading">
            <h2 id="eval-summary-heading">Latest golden run</h2>
            <MetricGrid cards={primaryCards(report)} />
            <MetricGrid cards={secondaryCards(report)} />
          </section>

          <section className="panel eval-cases" aria-labelledby="eval-cases-heading">
            <h2 id="eval-cases-heading">Golden cases</h2>
            {report.cases.length === 0 ? (
              <p className="lede">This eval report does not list any golden cases.</p>
            ) : (
              <div className="eval-table-wrap">
                <table className="eval-table" role="table">
                  <thead>
                    <tr role="row">
                      <th scope="col" role="columnheader">
                        Case id
                      </th>
                      <th scope="col" role="columnheader">
                        Expected category
                      </th>
                      <th scope="col" role="columnheader">
                        Predicted category
                      </th>
                      <th scope="col" role="columnheader">
                        Escalation match
                      </th>
                      <th scope="col" role="columnheader">
                        Citation existence
                      </th>
                      <th scope="col" role="columnheader">
                        Result
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.cases.map((row) => (
                      <tr key={row.id} role="row">
                        <td className="case-id" role="cell" data-label="Case id">
                          {row.id}
                        </td>
                        <td role="cell" data-label="Expected category">
                          {row.expectedCategory}
                        </td>
                        <td role="cell" data-label="Predicted category">
                          {row.predictedCategory}
                        </td>
                        <td role="cell" data-label="Escalation match">
                          {row.scores.escalation_match ? "Match" : "Mismatch"}
                        </td>
                        <td className="metric-figure" role="cell" data-label="Citation existence">
                          {formatScore(row.scores.citation_existence)}
                        </td>
                        <td
                          className={row.passed ? "case-pass" : "case-fail"}
                          role="cell"
                          data-label="Result"
                        >
                          {row.passed ? "Pass" : "Fail"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
