import { html, nothing, type TemplateResult } from "lit";
import "./maestro-chart";
import { asMonths, sizingYearOptions } from "./charts";
import { memo } from "./memo";
import { ref } from "lit/directives/ref.js";
import { sliderField } from "./slider-field";
import { E, type Hass, type HassEntity } from "./entities";
import type { I18n, Key } from "./i18n";
import {
  actionFrom,
  actionTo,
  blocksFor,
  emptySlot,
  entityChoices,
  entityInputAction,
  fieldLabel,
  notifyDevices,
  notifyTargetsFrom,
  toggleNotifyTarget,
  modul3HasOwnPrices,
  modul3HasOwnWindows,
  modul3PriceFor,
  modul3QuartersFrom,
  modul3StatusFrom,
  modul3WindowsFor,
  modul3WithPrice,
  modul3WithWindows,
  modul3WithoutQuarterPrices,
  modul3WithoutQuarterWindows,
  selectValue,
  timeValue,
  type Modul3ZoneKey,
  type Modul3Zones,
  type OptionArea,
  type OptionBlock,
  type OptionField,
  type Slot,
} from "./options";
import { hoursToTime, timeToHours } from "./time-hours";

export interface OptionCtx {
  hass: Hass;
  i18n: I18n;
  isAdmin: boolean;
  options: Record<string, unknown>;
  /** True after the panel options were read successfully. */
  ready: boolean;
  error?: string;
  notice?: string;
  query: Record<string, string>;
  pending: ReadonlySet<string>;
  slots: Slot[];
  modul3Zones: Modul3Zones;
  /** Quartal, dessen Zeiten der Editor zeigt; 0 = gemeinsame Zeiten. */
  modul3Quarter: number;
  onModul3Quarter: (quarter: number) => void;
  onQuery: (key: string, query: string) => void;
  onChange: (key: string, value: unknown) => void;
  onSlots: (slots: Slot[]) => void;
  onSaveSlots: () => void;
  onModul3Zones: (zones: Modul3Zones) => void;
  onSaveModul3Zones: () => void;
  onRunSizing: () => void;
  audit?: import("./audit").AuditPayload;
  auditNotice?: string;
  auditReserve?: [number, number];
  onAuditRun?: () => void;
  onAuditReserve?: (value: [number, number]) => void;
  auditAsk?: string;
  auditBusy?: boolean;
  auditDone?: string;
  auditHasPlace?: (key: string) => boolean;
  onAuditOpen?: (keys: readonly string[]) => void;
  onAuditAsk?: (ref: string | undefined) => void;
  onAuditApply?: (ref: string, changes: readonly import("./audit").AuditChange[]) => void;
  onAuditUndo?: (id: string) => void;
  serviceCase?: import("./service-case").ServiceCaseState;
  onServiceCaseChange?: (patch: Partial<import("./service-case").ServiceCaseState>) => void;
  onServiceCaseBuild?: () => void;
  onServiceCaseAi?: () => void;
  onServiceCasePrint?: () => void;
  onProbePrepare?: () => void;
  onProbeRun?: () => void;
  monthlyReport?: import("./monthly-report").MonthlyReportPayload;
  monthlyReportMonth?: string;
  monthlyReportBusy?: boolean;
  monthlyReportNotice?: string;
  onMonthlyReportMonth?: (month: string) => void;
  onMonthlyReportRun?: (month: string) => void;
  aiReportBusy?: boolean;
  onAiReportRun?: (month: string) => void;
  tariffReplay?: import("./tariff-replay").TariffReplayPayload;
  replaySelection?: import("./tariff-replay").ReplaySelection;
  onReplaySelection?: (value: import("./tariff-replay").ReplaySelection) => void;
  tariffReplayCandidates?: import("./tariff-replay").TariffReplayCandidate[];
  tariffReplayBaseFee?: number;
  tariffReplayMarkupCt?: number;
  tariffReplaySpotAsk?: boolean;
  tariffReplayNotice?: string;
  onTariffReplayCandidates?: (list: import("./tariff-replay").TariffReplayCandidate[]) => void;
  onTariffReplayBaseFee?: (value: number) => void;
  onTariffReplayMarkupCt?: (value: number) => void;
  onTariffReplayCompare?: (fetchSpot: boolean) => void;
  onTariffReplaySpotAsk?: (open: boolean) => void;
}

const idsOf = (hass: Hass): string[] => Object.keys(hass.states).sort();

const focused = (el: HTMLInputElement): boolean => {
  const root = el.getRootNode();
  const active = root instanceof ShadowRoot ? root.activeElement : document.activeElement;
  return active === el;
};

/** `wide` stacks the control under the label so long entity ids get the full row. */
const row = (key: string, label: string, control: TemplateResult, locked: boolean, wide = false, plain = false): TemplateResult =>
  html`<div class="${plain ? "setting-line stack" : "ctrl setting-row"} ${locked && !plain ? "locked" : ""} ${wide && !plain ? "wide" : ""}" data-setting=${key}>
    <div class="txt"><span class="name"><b>${label}</b></span></div>
    ${control}
  </div>`;

function numberField(c: OptionCtx, field: OptionField, label: string): TemplateResult {
  const current = c.options[field.key];
  const text = typeof current === "number" ? String(current) : "";
  if (field.unit === "%" && field.min !== undefined && field.max !== undefined) {
    return sliderField({
      label,
      min: field.min,
      max: field.max,
      step: field.step ?? 1,
      value: typeof current === "number" ? current : field.min,
      unit: "%",
      disabled: !c.isAdmin || c.pending.has(field.key),
      onCommit: (value) => c.onChange(field.key, value),
    });
  }
  return html`<label class="setting-num">
    <input
      type="number"
      inputmode="decimal"
      aria-label=${label}
      min=${field.min ?? nothing}
      max=${field.max ?? nothing}
      step=${field.step ?? "any"}
      ?disabled=${!c.isAdmin || c.pending.has(field.key)}
      ${ref((el) => {
        if (el instanceof HTMLInputElement && !focused(el) && el.value !== text) el.value = text;
      })}
      @change=${(e: Event) => {
        const value = Number.parseFloat((e.target as HTMLInputElement).value);
        if (Number.isFinite(value)) c.onChange(field.key, value);
      }}
    />
  </label>`;
}

function entityField(c: OptionCtx, field: OptionField, label: string, multiple: boolean): TemplateResult {
  const query = c.query[field.key] ?? "";
  const choices = query.trim() ? entityChoices(idsOf(c.hass), field.domains, query) : [];
  const current = c.options[field.key];
  const selected = multiple
    ? Array.isArray(current)
      ? current.filter((item): item is string => typeof item === "string")
      : typeof current === "string" && current
        ? [current]
        : []
    : [];
  const single = !multiple && typeof current === "string" ? current : "";
  return html`<div class="opt-entity">
    ${multiple
      ? html`<div class="opt-chips">
          ${selected.map(
            (id) => html`<button type="button" class="chip" ?disabled=${!c.isAdmin} @click=${() => c.onChange(field.key, selected.filter((item) => item !== id))}>${id}</button>`,
          )}
        </div>`
      : nothing}
    <input
      type="search"
      aria-label=${label}
      placeholder=${c.i18n.t("optSearch")}
      .value=${query || single}
      ?disabled=${!c.isAdmin}
      @input=${(e: Event) => c.onQuery(field.key, (e.target as HTMLInputElement).value)}
      @change=${(e: Event) => {
        const action = entityInputAction((e.target as HTMLInputElement).value, (id) => id in c.hass.states);
        if (multiple) {
          if (action.kind === "set" && !selected.includes(action.id)) {
            c.onChange(field.key, [...selected, action.id]);
            c.onQuery(field.key, "");
          }
          return;
        }
        if (action.kind === "set") c.onChange(field.key, action.id);
        else if (action.kind === "clear" && !field.required && single) c.onChange(field.key, null);
      }}
    />
    ${choices.length
      ? html`<div class="opt-choices">
          ${choices.map(
            (id) => html`<button
              type="button"
              ?disabled=${!c.isAdmin}
              @click=${() => {
                if (multiple) c.onChange(field.key, selected.includes(id) ? selected : [...selected, id]);
                else c.onChange(field.key, id);
                c.onQuery(field.key, "");
              }}
            >${id}</button>`,
          )}
        </div>`
      : nothing}
    ${!field.required && !multiple && single
      ? html`<button type="button" class="btn" ?disabled=${!c.isAdmin} @click=${() => c.onChange(field.key, null)}>${c.i18n.t("optClear")}</button>`
      : nothing}
  </div>`;
}

function actionField(c: OptionCtx, field: OptionField): TemplateResult {
  const parts = actionFrom(c.options[field.key]);
  const commit = (service: string, entity: string) => c.onChange(field.key, actionTo(service, entity));
  return html`<div class="opt-action">
    <input
      aria-label=${c.i18n.t("optService")}
      placeholder=${c.i18n.t("optService")}
      .value=${parts.service}
      ?disabled=${!c.isAdmin}
      @change=${(e: Event) => commit((e.target as HTMLInputElement).value, parts.entity)}
    />
    <input
      aria-label=${c.i18n.t("optTarget")}
      placeholder=${c.i18n.t("optTarget")}
      .value=${parts.entity}
      ?disabled=${!c.isAdmin}
      @change=${(e: Event) => commit(parts.service, (e.target as HTMLInputElement).value)}
    />
    <button type="button" class="btn" ?disabled=${!c.isAdmin} @click=${() => c.onChange(field.key, null)}>${c.i18n.t("optClear")}</button>
  </div>`;
}

/** Companion-App-Geräte zum Antippen. Gespeicherte Geräte, die HA nicht mehr kennt, bleiben sichtbar und lassen sich abwählen. */
function notifyField(c: OptionCtx, field: OptionField): TemplateResult {
  const { t } = c.i18n;
  const devices = notifyDevices(c.hass.services);
  const selected = notifyTargetsFrom(c.options[field.key]);
  const names = [...devices, ...selected.filter((name) => !devices.includes(name))];
  const busy = !c.isAdmin || c.pending.has(field.key);
  if (!names.length) return html`<p class="hint">${t("optNotifyNone")}</p>`;
  return html`<div class="opt-entity">
    <div class="opt-chips">
      ${names.map((name) => {
        const on = selected.includes(name);
        return html`<button
          type="button"
          class="chip ${on ? "on" : ""}"
          aria-pressed=${on}
          ?disabled=${busy}
          @click=${() => c.onChange(field.key, toggleNotifyTarget(selected, name, devices))}
        ><i></i>${name.replace(/^mobile_app_/, "")}</button>`;
      })}
    </div>
    <p class="hint">${t("optNotifyHint")}</p>
  </div>`;
}

const WEEKDAYS: Key[] = ["wd0", "wd1", "wd2", "wd3", "wd4", "wd5", "wd6"];

const MODUL3_ZONE_KEYS: Modul3ZoneKey[] = ["nt", "st", "ht"];
const MODUL3_ZONE_TITLE: Record<Modul3ZoneKey, Key> = {
  nt: "modul3Nt",
  st: "modul3St",
  ht: "modul3Ht",
};

const MODUL3_QUARTERS = [1, 2, 3, 4] as const;
const MODUL3_QUARTER_LABEL: Record<number, Key> = {
  1: "modul3Q1",
  2: "modul3Q2",
  3: "modul3Q3",
  4: "modul3Q4",
};
const MODUL3_ZONE_STATUS: Record<Modul3ZoneKey, Key> = {
  nt: "modul3StatusNt",
  st: "modul3StatusSt",
  ht: "modul3StatusHt",
};

const _timeDisplay = (hours: number, end = false): string =>
  hoursToTime(hours) ?? (end && hours === 24 ? "00:00" : "00:00");

function modul3ZonesEditor(c: OptionCtx): TemplateResult {
  const { t } = c.i18n;
  const enabled = c.options.modul3_enabled === true;
  const locked = !c.isAdmin || !enabled;
  const quarters = modul3QuartersFrom(c.options.modul3_quarters);
  const status = modul3StatusFrom(c.options, c.modul3Zones);
  const liveOn = c.options.modul3_tariff_slots === true;
  const tab = quarters.includes(c.modul3Quarter) ? c.modul3Quarter : 0;
  const ownTimes = tab !== 0 && modul3HasOwnWindows(c.modul3Zones, tab);
  const ownPrices = tab !== 0 && modul3HasOwnPrices(c.modul3Zones, tab);
  const windowsLocked = locked || (tab !== 0 && !ownTimes);
  const pricesLocked = locked || (tab !== 0 && !ownPrices);
  const setZone = (key: Modul3ZoneKey, zone: Modul3Zones[Modul3ZoneKey]) =>
    c.onModul3Zones({ ...c.modul3Zones, [key]: zone });
  const setWindows = (key: Modul3ZoneKey, windows: Modul3Zones[Modul3ZoneKey]["windows"]) =>
    setZone(key, modul3WithWindows(c.modul3Zones[key], tab, windows));
  const setPrice = (key: Modul3ZoneKey, price: number) =>
    setZone(key, modul3WithPrice(c.modul3Zones[key], tab, price));
  const setWindowHours = (
    key: Modul3ZoneKey,
    index: number,
    which: "start_h" | "end_h",
    raw: string,
  ) => {
    const hours = timeToHours(raw, which === "end_h");
    if (hours === null) return;
    const current = modul3WindowsFor(c.modul3Zones[key], tab);
    const other = which === "start_h" ? current[index].end_h : current[index].start_h;
    if (hours === other) return;
    setWindows(
      key,
      current.map((window, i) => (i === index ? { ...window, [which]: hours } : window)),
    );
  };
  const setOwnTimes = (on: boolean) => {
    const next = { ...c.modul3Zones };
    for (const key of ["nt", "ht"] as const) {
      next[key] = on
        ? modul3WithWindows(next[key], tab, next[key].windows.map((w) => ({ ...w })))
        : modul3WithoutQuarterWindows(next[key], tab);
    }
    c.onModul3Zones(next);
  };
  const setOwnPrices = (on: boolean) => {
    const next = { ...c.modul3Zones };
    for (const key of MODUL3_ZONE_KEYS) {
      next[key] = on
        ? modul3WithPrice(next[key], tab, next[key].price_ct_kwh)
        : modul3WithoutQuarterPrices(next[key], tab);
    }
    c.onModul3Zones(next);
  };
  const toggleQuarter = (quarter: number) => {
    const next = quarters.includes(quarter)
      ? quarters.filter((item) => item !== quarter)
      : [...quarters, quarter].sort((a, b) => a - b);
    if (next.length < 2) return;
    c.onChange("modul3_quarters", next);
  };
  return html`<div class="modul3-zones">
    ${c.options.modul3_slots_migrated === true
      ? html`<p class="hint">
          ${t("modul3MigratedHint")}
          <button type="button" class="btn" ?disabled=${!c.isAdmin || c.pending.has("modul3_slots_migrated")}
            @click=${() => c.onChange("modul3_slots_migrated", false)}
          >${t("modul3MigratedDismiss")}</button>
        </p>`
      : nothing}
    <h4>${t("modul3QuartersTitle")}</h4>
    <p class="sub">${t("modul3QuartersHint")}</p>
    <div class="opt-days" role="group" aria-label=${t("modul3QuartersTitle")}>
      ${MODUL3_QUARTERS.map(
        (quarter) => html`<button
          type="button"
          class=${quarters.includes(quarter) ? "on" : ""}
          aria-pressed=${quarters.includes(quarter)}
          ?disabled=${locked || c.pending.has("modul3_quarters") || (quarters.includes(quarter) && quarters.length <= 2)}
          @click=${() => toggleQuarter(quarter)}
        >${t(MODUL3_QUARTER_LABEL[quarter])}</button>`,
      )}
    </div>
    <h4>${t("secModul3Zones")}</h4>
    <p class="sub">${t("secModul3ZonesHint")}</p>
    ${!enabled ? html`<p class="hint">${t("modul3OffHint")}</p>` : nothing}
    <div class="opt-days" role="group" aria-label=${t("modul3TimesFor")}>
      <button
        type="button"
        class=${tab === 0 ? "on" : ""}
        aria-pressed=${tab === 0}
        ?disabled=${!enabled}
        @click=${() => c.onModul3Quarter(0)}
      >${t("modul3TimesAll")}</button>
      ${quarters.map(
        (quarter) => html`<button
          type="button"
          class=${tab === quarter ? "on" : ""}
          aria-pressed=${tab === quarter}
          ?disabled=${!enabled}
          @click=${() => c.onModul3Quarter(quarter)}
        >${t(MODUL3_QUARTER_LABEL[quarter])}${
          modul3HasOwnWindows(c.modul3Zones, quarter) || modul3HasOwnPrices(c.modul3Zones, quarter) ? " •" : ""
        }</button>`,
      )}
    </div>
    ${tab === 0
      ? html`<p class="hint">${t("modul3TimesAllHint")}</p>`
      : html`<p class="hint">
          ${t(ownTimes ? "modul3TimesOwnHint" : "modul3TimesSharedHint").replace("{quarter}", `Q${tab}`)}
          <button type="button" class="btn" ?disabled=${locked} @click=${() => setOwnTimes(!ownTimes)}
          >${t(ownTimes ? "modul3TimesUseShared" : "modul3TimesMakeOwn").replace("{quarter}", `Q${tab}`)}</button>
          ${t(ownPrices ? "modul3PricesOwnHint" : "modul3PricesSharedHint").replace("{quarter}", `Q${tab}`)}
          <button type="button" class="btn" ?disabled=${locked} @click=${() => setOwnPrices(!ownPrices)}
          >${t(ownPrices ? "modul3PricesUseShared" : "modul3PricesMakeOwn").replace("{quarter}", `Q${tab}`)}</button>
        </p>`}
    ${MODUL3_ZONE_KEYS.map((key) => {
      const zone = c.modul3Zones[key];
      const windows = modul3WindowsFor(zone, tab);
      const price = modul3PriceFor(zone, tab);
      return html`<div class="slot-card">
        <div class="txt"><span class="name"><b>${t(MODUL3_ZONE_TITLE[key])}</b></span></div>
        <div class="opt-slot-fields">
          <label>${t("modul3PriceCt")}
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              .value=${String(price)}
              ?disabled=${pricesLocked}
              @change=${(e: Event) => setPrice(key, Number((e.target as HTMLInputElement).value) || 0)}
            />
          </label>
          ${key === "st"
            ? html`<p class="hint">${t("modul3StRest")}</p>`
            : html`${windows.map(
                (window, index) => html`<label>${t("optFrom")}
                  <input type="time" step="900" .value=${_timeDisplay(window.start_h)} ?disabled=${windowsLocked}
                    @change=${(e: Event) => setWindowHours(key, index, "start_h", (e.target as HTMLInputElement).value)}
                  /></label>
                  <label>${t("optTo")}
                  <input type="time" step="900" .value=${_timeDisplay(window.end_h, true)} ?disabled=${windowsLocked}
                    @change=${(e: Event) => setWindowHours(key, index, "end_h", (e.target as HTMLInputElement).value)}
                  /></label>
                  <button type="button" class="btn" ?disabled=${windowsLocked}
                    @click=${() => setWindows(key, windows.filter((_, i) => i !== index))}
                  >${t("optRemove")}</button>`,
              )}
              ${!windows.length && tab !== 0 ? html`<p class="hint">${t("modul3NoWindow")}</p>` : nothing}
              <button type="button" class="btn" ?disabled=${windowsLocked}
                @click=${() => setWindows(key, [...windows, { start_h: 0, end_h: 6 }])}
              >${t("modul3AddWindow")}</button>`}
        </div>
      </div>`;
    })}
    <div class="opt-actions">
      <button type="button" class="btn" ?disabled=${!c.isAdmin || c.pending.has("modul3_zones")} @click=${() => c.onSaveModul3Zones()}>${t("modul3SaveZones")}</button>
    </div>
    ${fieldRow(c, { key: "modul3_tariff_slots", kind: "bool" }, true)}
    <p class="hint">${t("modul3TariffSlotsHint")}</p>
    <p class="hint">
      ${status.active
        ? t(MODUL3_ZONE_STATUS[status.zone])
        : t("modul3StatusInactive")}
      ${` (Q${status.quarter})`}
    </p>
    ${liveOn && status.derived_slots.length
      ? html`<div class="slot-card">
          <div class="txt"><span class="name"><b>${t("modul3DerivedTitle")}</b></span></div>
          <p class="hint">${t("modul3DerivedHint").replace(
            "{quarters}",
            status.quarters.map((q) => `Q${q}`).join(", "),
          )}</p>
          <ul class="hint">
            ${status.derived_slots.map(
              (slot) => html`<li>${slot.class_ === "low" ? t("classLow") : t("classHigh")}:
                ${_timeDisplay(slot.start_h)}–${_timeDisplay(slot.end_h, true)}
                (${slot.quarters.map((q) => `Q${q}`).join(", ")})</li>`,
            )}
          </ul>
        </div>`
      : nothing}
  </div>`;
}

export function slotsEditor(c: OptionCtx, highlight = false): TemplateResult {
  const { t } = c.i18n;
  const update = (index: number, next: Slot) => c.onSlots(c.slots.map((slot, i) => (i === index ? next : slot)));
  return html`<section class="settings-section ${highlight ? "tariff-focus" : ""}" id="tariff-slots">
    <h3>${t("secSlots")}</h3>
    <p class="sub">${t(highlight ? "secSlotsHint" : "secSlotsHintOther")}</p>
    ${c.slots.map(
      (slot, index) => html`<div class="slot-card">
        <div class="opt-days" role="group" aria-label=${t("optWeekdays")}>
          ${WEEKDAYS.map(
            (key, day) => html`<button
              type="button"
              class=${slot.weekdays.includes(day) ? "on" : ""}
              aria-pressed=${slot.weekdays.includes(day)}
              ?disabled=${!c.isAdmin}
              @click=${() => {
                const weekdays = slot.weekdays.includes(day) ? slot.weekdays.filter((item) => item !== day) : [...slot.weekdays, day].sort();
                update(index, { ...slot, weekdays });
              }}
            >${t(key)}</button>`,
          )}
        </div>
        <div class="opt-slot-fields">
          <label>${t("optFrom")}<input type="number" min="0" max="24" .value=${String(slot.start_h)} ?disabled=${!c.isAdmin} @change=${(e: Event) => update(index, { ...slot, start_h: Number((e.target as HTMLInputElement).value) })} /></label>
          <label>${t("optTo")}<input type="number" min="0" max="24" .value=${String(slot.end_h)} ?disabled=${!c.isAdmin} @change=${(e: Event) => update(index, { ...slot, end_h: Number((e.target as HTMLInputElement).value) })} /></label>
          <label>${t("optClass")}
            <select .value=${slot.class_} ?disabled=${!c.isAdmin} @change=${(e: Event) => update(index, { ...slot, class_: (e.target as HTMLSelectElement).value as Slot["class_"] })}>
              <option value="high">${t("classHigh")}</option>
              <option value="low">${t("classLow")}</option>
              <option value="normal">${t("classNormal")}</option>
            </select>
          </label>
          ${slot.class_ === "high"
            ? html`<label>${t("optReserve")}
            <input
              type="number"
              min="0"
              max="100"
              .value=${slot.min_reserve_soc === undefined ? "" : String(slot.min_reserve_soc)}
              ?disabled=${!c.isAdmin}
              @change=${(e: Event) => {
                const raw = (e.target as HTMLInputElement).value.trim();
                const next = { ...slot };
                if (!raw) delete next.min_reserve_soc;
                else next.min_reserve_soc = Number(raw);
                update(index, next);
              }}
            />
          </label>`
            : nothing}
          <button type="button" class="btn" ?disabled=${!c.isAdmin} @click=${() => c.onSlots(c.slots.filter((_, i) => i !== index))}>${t("optRemove")}</button>
        </div>
      </div>`,
    )}
    <div class="opt-actions">
      <button type="button" class="btn" ?disabled=${!c.isAdmin} @click=${() => c.onSlots([...c.slots, emptySlot()])}>${t("optAddSlot")}</button>
      <button type="button" class="btn" ?disabled=${!c.isAdmin || c.pending.has("tariff_slots")} @click=${() => c.onSaveSlots()}>${t("optSaveSlots")}</button>
    </div>
  </section>`;
}

function fieldRow(c: OptionCtx, field: OptionField, plain = false): TemplateResult {
  const label = fieldLabel(c.hass.language, field.key);
  const locked = !c.isAdmin;
  if (field.kind === "bool") {
    const on = c.options[field.key] === true;
    return row(
      field.key,
      label,
      html`<button class="switch ${on ? "on" : ""}" role="switch" aria-checked=${on} aria-label=${label} ?disabled=${locked || c.pending.has(field.key)} @click=${() => c.onChange(field.key, !on)}></button>`,
      locked,
      false,
      plain,
    );
  }
  if (field.kind === "number") return row(field.key, label, numberField(c, field, label), locked, field.unit === "%", plain);
  if (field.kind === "select") {
    const choices = field.choices ?? [];
    const value = selectValue(c.options[field.key], choices);
    const { t } = c.i18n;
    return row(
      field.key,
      label,
      html`<select aria-label=${label} .value=${value} ?disabled=${locked} @change=${(e: Event) => c.onChange(field.key, (e.target as HTMLSelectElement).value)}>
        ${choices.map((choice) => {
          const key = field.choiceLabels?.[choice];
          const text = key ? t(key as never) : choice;
          return html`<option value=${choice} ?selected=${choice === value}>${text}</option>`;
        })}
      </select>`,
      locked,
      false,
      plain,
    );
  }
  if (field.kind === "time") {
    return row(
      field.key,
      label,
      html`<input type="time" aria-label=${label} .value=${timeValue(c.options[field.key])} ?disabled=${locked} @change=${(e: Event) => c.onChange(field.key, (e.target as HTMLInputElement).value)} />`,
      locked,
      false,
      plain,
    );
  }
  if (field.kind === "text") {
    const value = typeof c.options[field.key] === "string" ? (c.options[field.key] as string) : "";
    const maxLength = field.maxLength ?? 64;
    return row(
      field.key,
      label,
      html`<input
        aria-label=${label}
        type=${field.secret ? "password" : "text"}
        autocomplete=${field.secret ? "off" : "on"}
        .value=${value}
        maxlength=${maxLength}
        ?disabled=${locked}
        @change=${(e: Event) => c.onChange(field.key, (e.target as HTMLInputElement).value)}
      />`,
      locked,
      false,
      plain,
    );
  }
  if (field.kind === "action") return row(field.key, label, actionField(c, field), locked, true, plain);
  if (field.kind === "notify") return row(field.key, label, notifyField(c, field), locked, true, plain);
  return row(field.key, label, entityField(c, field, label, field.kind === "entities"), locked, true, plain);
}

const shown = (entity: HassEntity | undefined): string =>
  !entity || entity.state === "unknown" || entity.state === "unavailable" ? "–" : entity.state;

const REC_HINT: Record<string, Key> = {
  recommended_economic: "recEconomicHint",
  recommended_technical: "recTechnicalHint",
  recommended_balanced: "recBalancedHint",
};

const amount = (language: string, value: unknown, digits: number): string | undefined =>
  typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString(language || "de", { minimumFractionDigits: digits, maximumFractionDigits: digits })
    : undefined;

const recCard = (c: OptionCtx, key: string, title: Key): TemplateResult => {
  const raw = c.hass.states[E.sizingMatrix]?.attributes[key];
  if (!raw || typeof raw !== "object") return html``;
  const rec = raw as Record<string, unknown>;
  const line = (label: Key, value: unknown, unit: string) =>
    html`<div class="row"><span>${c.i18n.t(label)}</span><b>${value ?? "–"}${unit}</b></div>`;
  return html`<div class="card">
    <h3>${c.i18n.t(title)}</h3>
    <p class="sub">${c.i18n.t(REC_HINT[key])}</p>
    <div class="rows">
      ${line("sizingBattery", rec.battery_kwh, " kWh")}
      ${line("sizingPv", rec.pv_kwp, " kWp")}
      ${line("sizingAutarky", rec.self_sufficiency_pct, " %")}
      ${line("sizingSavings", rec.savings_eur_per_year, " €")}
      ${line("sizingPayback", rec.payback_years, " a")}
    </div>
    ${typeof rec.reason === "string" ? html`<p class="sub">${rec.reason}</p>` : nothing}
  </div>`;
};

const expansionStory = (c: OptionCtx, scenario: Record<string, unknown>): string | undefined => {
  const loc = c.hass.language;
  const bat = amount(loc, scenario.slider_battery_kwh, 1);
  const pv = amount(loc, scenario.slider_pv_kwp, 1);
  const aut = amount(loc, scenario.scenario_self_sufficiency_pct, 0);
  const save = amount(loc, scenario.scenario_savings_eur, 0);
  if (!bat || !pv || !aut || !save) return undefined;
  const years = amount(loc, scenario.scenario_payback_years, 1);
  return years
    ? c.i18n.t("sizingStory", { bat, pv, aut, save, years })
    : c.i18n.t("sizingStoryOpen", { bat, pv, aut, save });
};

export function sizingPage(c: OptionCtx, expansion: TemplateResult, prices: TemplateResult): TemplateResult {
  const { t } = c.i18n;
  const status = c.hass.states[E.sizingStatus]?.state;
  const statusText = status === "running" ? t("sizingRunning") : status === "ready" ? t("sizingReady") : t("sizingNotRun");
  const scenario = c.hass.states[E.sizingScenario]?.attributes ?? {};
  const matrix = c.hass.states[E.sizingMatrix]?.attributes ?? {};
  const top = Array.isArray(matrix.top_savings_scenarios) ? (matrix.top_savings_scenarios as Record<string, unknown>[]) : [];
  const numOf = (value: unknown): string => (typeof value === "number" && Number.isFinite(value) ? String(value) : "–");
  const story = expansionStory(c, scenario);
  return html`<div class="settings-detail">
    <section class="settings-section">
      <p class="sub">${t("sizingLead")}</p>
    </section>
    <section class="settings-section">
      <h3>${t("sizingAdd")}</h3>
      <p class="sub">${t("sizingAddHint")}</p>
      ${expansion}
    </section>
    <section class="settings-section">
      <div class="opt-actions">
        <button type="button" class="btn" ?disabled=${!c.hass.states[E.btnSizing] || status === "running"} @click=${() => c.onRunSizing()}>${t("sizingRun")}</button>
        <span class="hint">${statusText}</span>
      </div>
    </section>
    <section class="settings-section">
      <h3>${t("sizingScenario")}</h3>
      <p class="sub">${story ?? t("sizingNeedRun")}</p>
      ${(() => {
        const avoided = asMonths(scenario.scenario_monthly_avoided_kwh);
        const baseline = asMonths(scenario.scenario_monthly_baseline_grid_in);
        if (!avoided || !baseline) return nothing;
        return html`<maestro-chart .options=${memo("sizing-year", [c.hass.language, avoided.join(","), baseline.join(",")], () => sizingYearOptions(c.hass.language, avoided, baseline, t("sizingChartAvoided"), t("sizingChartBaseline")))}></maestro-chart>
          <p class="hint">${t("sizingChartCaption")}</p>`;
      })()}
      ${story
        ? html`<div class="rows">
            <div class="row"><span>${t("sizingAutarky")}</span><b>${numOf(scenario.scenario_self_sufficiency_pct)} %</b></div>
            <div class="row"><span>${t("sizingAvoided")}</span><b>${numOf(scenario.scenario_avoided_kwh)} kWh</b></div>
            <div class="row"><span>${t("sizingSavings")}</span><b>${numOf(scenario.scenario_savings_eur)} €</b></div>
            <div class="row"><span>${t("sizingInvestment")}</span><b>${numOf(scenario.scenario_investment_eur)} €</b></div>
            <div class="row"><span>${t("sizingPayback")}</span><b>${numOf(scenario.scenario_payback_years)} a</b></div>
            <div class="row"><span>${t("sizingInverter")}</span><b>${shown(c.hass.states[E.sizingInverter])}</b></div>
          </div>`
        : nothing}
    </section>
    <section class="settings-section">
      <h3>${t("sizingRecs")}</h3>
      <p class="sub">${t("sizingRecsHint")}</p>
      <div class="grid">${recCard(c, "recommended_economic", "recEconomic")}${recCard(c, "recommended_technical", "recTechnical")}${recCard(c, "recommended_balanced", "recBalanced")}</div>
      <div class="rows">
        <div class="row"><span>${t("matrixDays")}</span><b>${numOf(matrix.analysis_days)}</b></div>
        <div class="row"><span>${t("matrixRecords")}</span><b>${numOf(matrix.records_count)}</b></div>
        <div class="row"><span>${t("matrixAnomaly")}</span><b>${numOf(matrix.anomaly_rate_pct)} %</b></div>
        <div class="row"><span>${t("sizingBaseline")}</span><b>${numOf(matrix.baseline_grid_import_kwh)} kWh</b></div>
      </div>
      ${top.length
        ? html`<div class="opt-top">
            ${top.map((item) => html`<div class="row"><span>${numOf(item.b)} kWh · ${numOf(item.p)} kWp</span><b>${numOf(item.savings)} €</b></div>`)}
          </div>`
        : nothing}
    </section>
    <section class="settings-section">
      <h3>${t("sizingBasis")}</h3>
      <p class="sub">${t("sizingBasisHint")}</p>
      ${prices}
    </section>
    ${optionSections(c, "sizing")}
  </div>`;
}

const FOLD_CHEVRON = html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>`;

function blockBody(c: OptionCtx, block: OptionBlock, lead?: TemplateResult): TemplateResult {
  if (lead) {
    return html`<div class="ctrl setting-bundle">
      ${lead}
      <div class="bundle-fields">${block.fields.map((field) => fieldRow(c, field, true))}</div>
    </div>`;
  }
  return block.bundle
    ? html`<div class="ctrl setting-bundle">${block.fields.map((field) => fieldRow(c, field, true))}</div>`
    : html`${block.fields.map((field) => fieldRow(c, field))}`;
}

function optionNotices(c: OptionCtx): TemplateResult {
  const { t } = c.i18n;
  return html`${c.notice ? html`<p class="hint">${c.notice === "reload" ? t("optReload") : t("optSaved")}</p>` : nothing}
    ${c.error ? html`<p class="err">${c.error}</p>` : nothing}
    ${!c.isAdmin ? html`<p class="hint">${t("optAdmin")}</p>` : nothing}`;
}

/** Preis-Sensor + eingeklapptes Energyforecast (Tarif-Seite oben). */
export function tariffPriceSections(c: OptionCtx): TemplateResult {
  const { t } = c.i18n;
  const blocks = blocksFor("tariff").filter((block) => block.tariffBand === "price");
  const forecastOpen = typeof c.options.energyforecast_token === "string" && c.options.energyforecast_token.length > 0;
  return html`${optionNotices(c)}
    ${blocks.map((block) => {
      if (block.title === "secEnergyforecast") {
        return html`<section class="settings-section settings-fold" id="tariff-price-forecast">
          <details ?open=${forecastOpen}>
            <summary class="group-head">
              ${FOLD_CHEVRON}
              <span>${t(block.title)}</span>
            </summary>
            <p class="sub">${t(block.hint)}</p>
            ${blockBody(c, block)}
          </details>
        </section>`;
      }
      return html`<section class="settings-section" id="tariff-price">
        <h3>${t(block.title)}</h3>
        <p class="sub">${t(block.hint)}</p>
        ${blockBody(c, block)}
      </section>`;
    })}`;
}

/** Modul 3: Hauptschalter immer sichtbar; Details nur bei an. */
export function tariffModul3Sections(c: OptionCtx): TemplateResult {
  const { t } = c.i18n;
  const block = blocksFor("tariff").find((item) => item.tariffBand === "modul3");
  if (!block) return html``;
  const enabled = c.options.modul3_enabled === true;
  const enableField = block.fields.find((field) => field.key === "modul3_enabled");
  const customVat = c.options.modul3_vat === "custom";
  const detailFields = block.fields.filter((field) => {
    if (field.key === "modul3_enabled") return false;
    if (field.key === "modul3_vat_percent" && !customVat) return false;
    return true;
  });
  return html`<section class="settings-section" id="tariff-modul3">
    <h3>${t(block.title)}</h3>
    <p class="sub">${t(block.hint)}</p>
    ${enableField ? fieldRow(c, enableField) : nothing}
    ${enabled
      ? html`<div class="ctrl setting-bundle">${detailFields.map((field) => fieldRow(c, field, true))}</div>
          ${modul3ZonesEditor(c)}`
      : html`<p class="hint">${t("modul3OffHint")}</p>`}
  </section>`;
}

export function optionSections(
  c: OptionCtx,
  area: string,
  pick?: (block: OptionBlock) => boolean,
  withNotices = true,
  lead?: TemplateResult,
): TemplateResult {
  if (area === "tariff") {
    // Composed by settingsView(tariff) — price / slots / modul3 interleaved with strategy.
    return html``;
  }
  const blocks = blocksFor(area as OptionArea).filter((block) => !pick || pick(block));
  if (!blocks.length) return html``;
  const { t } = c.i18n;
  return html`${withNotices ? optionNotices(c) : nothing}
    ${blocks.map(
      (block) => html`<section class="settings-section">
        <h3>${t(block.title)}</h3>
        <p class="sub">${t(block.hint)}</p>
        ${blockBody(c, block, lead)}
      </section>`,
    )}`;
}
