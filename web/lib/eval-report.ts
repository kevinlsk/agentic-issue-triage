export type EvalCaseScores = {
  category_match: boolean;
  escalation_match: boolean;
  citation_existence: number;
};

export type EvalCaseRow = {
  id: string;
  expectedCategory: string;
  predictedCategory: string;
  expectedEscalated: boolean;
  predictedEscalated: boolean;
  scores: EvalCaseScores;
  passed: boolean;
};

export type EvalReport = {
  passed: boolean;
  schemaValidity: number | null;
  routingAccuracy: number;
  routingMacroF1: number | null;
  citationExistence: number | null;
  guardrailCatchRate: number;
  groundedness: number;
  p95LatencyMs: number;
  avgCostUsd: number;
  cases: EvalCaseRow[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asFiniteNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asBoolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function asNonEmptyString(value: unknown): string | null {
  return typeof value === "string" && value.trim() !== "" ? value : null;
}

function hasFloatNoise(value: number): boolean {
  const rendered = String(value);
  if (rendered.includes("e") || rendered.includes("E")) {
    return true;
  }
  const fraction = rendered.split(".")[1] ?? "";
  return fraction.length > 4;
}

export function formatScore(value: number): string {
  if (Number.isInteger(value)) {
    return value.toFixed(1);
  }
  if (hasFloatNoise(value)) {
    return value.toFixed(3);
  }
  return String(value);
}

export function formatLatency(value: number): string {
  if (hasFloatNoise(value)) {
    return value.toFixed(2);
  }
  return String(value);
}

export function formatCost(value: number): string {
  if (hasFloatNoise(value)) {
    return value.toFixed(6);
  }
  return String(value);
}

export function casePassed(scores: EvalCaseScores): boolean {
  return (
    scores.category_match === true &&
    scores.escalation_match === true &&
    scores.citation_existence === 1.0
  );
}

function parseCase(value: unknown): EvalCaseRow | null {
  if (!isRecord(value)) {
    return null;
  }
  const id = asNonEmptyString(value.id);
  const expected = isRecord(value.expected) ? value.expected : null;
  const predicted = isRecord(value.predicted) ? value.predicted : null;
  const scores = isRecord(value.scores) ? value.scores : null;
  if (!id || !expected || !predicted || !scores) {
    return null;
  }
  const expectedCategory = asNonEmptyString(expected.category);
  const predictedCategory = asNonEmptyString(predicted.category);
  const expectedEscalated = asBoolean(expected.escalated);
  const predictedEscalated = asBoolean(predicted.escalated);
  const categoryMatch = asBoolean(scores.category_match);
  const escalationMatch = asBoolean(scores.escalation_match);
  const citationExistence = asFiniteNumber(scores.citation_existence);
  if (
    !expectedCategory ||
    !predictedCategory ||
    expectedEscalated === null ||
    predictedEscalated === null ||
    categoryMatch === null ||
    escalationMatch === null ||
    citationExistence === null
  ) {
    return null;
  }
  const parsedScores = {
    category_match: categoryMatch,
    escalation_match: escalationMatch,
    citation_existence: citationExistence,
  };
  return {
    id,
    expectedCategory,
    predictedCategory,
    expectedEscalated,
    predictedEscalated,
    scores: parsedScores,
    passed: casePassed(parsedScores),
  };
}

export function parseEvalReport(payload: unknown): EvalReport | null {
  if (!isRecord(payload) || Object.keys(payload).length === 0) {
    return null;
  }
  const passed = asBoolean(payload.passed);
  const routingAccuracy = asFiniteNumber(payload.routing_accuracy);
  const guardrailCatchRate = asFiniteNumber(payload.guardrail_catch_rate);
  const groundedness = asFiniteNumber(payload.groundedness);
  const p95LatencyMs = asFiniteNumber(payload.p95_latency_ms);
  const avgCostUsd = asFiniteNumber(payload.avg_cost_usd);
  if (
    passed === null ||
    routingAccuracy === null ||
    guardrailCatchRate === null ||
    groundedness === null ||
    p95LatencyMs === null ||
    avgCostUsd === null
  ) {
    return null;
  }
  const rawCases = Array.isArray(payload.cases) ? payload.cases : [];
  const cases = rawCases
    .map((item) => parseCase(item))
    .filter((item): item is EvalCaseRow => item !== null);
  return {
    passed,
    schemaValidity: asFiniteNumber(payload.schema_validity),
    routingAccuracy,
    routingMacroF1: asFiniteNumber(payload.routing_macro_f1),
    citationExistence: asFiniteNumber(payload.citation_existence),
    guardrailCatchRate,
    groundedness,
    p95LatencyMs,
    avgCostUsd,
    cases,
  };
}
