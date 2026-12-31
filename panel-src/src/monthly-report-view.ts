import { css, html, nothing, type TemplateResult } from "lit";

import { aiReportBody, aiReportCard, aiReportStyles } from "./ai-report-view";
import { donateHint } from "./donate-hint";
import type { OptionCtx } from "./options-view";
import {
  formatReportValue,
  monthName,
  REPORT_ROWS,
  shownMonth,
  type MonthlyReport,
  type MonthlyReportPayload,
} from "./monthly-report";

export interface MonthlyReportUiCtx extends OptionCtx {
  monthlyReport?: MonthlyReportPayload;
  monthlyReportMonth?: string;
  monthlyReportBusy: boolean;
  monthlyReportNotice?: string;
  onMonthlyReportMonth: (month: string) => void;
  onMonthlyReportRun: (month: string) => void;
  aiReportBusy: boolean;
  onAiReportRun: (month: string) => void;
}

function reportBody(c: MonthlyReportUiCtx, report: MonthlyReport): TemplateResult {
  const { t } = c.i18n;
  const lang = c.hass.language || "de";
  const rows = REPORT_ROWS.filter((row) => typeof report.values[row.key] === "number");
  const { previous, year_ago: yearAgo } = report;
  return html`<section class="card mr-text">
      <h3>${report.text.headline}</h3>
      ${report.text.summary.map((line) => html`<p>${line}</p>`)}
    </section>
    ${report.ai && !report.text.findings.length ? nothing : html`<section class="card mr-text">
      <h4>${t("monthlyReportFindings")}</h4>
      ${report.text.findings.length
        ? html`<ul>${report.text.findings.map((line) => html`<li>${line}</li>`)}</ul>`
        : html`<p>${t("monthlyReportNoFindings")}</p>`}
    </section>`}
    <section class="card mr-table">
      <table>
        <caption>${t("monthlyReportNumbers")}</caption>
        <thead><tr>
          <th scope="col">${t("monthlyReportValue")}</th>
          <th scope="col">${report.text.title}</th>
          ${previous ? html`<th scope="col">${t("monthlyReportBefore")}</th>` : nothing}
          ${yearAgo ? html`<th scope="col">${t("monthlyReportYearAgo")}</th>` : nothing}
        </tr></thead>
        <tbody>${rows.map((row) => html`<tr>
          <th scope="row">${t(row.label)}</th>
          <td><b>${formatReportValue(report.values[row.key], row.unit, lang)}</b></td>
          ${previous ? html`<td>${formatReportValue(previous.values[row.key], row.unit, lang)}</td>` : nothing}
          ${yearAgo ? html`<td>${formatReportValue(yearAgo.values[row.key], row.unit, lang)}</td>` : nothing}
        </tr>`)}</tbody>
      </table>
    </section>`;
}

export function monthlyReportSection(c: MonthlyReportUiCtx): TemplateResult {
  const { t } = c.i18n;
  const payload = c.monthlyReport;
  const notice = c.monthlyReportNotice ? html`<p class="mr-notice" role="alert">${c.monthlyReportNotice}</p>` : nothing;
  if (!payload) {
    return html`<div class="monthly-report">${c.monthlyReportNotice ? notice : html`<p role="status">${t("monthlyReportBusy")}</p>`}</div>`;
  }
  const month = shownMonth(payload, c.monthlyReportMonth);
  const report = payload.reports[month];
  return html`<div class="monthly-report" aria-busy=${c.monthlyReportBusy ? "true" : "false"}>
    <p>${t("monthlyReportLead")}</p>
    <div class="mr-bar">
      <label><span>${t("monthlyReportMonth")}</span>
        <select ?disabled=${c.monthlyReportBusy}
          @change=${(e: Event) => c.onMonthlyReportMonth((e.target as HTMLSelectElement).value)}>
          ${payload.months.map((m) => html`<option value=${m} .selected=${m === month}>${monthName(m, c.hass.language || "de")}</option>`)}
        </select></label>
      <button class="btn" ?disabled=${c.monthlyReportBusy} @click=${() => c.onMonthlyReportRun(month)}>
        ${t(c.monthlyReportBusy && !c.aiReportBusy ? "monthlyReportBusy" : report ? "monthlyReportRedo" : "monthlyReportCreate")}
      </button>
    </div>
    ${notice}
    ${report
      ? html`${report.ai ? aiReportBody(c, report, report.ai) : aiReportCard(c, report)}
          ${reportBody(c, report)} ${donateHint(t)} ${report.ai ? aiReportCard(c, report) : nothing}`
      : html`<p>${t("monthlyReportNone")}</p>`}
  </div>`;
}

export const monthlyReportStyles = css`
  .monthly-report {
    --secondary: color-mix(in srgb, var(--muted) 74%, var(--text));
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--gap-block);
    font-size: 14px;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }
  .monthly-report p { margin: 0; color: var(--secondary); }
  .monthly-report .mr-notice { color: var(--warn); }
  .mr-bar { display: flex; flex-wrap: wrap; align-items: end; gap: 12px; }
  .mr-bar label { display: grid; gap: 4px; color: var(--secondary); font-size: 13px; }
  .mr-bar select {
    min-height: 40px;
    padding: 6px 12px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--stroke);
    background: var(--glass);
    color: var(--text);
    font: inherit;
  }
  .mr-bar :is(select, button):focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .mr-text { display: grid; gap: 8px; }
  .monthly-report :is(h3, h4, caption) {
    margin: 0;
    color: var(--text);
    font-size: 15px;
    font-weight: 650;
    letter-spacing: -0.02em;
    text-align: start;
    text-transform: none;
  }
  .monthly-report h3 { font-size: 20px; line-height: 1.3; text-wrap: balance; }
  .mr-text ul { margin: 0; padding-inline-start: 18px; display: grid; gap: 8px; }
  .mr-table table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
  .mr-table caption { padding-bottom: 8px; }
  .mr-table :is(th, td) { padding: 8px 0 8px 10px; text-align: end; font-weight: 400; border-top: 1px solid var(--stroke); }
  .mr-table :is(th, td):first-child { padding-inline-start: 0; text-align: start; }
  .mr-table :is(thead th, td) { color: var(--secondary); }
  .mr-table thead th { font-size: 12px; border-top: 0; }
  .mr-table td b { color: var(--text); font-weight: 600; }
  ${aiReportStyles}
`;
