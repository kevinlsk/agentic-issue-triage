import { expect, test, type Page, type Route } from "@playwright/test";

const LATEST_REPORT_ROUTE = "**/evals/latest.json";

type CaseScores = {
  category_match: boolean;
  escalation_match: boolean;
  citation_existence: number;
};

type EvalCase = {
  id: string;
  expected: { category: string; escalated: boolean };
  predicted: { category: string; escalated: boolean };
  scores: CaseScores;
  latency_ms: number;
  cost_usd: number;
};

type EvalReport = {
  passed: boolean;
  schema_validity: number;
  routing_accuracy: number;
  routing_macro_f1: number;
  citation_existence: number;
  guardrail_catch_rate: number;
  groundedness: number;
  p95_latency_ms: number;
  avg_cost_usd: number;
  cases: EvalCase[];
};

const PASSING_CASES: EvalCase[] = [
  {
    id: "case-1",
    expected: { category: "bug", escalated: false },
    predicted: { category: "bug", escalated: false },
    scores: {
      category_match: true,
      escalation_match: true,
      citation_existence: 1.0,
    },
    latency_ms: 96,
    cost_usd: 0.008,
  },
  {
    id: "case-2",
    expected: { category: "documentation", escalated: false },
    predicted: { category: "documentation", escalated: true },
    scores: {
      category_match: true,
      escalation_match: false,
      citation_existence: 1.0,
    },
    latency_ms: 104,
    cost_usd: 0.009,
  },
];

function passingReport(overrides: Partial<EvalReport> = {}): EvalReport {
  return {
    passed: true,
    schema_validity: 1.0,
    routing_accuracy: 0.84,
    routing_macro_f1: 0.81,
    citation_existence: 0.97,
    guardrail_catch_rate: 1.0,
    groundedness: 0.9,
    p95_latency_ms: 120,
    avg_cost_usd: 0.01,
    cases: PASSING_CASES,
    ...overrides,
  };
}

async function stubLatestReport(page: Page, body: unknown, status = 200) {
  await page.route(LATEST_REPORT_ROUTE, async (route: Route) => {
    await route.fulfill({
      status,
      contentType: "application/json",
      body: typeof body === "string" ? body : JSON.stringify(body),
    });
  });
}

async function stubMissingReport(page: Page) {
  await page.route(LATEST_REPORT_ROUTE, async (route: Route) => {
    await route.fulfill({
      status: 404,
      contentType: "text/plain",
      body: "Not found",
    });
  });
}

async function openEvalMetrics(page: Page) {
  await page.goto("/");
  await page.getByRole("link", { name: /eval/i }).click();
  await expect(page.getByRole("heading", { name: "Eval metrics" })).toBeVisible();
}

async function expectNoCrash(page: Page, pageErrors: string[]) {
  await expect(page.getByRole("heading", { name: "Eval metrics" })).toBeVisible();
  await expect(page.getByText(/application error|unhandled|something went wrong/i)).toHaveCount(0);
  expect(pageErrors).toEqual([]);
}

test("The eval view renders the latest golden-run summary", async ({ page }) => {
  await stubLatestReport(page, passingReport({ passed: true }));
  await openEvalMetrics(page);
  await expect(page.getByRole("status").filter({ hasText: /pass/i })).toBeVisible();
  await expect(page.getByText("0.84", { exact: true })).toBeVisible();
  await expect(page.getByText("0.9", { exact: true })).toBeVisible();
  await expect(page.getByText("1.0", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("120", { exact: true })).toBeVisible();
  await expect(page.getByText("0.01", { exact: true })).toBeVisible();
  await expect(page.getByText("0.81", { exact: true })).toBeVisible();
  await expect(page.getByText("0.97", { exact: true })).toBeVisible();
});

test("A failing latest run shows a fail badge", async ({ page }) => {
  await stubLatestReport(
    page,
    passingReport({
      passed: false,
      routing_accuracy: 0.84,
      groundedness: 0.9,
      guardrail_catch_rate: 1.0,
      p95_latency_ms: 120,
      avg_cost_usd: 0.01,
    }),
  );
  await openEvalMetrics(page);
  await expect(page.getByRole("status").filter({ hasText: /fail/i })).toBeVisible();
  await expect(page.getByText("0.84", { exact: true })).toBeVisible();
  await expect(page.getByText("0.9", { exact: true })).toBeVisible();
  await expect(page.getByText("1.0", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("120", { exact: true })).toBeVisible();
  await expect(page.getByText("0.01", { exact: true })).toBeVisible();
});

test("A per-case table lists golden cases", async ({ page }) => {
  await stubLatestReport(page, passingReport());
  await openEvalMetrics(page);
  const table = page.getByRole("table");
  await expect(table).toBeVisible();
  await expect(table.getByText("case-1")).toBeVisible();
  await expect(table.getByText("case-2")).toBeVisible();
  const caseOne = table.getByRole("row").filter({ hasText: "case-1" });
  const caseTwo = table.getByRole("row").filter({ hasText: "case-2" });
  await expect(caseOne.getByText("bug").first()).toBeVisible();
  await expect(caseTwo.getByText("documentation").first()).toBeVisible();
  await expect(caseOne.getByText(/pass/i)).toBeVisible();
  await expect(caseTwo.getByText(/fail/i)).toBeVisible();
});

test("Long floating-point metric values render without raw float noise", async ({ page }) => {
  await stubLatestReport(
    page,
    passingReport({
      routing_accuracy: 0.6111111111111112,
      routing_macro_f1: 0.5418248418248418,
      groundedness: 0.9555555555555555,
      p95_latency_ms: 11.87918299999069,
      avg_cost_usd: 0.00004666666666666667,
    }),
  );
  await openEvalMetrics(page);
  await expect(page.getByText("0.6111111111111112", { exact: true })).toHaveCount(0);
  await expect(page.getByText("0.5418248418248418", { exact: true })).toHaveCount(0);
  await expect(page.getByText("0.9555555555555555", { exact: true })).toHaveCount(0);
  await expect(page.getByText("11.87918299999069", { exact: true })).toHaveCount(0);
  await expect(page.getByText("0.00004666666666666667", { exact: true })).toHaveCount(0);
  await expect(page.getByText("0.611", { exact: true })).toBeVisible();
  await expect(page.getByText("0.542", { exact: true })).toBeVisible();
  await expect(page.getByText("0.956", { exact: true })).toBeVisible();
  await expect(page.getByText("11.88", { exact: true })).toBeVisible();
  await expect(page.getByText("0.000047", { exact: true })).toBeVisible();

  await stubLatestReport(page, passingReport({ passed: true }));
  await openEvalMetrics(page);
  await expect(page.getByText("0.84", { exact: true })).toBeVisible();
  await expect(page.getByText("0.9", { exact: true })).toBeVisible();
  await expect(page.getByText("1.0", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("120", { exact: true })).toBeVisible();
  await expect(page.getByText("0.01", { exact: true })).toBeVisible();
});

test("Empty / missing static report renders without crashing", async ({ page }) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => {
    pageErrors.push(error.message);
  });

  await stubMissingReport(page);
  await openEvalMetrics(page);
  await expectNoCrash(page, pageErrors);
  await expect(page.getByText(/no eval run/i)).toBeVisible();
  await page.getByRole("link", { name: /ticket|desk/i }).click();
  await expect(page.getByRole("heading", { name: "Ticket submission and trace" })).toBeVisible();

  await stubLatestReport(page, {});
  await openEvalMetrics(page);
  await expectNoCrash(page, pageErrors);
  await expect(page.getByText(/no eval run/i)).toBeVisible();
  await page.getByRole("link", { name: /ticket|desk/i }).click();
  await expect(page.getByRole("heading", { name: "Ticket submission and trace" })).toBeVisible();
});
