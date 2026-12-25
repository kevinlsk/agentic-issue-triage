export type Citation = {
  id: string;
  source_type: string;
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
  arguments: Record<string, unknown>;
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

export type Ticket = {
  id: string;
  title: string;
  body: string;
  idempotency_key: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type TriageJob = {
  id: string;
  ticket_id: string;
  status: string;
  retry_count: number;
  max_retries: number;
  available_at: string;
  last_error: string | null;
  claimed_at: string | null;
  claimed_by: string | null;
};

export type SubmitResponse = {
  ticket: Ticket;
  job: TriageJob;
};

export type TicketDetail = {
  ticket: Ticket;
  job: TriageJob;
  triage_result: TriageResult | null;
};

export type SampleIssue = {
  id: string;
  title: string;
  body: string;
};
