import { html, nothing, type TemplateResult } from "lit";

import { replayResults } from "./tariff-replay-results";
import type { OptionCtx } from "./options-view";
import {
  ctToEurKwh,
  defaultCandidate,
  eurKwhToCt,
  needsSpotConfirm,
  newCandidateKey,
  normalizeCandidate,
  runBodyFromEditor,
  tariffReplayErrorText,
  type ReplaySelection,
  type TariffReplayCandidate,
  type TariffReplayPayload,
} from "./tariff-replay";

export interface TariffReplayUiCtx extends OptionCtx {
  replaySelection: ReplaySelection;
  onReplaySelection: (value: ReplaySelection) => void;
  tariffReplay?: TariffReplayPayload;
  tariffReplayCandidates: TariffReplayCandidate[];
  tariffReplayBaseFee: number;
  tariffReplayMarkupCt: number;
  tariffReplaySpotAsk: boolean;
  tariffReplayNotice?: string;
  onTariffReplayCandidates: (list: TariffReplayCandidate[]) => void;
  onTariffReplayBaseFee: (value: number) => void;
  onTariffReplayMarkupCt: (value: number) => void;
  onTariffReplayCompare: (fetchSpot: boolean) => void;
  onTariffReplaySpotAsk: (open: boolean) => void;
}

function currentEditor(c: TariffReplayUiCtx) {
  const { t } = c.i18n;
  const cur = c.tariffReplay?.current;
  if (!cur) return nothing;
  const price = (value?: number) => ((value ?? 0) * 100).toLocaleString(c.hass.language || "de", {
    minimumFractionDigits: 2, maximumFractionDigits: 3,
  });
  return html`<div class="tr-current">
    <h4>${t("tariffReplayCurrent")}</h4>
    <div class="tr-fields">
      <div><span>${t("tariffReplayKind")}</span><b>${t(cur.kind === "dynamic" ? "tariffReplayDynamic" : "tariffReplayFixed")}
        ${cur.modul3 ? " · Modul 3" : ""}</b></div>
      ${cur.kind === "fixed"
        ? html`<div><span>${t("tariffReplayWorkPrice")}</span><b>${price(cur.energy_price_eur_kwh)}</b></div>`
        : html`<label><span>${t("tariffReplayMarkupFallback")}</span>
            <input type="number" min="0" max="200" step="any" .value=${String(c.tariffReplayMarkupCt)}
              @input=${(e: Event) => c.onTariffReplayMarkupCt(Number((e.target as HTMLInputElement).value))} /></label>`}
      <div><span>${t("tariffReplayFeedIn")}</span><b>${price(cur.feed_in_price_eur_kwh)} ct/kWh</b></div>
      <label><span>${t("tariffReplayBaseFee")}</span>
        <input type="number" min="0" max="100" step="any" .value=${String(c.tariffReplayBaseFee)}
          @input=${(e: Event) => c.onTariffReplayBaseFee(Number((e.target as HTMLInputElement).value))} /></label>
    </div>
    ${cur.kind === "dynamic" ? html`<p>${t("tariffReplayMarkupFallbackHint")}</p>` : nothing}
  </div>`;
}

function candidateEditor(c: TariffReplayUiCtx, item: TariffReplayCandidate, index: number): TemplateResult {
  const { t } = c.i18n;
  const patch = (next: Partial<TariffReplayCandidate>) => {
    const list = [...c.tariffReplayCandidates];
    list[index] = normalizeCandidate({ ...list[index], ...next });
    c.onTariffReplayCandidates(list);
  };
  const modul3Disabled = !c.tariffReplay?.modul3_configured;
  return html`<div class="tr-offer">
    <div class="tr-fields">
      <label>
        <span>${t("tariffReplayName")}</span>
        <input type="text" maxlength="40" .value=${item.name} @input=${(e: Event) => patch({ name: (e.target as HTMLInputElement).value })} />
      </label>
      <label>
        <span>${t("tariffReplayKind")}</span>
        <select .value=${item.kind} @change=${(e: Event) => patch({ kind: (e.target as HTMLSelectElement).value as "fixed" | "dynamic" })}>
          <option value="fixed">${t("tariffReplayFixed")}</option>
          <option value="dynamic">${t("tariffReplayDynamic")}</option>
        </select>
      </label>
      ${item.kind === "fixed"
        ? html`<label>
            <span>${t("tariffReplayWorkPrice")}</span>
            <input
              type="number"
              min="0"
              max="200"
              step="any"
              .value=${String(eurKwhToCt(item.energy_price_eur_kwh ?? 0))}
              @input=${(e: Event) => patch({ energy_price_eur_kwh: ctToEurKwh(Number((e.target as HTMLInputElement).value)) })}
            />
          </label>`
        : html`<label>
            <span>${t("tariffReplayMarkup")}</span>
            <input
              type="number"
              min="0"
              max="200"
              step="any"
              .value=${String(eurKwhToCt(item.markup_eur_kwh ?? 0))}
              @input=${(e: Event) => patch({ markup_eur_kwh: ctToEurKwh(Number((e.target as HTMLInputElement).value)) })}
            />
          </label>`}
      <label>
        <span>${t("tariffReplayBaseFee")}</span>
        <input
          type="number"
          min="0"
          max="100"
          step="any"
          .value=${String(item.base_fee_eur_month ?? 0)}
          @input=${(e: Event) => patch({ base_fee_eur_month: Number((e.target as HTMLInputElement).value) })}
        />
      </label>
    </div>
    <div class="tr-head">
      <label class="tr-check">
        <input type="checkbox" .checked=${item.modul3} ?disabled=${modul3Disabled}
          @change=${(e: Event) => patch({ modul3: (e.target as HTMLInputElement).checked })} />
        ${t("tariffReplayModul3")}
      </label>
      <button type="button" class="tr-remove" aria-label=${`${t("tariffReplayRemove")}: ${item.name}`}
        @click=${() => c.onTariffReplayCandidates(c.tariffReplayCandidates.filter((_, i) => i !== index))}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7" /></svg>
        ${t("tariffReplayRemove")}
      </button>
    </div>
    ${item.kind === "dynamic" && !item.markup_eur_kwh ? html`<p class="tr-warning">${t("tariffReplayZero")}</p>` : nothing}
  </div>`;
}

export function tariffReplaySection(c: TariffReplayUiCtx): TemplateResult {
  const { t } = c.i18n;
  const payload = c.tariffReplay;
  if (!payload) return html`<p role="status">${c.tariffReplayNotice ?? t("tariffReplayLoading")}</p>`;
  const { running, progress, result } = payload;
  if (running) return html`<section class="tariff-replay">
    <div class="card tr-progress" role="status">
      ${t(progress?.phase === "fetching_spot" ? "tariffReplayDownloading"
        : progress?.phase === "loading_data" ? "tariffReplayHistory" : "tariffReplayRunning")}
      ${progress ? html`${progress.percent} %<progress max="100" value=${progress.percent}></progress>` : nothing}
    </div>
  </section>`;
  const candidates = c.tariffReplayCandidates;
  const error = c.tariffReplayNotice || (payload.error && tariffReplayErrorText(payload.error, t));
  const showResults = !error && result?.status === "ok" && (result.tariffs?.length ?? 0) > 1;
  const dirty = showResults && JSON.stringify(bodyForCompare(c, false)) !== JSON.stringify(
    runBodyFromEditor(payload.candidates, payload.base_fee_current, payload.markup_current_eur_kwh, false),
  );
  const startCompare = () => {
    if (needsSpotConfirm(payload, candidates)) {
      c.onTariffReplaySpotAsk(true);
      return;
    }
    c.onTariffReplayCompare(false);
  };
  const add = () => {
    const key = newCandidateKey(candidates);
    c.onTariffReplayCandidates([...candidates, {
      ...defaultCandidate(payload.current.feed_in_price_eur_kwh ?? 0.08, false),
      key, name: `${t("tariffReplayNameFallback")} ${key.slice(1)}`,
    }]);
  };
  return html`<section class="tariff-replay">
    <details class="card tr-editor" ?open=${!showResults}>
      <summary>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h4m6 0h8M3 17h9m6 0h3"/><circle cx="10" cy="7" r="3"/><circle cx="15" cy="17" r="3"/></svg>
        ${t("tariffReplayEdit")}
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
      </summary>
      <fieldset ?disabled=${!c.isAdmin}>
        <p>${t("tariffReplayLead")}</p>
        ${currentEditor(c)}
        <h4>${t("tariffReplayCompareTariffs")} <span>${candidates.length} / 3</span></h4>
        ${candidates.length ? candidates.map((item, index) => candidateEditor(c, item, index))
          : html`<p>${t("tariffReplayCompareHint")}</p>`}
        <div class="tr-actions">
          <button type="button" class="btn" ?disabled=${candidates.length >= 3 || c.tariffReplaySpotAsk} @click=${add}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M4 12h16"/></svg>${t("tariffReplayAdd")}
          </button>
          <button type="button" class="btn primary" ?disabled=${!candidates.length || c.tariffReplaySpotAsk} @click=${startCompare}>
            ${t("tariffReplayRun")}
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h16m-6-6 6 6-6 6"/></svg>
          </button>
        </div>
        ${payload.spot_cache_days > 0 ? html`<p>${t("tariffReplaySpotDays", { n: Math.round(payload.spot_cache_days) })}</p>` : nothing}
        ${c.tariffReplaySpotAsk ? html`<div class="tr-current">
          <p>${t("tariffReplaySpotConfirm")}</p>
          <div class="tr-actions">
            <button type="button" class="btn" @click=${() => c.onTariffReplaySpotAsk(false)}>${t("tariffReplaySpotCancel")}</button>
            <button type="button" class="btn primary" ?disabled=${!candidates.length} @click=${() => {
              c.onTariffReplaySpotAsk(false);
              c.onTariffReplayCompare(true);
            }}>${t("tariffReplaySpotLoad")}</button>
          </div>
        </div>` : nothing}
      </fieldset>
    </details>
    ${error || result?.status === "too_little_data" || result?.status === "spot_needed"
      ? html`<p role="alert" class="tr-warning">${error || t(result?.status === "spot_needed" ? "tariffReplaySpotNeeded" : "tariffReplayTooLittle")}</p>` : nothing}
    ${dirty ? html`<p role="status" class="tr-warning">${t("tariffReplayDirty")}</p>` : nothing}
    ${showResults ? replayResults(c, result) : nothing}
  </section>`;
}

export function syncEditorFromPayload(
  payload: TariffReplayPayload | undefined,
  cur: TariffReplayCandidate[],
): { candidates: TariffReplayCandidate[]; baseFee: number; markupCt: number } {
  if (!payload) {
    return { candidates: cur, baseFee: 0, markupCt: 0 };
  }
  const candidates =
    cur.length || !payload.candidates.length
      ? cur
      : payload.candidates.map((item) => normalizeCandidate(item));
  return {
    candidates,
    baseFee: payload.base_fee_current ?? 0,
    markupCt: eurKwhToCt(payload.markup_current_eur_kwh ?? 0),
  };
}

export function bodyForCompare(c: TariffReplayUiCtx, fetchSpot: boolean) {
  return runBodyFromEditor(
    c.tariffReplayCandidates,
    c.tariffReplayBaseFee,
    ctToEurKwh(c.tariffReplayMarkupCt),
    fetchSpot,
  );
}