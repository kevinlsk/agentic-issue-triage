import { expect, test, type Page } from "@playwright/test";
import {
  DRAFTED_REPLY,
  EXTRA_FIELDS_SNIPPET,
  SAMPLE_JSON_SCHEMA_TITLE,
  installTicketApiMock,
} from "./fixtures";

async function openHome(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Ticket submission and trace" })).toBeVisible();
}

async function fillCustomTicket(page: Page, title: string, body: string) {
  await page.getByRole("textbox", { name: "Title" }).fill(title);
  await page.getByRole("textbox", { name: "Body" }).fill(body);
}

async function submitTicket(page: Page) {
  await page.getByRole("button", { name: /submit/i }).click();
}

function pendingRegion(page: Page) {
  return page.getByRole("status").filter({ hasText: /pending|looking up|loading|triage/i });
}

function triageCard(page: Page) {
  return page.getByRole("region", { name: /triage result/i });
}

test("A sample issue can be picked and submitted", async ({ page }) => {
  await installTicketApiMock(page);
  await openHome(page);
  await page.getByRole("radio", { name: /json schema/i }).check();
  await submitTicket(page);
  await expect(pendingRegion(page)).toBeVisible();
  await expect(triageCard(page)).toBeVisible();
  await expect(triageCard(page).getByText(/json_schema/i)).toBeVisible();
  await expect(triageCard(page).getByText(/high/i)).toBeVisible();
  await expect(triageCard(page).getByText(DRAFTED_REPLY)).toBeVisible();
  await expect(triageCard(page).getByText(SAMPLE_JSON_SCHEMA_TITLE)).toBeVisible();
});

test("Custom title and body can be entered and submitted", async ({ page }) => {
  await installTicketApiMock(page);
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(pendingRegion(page)).toBeVisible();
  await expect(triageCard(page).getByText("Custom crash")).toBeVisible();
});

test("Empty title blocks submit with an accessible error", async ({ page }) => {
  await installTicketApiMock(page);
  await openHome(page);
  await page.getByRole("textbox", { name: "Body" }).fill("repro steps");
  await submitTicket(page);
  await expect(pendingRegion(page)).toHaveCount(0);
  await expect(triageCard(page)).toHaveCount(0);
  const titleError = page.getByRole("alert").filter({ hasText: /title/i });
  await expect(titleError).toBeVisible();
  const titleField = page.getByRole("textbox", { name: "Title" });
  const describedBy = await titleField.getAttribute("aria-describedby");
  const invalid = await titleField.getAttribute("aria-invalid");
  if (describedBy) {
    await expect(titleError).toHaveAttribute("id", describedBy);
  } else {
    expect(invalid).toBe("true");
    await expect(titleField).toBeFocused();
  }
  await expect(titleField).toBeFocused();
});

test("Completed triage card shows category, priority, escalation badge, reply, and citations", async ({
  page,
}) => {
  await installTicketApiMock(page, {
    triageResult: {
      category: "json_schema",
      priority: "high",
      escalated: true,
      drafted_reply: DRAFTED_REPLY,
    },
  });
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(triageCard(page)).toBeVisible();
  await expect(triageCard(page).getByText("json_schema")).toBeVisible();
  await expect(triageCard(page).getByText("high")).toBeVisible();
  await expect(
    triageCard(page).getByRole("status").filter({ hasText: /escalat/i }),
  ).toBeVisible();
  await expect(triageCard(page).getByText(DRAFTED_REPLY)).toBeVisible();
  await expect(page.getByRole("button", { name: /Extra fields/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /model_config/ })).toBeVisible();
});

test("Clicking a citation reveals the source snippet from the GET payload", async ({ page }) => {
  const mock = await installTicketApiMock(page);
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(triageCard(page)).toBeVisible();
  const lookupsBefore = mock.gets.length;
  await page.getByRole("button", { name: /Extra fields/ }).click();
  const snippetPanel = page.getByRole("dialog", { name: /Extra fields/ });
  await expect(snippetPanel).toBeVisible();
  await expect(snippetPanel.getByRole("heading", { name: "Extra fields" })).toBeVisible();
  await expect(snippetPanel.getByText(EXTRA_FIELDS_SNIPPET)).toBeVisible();
  expect(mock.gets.length).toBe(lookupsBefore);
  expect(mock.extraRoutes).toEqual([]);
  await snippetPanel.getByRole("button", { name: /close/i }).click();
  await expect(snippetPanel).toBeHidden();
});

test("Non-escalated tickets do not show the escalation badge", async ({ page }) => {
  await installTicketApiMock(page, {
    triageResult: {
      escalated: false,
      category: "json_schema",
      priority: "high",
      drafted_reply: DRAFTED_REPLY,
    },
  });
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(triageCard(page)).toBeVisible();
  await expect(page.getByText(/escalat/i)).toHaveCount(0);
  await expect(triageCard(page).getByText("json_schema")).toBeVisible();
  await expect(triageCard(page).getByText("high")).toBeVisible();
  await expect(triageCard(page).getByText(DRAFTED_REPLY)).toBeVisible();
});

test("The execution trace panel expands tool calls, timings, and token/cost from triage_result", async ({
  page,
}) => {
  await installTicketApiMock(page);
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(triageCard(page)).toBeVisible();
  await expect(page.getByText("search_docs")).toHaveCount(0);
  const traceToggle = page.getByRole("button", { name: /trace/i });
  await traceToggle.click();
  const traceRegion = page.getByRole("region", { name: /trace/i });
  await expect(traceRegion.getByText("search_docs")).toBeVisible();
  await expect(traceRegion.getByText("search_similar_issues")).toBeVisible();
  await expect(traceRegion.getByText(/12\s*ms/i)).toBeVisible();
  await expect(traceRegion.getByText(/8\s*ms/i)).toBeVisible();
  await expect(traceRegion.getByText("fake-triage")).toBeVisible();
  await expect(traceRegion.getByText("100")).toBeVisible();
  await expect(traceRegion.getByText("40")).toBeVisible();
  await expect(traceRegion.getByText(/0\.002/)).toBeVisible();
  await traceToggle.click();
  await expect(page.getByText("search_docs")).toHaveCount(0);
  await expect(page.getByText("search_similar_issues")).toHaveCount(0);
});

test("The execution trace panel renders structured tool error objects without crashing", async ({
  page,
}) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => {
    pageErrors.push(error.message);
  });
  await installTicketApiMock(page, {
    triageResult: {
      trace: [
        {
          name: "search_docs",
          arguments: { query_text: "" },
          duration_ms: 4,
          error: {
            code: "invalid_tool_arguments",
            message: "query_text must be a non-empty string",
            field: "query_text",
          },
        },
      ],
    },
  });
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(triageCard(page)).toBeVisible();
  await page.getByRole("button", { name: /trace/i }).click();
  const traceRegion = page.getByRole("region", { name: /trace/i });
  await expect(traceRegion.getByText(/invalid_tool_arguments/)).toBeVisible();
  await expect(traceRegion.getByText(/query_text must be a non-empty string/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ticket submission and trace" })).toBeVisible();
  expect(pageErrors).toEqual([]);
});

test("An API 500 surfaces an accessible error banner with retry", async ({ page }) => {
  await installTicketApiMock(page, { postStatus: 500, postFailures: 1 });
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  const banner = page.getByRole("alert").filter({ hasText: /fail|error|unable|could not/i });
  await expect(banner).toBeVisible();
  await expect(banner).toContainText(/fail|error|unable|could not/i);
  await expect(page.getByRole("button", { name: /retry/i })).toBeVisible();
  await expect(triageCard(page)).toHaveCount(0);
});

test("A network error surfaces the same accessible error banner with retry", async ({ page }) => {
  await installTicketApiMock(page, { unreachable: true });
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(page.getByRole("alert").filter({ hasText: /fail|error|unable|could not/i })).toBeVisible();
  await expect(page.getByRole("button", { name: /retry/i })).toBeVisible();
  await expect(pendingRegion(page)).toHaveCount(0);
});

test("Retry after a failed submit re-attempts the request", async ({ page }) => {
  await installTicketApiMock(page, { postFailures: 1 });
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(page.getByRole("alert").filter({ hasText: /fail|error|unable|could not/i })).toBeVisible();
  await page.getByRole("button", { name: /retry/i }).click();
  await expect(pendingRegion(page)).toBeVisible();
  await expect(triageCard(page)).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: /fail|error|unable|could not/i })).toHaveCount(0);
});

test("Poll failure after 202 does not create a second ticket on Retry", async ({ page }) => {
  const mock = await installTicketApiMock(page, { getFailures: 1 });
  await openHome(page);
  await fillCustomTicket(page, "Custom crash", "repro steps");
  await submitTicket(page);
  await expect(page.getByRole("alert").filter({ hasText: /fail|error|unable|could not/i })).toBeVisible();
  expect(mock.posts).toHaveLength(1);
  await page.getByRole("button", { name: /retry/i }).click();
  await expect(triageCard(page)).toBeVisible();
  expect(mock.posts).toHaveLength(1);
  expect(mock.tickets).toHaveLength(1);
  expect(new Set(mock.posts.map((post) => post.key)).size).toBe(1);
});

test("Keyboard-only demo users can complete submit", async ({ page }) => {
  await installTicketApiMock(page);
  await openHome(page);
  const title = page.getByRole("textbox", { name: "Title" });
  for (let step = 0; step < 12; step += 1) {
    if (await title.evaluate((element) => element === document.activeElement)) {
      break;
    }
    await page.keyboard.press("Tab");
  }
  await expect(title).toBeFocused();
  await page.keyboard.type("Keyboard crash");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("textbox", { name: "Body" })).toBeFocused();
  await page.keyboard.type("keyboard repro");
  await page.keyboard.press("Tab");
  const submit = page.getByRole("button", { name: /submit/i });
  for (let step = 0; step < 6; step += 1) {
    if (await submit.evaluate((element) => element === document.activeElement)) {
      break;
    }
    await page.keyboard.press("Tab");
  }
  await expect(submit).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(pendingRegion(page)).toBeVisible();
  await expect(triageCard(page).getByText("Keyboard crash")).toBeVisible();
});
