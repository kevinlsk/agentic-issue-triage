import type { SubmitResponse, TicketDetail } from "./types";

export class TicketApiError extends Error {
  readonly status: number | null;

  constructor(message: string, status: number | null) {
    super(message);
    this.name = "TicketApiError";
    this.status = status;
  }
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function failureMessage(status: number | null): string {
  if (status === null) {
    return "Could not reach the ticket API. Check the connection and retry.";
  }
  return `Ticket request failed with status ${status}. Retry to continue.`;
}

export async function submitTicket(input: {
  title: string;
  body: string;
  idempotencyKey: string;
}): Promise<SubmitResponse> {
  let response: Response;
  try {
    response = await fetch("/api/tickets", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": input.idempotencyKey,
      },
      body: JSON.stringify({ title: input.title, body: input.body }),
    });
  } catch {
    throw new TicketApiError(failureMessage(null), null);
  }
  if (!response.ok) {
    await readJson(response);
    throw new TicketApiError(failureMessage(response.status), response.status);
  }
  return (await response.json()) as SubmitResponse;
}

export async function lookupTicket(ticketId: string): Promise<TicketDetail> {
  let response: Response;
  try {
    response = await fetch(`/api/tickets/${ticketId}`);
  } catch {
    throw new TicketApiError(failureMessage(null), null);
  }
  if (!response.ok) {
    await readJson(response);
    throw new TicketApiError(failureMessage(response.status), response.status);
  }
  return (await response.json()) as TicketDetail;
}

export function isTerminalFailure(status: string): boolean {
  return status === "failed" || status === "dead_letter";
}
