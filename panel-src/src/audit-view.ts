import { css, html, nothing, type TemplateResult } from "lit";

import { nearestLevel, reservePrice, STATUS_LABEL, type AuditNumbers, type AuditPayload, type AuditReserve, type AuditResult } from "./audit";
import { donateHint } from "./donate-hint";
import { formatReportValue } from "./monthly-report";
import type { OptionCtx } from "./options-view";

export interface AuditUiCtx extends OptionCtx {
  audit?: AuditPayload;
  auditNotice?: string;
  /** Slider positions for winter and summer, unset until the user moves one. */
  auditReserve?: [number, number];
  onAuditRun: () => void;
  onAuditReserve: (value: [number, number]) => void;
}

function numbers(c: AuditUiCtx, r: AuditResult, now: AuditNumbers): TemplateResult {
  const { t } = c.i18n;
  const lang = c.hass.language || "de";
  const rows: [string, "eur0" | "kwh" | "pct" | "count", keyof AuditNumbers][] = [
    ...(r.euro ? [[t("auditNet"), "eur0", "net"] as [string, "eur0", "net"]] : []),
    [t("monthlyReportImport"), "kwh", "import"],
    [t("monthlyReportAutarky"), "pct", "autarky"],
    [t("auditCycles"), "count", "cycles"],
  ];
  const show = (value: number, unit: (typeof rows)[number][1]) =>
    unit === "count" ? Math.round(value).toLocaleString(lang) : formatReportValue(value, unit, lang);
  return html`<section class="card mr-table"><table>
    <caption>${t(r.full_year ? "auditPerYear" : "auditPerPeriod", { days: r.days })}</caption>
    <thead><tr><th scope="col">${t("monthlyReportValue")}</th><th scope="col">${t("auditToday")}</th>
      ${r.combined ? html`<th scope="col">${t("auditAfter")}</th>` : nothing}</tr></thead>
    <tbody>${rows.map(([label, unit, key]) => html`<tr><th scope="row">${label}</th><td>${show(now[key], unit)}</td>
      ${r.combined ? html`<td><b>${show(r.combined[key], unit)}</b></td>` : nothing}</tr>`)}</tbody>
  </table></section>`;
}

function steps(c: AuditUiCtx, r: AuditResult): TemplateResult | typeof nothing {
  if (!r.steps.length) return nothing;
  const { t } = c.i18n;
  return html`<section class="card mr-text">
    <h4>${t("auditSteps")}</h4>
    <ol class="audit-steps">${r.steps.map((step) => html`<li>
      <div class="audit-step"><b>${step.title}</b><strong>${step.gain}</strong></div>
      ${step.wish ? html`<span class="audit-chip is-choose">${t("auditChoose")}</span>` : nothing}
      <p>${step.text}</p>
      <ul class="audit-changes" aria-label=${t("auditSet")}>${step.changes.map((change) => html`<li>${change.label}: <b>${change.value}</b></li>`)}</ul>
    </li>`)}</ol>
    ${r.steps.length > 1 ? html`<p>${t("auditTogether")}</p>` : nothing}
  </section>`;
}

function reserve(c: AuditUiCtx, r: AuditResult, data: AuditReserve): TemplateResult {
  const { t } = c.i18n;
  const lang = c.hass.language || "de";
  const picked = c.auditReserve ?? [nearestLevel(data.levels, data.now[0]), nearestLevel(data.levels, data.now[1])];
  const [winter, summer] = picked;
  const hours = (value: number) => Math.round(value).toLocaleString(lang);
  const top = Math.max(1, reservePrice(data, data.levels.length - 1, data.levels.length - 1));
  const price = reservePrice(data, winter, summer);
  const slider = (label: string, index: number, value: number, runtime: number) => html`<label class="audit-slider">
    <span>${label}<b>${data.levels[value]} %</b></span>
    <input type="range" min="0" max=${data.levels.length - 1} step="1" .value=${String(value)}
      aria-valuetext="${data.levels[value]} %, ${t("auditHours", { h: hours(runtime) })}"
      @input=${(e: Event) => {
        const next: [number, number] = [winter, summer];
        next[index] = Number((e.target as HTMLInputElement).value);
        c.onAuditReserve(next);
      }} />
    <small>${t("auditHours", { h: hours(runtime) })}</small>
  </label>`;
  return html`<section class="card mr-text audit-reserve">
    <h4>${t("auditReserveTitle")}</h4>
    <p>${t("auditReserveLead")}</p>
    ${slider(t("auditWinter"), 0, winter, data.winter_hours[winter])}
    ${slider(t("auditSummer"), 1, summer, data.summer_hours[summer])}
    <output class="audit-price" aria-live="polite">
      <strong>${t(r.full_year ? "auditPriceYear" : "auditPricePeriod", { eur: formatReportValue(price, "eur0", lang), days: r.days })}</strong>
      <i style="width:${(price / top) * 100}%"></i>
    </output>
  </section>`;
}

function auditBody(c: AuditUiCtx, r: AuditResult): TemplateResult {
  const { t } = c.i18n;
  const lang = c.hass.language || "de";
  return html`
    <section class="card mr-text"><h3>${r.headline}</h3><p>${r.lead}</p>${r.notes.map((note) => html`<p>${note}</p>`)}</section>
    ${steps(c, r)}
    ${r.now ? numbers(c, r, r.now) : nothing}
    ${r.reserve ? reserve(c, r, r.reserve) : nothing}
    ${r.areas.map((area) => {
      const open = area.checks.filter((check) => check.status === "change" || check.status === "tidy").length;
      return html`<section class="card mr-text"><details ?open=${open > 0}>
        <summary><h4>${area.title}</h4><span>${open ? t("auditOpen", { n: open }) : t("auditNoOpen")}</span></summary>
        <ul class="audit-checks">${area.checks.map((check) => html`<li>
          <div><b>${check.title}</b><span class="audit-chip is-${check.status}">${t(STATUS_LABEL[check.status])}</span></div>
          <p>${check.text}</p></li>`)}</ul>
      </details></section>`;
    })}
    ${donateHint(t)}
    <p class="ai-note">${r.method} ${t("auditCreated", { when: new Date(r.created).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" }) })}</p>`;
}

export function auditSection(c: AuditUiCtx): TemplateResult {
  const { t } = c.i18n;
  const payload = c.audit;
  const notice = c.auditNotice ? html`<p class="mr-notice" role="alert">${c.auditNotice}</p>` : nothing;
  if (!payload) {
    return html`<div class="monthly-report">${c.auditNotice ? notice : html`<p role="status">${t("auditLoading")}</p>`}</div>`;
  }
  return html`<div class="monthly-report audit" aria-busy=${payload.running ? "true" : "false"}>
    <p>${t("auditLead")}</p>
    ${payload.running
      ? html`<div class="audit-progress" role="progressbar" aria-label=${t("auditRunning")} aria-valuemin="0" aria-valuemax="100" aria-valuenow=${payload.progress}>
          <span>${t("auditRunning")} ${payload.progress} %</span><div><i style="width:${payload.progress}%"></i></div></div>`
      : html`<div class="mr-bar"><button class="btn" ?disabled=${!c.isAdmin} @click=${() => c.onAuditRun()}>
          ${t(payload.result ? "auditRedo" : "auditStart")}</button></div>
          ${c.isAdmin ? nothing : html`<p>${t("auditForbidden")}</p>`}`}
    ${notice}
    ${payload.error && !payload.running ? html`<p class="mr-notice" role="alert">${t("auditFailed")}</p>` : nothing}
    ${payload.result ? auditBody(c, payload.result) : nothing}
  </div>`;
}

export const auditStyles = css`
  .audit-steps { margin: 0; padding-inline-start: 20px; display: grid; gap: 18px; }
  .audit-steps > li { padding-inline-start: 4px; }
  .audit-steps > li > * + * { margin-top: 6px; }
  .audit-step { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 16px; }
  .audit-step b { flex: 1 1 260px; color: var(--text); font-size: 15px; }
  .audit-step strong { color: var(--text); font-size: 17px; font-weight: 650; }
  .mr-text .audit-changes { margin: 6px 0 0; padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 6px; }
  .audit-changes li { padding: 4px 10px; border: 1px solid var(--stroke); border-radius: var(--radius-sm); font-size: 13px; color: var(--secondary); }
  .audit-changes b { color: var(--text); }
  .audit-chip { display: inline-block; padding: 2px 10px; border-radius: 999px; border: 1px solid var(--stroke); font-size: 12px; font-weight: 600; color: var(--text); white-space: nowrap; }
  .audit-chip.is-ok { border-color: var(--ok); }
  .audit-chip:is(.is-change, .is-tidy) { border-color: var(--warn); background: color-mix(in srgb, var(--warn) 16%, transparent); }
  .audit-chip.is-choose { border-color: var(--accent); background: var(--accent-wash); }
  .audit-chip.is-skipped { color: var(--secondary); border-style: dashed; }
  .audit summary { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 4px 12px; min-height: 32px; }
  .audit summary span { font-size: 13px; color: var(--secondary); }
  .audit-checks { margin: 0; padding: 0; list-style: none; }
  .mr-text .audit-checks { padding: 0; gap: 0; }
  .audit-checks li { padding: 12px 0; border-top: 1px solid var(--stroke); display: grid; gap: 4px; }
  .audit-checks li > div { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .audit-checks b { color: var(--text); }
  .audit-slider { display: grid; gap: 4px; }
  .audit-slider span { display: flex; justify-content: space-between; color: var(--text); }
  .audit-slider input { width: 100%; min-height: 32px; accent-color: var(--accent); }
  .audit-slider small { color: var(--secondary); font-size: 13px; }
  .audit-price { display: grid; gap: 8px; }
  .audit-price strong { color: var(--text); font-size: 20px; font-weight: 650; font-variant-numeric: tabular-nums; }
  .audit-price i, .audit-progress i { display: block; height: 8px; border-radius: 4px; background: var(--accent); }
  .audit-progress { display: grid; gap: 8px; color: var(--text); }
  .audit-progress div { border-radius: 4px; background: var(--fill); overflow: hidden; }
  .audit input[type="range"]:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
`;
