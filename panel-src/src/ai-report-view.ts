import { css, html, nothing, svg, type TemplateResult } from "lit";

import { CAR_DAY_KWH, formatReportValue, socLines, type AiReport, type MonthlyReport, type ReportDay } from "./monthly-report";
import type { MonthlyReportUiCtx } from "./monthly-report-view";

const DONATE_URL = "https://www.paypal.com/paypalme/tommigraf";

const shortDay = (day: string, lang: string): string => {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(lang, { day: "numeric", month: "short" });
};

const axis = (daily: ReportDay[], lang: string): TemplateResult =>
  html`<div class="ai-axis" aria-hidden="true"><span>${shortDay(daily[0].day, lang)}</span><span>${shortDay(daily[daily.length - 1].day, lang)}</span></div>`;

function costChart(c: MonthlyReportUiCtx, daily: ReportDay[]): TemplateResult {
  const { t } = c.i18n;
  const lang = c.hass.language || "de";
  const top = daily.reduce((a, b) => (b.cost > a.cost ? b : a));
  const anyCar = daily.some((d) => d.car >= CAR_DAY_KWH);
  const peak = t("aiReportCostPeak", { cost: formatReportValue(top.cost, "eur", lang), day: shortDay(top.day, lang) });
  return html`<figure class="card ai-chart">
    <figcaption><b>${t("aiReportCostChart")}</b><span>${peak}</span></figcaption>
    ${anyCar
      ? html`<div class="ai-legend"><span><i class="house"></i>${t("aiReportDayHouse")}</span><span><i class="car"></i>${t("aiReportDayCar")}</span></div>`
      : nothing}
    <div class="ai-bars" role="img" aria-label="${t("aiReportCostChart")}. ${peak}">
      ${daily.map(
        (d) => html`<div title="${shortDay(d.day, lang)}: ${formatReportValue(d.cost, "eur", lang)}${d.car >= CAR_DAY_KWH ? `, ${t("monthlyReportWallbox")} ${formatReportValue(d.car, "kwh", lang)}` : ""}">
          <i class=${d.car >= CAR_DAY_KWH ? "car" : "house"} style="height:${top.cost > 0 ? (d.cost / top.cost) * 100 : 0}%"></i></div>`,
      )}
    </div>
    ${axis(daily, lang)}
    <details><summary>${t("aiReportTable")}</summary>
      <div class="mr-table ai-scroll" tabindex="0" role="region" aria-label=${t("aiReportTable")}><table>
        <thead><tr><th scope="col">${t("aiReportDay")}</th><th scope="col">${t("aiReportCost")}</th><th scope="col">${t("monthlyReportImport")}</th>
          <th scope="col">${t("monthlyReportWallbox")}</th><th scope="col">${t("aiReportSoc")}</th></tr></thead>
        <tbody>${daily.map((d) => html`<tr><th scope="row">${shortDay(d.day, lang)}</th><td>${formatReportValue(d.cost, "eur", lang)}</td>
          <td>${formatReportValue(d.grid, "kwh", lang)}</td><td>${formatReportValue(d.car, "kwh", lang)}</td><td>${formatReportValue(d.soc, "pct", lang)}</td></tr>`)}</tbody>
      </table></div>
    </details>
  </figure>`;
}

function socChart(c: MonthlyReportUiCtx, daily: ReportDay[], mean: number | undefined): TemplateResult | typeof nothing {
  const lines = socLines(daily);
  if (!lines.length) return nothing;
  const { t } = c.i18n;
  const lang = c.hass.language || "de";
  const label = t("aiReportSocMean", { soc: formatReportValue(mean, "pct", lang) });
  return html`<figure class="ai-chart">
    <figcaption><b>${t("aiReportSocChart")}</b><span>${label}</span></figcaption>
    <div class="ai-line">
      <span aria-hidden="true">100 %</span>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="${t("aiReportSocChart")}. ${label}">
        ${[0, 50, 100].map((y) => svg`<line x1="0" x2="100" y1=${y} y2=${y}></line>`)}
        ${lines.map((points) => svg`<polyline points=${points}></polyline>`)}
      </svg>
      <span aria-hidden="true">0 %</span>
    </div>
    ${axis(daily, lang)}
  </figure>`;
}

function loadBars(c: MonthlyReportUiCtx, base: number | undefined, car: number | undefined): TemplateResult | typeof nothing {
  if (!base || !car) return nothing;
  const { t } = c.i18n;
  const lang = c.hass.language || "de";
  const max = Math.max(base, car);
  const bar = (label: string, value: number, kind: string) => html`<div><span>${label}</span><b>${t("aiReportUpTo", { value: formatReportValue(value, "eur0", lang) })}</b>
    <i class=${kind} style="width:${(value / max) * 100}%"></i></div>`;
  return html`<div class="ai-compare">${bar(t("aiReportBaseLoad"), base, "house")}${bar(t("aiReportCar"), car, "car")}</div>`;
}

export function aiReportBody(c: MonthlyReportUiCtx, report: MonthlyReport, ai: AiReport): TemplateResult {
  const { t } = c.i18n;
  const facts = report.analysis?.facts ?? {};
  const daily = report.analysis?.daily ?? [];
  return html`<article class="ai-report" lang=${ai.lang}>
    <section class="card mr-text"><h3>${ai.headline}</h3><p>${ai.intro}</p></section>
    ${daily.length > 1 ? costChart(c, daily) : nothing}
    ${ai.sections.map((s) => html`<section class="card mr-text"><h4>${s.title}</h4><p>${s.text}</p>
      ${s.id === "base_load" ? loadBars(c, facts.base_load_cost, facts.car_cost) : nothing}
      ${s.id === "battery_idle" ? socChart(c, daily, facts.soc_mean) : nothing}
    </section>`)}
    ${ai.steps.length
      ? html`<section class="card mr-text"><h4>${t("aiReportSteps")}</h4><ol>${ai.steps.map((s) => html`<li>${s}</li>`)}</ol>
          ${ai.sections.some((s) => s.id === "base_load") ? html`<p class="ai-note">${t("aiReportSafety")}</p>` : nothing}</section>`
      : nothing}
    ${ai.skips ? html`<section class="card mr-text"><h4>${t("aiReportSkips")}</h4><p>${ai.skips}</p></section>` : nothing}
    <section class="card mr-text"><h4>${t("aiReportOutlook")}</h4><p>${ai.outlook}</p><p><b>${ai.question}</b></p></section>
    <p class="ai-note">${t("aiReportMethod")}</p>
    <p class="ai-note">${t("aiReportDonate")} <a href=${DONATE_URL} target="_blank" rel="noopener noreferrer">${t("aiReportDonateLink")}</a></p>
  </article>`;
}

/** Consent, choice of AI and the exact data, plus the button that starts it. */
export function aiReportCard(c: MonthlyReportUiCtx, report: MonthlyReport): TemplateResult {
  const { t } = c.i18n;
  const info = c.monthlyReport?.ai;
  const enabled = c.options.ai_report_enabled === true;
  const entities = info?.entities ?? [];
  const chosen = typeof c.options.ai_report_entity === "string" ? c.options.ai_report_entity : "";
  return html`<section class="card mr-text ai-setup">
    <div class="ai-head"><h4 id="ai-report-title">${t("aiReportTitle")}</h4>
      <button class="switch ${enabled ? "on" : ""}" role="switch" aria-checked=${enabled ? "true" : "false"} aria-labelledby="ai-report-title"
        ?disabled=${!c.isAdmin || !c.ready || c.pending.has("ai_report_enabled") || (!enabled && (!info?.available || !report.prompt))}
        @click=${() => c.onChange("ai_report_enabled", !enabled)}></button></div>
    <p>${t("aiReportLead")}</p>
    ${info?.available ? nothing : html`<p class="mr-notice">${t("aiReportUnavailable")}</p>`}
    ${report.prompt
      ? html`<p>${t("aiReportPrivacy")}</p>
          <details ?open=${!enabled}><summary>${t("aiReportPreview")}</summary>
            <pre class="ai-scroll" tabindex="0" role="region" aria-label=${t("aiReportPreview")}>${report.prompt}</pre></details>`
      : html`<p>${t("aiReportRedoFirst")}</p>`}
    ${enabled && entities.length
      ? html`<div class="mr-bar"><label><span>${t("aiReportEntity")}</span>
          <select ?disabled=${!c.isAdmin || c.pending.has("ai_report_entity")}
            @change=${(e: Event) => c.onChange("ai_report_entity", (e.target as HTMLSelectElement).value || null)}>
            <option value="" .selected=${!chosen}>${t("aiReportEntityDefault")}</option>
            ${entities.map((e) => html`<option value=${e.id} .selected=${e.id === chosen}>${e.name}</option>`)}
          </select></label></div>`
      : nothing}
    ${enabled && report.prompt
      ? html`<div><button class="btn" ?disabled=${!c.isAdmin || !info?.available || info.running || c.monthlyReportBusy} @click=${() => c.onAiReportRun(report.month)}>
          ${t(report.ai ? "aiReportRedo" : "aiReportCreate")}</button></div>`
      : nothing}
    ${c.aiReportBusy || info?.running ? html`<p role="status">${t(c.aiReportBusy ? "aiReportBusy" : "aiReportRunning")}</p>` : nothing}
  </section>`;
}

export const aiReportStyles = css`
  .ai-report { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--gap-block); }
  .ai-report .mr-text p { color: var(--text); }
  .monthly-report .ai-note { font-size: 13px; color: var(--secondary); }
  .ai-note a { color: inherit; text-decoration: underline; }
  .ai-report ol { margin: 0; padding-inline-start: 20px; display: grid; gap: 8px; }
  .ai-chart { margin: 0; display: grid; gap: 8px; }
  .ai-chart figcaption { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; }
  .ai-chart figcaption span, .ai-legend, .ai-axis, .ai-line > span { color: var(--secondary); font-size: 12px; }
  .ai-legend { display: flex; flex-wrap: wrap; gap: 4px 16px; }
  .ai-legend span { display: inline-flex; align-items: center; gap: 6px; }
  .ai-legend i { width: 10px; height: 10px; border-radius: 3px; }
  .ai-report i.house { background: #3987e5; background: light-dark(#257de0, #3987e5); }
  .ai-report i.car { background: #d95926; background: light-dark(#f47230, #d95926); }
  .ai-bars { display: flex; align-items: stretch; height: 150px; border-bottom: 1px solid var(--stroke); }
  .ai-bars div { flex: 1; min-width: 0; display: flex; align-items: flex-end; padding: 0 1px; }
  .ai-bars div:hover { background: var(--fill); }
  .ai-bars i { width: 100%; min-height: 1px; border-radius: 4px 4px 0 0; }
  .ai-axis { display: flex; justify-content: space-between; }
  .ai-line { display: grid; gap: 2px; }
  .ai-line svg { width: 100%; height: 110px; overflow: visible; }
  .ai-line line { stroke: var(--stroke); stroke-width: 1; vector-effect: non-scaling-stroke; }
  .ai-line polyline {
    fill: none;
    stroke: #3987e5;
    stroke: light-dark(#257de0, #3987e5);
    stroke-width: 2;
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }
  .ai-compare { display: grid; gap: 10px; }
  .ai-compare div { display: grid; grid-template-columns: 1fr auto; gap: 4px 12px; }
  .ai-compare i { grid-column: 1 / -1; height: 10px; border-radius: 0 4px 4px 0; }
  .ai-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .monthly-report summary { cursor: pointer; padding: 6px 0; color: var(--text); }
  .ai-scroll { max-height: 280px; overflow: auto; }
  .ai-setup pre { margin: 0; padding: 12px; border-radius: var(--radius-sm); background: var(--field); font-size: 12px; line-height: 1.5; white-space: pre-wrap; }
  .monthly-report :is(summary, .ai-scroll, .switch, a):focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
`;
