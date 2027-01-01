import { afterEach, describe, expect, it } from "vitest";
import { applyPlantMap, E, type HassEntity } from "./entities";
import { makeFmt } from "./format";
import { makeI18n } from "./i18n";
import { DEVICE_MODELS, DEVICE_SHAPES, detectModel, moduleFill, parseDeviceChoice, parseSceneView, resolveModel, spreadModules } from "./plant-devices";
import { ringPaths, ringPoint, ringSlots, slotOf } from "./plant-ring";
import { phaseShares, sohValues, xrayItems } from "./plant-scene";
import type { Point, Trajectory } from "./transform";

describe("device model", () => {
  it("maps the names of the RSCP library", () => {
    expect(detectModel("S10E")).toBe("s10e");
    expect(detectModel("S10E_Pro")).toBe("s10epro");
    expect(detectModel("S10E_Compact")).toBe("compact");
    expect(detectModel("S10E_Pro_Compact")).toBe("compact");
    expect(detectModel("S10X")).toBe("s10x");
    expect(detectModel("S20 X PRO")).toBe("s20x");
    expect(detectModel("one")).toBe("one");
  });

  it("does not guess unknown models", () => {
    expect(detectModel("NA")).toBeUndefined();
    expect(detectModel(undefined)).toBeUndefined();
    expect(resolveModel("auto", "NA")).toBe("s10x");
  });

  it("lets the user's choice win", () => {
    expect(resolveModel("one", "S10X")).toBe("one");
  });

  it("drops stored values that no longer exist", () => {
    expect(parseDeviceChoice("s99")).toBe("auto");
    expect(parseSceneView(null)).toBe("scene");
  });

  it("keeps every drawing inside the picker frame", () => {
    for (const model of DEVICE_MODELS) {
      const { inverter, cells } = DEVICE_SHAPES[model];
      for (const r of [inverter, ...cells]) {
        expect(r.x).toBeGreaterThanOrEqual(-215);
        expect(r.x + r.w).toBeLessThanOrEqual(215);
        expect(r.y + r.h).toBeLessThanOrEqual(0);
      }
    }
  });
});

describe("battery modules", () => {
  it("spreads the reported modules over the boxes", () => {
    expect(spreadModules(3, 2)).toEqual([2, 1]);
    expect(spreadModules(1, 2)).toEqual([1, 1]);
    expect(spreadModules(99, 1)).toEqual([10]);
  });

  it("fills the stack from the bottom", () => {
    expect([0, 1, 2, 3].map((i) => moduleFill(50, i, 4))).toEqual([1, 1, 0, 0]);
    expect(moduleFill(62.5, 2, 4)).toBeCloseTo(0.5);
    expect(moduleFill(undefined, 0, 4)).toBe(0);
  });
});

describe("phaseShares", () => {
  it("uses a third of the AC rating", () => {
    expect(phaseShares([2, -1, undefined], 12)).toEqual([0.5, 0.25, undefined]);
  });

  it("never exceeds the track", () => {
    expect(Math.max(...(phaseShares([6, 1, 1], 12) as number[]))).toBe(1);
  });
});

describe("day ring", () => {
  const at = (h: number, m = 0) => new Date(2026, 5, 10, h, m).getTime();
  const now = at(12, 5);
  const flat = (v: number): Point[] => [[at(-1), v], [at(13), v], [at(23, 50), v], [at(24), 999]];
  const traj = { trajectory_points: flat(80), pv_points: flat(1000), house_points: [], grid_points: flat(-300), trajectory_phases: [] } as Trajectory;
  const history = { pv: [[at(-2), 0], [at(10), 4000], [at(10, 5), 2000]] as Point[], soc: [[at(-2), 40]] as Point[], grid: [] as Point[] };

  it("joins measured values and the forecast at the current quarter", () => {
    const slots = ringSlots(history, traj, now);
    expect(slots).toHaveLength(96);
    expect(slots[40].pv).toBe(3000);
    expect(slots[0].soc).toBe(40);
    expect(slots[slotOf(now)].forecast).toBe(false);
    expect(slots[slotOf(now)].pv).toBe(3000);
    expect(slots[52]).toMatchObject({ pv: 1000, soc: 80, grid: -300, forecast: true });
  });

  it("leaves gaps in the forecast and drops tomorrow", () => {
    const slots = ringSlots(history, traj, now);
    expect(slots[60].pv).toBeUndefined();
    expect(slots[95].pv).toBe(1000);
  });

  it("works without history and forecast", () => {
    const paths = ringPaths(ringSlots(undefined, undefined, now));
    expect(paths.pv + paths.soc + paths.draw + paths.feedAhead).toBe("");
    expect(paths.pvPeak).toBe(0);
  });

  it("separates import from feed-in", () => {
    const paths = ringPaths([{ grid: -800, forecast: false }, { grid: 900, forecast: true }]);
    expect(paths.draw).not.toBe("");
    expect(paths.feedAhead).not.toBe("");
    expect(paths.feed + paths.drawAhead).toBe("");
  });

  it("puts noon at the top and the morning on the left", () => {
    expect(ringPoint(100, 12)[1]).toBeCloseTo(200);
    expect(ringPoint(100, 6)[0]).toBeCloseTo(200);
  });
});

describe("xrayItems", () => {
  afterEach(() => applyPlantMap({}));
  const state = (id: string, value: string, unit = ""): [string, HassEntity] => [id, { entity_id: id, state: value, attributes: { unit_of_measurement: unit }, last_changed: "" }];
  const ctx = (rows: [string, HassEntity][]) => ({ hass: { states: Object.fromEntries(rows) }, i18n: makeI18n("de"), fmt: makeFmt("de") }) as never;

  it("shows only what the integration reports", () => {
    expect(xrayItems(ctx([]))).toEqual({ inverter: [], battery: [] });
  });

  it("uses the module health before the pack health", () => {
    const pack = { name: "1", entities: { soh: "sensor.pack" }, modules: [{ name: "a", entities: { sohReported: "sensor.a" } }, { name: "b", entities: { sohReported: "sensor.b" } }] };
    applyPlantMap({ plant: { entities: {}, packs: [pack], wallboxes: [] } });
    expect(sohValues(ctx([state("sensor.pack", "100", "%"), state("sensor.a", "88", "%"), state("sensor.b", "91", "%")]))).toEqual([88, 91]);
    expect(sohValues(ctx([state("sensor.pack", "100", "%")]))).toEqual([100]);
  });

  it("takes the widest spread inside one pack, sums the strings and hides sleeping probes", () => {
    applyPlantMap({
      plant: {
        entities: {},
        packs: [
          { name: "1", entities: { cellVoltMin: "sensor.lo", cellVoltMax: "sensor.hi" } },
          { name: "2", entities: { cellVoltMin: "sensor.lo2", cellVoltMax: "sensor.hi2" } },
        ],
        inverterTemps: ["sensor.t1", "sensor.t2"],
        wallboxes: [],
        strings: [{ number: 1, entities: { power: "sensor.s1" } }, { number: 2, entities: { power: "sensor.s2" } }],
      },
    });
    const items = xrayItems(ctx([state("sensor.lo", "3.912", "V"), state("sensor.hi", "3.921", "V"), state("sensor.lo2", "3.965", "V"), state("sensor.hi2", "3.971", "V"), state("sensor.t1", "0.0", "°C"), state("sensor.t2", "0.0", "°C"), state("sensor.s1", "3200", "W"), state("sensor.s2", "2900", "W"), state(E.battery, "-900", "W")]));
    expect(items.inverter[0]).toMatchObject({ value: "6,1 kW", sub: "S1 3,2 · S2 2,9" });
    expect(items.inverter).toHaveLength(1);
    expect(items.battery.map((i) => i.value)).toEqual(["900 W", "9 mV"]);
  });
});
