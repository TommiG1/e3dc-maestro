import { css, html, nothing, type TemplateResult } from "lit";

import type { OptionCtx } from "./options-view";
import { adoptClaim, localDay, noProbe, noteChanged, PROBE_GROUPS, SERVICE_CASES, type ProbeClaim, type ProbeView, type ServiceCaseDoc, type ServiceCaseSection, type ServiceCaseState } from "./service-case";

export interface ServiceCaseUiCtx extends OptionCtx {
  serviceCase: ServiceCaseState;
  onServiceCaseChange: (patch: Partial<ServiceCaseState>) => void;
  onServiceCaseBuild: () => void;
  onServiceCaseAi: () => void;
  onServiceCasePrint: () => void;
  onProbePrepare: () => void;
  onProbeRun: () => void;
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

function evidence(
  c: ServiceCaseUiCtx, section: ServiceCaseSection, shown: boolean, onToggle: () => void, label = "",
): TemplateResult {
  const { t } = c.i18n;
  return html`<li class=${shown ? "" : "is-off"}>
    <label><input type="checkbox" .checked=${shown} aria-label="${t("serviceCaseInclude")}: ${section.title}"
      @change=${onToggle} />
      <b>${label}${section.title}</b></label>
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

const toggled = <T>(list: readonly T[], item: T): T[] => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item]);

const STATE_TEXT = { supported: "probeSupported", refuted: "probeRefuted", open: "probeOpen" } as const;

function claim(c: ServiceCaseUiCtx, s: ServiceCaseState, p: ProbeView, item: ProbeClaim): TemplateResult {
  const { t } = c.i18n;
  const adopted = s.adopted.includes(item.text);
  const names = p.evidence.filter((e) => item.evidence.includes(e.id)).map((e) => `${e.id} ${e.title}`);
  return html`<li>
    <span class="sc-state is-${item.state}">${t(STATE_TEXT[item.state])}</span>
    <p>${item.text}</p>
    <small>${names.length ? `${t("probeBasis")}: ${names.join(", ")}` : t("probeNoBasis")}</small>
    ${s.busy || p.status === "asking" ? nothing : html`<button type="button" class="btn" ?disabled=${adopted}
      @click=${() => c.onServiceCaseChange(adoptClaim(s, item, `${t("probeLetter")} (${t(STATE_TEXT[item.state])}): ${item.text.replace(/\s*\(?\bE\d+(?:\s*(?:,|und|and)\s*E\d+)*\b\)?/g, "")}`))}>
      ${t(adopted ? "probeAdopted" : "probeAdopt")}</button>`}
  </li>`;
}

function probeStart(c: ServiceCaseUiCtx, s: ServiceCaseState): TemplateResult {
  const { t } = c.i18n;
  return html`<p>${t("probeLead")}</p>
    <fieldset ?disabled=${!!s.busy}><legend>${t("probeGroups")}</legend>
      <div class="sc-topics">${PROBE_GROUPS.map(({ id, label }) => html`<label>
        <input type="checkbox" .checked=${s.groups.includes(id)}
          @change=${() => c.onServiceCaseChange({ groups: toggled(s.groups, id) })} /><span>${t(label)}</span></label>`)}</div></fieldset>
    <p>${t("probeAlways")}</p>
    <div><button type="button" class="btn primary" ?disabled=${!!s.busy || !s.groups.length || noteChanged(s)} @click=${() => c.onProbePrepare()}>
      ${t(s.busy === "prepare" ? "serviceCaseBusy" : "probePrepare")}</button></div>`;
}

function probeNext(c: ServiceCaseUiCtx, s: ServiceCaseState, p: ProbeView): TemplateResult | typeof nothing {
  const { t } = c.i18n;
  if (s.busy === "probe") {
    return html`<div class="mr-bar"><span role="status">${t("probeRound")} ${Math.min(p.round + 1, p.rounds)} / ${p.rounds} …</span>
      <button type="button" class="btn" ?disabled=${!!s.probeStop} @click=${() => c.onServiceCaseChange({ probeStop: true })}>
        ${t(s.probeStop ? "probeStopping" : "probeStop")}</button></div>`;
  }
  if (p.status === "asking") {
    return html`<h5>${t("probeQuestions")}</h5>
      ${p.questions.map((q, n) => html`<label class="sc-field"><span>${q}</span>
        <textarea rows="2" maxlength="500" .value=${s.answers[n] ?? ""} @input=${(e: Event) => {
          const answers = p.questions.map((_, i) => s.answers[i] ?? "");
          answers[n] = (e.target as HTMLTextAreaElement).value;
          c.onServiceCaseChange({ answers });
        }}></textarea></label>`)}
      <p>${t("probeAnswerHint")}</p>
      <div><button type="button" class="btn primary" ?disabled=${!!s.busy} @click=${() => c.onProbeRun()}>${t("probeAnswer")}</button></div>`;
  }
  if (p.status === "done") return nothing;
  return html`${p.round ? nothing : html`<p>${t("probePreview")}</p>`}
    <pre class="sc-prompt" tabindex="0">${p.prompt}</pre>
    <div><button type="button" class="btn primary" ?disabled=${!!s.busy} @click=${() => c.onProbeRun()}>
      ${t(p.round ? "probeContinue" : "serviceCaseAiSend")}</button></div>`;
}

function probe(c: ServiceCaseUiCtx, s: ServiceCaseState, doc: ServiceCaseDoc): TemplateResult {
  const { t } = c.i18n;
  const p = s.probe;
  return html`<section class="card mr-text sc-probe"><h4>${t("probeTitle")}</h4>
    ${!doc.ai ? html`<p>${t("serviceCaseAiNone")}</p>` : p ? probeNext(c, s, p) : probeStart(c, s)}
    ${p?.claims.length
      ? html`<h5>${t(p.status === "done" ? "probeResult" : "probeInterim")}</h5>
          <ul class="sc-evidence">${p.claims.map((item) => claim(c, s, p, item))}</ul>
          <p class="ai-note">${t("probeNote")}</p>`
      : nothing}
    ${p
      ? html`<details><summary><h4>${t("probeEvidence")} (${p.evidence.length})</h4></summary><p>${t("probeEvidenceHint")}</p>
            <ul class="sc-evidence">${p.evidence.map((e) =>
              evidence(c, e, s.add.includes(e.id), () => c.onServiceCaseChange({ add: toggled(s.add, e.id) }), `${e.id} `))}</ul></details>
          ${p.sent.length
            ? html`<details><summary><h4>${t("probeSent")} (${p.sent.length})</h4></summary>
                ${p.sent.map((text) => html`<pre class="sc-prompt" tabindex="0">${text}</pre>`)}</details>`
            : nothing}
          ${s.busy ? nothing : html`<div><button type="button" class="btn" @click=${() => c.onServiceCaseChange(noProbe())}>${t("probeAgain")}</button></div>`}`
      : nothing}
  </section>`;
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
          ${probe(c, s, doc)}
          ${ai(c, s, doc)}
          <section class="card mr-text">
            <label class="sc-field"><h4>${t("serviceCaseLetter")}</h4><span>${t("serviceCaseLetterHint")}</span>
              <textarea rows="18" maxlength="6000" .value=${s.letter}
                @input=${(e: Event) => c.onServiceCaseChange({ letter: (e.target as HTMLTextAreaElement).value })}></textarea></label>
          </section>
          <section class="card mr-text"><h4>${t("serviceCaseEvidence")}</h4>
            <ul class="sc-evidence">${doc.sections.map((section) =>
              evidence(c, section, !s.hide.includes(section.id), () => c.onServiceCaseChange({ hide: toggled(s.hide, section.id) })))}</ul></section>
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
  .sc-probe .is-off .sc-table { display: block; }
  .sc-evidence input { flex: none; }
  .sc-evidence small { color: var(--secondary); font-size: 12px; }
  .sc-probe { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .sc-probe h5 { margin: 4px 0 0; font-size: 14px; }
  .sc-probe .sc-evidence li > .btn { justify-self: start; }
  .sc-state { justify-self: start; padding: 2px 10px; border: 1px solid var(--stroke); border-radius: 999px; color: var(--text); font-size: 12px; }
  .sc-state.is-supported { border-color: var(--accent); background: var(--accent-wash); }
  .service-case .sc-own { border-color: var(--accent); }
  .sc-table { max-height: 320px; overflow: auto; }
  .sc-table table { width: 100%; border-collapse: collapse; font-size: 13px; font-variant-numeric: tabular-nums; overflow-wrap: normal; }
  .sc-table :is(th, td) { padding: 6px 12px 6px 0; text-align: start; vertical-align: top; border-bottom: 1px solid var(--stroke); color: var(--text); }
  .sc-table th { color: var(--secondary); font-weight: 400; }
  .service-case .mr-bar { align-items: center; color: var(--secondary); }
`;
