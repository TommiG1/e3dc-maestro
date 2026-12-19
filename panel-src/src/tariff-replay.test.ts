import { describe, expect, it } from "vitest";

import {
  ctToEurKwh,
  eurKwhToCt,
  needsSpotConfirm,
  normalizeCandidate,
  runBodyFromEditor,
  savingsClass,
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
  });

  it("colors savings", () => {
    expect(savingsClass(12)).toBe("pos");
    expect(savingsClass(-3)).toBe("neg");
    expect(savingsClass(0)).toBe("");
  });
});