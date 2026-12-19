import { describe, expect, it } from "vitest";

import {
  billParts,
  ctToEurKwh,
  eurKwhToCt,
  monthParts,
  needsSpotConfirm,
  normalizeCandidate,
  runBodyFromEditor,
  replayComparison,
  tariffReplayErrorText,
} from "./tariff-replay";
import type { TariffReplayPayload } from "./tariff-replay";

describe("tariff-replay helpers", () => {
  it("converts ct and eur", () => {
    expect(eurKwhToCt(0.3124)).toBeCloseTo(31.2);
    expect(ctToEurKwh(31.2)).toBeCloseTo(0.312);
  });

  it("normalizes candidate bounds", () => {
    const c = normalizeCandidate({
      key: "a",
      name: "x".repeat(50),
      kind: "fixed",
      energy_price_eur_kwh: 3,
      base_fee_eur_month: 200,
      modul3: true,
    });
    expect(c.name.length).toBe(40);
    expect(c.energy_price_eur_kwh).toBe(2);
    expect(c.base_fee_eur_month).toBe(100);
  });

  it("builds run body", () => {
    const body = runBodyFromEditor(
      [{ key: "c1", name: "T", kind: "dynamic", markup_eur_kwh: 0.05, base_fee_eur_month: 5, modul3: false }],
      10,
      0.08,
      true,
    );
    expect(body.fetch_spot).toBe(true);
    expect(body.base_fee_current).toBe(10);
  });

  it("fills an empty tariff name before the run", () => {
    const body = runBodyFromEditor(
      [{ key: "c1", name: "  ", kind: "fixed", energy_price_eur_kwh: 0.3, base_fee_eur_month: 0, modul3: false }],
      0,
      0,
      true,
    );
    expect(body.candidates[0].name).toBe("Tarif 1");
  });

  it("maps a rate limit to a readable notice", () => {
    const text = tariffReplayErrorText("Energy-Charts HTTP 429 for 2026-02-01..2026-02-28", (key) => key);
    expect(text).toBe("tariffReplaySpotBusy");
  });

  it("detects spot confirm when cache thin and dynamic candidate", () => {
    const payload: TariffReplayPayload = {
      result: null,
      candidates: [],
      current: { key: "current", name: "A", kind: "fixed", base_fee_eur_month: 0, modul3: false, energy_price_eur_kwh: 0.3 },
      base_fee_current: 0,
      markup_current_eur_kwh: 0,
      running: false,
      progress: null,
      error: null,
      spot_cache_days: 10,
      modul3_configured: false,
    };
    const needs = needsSpotConfirm(payload, [
      { key: "c1", name: "D", kind: "dynamic", markup_eur_kwh: 0.1, base_fee_eur_month: 0, modul3: false },
    ]);
    expect(needs).toBe(true);
    expect(needsSpotConfirm({ ...payload, spot_cache_days: 366, result: { status: "spot_needed" } }, [
      { key: "c1", name: "D", kind: "dynamic", base_fee_eur_month: 0, modul3: false },
    ])).toBe(true);
  });
});

describe("replayComparison", () => {
  const current = {
    key: "current", name: "Aktuell", kind: "fixed" as const,
    cost_real_flows_eur: 13.36, cost_maestro_eur: 453.32,
    monthly_real_flows_eur: Array(12).fill(-10), monthly_maestro_eur: Array(12).fill(40),
    grid_charge_kwh: 0, extra_cycles: 0,
    savings_real_flows_vs_current_eur: 0, savings_maestro_vs_current_eur: -439.96,
  };
  const other = { ...current, key: "c1", cost_real_flows_eur: 33.58, cost_maestro_eur: 374.7 };

  it("orders by annual cost and keeps cent differences, ties and credits distinct", () => {
    const results = replayComparison([
      other, current, { ...other, key: "c2", cost_real_flows_eur: -10 },
      { ...other, key: "c3", cost_real_flows_eur: 13.36 },
    ], { simulated: false, tariff: "c1" })!;
    expect(results.rows.map((x) => x.difference)).toEqual([-2336, 0, 2022]);
    expect(results.selected.difference).toBe(2022);
    expect(replayComparison([current, { ...other, cost_real_flows_eur: 13.35 }], { simulated: false })?.selected.difference).toBe(-1);
  });

  it("keeps the measured reference for Maestro, including today's tariff with simulated controls", () => {
    const results = replayComparison([current, other], { simulated: true })!;
    expect(results.rows.map((x) => x.difference)).toEqual([36134, 43996]);
    expect(results.months[0].difference).toBe(5000);
  });

  it("uses unscaled monthly bills and selects the largest absolute change", () => {
    const monthly = Array(12).fill(-10);
    monthly[1] = -11.4;
    monthly[10] = 80;
    const results = replayComparison([current, { ...other, monthly_real_flows_eur: monthly }], { simulated: false })!;
    expect(results.months[1].difference).toBe(-140);
    expect(results.month).toBe(10);
    expect(results.months[10].difference).toBe(9000);
    expect(results.saved).toEqual({ count: 1, cents: 140 });
    expect(results.extra).toEqual({ count: 1, cents: 9000 });
  });

  it("reads the feed-in split only when the saved result contains it", () => {
    expect(billParts(current, false)).toBeUndefined();
    expect(monthParts(current, false, 0)).toBeUndefined();
    const split = {
      ...current,
      import_real_eur: 900,
      feed_in_real_eur: 886.64,
      base_fee_eur: 0,
      monthly_import_real_eur: Array(12).fill(20),
      monthly_feed_in_real_eur: Array(12).fill(30),
    };
    expect(billParts(split, false)).toEqual({ imported: 900, credited: 886.64, base: 0, net: 13.36 });
    expect(monthParts(split, false, 3)).toEqual({ imported: 20, credited: 30 });
  });

  it("does not invent a comparison when data are missing", () => {
    expect(replayComparison([other], { simulated: false })).toBeUndefined();
    expect(replayComparison([current], { simulated: false })).toBeUndefined();
    expect(replayComparison([current, { ...other, monthly_real_flows_eur: [] }], { simulated: false })?.months).toEqual([]);
  });
});