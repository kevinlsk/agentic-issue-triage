"use client";

import { FormEvent, KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { isTerminalFailure, lookupTicket, submitTicket, TicketApiError } from "@/lib/api";
import { SAMPLE_ISSUES } from "@/lib/samples";
import type { Citation, TicketDetail, TraceStep, TriageResult } from "@/lib/types";

type Phase = "empty" | "loading" | "completed" | "error";

type Attempt = {
  title: string;
  body: string;
  idempotencyKey: string;
  ticketId: string | null;
};

const POLL_MS = 250;
const LOOKUP_LIMIT = 40;

function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}

function formatTraceError(error: TraceStep["error"]): string | null {
  if (!error) {
    return null;
  }
  if (typeof error === "string") {
    return error;
  }
  const field = error.field ? ` (${error.field})` : "";
  return `${error.code}: ${error.message}${field}`;
}

export function TicketDesk() {
  const titleId = useId();
  const bodyId = useId();
  const titleErrorId = useId();
  const sampleLegendId = useId();
  const titleRef = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const lookupToken = useRef(0);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [sampleId, setSampleId] = useState<string | null>(null);
  const [titleError, setTitleError] = useState<string | null>(null);
  const [phase, setPhase] = useState<Phase>("empty");
  const [banner, setBanner] = useState<string | null>(null);
  const [detail, setDetail] = useState<TicketDetail | null>(null);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [traceOpen, setTraceOpen] = useState(false);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }
    if (activeCitation) {
      if (!dialog.open) {
        dialog.showModal();
      }
      return;
    }
    if (dialog.open) {
      dialog.close();
    }
  }, [activeCitation]);

  function applySample(id: string) {
    const sample = SAMPLE_ISSUES.find((item) => item.id === id);
    if (!sample) {
      return;
    }
    setSampleId(id);
    setTitle(sample.title);
    setBody(sample.body);
    setTitleError(null);
  }

  async function pollUntilComplete(ticketId: string, token: number): Promise<TicketDetail> {
    for (let index = 0; index < LOOKUP_LIMIT; index += 1) {
      const next = await lookupTicket(ticketId);
      if (token !== lookupToken.current) {
        return next;
      }
      if (next.triage_result) {
        return next;
      }
      if (isTerminalFailure(next.job.status)) {
        throw new TicketApiError("Triage failed before a result was stored. Retry lookup.", 500);
      }
      await wait(POLL_MS);
    }
    throw new TicketApiError("Triage is taking longer than expected. Retry lookup.", 504);
  }

  async function runAttempt(nextAttempt: Attempt) {
    const token = lookupToken.current + 1;
    lookupToken.current = token;
    setAttempt(nextAttempt);
    setBanner(null);
    setDetail(null);
    setTraceOpen(false);
    setActiveCitation(null);
    setPhase("loading");
    try {
      let ticketId = nextAttempt.ticketId;
      if (!ticketId) {
        const submitted = await submitTicket({
          title: nextAttempt.title,
          body: nextAttempt.body,
          idempotencyKey: nextAttempt.idempotencyKey,
        });
        ticketId = submitted.ticket.id;
        if (token !== lookupToken.current) {
          return;
        }
        setAttempt({ ...nextAttempt, ticketId });
      }
      const completed = await pollUntilComplete(ticketId, token);
      if (token !== lookupToken.current) {
        return;
      }
      setDetail(completed);
      setPhase("completed");
    } catch (error) {
      if (token !== lookupToken.current) {
        return;
      }
      const message =
        error instanceof TicketApiError
          ? error.message
          : "Could not complete ticket triage. Retry to continue.";
      setBanner(message);
      setPhase("error");
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setTitleError("Title is required.");
      titleRef.current?.focus();
      return;
    }
    setTitleError(null);
    void runAttempt({
      title: trimmedTitle,
      body,
      idempotencyKey: newIdempotencyKey(),
      ticketId: null,
    });
  }

  function onRetry() {
    if (!attempt) {
      return;
    }
    void runAttempt(attempt);
  }

  function onTitleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.currentTarget.form?.requestSubmit();
    }
  }

  const result = detail?.triage_result ?? null;
  const pendingVisible = phase === "loading";

  return (
    <div className="page">
      <header className="hero">
        <p className="eyebrow">Demo desk</p>
        <h1>Ticket submission and trace</h1>
        <p className="lede">
          Pick a sample issue or write a custom ticket. The desk submits it, looks up the triage
          result, and shows citations plus the stored execution trace.
        </p>
      </header>

      <div className="layout">
        <form className="panel form-panel" onSubmit={onSubmit} noValidate>
          <h2>New ticket</h2>
          <div className="field">
            <label htmlFor={titleId}>Title</label>
            <input
              ref={titleRef}
              id={titleId}
              name="title"
              type="text"
              autoComplete="off"
              value={title}
              aria-invalid={titleError ? "true" : "false"}
              aria-describedby={titleError ? titleErrorId : undefined}
              onChange={(event) => {
                setTitle(event.target.value);
                setSampleId(null);
                if (titleError) {
                  setTitleError(null);
                }
              }}
              onKeyDown={onTitleKeyDown}
            />
            {titleError ? (
              <p id={titleErrorId} className="field-error" role="alert">
                {titleError}
              </p>
            ) : null}
          </div>

          <div className="field">
            <label htmlFor={bodyId}>Body</label>
            <textarea
              id={bodyId}
              name="body"
              rows={7}
              value={body}
              onChange={(event) => {
                setBody(event.target.value);
                setSampleId(null);
              }}
            />
          </div>

          <fieldset className="samples" aria-labelledby={sampleLegendId}>
            <legend id={sampleLegendId}>Sample issue</legend>
            {SAMPLE_ISSUES.map((sample) => (
              <label key={sample.id} className="sample-option">
                <input
                  type="radio"
                  name="sample-issue"
                  value={sample.id}
                  checked={sampleId === sample.id}
                  onChange={() => applySample(sample.id)}
                />
                <span>{sample.title}</span>
              </label>
            ))}
          </fieldset>

          <button className="primary" type="submit">
            Submit ticket
          </button>
        </form>

        <section className="panel result-panel" aria-live="polite">
          {phase === "empty" ? (
            <div className="empty-state">
              <h2>No ticket yet</h2>
              <p>Submit a sample issue or a custom title and body to see the triage result here.</p>
            </div>
          ) : null}

          {pendingVisible ? (
            <div className="pending" role="status" aria-busy="true">
              Looking up ticket and waiting for triage to complete.
            </div>
          ) : null}

          {phase === "error" && banner ? (
            <div className="banner" role="alert">
              <p>{banner}</p>
              <button className="secondary" type="button" onClick={onRetry}>
                Retry
              </button>
            </div>
          ) : null}

          {phase === "completed" && detail && result ? (
            <TriageCard
              detail={detail}
              result={result}
              traceOpen={traceOpen}
              onToggleTrace={() => setTraceOpen((open) => !open)}
              onOpenCitation={setActiveCitation}
            />
          ) : null}
        </section>
      </div>

      <dialog
        ref={dialogRef}
        className="citation-dialog"
        aria-modal="true"
        aria-labelledby="citation-dialog-title"
        onClose={() => setActiveCitation(null)}
      >
        {activeCitation ? (
          <>
            <h2 id="citation-dialog-title">{activeCitation.title}</h2>
            <p className="citation-meta">
              {activeCitation.source_type} · {activeCitation.id}
            </p>
            <p>{activeCitation.snippet}</p>
            <button
              className="secondary"
              type="button"
              onClick={() => {
                dialogRef.current?.close();
                setActiveCitation(null);
              }}
            >
              Close
            </button>
          </>
        ) : null}
      </dialog>
    </div>
  );
}

function TriageCard({
  detail,
  result,
  traceOpen,
  onToggleTrace,
  onOpenCitation,
}: {
  detail: TicketDetail;
  result: TriageResult;
  traceOpen: boolean;
  onToggleTrace: () => void;
  onOpenCitation: (citation: Citation) => void;
}) {
  return (
    <article className="triage-card" role="region" aria-labelledby="triage-result-heading">
      <div className="card-head">
        <h2 id="triage-result-heading">Triage result</h2>
        {result.escalated ? (
          <p className="escalation-badge" role="status">
            Escalated for human review
          </p>
        ) : null}
      </div>
      <h3 className="ticket-title">{detail.ticket.title}</h3>
      <dl className="meta-grid">
        <div>
          <dt>Category</dt>
          <dd>{result.category}</dd>
        </div>
        <div>
          <dt>Priority</dt>
          <dd>{result.priority}</dd>
        </div>
        <div>
          <dt>Confidence</dt>
          <dd>{result.confidence.toFixed(2)}</dd>
        </div>
      </dl>
      <section className="reply">
        <h3>Drafted reply</h3>
        <p>{result.drafted_reply}</p>
      </section>
      <section className="citations">
        <h3>Citations</h3>
        {result.citations.length === 0 ? (
          <p>No citations were stored for this triage result.</p>
        ) : (
          <ul>
            {result.citations.map((citation) => (
              <li key={citation.id}>
                <button
                  className="citation-button"
                  type="button"
                  onClick={() => onOpenCitation(citation)}
                >
                  {citation.title}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="trace">
        <button
          className="secondary"
          type="button"
          aria-expanded={traceOpen}
          aria-controls="execution-trace-panel"
          onClick={onToggleTrace}
        >
          Execution trace
        </button>
        {traceOpen ? (
          <div
            id="execution-trace-panel"
            className="trace-panel"
            role="region"
            aria-label="Execution trace"
          >
            <ol>
              {result.trace.map((step, index) => {
                const errorText = formatTraceError(step.error);
                return (
                  <li key={`${step.name}-${index}`}>
                    <strong>{step.name}</strong>
                    <span>{step.duration_ms} ms</span>
                    {errorText ? <span>{errorText}</span> : null}
                  </li>
                );
              })}
            </ol>
            <dl className="usage-grid">
              <div>
                <dt>Model</dt>
                <dd>{result.usage.model_id}</dd>
              </div>
              <div>
                <dt>Input tokens</dt>
                <dd>{result.usage.input_tokens}</dd>
              </div>
              <div>
                <dt>Output tokens</dt>
                <dd>{result.usage.output_tokens}</dd>
              </div>
              <div>
                <dt>Estimated cost</dt>
                <dd>{result.usage.estimated_cost_usd} USD</dd>
              </div>
            </dl>
          </div>
        ) : null}
      </section>
    </article>
  );
}
