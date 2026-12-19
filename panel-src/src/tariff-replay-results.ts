import { html, nothing } from "lit";
import {
  billParts,
  monthParts,
  replayComparison,
  type TariffReplayResult,
  type TariffReplayTariffResult,
} from "./tariff-replay";
import type { TariffReplayUiCtx } from "./tariff-replay-view";

const tone = (diff: number) => diff < 0 ? "less" : diff > 0 ? "more" : "same";

function trend(diff: number) {
  return html`<svg viewBox="0 0 24 24" aria-hidden="true">
    <path d=${diff === 0 ? "M4 9h16M4 15h16" : diff > 0
      ? "M3 18l7-7 4 4 7-9M14 6h7v7"
      : "M3 6l7 7 4-4 7 9M14 18h7v-7"} />
  </svg>`;
}

export function replayResults(c: TariffReplayUiCtx, result: TariffReplayResult) {
  const { t } = c.i18n;
  const { replaySelection: selection, onReplaySelection: select } = c;
  const comparison = replayComparison(result.tariffs ?? [], selection);
  if (!comparison) return nothing;
  const { selected, rows, current, reference, months, month, largest, saved, extra } = comparison;
  const { simulated } = selection;
  const { row, difference } = selected;
  const locale = c.hass.language || "de";
  const currency = new Intl.NumberFormat(locale, { style: "currency", currency: "EUR" });
  const money = (cents: number) => currency.format(cents / 100);
  const euro = (value: number) => currency.format(value);
  const rate = (row.feed_in_price_eur_kwh ?? current.feed_in_price_eur_kwh ?? c.tariffReplay?.current.feed_in_price_eur_kwh ?? 0) * 100;
  const name = (item: TariffReplayTariffResult) => item === current ? t("tariffReplaySimCurrent") : item.name;
  const verdict = (diff: number) => diff === 0 ? t("tariffReplayEqual")
    : t(diff < 0 ? "tariffReplayCheaper" : "tariffReplayDearer", { amount: money(Math.abs(diff)) });
  const average = Math.round(Math.abs(difference) / 12);
  const deviation = Math.abs(result.calibration_pct ?? 0);
  const best = Math.min(reference, rows[0].cost);
  const bestLabel = (cost: number) => cost === best ? html`<small>${t("tariffReplayBest")}</small>` : nothing;
  const offer = c.tariffReplay?.candidates.find((item) => item.key === row.key);
  const annualRow = (item: typeof selected) => html`
    <span>${name(item.row)} ${bestLabel(item.cost)}</span>
    <b>${money(item.cost)}</b>
    <strong class=${tone(item.difference)}>${trend(item.difference)}${verdict(item.difference)}</strong>`;
  const receipt = (item: TariffReplayTariffResult, simulatedBill: boolean, title: string) => {
    const parts = billParts(item, simulatedBill);
    if (!parts) return nothing;
    const ct = ((item.feed_in_price_eur_kwh ?? rate / 100) * 100).toLocaleString(locale, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    return html`<div class="tr-receipt">
      <h4>${title}</h4>
      <div><span>${t("tariffReplayImport")}</span><b>${euro(parts.imported)}</b></div>
      <div><span>${t("tariffReplayBaseYear")}</span><b>${euro(parts.base)}</b></div>
      <div class="credit"><span>${t("tariffReplayCreditRate", { rate: ct })}</span><b>−${euro(parts.credited)}</b></div>
      <div class="net"><span>${t("tariffReplayNet")}</span><b>${euro(parts.net)}</b></div>
    </div>`;
  };

  const monthly = () => {
    if (!months[month]) return nothing;
    const peak = Math.abs(months[largest].difference);
    const step = peak >= 5000 ? 10 : peak >= 500 ? 5 : 1;
    const scale = Math.max(1, Math.ceil(peak / (100 * step)) * step);
    const short = new Intl.DateTimeFormat(locale, { month: "short" });
    const long = new Intl.DateTimeFormat(locale, { month: "long" });
    const focus = months[month];
    return html`<section class="card tr-months">
      <div class="tr-head">
        <h3>${t("tariffReplayMonthly")} <span>· ${name(row)}</span></h3>
        <div class="tr-legend">
          ${saved.count ? html`<span class="less">${t(saved.count === 1 ? "tariffReplayLowerOne" : "tariffReplayLower", { n: saved.count })}
            <b>${t("tariffReplaySaved", { amount: money(saved.cents) })}</b></span>` : nothing}
          ${extra.count ? html`<span class="more">${t(extra.count === 1 ? "tariffReplayHigherOne" : "tariffReplayHigher", { n: extra.count })}
            <b>${t("tariffReplayExtra", { amount: money(extra.cents) })}</b></span>` : nothing}
        </div>
      </div>
      <div class="tr-chart" role="group" aria-label=${t("tariffReplayMonthly")}>
        <div class="tr-axis" aria-hidden="true"><span>+${scale} €</span><span>0 €</span><span>−${scale} €</span></div>
        ${months.map(({ difference: diff }, i) => {
          const date = new Date(2024, i, 1);
          const label = `${long.format(date)}: ${verdict(diff)}`;
          return html`<button type="button" class="tr-month ${tone(diff)}" aria-pressed=${i === month}
            aria-label=${label} title=${label} @click=${() => select({ ...selection, month: i })}>
            <span><i style=${`height: ${Math.abs(diff) / (2 * scale)}%`}></i></span>
            <b>${short.format(date).replace(/\.$/, "").slice(0, 3)}</b>
          </button>`;
        })}
      </div>
      <div class="tr-detail" aria-live="polite">
        <b>${long.format(new Date(2024, month, 1))}</b>
        <span>${t("tariffReplayCurrent")} <b>${money(focus.reference)}</b></span>
        <span>${name(row)} <b>${money(focus.cost)}</b></span>
        <strong class=${tone(focus.difference)}>${trend(focus.difference)}${verdict(focus.difference)}</strong>
      </div>
      ${(() => {
        const today = monthParts(current, false, month);
        const chosen = monthParts(row, simulated, month);
        if (!today || !chosen) return nothing;
        const line = (title: string, parts: { imported: number; credited: number }, netCents: number) => {
          const base = netCents / 100 - parts.imported + parts.credited;
          return html`<span>${title}: ${t("tariffReplayImport")} ${euro(parts.imported)}, ${t("tariffReplayBaseYear")} ${euro(base)}, ${t("tariffReplayCredit")} −${euro(parts.credited)}, ${t("tariffReplayNet")} ${money(netCents)}</span>`;
        };
        return html`<div class="tr-detail tr-month-split">
          <span>${t("tariffReplayMonthNet")}</span>
          ${line(t("tariffReplayCurrent"), today, focus.reference)}
          ${line(name(row), chosen, focus.cost)}
        </div>`;
      })()}
      ${result.scaled_to_year ? html`<p>${t("tariffReplayMonthlyNote")}</p>` : nothing}
    </section>`;
  };

  return html`<section class="card tr-results ${tone(difference)}">
    <div class="tr-head">
      <div>
        <h3>${t("tariffReplayYear")}</h3>
        <p>${result.scaled_to_year && result.days_covered === 365 ? t("tariffReplayAlmostYear")
          : result.days_covered != null ? t("tariffReplayDays", { n: result.days_covered.toLocaleString(locale) }) : ""}
          ${result.scaled_to_year ? ` · ${t("tariffReplayScaled")}` : ""}</p>
      </div>
      <div class="seg" role="group" aria-label=${t("tariffReplayYear")}>
        ${[false, true].map((mode) => html`<button type="button" class=${simulated === mode ? "on" : ""}
          aria-pressed=${simulated === mode} @click=${() => select({ simulated: mode })}>
          ${t(mode ? "tariffReplaySimulation" : "tariffReplayActual")}
        </button>`)}
      </div>
    </div>
    ${simulated && deviation > 10 ? html`<p class="tr-warning" role="status">
      ${t("tariffReplayCalibration", { pct: deviation.toLocaleString(locale) })} ${t("tariffReplayCheck")}
    </p>` : nothing}
    <div class="tr-overview">
      <div class="tr-verdict" aria-live="polite">
        <b>${t("tariffReplayAnnual", { name: name(row) })}</b>
        <strong>${trend(difference)}${verdict(difference)}</strong>
        <p>${difference === 0 ? t("tariffReplaySame") : average === 0 ? t("tariffReplayVsToday")
          : t(difference < 0 ? "tariffReplayLess" : "tariffReplayMore", { amount: money(average) })}</p>
      </div>
      <div class="tr-costs">
        <h4>${t("tariffReplayCosts")}</h4>
        <p>${t("tariffReplayNetHint")}</p>
        <div class="tr-cost"><span>${t("tariffReplayCurrent")} ${bestLabel(reference)}</span><b>${money(reference)}</b>
          <span>${t("tariffReplayReference")}</span></div>
        ${rows.map((item) => rows.length === 1
          ? html`<div class="tr-cost">${annualRow(item)}</div>`
          : html`<button class="tr-cost" type="button" aria-pressed=${item === selected}
              @click=${() => select({ simulated, tariff: item.row.key })}>${annualRow(item)}</button>`)}
      </div>
    </div>
    ${simulated ? html`<div class="tr-detail">
      <span>${t("tariffReplayGridCharge")} <b>${row.grid_charge_kwh.toLocaleString(locale)} kWh</b></span>
      <span>${t("tariffReplayExtraCycles")} <b>${row.extra_cycles.toLocaleString(locale)}</b></span>
    </div>` : nothing}
    ${billParts(current, false) && billParts(row, simulated)
      ? html`<div class="tr-receipts">
          <h3>${t("tariffReplayReceipt")}</h3>
          ${receipt(current, false, t("tariffReplayCurrent"))}
          ${row === current ? nothing : receipt(row, simulated, name(row))}
          <p>${t("tariffReplaySameCredit")}</p>
        </div>`
      : html`<p class="tr-warning">${t("tariffReplayNeedSplit")}</p>`}
    <div class="tr-notes">
      <p>${t(simulated ? "tariffReplaySimulationHint" : "tariffReplayActualHint")} ${t("tariffReplayBill")}</p>
      ${offer?.kind === "dynamic" && !offer.markup_eur_kwh ? html`<p>${offer.name}: ${t("tariffReplayZero")}</p>` : nothing}
      ${simulated ? html`<p>${t("tariffReplayOptimistic")}
        ${result.calibration_pct != null && deviation <= 10 ? t("tariffReplayCalibration", { pct: deviation.toLocaleString(locale) }) : ""}</p>` : nothing}
      ${[current, row].filter((item, index) => item.missing_price_hours && (!index || item !== current))
        .map((item) => html`<p class="tr-warning">${item === current ? t("tariffReplayCurrent") : item.name}:
          ${t("tariffReplayGaps", { n: item.missing_price_hours! })}</p>`)}
    </div>
  </section>
  ${monthly()}
  ${[row, current].some((item) => item.kind === "dynamic") ? html`<p>${t("tariffReplayHourlyNote")}</p>` : nothing}`;
}
