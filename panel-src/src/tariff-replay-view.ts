import { html, nothing, type TemplateResult } from "lit";

import { tariffReplayMonthOptions } from "./charts";
import { memo } from "./memo";
import type { OptionCtx } from "./options-view";
import {
  ctToEurKwh,
  eurKwhToCt,
  needsSpotConfirm,
  newCandidateKey,
  normalizeCandidate,
  runBodyFromEditor,
  savingsClass,
  type TariffReplayCandidate,
  type TariffReplayPayload,
  type TariffReplayTariffResult,
} from "./tariff-replay";

export interface TariffReplayUiCtx extends OptionCtx {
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

const num = (value: unknown, digits = 1): string =>
  typeof value === "number" && Number.isFinite(value) ? value.toFixed(digits) : "–";

function currentRows(c: TariffReplayUiCtx): TemplateResult | typeof nothing {
  const { t } = c.i18n;
  const cur = c.tariffReplay?.current;
  if (!cur) return nothing;
  const priceRow =
    cur.kind === "fixed"
      ? html`<div class="row"><span>${t("tariffReplayWorkPrice")}</span><b>${num((cur.energy_price_eur_kwh ?? 0) * 100, 2)} ct/kWh</b></div>`
      : html`<div class="row"><span>${t("tariffReplayMarkup")}</span><b>${num(eurKwhToCt(c.tariffReplayMarkupCt), 1)} ct/kWh</b></div>`;
  return html`<div class="rows">
    <div class="row"><span>${t("tariffReplayKind")}</span><b>${cur.kind === "dynamic" ? t("tariffReplayDynamic") : t("tariffReplayFixed")}</b></div>
    ${priceRow}
    <div class="row"><span>${t("tariffReplayFeedIn")}</span><b>${num((cur.feed_in_price_eur_kwh ?? 0) * 100, 2)} ct/kWh</b></div>
    ${cur.modul3 ? html`<div class="row"><span>Modul 3</span><b>${t("tariffReplayOn")}</b></div>` : nothing}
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
  return html`<div class="tariff-replay-card">
    <div class="tariff-replay-card-head">
      <label class="field grow">
        <span>${t("tariffReplayName")}</span>
        <input type="text" maxlength="40" .value=${item.name} @input=${(e: Event) => patch({ name: (e.target as HTMLInputElement).value })} />
      </label>
      <button
        type="button"
        class="btn ghost"
        aria-label=${t("tariffReplayRemove")}
        ?disabled=${c.tariffReplay?.running}
        @click=${() => c.onTariffReplayCandidates(c.tariffReplayCandidates.filter((_, i) => i !== index))}
      >×</button>
    </div>
    <div class="tariff-replay-row">
      <label class="field">
        <span>${t("tariffReplayKind")}</span>
        <select .value=${item.kind} @change=${(e: Event) => patch({ kind: (e.target as HTMLSelectElement).value as "fixed" | "dynamic" })}>
          <option value="fixed">${t("tariffReplayFixed")}</option>
          <option value="dynamic">${t("tariffReplayDynamic")}</option>
        </select>
      </label>
      ${item.kind === "fixed"
        ? html`<label class="field">
            <span>${t("tariffReplayWorkPrice")}</span>
            <input
              type="number"
              min="0"
              max="200"
              step="0.1"
              .value=${String(eurKwhToCt(item.energy_price_eur_kwh ?? 0))}
              @input=${(e: Event) => patch({ energy_price_eur_kwh: ctToEurKwh(Number((e.target as HTMLInputElement).value)) })}
            />
          </label>`
        : html`<label class="field">
            <span>${t("tariffReplayMarkup")}</span>
            <input
              type="number"
              min="0"
              max="200"
              step="0.1"
              .value=${String(eurKwhToCt(item.markup_eur_kwh ?? 0))}
              @input=${(e: Event) => patch({ markup_eur_kwh: ctToEurKwh(Number((e.target as HTMLInputElement).value)) })}
            />
          </label>`}
      <label class="field">
        <span>${t("tariffReplayBaseFee")}</span>
        <input
          type="number"
          min="0"
          max="100"
          step="0.5"
          .value=${String(item.base_fee_eur_month ?? 0)}
          @input=${(e: Event) => patch({ base_fee_eur_month: Number((e.target as HTMLInputElement).value) })}
        />
      </label>
    </div>
  <label class="check">
      <input
        type="checkbox"
        .checked=${item.modul3}
        ?disabled=${modul3Disabled}
        @change=${(e: Event) => patch({ modul3: (e.target as HTMLInputElement).checked })}
      />
      <span>${t("tariffReplayModul3")}</span>
    </label>
  </div>`;
}

function resultBlock(c: TariffReplayUiCtx, item: TariffReplayTariffResult, currentKey: string): TemplateResult {
  const { t } = c.i18n;
  const isCurrent = item.key === currentKey;
  const saveReal = item.savings_real_flows_vs_current_eur;
  const saveMaestro = item.savings_maestro_vs_current_eur;
  return html`<div class="tariff-replay-result">
    <h4>${item.name}${isCurrent ? ` (${t("tariffReplayCurrent")})` : ""}</h4>
    <div class="rows">
      <div class="row"><span>${t("tariffReplayCostReal")}</span><b>${num(item.cost_real_flows_eur, 0)} €/a</b></div>
      <div class="row"><span>${t("tariffReplayCostMaestro")}</span><b>${num(item.cost_maestro_eur, 0)} €/a</b></div>
      ${isCurrent
        ? nothing
        : html`<div class="row"><span>${t("tariffReplaySavingReal")}</span><b class="${savingsClass(saveReal)}">${num(saveReal, 0)} €</b></div>
            <div class="row"><span>${t("tariffReplaySavingMaestro")}</span><b class="${savingsClass(saveMaestro)}">${num(saveMaestro, 0)} €</b></div>`}
      <div class="row"><span>${t("tariffReplayGridCharge")}</span><b>${num(item.grid_charge_kwh, 0)} kWh</b></div>
      <div class="row"><span>${t("tariffReplayExtraCycles")}</span><b>${num(item.extra_cycles, 1)}</b></div>
    </div>
  </div>`;
}

export function tariffReplaySection(c: TariffReplayUiCtx): TemplateResult {
  const { t } = c.i18n;
  const payload = c.tariffReplay;
  const running = payload?.running;
  const progress = payload?.progress;
  const result = payload?.result;
  const compareDisabled = !c.isAdmin || running;
  const startCompare = () => {
    if (needsSpotConfirm(payload, c.tariffReplayCandidates)) {
      c.onTariffReplaySpotAsk(true);
      return;
    }
    c.onTariffReplayCompare(false);
  };
  return html`<section class="settings-section tariff-replay">
    <h3>${t("tariffReplayTitle")}</h3>
    <p class="sub">${t("tariffReplayLead")}</p>
    <h4>${t("tariffReplayCurrent")}</h4>
  ${currentRows(c)}
    <label class="field">
      <span>${t("tariffReplayBaseFee")}</span>
      <input
        type="number"
        min="0"
        max="100"
        step="0.5"
        ?disabled=${running}
        .value=${String(c.tariffReplayBaseFee)}
        @input=${(e: Event) => c.onTariffReplayBaseFee(Number((e.target as HTMLInputElement).value))}
      />
    </label>
    ${payload?.current.kind === "dynamic"
      ? html`<label class="field">
          <span>${t("tariffReplayMarkupFallback")}</span>
          <input
            type="number"
            min="0"
            max="200"
            step="0.1"
            ?disabled=${running}
            .value=${String(c.tariffReplayMarkupCt)}
            @input=${(e: Event) => c.onTariffReplayMarkupCt(Number((e.target as HTMLInputElement).value))}
          />
          <span class="hint">${t("tariffReplayMarkupFallbackHint")}</span>
        </label>`
      : nothing}
    <h4>${t("tariffReplayCompareTariffs")}</h4>
    <p class="sub">${t("tariffReplayCompareHint")}</p>
    ${c.tariffReplayCandidates.map((item, index) => candidateEditor(c, item, index))}
    <div class="opt-actions">
      <button
        type="button"
        class="btn ghost"
        ?disabled=${compareDisabled || c.tariffReplayCandidates.length >= 3}
        @click=${() => {
          const feed = payload?.current.feed_in_price_eur_kwh ?? 0.08;
          c.onTariffReplayCandidates([
            ...c.tariffReplayCandidates,
            normalizeCandidate({
              ...{
                key: newCandidateKey(c.tariffReplayCandidates),
                name: "",
                kind: "fixed",
                energy_price_eur_kwh: 0.3,
                base_fee_eur_month: 0,
                modul3: false,
                feed_in_price_eur_kwh: feed,
              },
            }),
          ]);
        }}
      >${t("tariffReplayAdd")}</button>
      <button type="button" class="btn" ?disabled=${compareDisabled} @click=${startCompare}>${t("tariffReplayRun")}</button>
      ${running
        ? html`<span class="hint">${t("tariffReplayRunning")} ${progress ? `${progress.percent} %` : ""}</span>`
        : payload?.spot_cache_days !== undefined
          ? html`<span class="hint">${t("tariffReplaySpotDays", { n: String(Math.round(payload.spot_cache_days)) })}</span>`
          : nothing}
    </div>
    ${c.tariffReplaySpotAsk
      ? html`<div class="tariff-replay-spot card">
          <p>${t("tariffReplaySpotConfirm")}</p>
          <div class="opt-actions">
            <button type="button" class="btn" @click=${() => {
              c.onTariffReplaySpotAsk(false);
              c.onTariffReplayCompare(true);
            }}>${t("tariffReplaySpotLoad")}</button>
            <button type="button" class="btn ghost" @click=${() => c.onTariffReplaySpotAsk(false)}>${t("tariffReplaySpotCancel")}</button>
          </div>
        </div>`
      : nothing}
    ${c.tariffReplayNotice ? html`<p class="hint warn">${c.tariffReplayNotice}</p>` : nothing}
    ${payload?.error ? html`<p class="hint warn">${payload.error}</p>` : nothing}
    ${result?.status === "too_little_data"
      ? html`<p class="hint">${t("tariffReplayTooLittle")}</p>`
      : result?.status === "spot_needed"
        ? html`<p class="hint">${t("tariffReplaySpotNeeded")}</p>`
        : nothing}
    ${result?.status === "ok" && result.tariffs?.length
      ? html`<section class="tariff-replay-results">
          ${result.scaled_to_year ? html`<p class="hint">${t("tariffReplayScaled")}</p>` : nothing}
          <p class="hint">${t("tariffReplayHourlyNote")}</p>
          <p class="hint">${t("tariffReplayOptimistic")}</p>
          ${result.calibration_pct !== undefined && result.calibration_pct !== null
            ? html`<p class="hint ${Math.abs(result.calibration_pct) > 10 ? "warn" : ""}">${t("tariffReplayCalibration", {
                pct: num(result.calibration_pct, 1),
              })}</p>`
            : nothing}
          <div class="grid">${result.tariffs.map((row) => resultBlock(c, row, "current"))}</div>
          ${(() => {
            const tariffs = result.tariffs ?? [];
            const chartSeries = tariffs.flatMap((row) => [
              { name: `${row.name} (${t("tariffReplayCostRealShort")})`, data: row.monthly_real_flows_eur },
              { name: `${row.name} (${t("tariffReplayCostMaestroShort")})`, data: row.monthly_maestro_eur },
            ]);
            if (!chartSeries.length || !chartSeries[0].data?.length) return nothing;
            return html`<maestro-chart
              .options=${memo(
                "tariff-replay-months",
                [c.hass.language, JSON.stringify(chartSeries)],
                () => tariffReplayMonthOptions(c.hass.language, chartSeries),
              )}
            ></maestro-chart>`;
          })()}
        </section>`
      : nothing}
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