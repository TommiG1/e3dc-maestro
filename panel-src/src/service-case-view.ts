import { css, html, nothing, type TemplateResult } from "lit";

import type { OptionCtx } from "./options-view";
import { localDay, noteChanged, SERVICE_CASES, type ServiceCaseDoc, type ServiceCaseSection, type ServiceCaseState } from "./service-case";

export interface ServiceCaseUiCtx extends OptionCtx {
  serviceCase: ServiceCaseState;
  onServiceCaseChange: (patch: Partial<ServiceCaseState>) => void;
  onServiceCaseBuild: () => void;
  onServiceCaseAi: () => void;
  onServiceCasePrint: () => void;
}

function form(c: ServiceCaseUiCtx, s: ServiceCaseState): TemplateResult {
  const { t } = c.i18n;
  const locked = !c.isAdmin || !!s.busy;
  return html`<section class="card mr-text sc-form">
    <fieldset ?disabled=${locked}>
      <legend>${t("serviceCaseTopic")}</legend>
      <div class="sc-topics">${SERVICE_CASES.map(({ id, label }) => html`<label>
        <input type="radio" name="service-case" value=${id} .checked=${s.topic === id}
          @change=${() => c.onServiceCaseChange({ topic: id, doc: undefined, notice: undefined })} /><span>${t(label)}</span></label>`)}</div>
    </fieldset>
    <label class="sc-field"><span>${t("serviceCaseDay")}</span>
      <input type="date" .value=${s.day} max=${localDay()} ?disabled=${locked}
        @change=${(e: Event) => {
          const day = (e.target as HTMLInputElement).value;
          if (day) c.onServiceCaseChange({ day, doc: undefined, notice: undefined });
        }} /></label>
    <label class="sc-field"><span>${t("serviceCaseNote")}</span>
      <textarea rows="3" maxlength="1500" placeholder=${t("serviceCaseNoteHint")} .value=${s.note} ?disabled=${locked}
        @input=${(e: Event) => c.onServiceCaseChange({ note: (e.target as HTMLTextAreaElement).value })}></textarea></label>
    ${noteChanged(s) ? html`<p role="status">${t("serviceCaseAiStale")}</p>` : nothing}
    <div><button type="button" class="btn primary" ?disabled=${locked} @click=${() => c.onServiceCaseBuild()}>
      ${t(s.busy === "build" ? "serviceCaseBusy" : s.doc ? "serviceCaseRebuild" : "serviceCaseBuild")}</button></div>
    ${c.isAdmin ? nothing : html`<p>${t("serviceCaseForbidden")}</p>`}
  </section>`;
}

function ai(c: ServiceCaseUiCtx, s: ServiceCaseState, doc: ServiceCaseDoc): TemplateResult {
  const { t } = c.i18n;
  return html`<section class="card mr-text"><details>
    <summary><h4>${t("serviceCaseAiTitle")}</h4></summary>
    ${doc.ai
      ? html`<p>${t("serviceCaseAiLead")}</p><pre class="sc-prompt" tabindex="0">${doc.prompt}</pre>
          <button type="button" class="btn" ?disabled=${!!s.busy || noteChanged(s)} @click=${() => c.onServiceCaseAi()}>
            ${t(s.busy === "ai" ? "serviceCaseAiBusy" : "serviceCaseAiSend")}</button>`
      : html`<p>${t("serviceCaseAiNone")}</p>`}
  </details></section>`;
}

function evidence(c: ServiceCaseUiCtx, s: ServiceCaseState, section: ServiceCaseSection): TemplateResult {
  const { t } = c.i18n;
  const shown = !s.hide.includes(section.id);
  return html`<li class=${shown ? "" : "is-off"}>
    <label><input type="checkbox" .checked=${shown} aria-label="${t("serviceCaseInclude")}: ${section.title}"
      @change=${() => c.onServiceCaseChange({ hide: shown ? [...s.hide, section.id] : s.hide.filter((id) => id !== section.id) })} />
      <b>${section.title}</b></label>
    ${section.text.map((line) => html`<p>${line}</p>`)}
    ${section.rows.length
      ? html`<div class="sc-table" tabindex="0" role="region" aria-label=${section.title}><table>
          ${section.head.length ? html`<thead><tr>${section.head.map((h) => html`<th scope="col">${h}</th>`)}</tr></thead>` : nothing}
          <tbody>${section.rows.map((row) => html`<tr>${row.map((cell) => html`<td>${cell}</td>`)}</tr>`)}</tbody>
        </table></div>`
      : nothing}
    ${section.source ? html`<small>${section.source}</small>` : nothing}
  </li>`;
}

export function serviceCaseSection(c: ServiceCaseUiCtx): TemplateResult {
  const { t } = c.i18n;
  const s = c.serviceCase;
  const { doc } = s;
  return html`<div class="monthly-report service-case" aria-busy=${s.busy ? "true" : "false"}>
    <p>${t("serviceCaseLead")}</p>
    ${form(c, s)}
    ${s.notice ? html`<p class="mr-notice" role="alert">${t(s.notice)}</p>` : nothing}
    ${doc
      ? html`${doc.notice ? html`<section class="card mr-text sc-own" role="status"><h4>${t("serviceCaseOwn")}</h4><p>${doc.notice}</p></section>` : nothing}
          ${ai(c, s, doc)}
          <section class="card mr-text">
            <label class="sc-field"><h4>${t("serviceCaseLetter")}</h4><span>${t("serviceCaseLetterHint")}</span>
              <textarea rows="18" maxlength="6000" .value=${s.letter}
                @input=${(e: Event) => c.onServiceCaseChange({ letter: (e.target as HTMLTextAreaElement).value })}></textarea></label>
          </section>
          <section class="card mr-text"><h4>${t("serviceCaseEvidence")}</h4>
            <ul class="sc-evidence">${doc.sections.map((section) => evidence(c, s, section))}</ul></section>
          <div class="mr-bar"><button type="button" class="btn primary" ?disabled=${!!s.busy} @click=${() => c.onServiceCasePrint()}>${t("serviceCasePrint")}</button>
            <span>${t("serviceCasePrintHint")}</span></div>
          <p class="ai-note">${doc.footer}</p>`
      : nothing}
  </div>`;
}

export const serviceCaseStyles = css`
  .sc-form { gap: 16px; }
  .service-case summary { min-height: 32px; cursor: pointer; }
  .service-case summary h4 { display: inline; }
  .service-case fieldset { margin: 0; padding: 0; border: 0; min-width: 0; }
  .service-case legend, .sc-field > span { padding: 0; color: var(--secondary); font-size: 13px; }
  .sc-topics { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }
  .sc-topics label { display: flex; align-items: center; gap: 8px; min-height: 40px; padding: 4px 14px; border: 1px solid var(--stroke); border-radius: var(--radius-sm); color: var(--text); cursor: pointer; }
  .sc-topics label:has(input:checked) { border-color: var(--accent); background: var(--accent-wash); }
  .service-case :is(input[type="radio"], input[type="checkbox"]) { width: 18px; height: 18px; margin: 0; accent-color: var(--accent); }
  .sc-field { display: grid; gap: 6px; }
  .sc-field :is(input, textarea) { box-sizing: border-box; width: 100%; min-height: 40px; padding: 8px 12px; border: 1px solid var(--stroke); border-radius: var(--radius-sm); background: var(--glass); color: var(--text); font: inherit; font-size: 16px; }
  .sc-field input { max-width: 220px; }
  .sc-field textarea { resize: vertical; line-height: 1.5; }
  .service-case :is(input, textarea, pre, .sc-table):focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .sc-prompt { margin: 8px 0; padding: 12px; max-height: 280px; overflow: auto; white-space: pre-wrap; border-radius: var(--radius-sm); background: var(--fill); color: var(--text); font: inherit; font-size: 13px; }
  .mr-text .sc-evidence { padding: 0; list-style: none; gap: 0; }
  .sc-evidence li { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; padding: 12px 0; border-top: 1px solid var(--stroke); }
  .sc-evidence label { display: flex; align-items: center; gap: 10px; min-height: 32px; color: var(--text); cursor: pointer; }
  .sc-evidence .is-off .sc-table { display: none; }
  .sc-evidence small { color: var(--secondary); font-size: 12px; }
  .service-case .sc-own { border-color: var(--accent); }
  .sc-table { max-height: 320px; overflow: auto; }
  .sc-table table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; overflow-wrap: normal; }
  .sc-table :is(th, td) { padding: 6px 12px 6px 0; text-align: start; vertical-align: top; border-bottom: 1px solid var(--stroke); color: var(--text); }
  .sc-table th { color: var(--secondary); font-weight: 400; }
  .service-case .mr-bar { align-items: center; color: var(--secondary); }
`;
