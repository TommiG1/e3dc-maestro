import { describe, expect, it } from "vitest";
import { healthChart, parseField, sohMonths, type HealthMeasurement, type HealthPayload } from "./battery-health";

const m = (start: string, capacity_kwh: number, excluded = false): HealthMeasurement => ({
  id: start, start, end: start, start_soc: 100, end_soc: 0, energy_kwh: capacity_kwh, capacity_kwh,
  avg_w: 1900, kind: "full", source: "live", uncertain: false, excluded,
});
const payload = (measurements: HealthMeasurement[], limit: number | null): HealthPayload => ({
  scanning: false,
  scan_failed: false,
  settings: { rated_kwh: 20.6, warranty_pct: 80, warranty_until: null },
  measurements,
  result: { state: "borderline", missing: 0, samples: 3, from_full: true, capacity_kwh: 16.3, percent: 79.1, limit_kwh: limit, tolerance_kwh: limit === null ? null : 0.5 },
});

describe("healthChart", () => {
  const rows = [m("2026-12-16T20:24:00Z", 16.51), m("2026-12-30T21:33:00Z", 16.14), m("2027-01-01T19:35:00Z", 16.26)];

  it("places measurements by date and value inside the frame", () => {
    const chart = healthChart(payload(rows, 16.48))!;
    const [a, b, c] = chart.full;
    expect(b.x - a.x).toBeGreaterThan(c.x - b.x);
    expect(a.y).toBeLessThan(chart.limitY!);
    expect(b.y).toBeGreaterThan(c.y);
    for (const y of [...[...chart.months, ...chart.full].map((p) => p.y), chart.band!.top, chart.band!.bottom]) {
      expect(y).toBeGreaterThanOrEqual(0);
      expect(y).toBeLessThanOrEqual(100);
    }
  });

  it("skips excluded measurements and works with one value and no limit", () => {
    const chart = healthChart(payload([m("2026-12-16T20:24:00Z", 16.5), m("2026-12-20T20:24:00Z", 9, true)], null))!;
    expect(chart.full).toHaveLength(1);
    expect(chart.months[0].x).toBe(50);
    expect(chart.limitY).toBeUndefined();
    expect(healthChart(payload([], 16.48))).toBeUndefined();
  });
});

describe("healthChart with a long history", () => {
  it("draws one median per month and keeps full live measurements", () => {
    const rough = [15, 15.2, 10].map((kwh, i) => ({ ...m(`2026-11-0${i + 1}T10:00:00Z`, kwh), source: "statistics" as const, kind: "partial" as const }));
    const chart = healthChart(payload([...rough, m("2026-11-20T10:00:00Z", 16)], null))!;
    expect(chart.months.map((p) => p.value)).toEqual([15.1]);
    expect(chart.full.map((p) => p.value)).toEqual([16]);
  });

  it("marks the turn of each year and uses round steps", () => {
    const chart = healthChart(payload([m("2024-03-03T10:00:00Z", 15.5), m("2026-12-30T10:00:00Z", 14.5)], 14))!;
    expect(chart.years.map((mark) => mark.year)).toEqual([2025, 2026]);
    expect(chart.ticks.every((tick) => tick.value % 0.5 === 0)).toBe(true);
  });
});

describe("reported state of health", () => {
  const nov = Date.UTC(2026, 10, 1);
  const dec = Date.UTC(2026, 11, 1);

  it("takes the weakest module per month and skips gaps and impossible values", () => {
    const now = dec + 2 * 86_400_000;
    const rows = sohMonths({ a: [{ start: dec, mean: 87.2 }, { start: nov, mean: 87.3 }], b: [{ start: nov, mean: 86.9 }, { start: dec, mean: null }], c: [{ start: dec, mean: 0 }] }, now);
    expect(rows.map((r) => r.pct)).toEqual([86.9, 87.2]);
    expect(rows[1].time).toBe(now);
  });

  it("is drawn in kWh of the rated capacity and left out without one", () => {
    const data = payload([m("2026-11-16T10:00:00Z", 16)], 16.48);
    const rows = [{ time: nov, pct: 50 }, { time: dec, pct: 80 }];
    const chart = healthChart(data, rows)!;
    expect(chart.soh.map((p) => p.value)).toEqual([10.3, 16.48]);
    expect(chart.soh[1].y).toBeCloseTo(chart.limitY!);
    for (const p of chart.soh) expect(p.y >= 0 && p.y <= 100 && p.x >= 0 && p.x <= 100).toBe(true);
    expect(healthChart({ ...data, settings: { ...data.settings, rated_kwh: null } }, rows)!.soh).toEqual([]);
  });
});

describe("parseField", () => {
  it("reads a decimal comma and rejects empty or impossible values", () => {
    expect(parseField("20,6", 1, 500)).toBe(20.6);
    expect(parseField(" ", 1, 500)).toBeNull();
    expect(parseField("0", 1, 500)).toBeNull();
    expect(parseField("abc", 1, 500)).toBeNull();
  });
});
