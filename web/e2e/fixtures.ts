import type { Page, Route } from "@playwright/test";

export const TICKET_ID = "11111111-1111-4111-8111-111111111111";
export const JOB_ID = "22222222-2222-4222-8222-222222222222";
export const CITATION_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
export const CITATION_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

export const SAMPLE_JSON_SCHEMA_TITLE =
  "JSON Schema generation omits additionalProperties for typed dicts";

export const EXTRA_FIELDS_SNIPPET =
  "Configure extra fields on BaseModel with model_config extra forbid.";

export const MODEL_CONFIG_SNIPPET =
  "Set model_config extra to forbid unexpected keys on nested models.";

export const DRAFTED_REPLY =
  "Set extra='forbid' on the model so unexpected fields are rejected during JSON Schema generation.";

export type Citation = {
  id: string;
  source_type: "document" | "historical_issue";
  title: string;
  snippet: string;
};

export type TraceError = {
  code: string;
  message: string;
  field?: string;
};

export type TraceStep = {
  name: string;
  arguments: Record<string, string>;
  duration_ms: number;
  error: TraceError | string | null;
};

export type Usage = {
  model_id: string;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
};

export type TriageResult = {
  category: string;
  priority: string;
  confidence: number;
  citations: Citation[];
  drafted_reply: string;
  escalated: boolean;
  trace: TraceStep[];
  usage: Usage;
};

export type TicketRecord = {
  id: string;
  title: string;
  body: string;
  idempotency_key: string;
};

export type MockOptions = {
  postStatus?: number;
  postFailures?: number;
  getFailures?: number;
  holdPending?: boolean;
  completeDelayMs?: number;
  unreachable?: boolean;
  triageResult?: Partial<TriageResult>;
};

export type MockState = {
  tickets: TicketRecord[];
  posts: { key: string; title: string; body: string }[];
  gets: string[];
  extraRoutes: string[];
};

const DEFAULT_RESULT: TriageResult = {
  category: "json_schema",
  priority: "high",
  confidence: 0.91,
  citations: [
    {
      id: CITATION_A,
      source_type: "document",
      title: "Extra fields",
      snippet: EXTRA_FIELDS_SNIPPET,
    },
    {
      id: CITATION_B,
      source_type: "historical_issue",
      title: "model_config",
      snippet: MODEL_CONFIG_SNIPPET,
    },
  ],
  drafted_reply: DRAFTED_REPLY,
  escalated: true,
  trace: [
    {
      name: "search_docs",
      arguments: { query_text: "json schema extra fields" },
      duration_ms: 12,
      error: null,
    },
    {
      name: "search_similar_issues",
      arguments: { query_text: "json schema extra fields" },
      duration_ms: 8,
      error: null,
    },
  ],
  usage: {
    model_id: "fake-triage",
    input_tokens: 100,
    output_tokens: 40,
    estimated_cost_usd: 0.002,
  },
};

function nowIso(): string {
  return "2026-03-01T12:00:00.000Z";
}

function ticketPayload(ticket: TicketRecord) {
  return {
    id: ticket.id,
    title: ticket.title,
    body: ticket.body,
    idempotency_key: ticket.idempotency_key,
    metadata: {},
    created_at: nowIso(),
    updated_at: nowIso(),
  };
}

function jobPayload(ticketId: string, status: string) {
  return {
    id: JOB_ID,
    ticket_id: ticketId,
    status,
    retry_count: 0,
    max_retries: 3,
    available_at: nowIso(),
    last_error: null,
    claimed_at: null,
    claimed_by: null,
  };
}

function json(route: Route, status: number, body: unknown) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

export async function installTicketApiMock(
  page: Page,
  options: MockOptions = {},
): Promise<MockState> {
  const state: MockState = {
    tickets: [],
    posts: [],
    gets: [],
    extraRoutes: [],
  };
  const result: TriageResult = { ...DEFAULT_RESULT, ...options.triageResult };
  let remainingPostFailures = options.postFailures ?? (options.postStatus === 500 ? 1 : 0);
  let remainingGetFailures = options.getFailures ?? 0;
  const completeDelayMs = options.completeDelayMs ?? 700;

  page.on("request", (request) => {
    const url = request.url();
    if (!url.includes("/api/")) {
      return;
    }
    if (!/\/api\/tickets(\/|$)/.test(new URL(url).pathname)) {
      state.extraRoutes.push(`${request.method()} ${url}`);
    }
  });

  await page.route("**/api/tickets", async (route) => {
    const request = route.request();
    if (options.unreachable) {
      await route.abort("failed");
      return;
    }
    if (request.method() !== "POST") {
      await json(route, 405, { error: { code: "method_not_allowed", message: "method not allowed", field: null } });
      return;
    }
    const payload = request.postDataJSON() as { title?: string; body?: string };
    const key = request.headers()["idempotency-key"] ?? "";
    const title = payload.title ?? "";
    const body = payload.body ?? "";
    state.posts.push({ key, title, body });
    if (remainingPostFailures > 0) {
      remainingPostFailures -= 1;
      await json(route, 500, { error: { code: "internal_error", message: "submit failed", field: null } });
      return;
    }
    const existing = state.tickets.find((ticket) => ticket.idempotency_key === key);
    const ticket =
      existing ??
      ({
        id: TICKET_ID,
        title,
        body,
        idempotency_key: key,
      } satisfies TicketRecord);
    if (!existing) {
      state.tickets.push(ticket);
    }
    await json(route, existing ? 200 : 202, {
      ticket: ticketPayload(ticket),
      job: jobPayload(ticket.id, "pending"),
    });
  });

  await page.route("**/api/tickets/*", async (route) => {
    const request = route.request();
    if (options.unreachable) {
      await route.abort("failed");
      return;
    }
    if (request.method() !== "GET") {
      await json(route, 405, { error: { code: "method_not_allowed", message: "method not allowed", field: null } });
      return;
    }
    const ticketId = new URL(request.url()).pathname.split("/").pop() ?? "";
    state.gets.push(ticketId);
    if (remainingGetFailures > 0) {
      remainingGetFailures -= 1;
      await json(route, 500, { error: { code: "internal_error", message: "lookup failed", field: null } });
      return;
    }
    const ticket = state.tickets.find((item) => item.id === ticketId);
    if (!ticket) {
      await json(route, 404, { error: { code: "not_found", message: "ticket not found", field: "id" } });
      return;
    }
    const lookupsForTicket = state.gets.filter((id) => id === ticketId).length;
    const stillPending = options.holdPending || lookupsForTicket === 1;
    if (stillPending) {
      if (!options.holdPending) {
        await new Promise((resolve) => {
          setTimeout(resolve, completeDelayMs);
        });
      }
      await json(route, 200, {
        ticket: ticketPayload(ticket),
        job: jobPayload(ticket.id, "pending"),
        triage_result: null,
      });
      return;
    }
    await json(route, 200, {
      ticket: ticketPayload(ticket),
      job: jobPayload(ticket.id, "completed"),
      triage_result: result,
    });
  });

  return state;
}
