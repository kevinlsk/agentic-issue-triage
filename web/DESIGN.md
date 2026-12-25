# Web design system

This document records the visual and interaction language that shipped with the M13 ticket desk, and the rules M18 must follow so the eval metrics view matches that desk. Implementation lives in `web/app/`. Colour, surface, spacing, and radius tokens live only in `web/app/globals.css`. That file is the single source of truth for those values. Do not copy token literals into components, inline styles, or this document.

## Source of truth

`web/app/globals.css` owns every colour, surface, spacing, radius, shadow, and type-stack decision. Components consume those tokens through class names. When a new surface, ink, or status treatment is required, add or reuse a token in `globals.css` first, then reference the token.

Semantic roles already defined there:

| Token | Role |
| --- | --- |
| `--paper` | Page canvas. Warm paper field behind every view. |
| `--panel` | Raised work surface for forms, result cards, metric tiles, and dialogs. |
| `--line` | Hairline borders, fieldset edges, table rules, and chart gridlines. |
| `--ink` | Primary reading text: titles, field values, table cells, metric figures. |
| `--muted` | Secondary text: ledes, empty-state copy, definition-term labels, timestamps, axis labels. |
| `--accent` | Brand and wayfinding: eyebrows, citation actions, pending outlines, focus rings, current nav. |
| `--accent-ink` | Text and icons that sit on a filled accent control. |
| `--danger` / `--danger-bg` | Blocking errors, failed requests, fail badges, missed thresholds. |
| `--warn` / `--warn-bg` | Escalation and caution that is not a request failure. |
| `--ok` | Success and pass. Pair with a quiet success surface derived from this token in `globals.css` when a filled pass badge is needed. |
| `--shadow` | Single elevation for panels and dialogs. Do not invent a second shadow scale. |
| `--radius` | Panel and dialog corner radius. Nested controls may use a tighter radius already present in `globals.css`; they must not introduce a new scale. |

The page canvas is `--paper` with a restrained accent wash at the top-left and a slightly deeper paper tone toward the bottom. That wash is atmosphere, not decoration. Keep it faint enough that `--ink` on `--paper` and `--panel` remains the figure-ground relationship.

`--ok` is reserved even though the M13 ticket desk never needed a pass state. M18 pass badges and in-threshold metrics use `--ok`. Do not recolour pass as `--accent`.

## M13 visual direction

The ticket desk is a light, editorial operations surface. It reads as a paper form and a result card, not as a dashboard product shot.

- Light colour scheme only (`color-scheme: light`).
- Warm paper canvas, cream panels, warm hairline borders.
- One accent: a deep teal used for eyebrows, primary actions, citation controls, pending state, and focus.
- Soft single shadow under panels and the citation dialog.
- Pill-shaped primary, secondary, citation, and badge controls.
- No dark theme, no neon, no glass, no multi-stop brand gradients.

Density is compact but not cramped. The page column is `min(1120px, calc(100% - 32px))` with `32px` top padding and `64px` bottom padding. Panels use `22px` padding. The two-column desk gap is `20px`. Body copy uses `line-height: 1.5`. Meta tiles and usage tiles sit in tight grids with `10px` gaps and `10px 12px` padding. Labels and definition terms are small, bold, and uppercase; values are bold `--ink`.

## Typography

Two families, already declared in `globals.css`:

- Headings (`h1`, `h2`, `h3`): Palatino, Palatino Linotype, Book Antiqua, Georgia, serif. Line height `1.15`.
- UI and body: Segoe UI, Helvetica Neue, Helvetica, Arial, sans-serif.

Hierarchy as shipped:

1. Eyebrow: accent, `0.82rem`, weight `700`, letter-spacing `0.12em`, uppercase. Names the surface (`Demo desk` on the ticket desk).
2. `h1`: `clamp(2rem, 4vw, 3.1rem)`, max width `16ch` on desktop. One per page.
3. Lede: `--muted`, max width `62ch`.
4. Panel `h2`: section title inside a panel (`New ticket`, `Triage result`, `No ticket yet`).
5. `h3`: ticket title (`1.35rem`) and subsection titles (`Drafted reply`, `Citations`).
6. Definition terms: `--muted`, `0.82rem`, weight `700`, uppercase, letter-spacing `0.04em`.
7. Definition values: weight `700`, `--ink`.

M18 reuses this stack. Metric figures are definition values, not a third display face. Do not import a webfont or switch headings to the sans stack.

## Layout grammar

The ticket desk (`/`) is a hero plus a two-column `.layout`:

- Left: form panel (title, body, sample-issue fieldset, submit).
- Right: result panel (`aria-live="polite"`) that swaps among empty, loading, error, and completed triage.

The completed card stacks a heading row (title plus optional escalation badge), ticket title, a three-column meta grid (category, priority, confidence), drafted reply, citation buttons, and a collapsed execution-trace disclosure. Trace timings and usage sit in a two-column usage grid. Citation snippets open in one native `dialog`, not an inline second card and not a second overlay.

Visual sign-off viewports, already used by `web/e2e/tickets-visual.spec.ts`:

- Desktop: `1280×720`. Two-column desk, three-column meta grid, constrained `h1`.
- Mobile: `390×844`. The `860px` breakpoint stacks `.layout`, `.meta-grid`, and `.usage-grid` to one column, drops the `h1` max-width, and tightens the page to `min(100% - 20px, 1120px)` with `20px` top padding.

M18 uses the same page column, hero, panel, and breakpoint. Do not introduce a wider dashboard canvas or a third desktop column that the ticket desk does not have.

## Interactive and keyboard states

Focus is always visible. `globals.css` draws a 3px accent outline at partial opacity with `2px` offset on text inputs, textareas, `button:focus-visible`, citation buttons, and sample options (`:focus-within`). New controls, including nav links, table sort buttons, and metric-card links, must join that rule. Do not rely on the browser default outline alone, and do not remove outlines.

Keyboard behaviour already required on the ticket desk:

- Tab order follows visual order: title, body, sample radios, submit, then result-panel actions.
- Enter in the title field submits the form.
- Empty title sets `aria-invalid`, associates the `role=alert` error through `aria-describedby`, and moves focus to the title textbox.
- Citation dialog is modal, labelled by its heading, and dismissed by an accessible Close control.
- Execution trace is a disclosure button with `aria-expanded` and `aria-controls`. Collapsed by default.

`prefers-reduced-motion: reduce` already disables animation and transition. Do not add motion that ignores that rule.

Primary actions are filled accent pills. Secondary actions are white pills with a `--line` border. Destructive or retry actions on an error banner stay secondary, not a second primary.

## Empty, loading, and error patterns

These four states are the M13 contract. M18 maps onto the same patterns.

**Empty.** The result panel keeps its `h2` and a muted sentence that says what to do next. Ticket desk copy: heading `No ticket yet`, then an instruction to submit a sample or a custom ticket. No illustration, no skeleton shimmer.

**Loading.** A `role=status` region with `aria-busy="true"`, dashed accent border, quiet accent wash, and a full sentence (`Looking up ticket and waiting for triage to complete.`). No spinner-only treatment. The pending region replaces empty copy; it does not stack on top of a stale completed card.

**Field error.** Inline `role=alert` under the field, `--danger` text, no banner. Submit does not start.

**Request error.** A `role=alert` banner on `--danger-bg` with `--danger` text, a full sentence, and a Retry button. Pending and completed cards are cleared. Retry after `202` repeats lookup, not a second submit.

**Escalation.** A `role=status` warn pill (`Escalated for human review`) in the card heading row. Hidden entirely when `escalated=false`. Colour is never the only signal.

M18 empty state uses the same panel pattern: a heading, a muted sentence that no eval run is available, and a reachable path back to the ticket desk. A missing or `{}` `web/public/evals/latest.json` must not crash or show the Next.js error overlay.

## Shared navigation shell

M13 ships no cross-view navigation. `web/app/layout.tsx` only sets `lang="en-GB"` and loads `globals.css`. M18 adds the eval metrics route at `/evals` and must introduce one shared shell used by both `/` (Ticket Desk) and `/evals` (Eval Metrics).

Rules for that shell:

- Place the shell in the root layout or a shared component imported by the layout. Do not fork a second header on the eval page.
- Keep the existing page column, paper canvas, eyebrow, and `h1` grammar. The shell sits above the hero; it does not replace the hero.
- Two destinations only: Ticket Desk (`/`) and Eval Metrics (`/evals`). Use real links (`role=link`) whose accessible names include `ticket` / `desk` and `eval` respectively, matching the M18 scenario that opens the eval view through a link or heading matching `/eval/i`.
- Mark the current view with `aria-current="page"` and the accent treatment already used for eyebrows. Do not invent a filled tab bar or a sidebar.
- Keyboard: both links are in tab order before page content. Focus rings match the existing 3px accent outline.
- From the eval empty state, the ticket desk remains reachable through this shell.
- Do not rewrite ticket-desk behaviour, copy, or form structure to make room for the shell. The shell is additive chrome.

Until that shell exists, do not lock visual regression baselines. Functional Playwright coverage remains the CI gate.

## KPI metric cards

M18 summarises the latest golden run with the same meta-tile grammar as the triage card: a muted uppercase label, a bold tabular figure, and a quiet inset surface inside a panel.

Primary cards, in this order:

1. Routing macro-F1 (`routing_macro_f1`)
2. Citation existence (`citation_existence`)
3. Guardrail catch rate (`guardrail_catch_rate`)
4. p95 latency (`p95_latency_ms`)
5. Average cost (`avg_cost_usd`)

The M18 spec also requires routing accuracy and groundedness as accessible text. Render those with the same card grammar, after the primary five, rather than as a second visual language. Schema validity may join that secondary row if shown.

Presentation rules:

- Show report values as stored (`0.84`, `1.0`, `120`, `0.01`). Do not silently convert fractions to percentages unless the label itself says percent.
- Put the unit in the label or as a suffix on the figure (`ms`, `USD`), not in a tooltip.
- Use `font-variant-numeric: tabular-nums` on every metric figure, case id, latency, cost, and timestamp.
- Cards wrap with the existing meta-grid: three columns on desktop, one column below `860px`. Five primary cards may sit as a wrapping row of the same tiles; they must not become a horizontally scrolling strip.
- Each card exposes its label and value as accessible text. Playwright must be able to read `0.84` (or the fixture value) without a CSS selector.
- Do not add sparklines inside KPI cards. Trend belongs in the chart section below.

## Pass/fail badges and threshold comparison

The pass flag is the M17 regression-gate boolean `passed`. It is not an M10 scorer field.

- Pass: accessible text matching `/pass/i`, `--ok` ink, pill shape matching the escalation badge.
- Fail: accessible text matching `/fail/i`, `--danger` ink on `--danger-bg`, same pill shape.
- Always render the word. Colour is supplementary.
- Place the badge in the eval hero or summary heading row, analogous to the escalation badge on the triage card.
- A failing run still shows every numeric metric.

Threshold comparison, when thresholds are available from the M17 gate:

- Floors: schema validity, routing accuracy, routing macro-F1, citation existence, guardrail catch rate, groundedness. A metric passes when actual `>=` floor.
- Ceilings: p95 latency, average cost. A metric passes when actual `<=` ceiling.
- Show actual, threshold, and signed diff for any metric that missed. In-bound metrics stay quiet; do not paint the whole card red.
- Per-case rows pass if and only if `category_match === true && escalation_match === true && citation_existence === 1.0`. Expose pass or fail as accessible text on the row.

## Eval runs table and trend charts

The M18 spec requires a per-case table for the latest run. If a later change adds a run history table or trend charts, they follow this section so they still match M13.

**Per-case table**

- Use `role=table` (or a grid with equivalent roles). Case ids are visible text.
- Columns stay few: case id, expected category, predicted category, citation existence, pass/fail. Add escalation match when it explains a fail.
- Header cells use the muted uppercase definition-term style. Body cells use `--ink`. Numeric cells use tabular numerals and right-align.
- Row pass/fail is text, optionally reinforced with `--ok` or `--danger`. Do not use colour-only dots.
- Borders come from `--line`. No zebra striping beyond the existing panel/paper contrast. No sticky rainbow header.

**Run history table** (only if added)

- One row per eval run: timestamp, pass/fail text, the five primary KPIs.
- Timestamps and figures use tabular numerals.
- Newest run first. The latest-run summary above the table remains the source of the pass badge.

**Trend and metric charts** (only if added)

- Restrained palette: `--accent` for the primary series, `--muted` for secondary series, `--line` for gridlines, `--ok` / `--danger` only to mark pass or fail against a threshold.
- No more than two series on one chart. No area fills with gradients. No 3D, no donuts for a single KPI, no chart junk.
- Threshold lines are dashed `--line` or `--warn`, labelled with the threshold value as text.
- Every chart has a nearby text equivalent: the same figures in the KPI cards or table. Charts are never the only way to read a value.
- Axis labels use `--muted`. Tick figures use tabular numerals and meet WCAG AA against `--panel`.
- Prefer a simple SVG or CSS bar/line drawn from tokens. Do not add a chart library whose default theme is purple, neon, or glassy.

## Accessibility floor

- WCAG AA contrast for text and interactive controls against `--paper`, `--panel`, `--danger-bg`, and `--warn-bg`. `--muted` is for secondary copy, not for metric figures or table values.
- Playwright functional tests query roles, accessible names, labels, and visible text only. Required roles already in use: `heading`, `textbox`, `radio`, `button`, `status`, `alert`, `region`, `dialog`, `link`, `table`.
- Visible focus rings on every interactive element, including new nav links.
- `tabular-nums` on metrics, identifiers, latencies, costs, token counts, and timestamps.
- Status is never colour alone: pair badges with Pass, Fail, Escalated, or equivalent text.
- Loading uses `role=status` or `aria-busy`. Errors use `role=alert`.
- The citation dialog remains the only modal pattern. It traps attention only while open and restores a close path.
- `lang="en-GB"` stays on the root `html` element.

## Testing and CI

Functional coverage lives in `web/e2e/tickets.spec.ts` and, after M18, `web/e2e/evals.spec.ts`. Visual captures live in `web/e2e/tickets-visual.spec.ts` and write deterministic screenshots for human sign-off. Baseline assertions stay off until `VISUAL_BASELINES=1` and until the shared nav shell has settled.

CI for the Next.js app is `.github/workflows/web.yml`: install, lint, `tsc --noEmit`, production build, and the Playwright functional suite on Chromium. That workflow does not run screenshot capture and does not lock pixel baselines.

## Never do

- Generic purple or neon gradients, glow, or candy accent ramps.
- Glassmorphism, frosted panels, or translucent cards over photography.
- Unrequested modal-on-modal flows. One citation dialog is the established overlay; do not stack a second dialog, drawer, or toast modal on top of it.
- Hardcoded hex colours in components, inline styles, or new CSS that bypass `globals.css` tokens.
- DOM snapshot tests, CSS-class selectors, or `page.locator('#id')` as the primary Playwright assertion.
- A second type pairing, a dark theme, or a dashboard chrome that the ticket desk does not share.
- Spinner-only loading, colour-only pass/fail, or charts as the sole presentation of a metric.
- Locking visual regression baselines in CI before the M18 shared nav shell is in place and screenshots are human-signed-off.
