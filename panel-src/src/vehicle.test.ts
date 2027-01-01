import { describe, expect, it } from "vitest";
import type { Hass } from "./entities";
import { CAR_STYLES, cablePath, packBox, portOf } from "./vehicle-styles";
import { minutesToTarget, particleTones, vehicleEntityIds, vehicleInfo, vehicleScene } from "./vehicle";

const P = "openwb_chargepoint_4";
const hassOf = (states: Record<string, [string, Record<string, unknown>?]>, entities = {}): Hass =>
  ({
    states: Object.fromEntries(Object.entries(states).map(([id, [state, attributes]]) => [id, { entity_id: id, state, attributes: attributes ?? {}, last_changed: "" }])),
    entities,
  }) as unknown as Hass;
const fmt = (v: number) => String(v);

describe("vehicleInfo", () => {
  const openwb = { wallbox_power_sensor: `sensor.${P}_ladeleistung` };

  it("takes name and active SoC target from openWB", () => {
    const hass = hassOf({
      [`sensor.${P}_fahrzeug`]: ["Testauto"],
      [`select.${P}_begrenzung_pv_laden`]: ["SoC"],
      [`number.${P}_soc_limit_pv_laden`]: ["80"],
      [`select.${P}_begrenzung_sofortladen`]: ["Keine"],
      [`number.${P}_soc_limit_sofortladen`]: ["70"],
    });
    expect(vehicleInfo(hass, openwb, "solar", fmt)).toMatchObject({ name: "Testauto", targetSoc: 80 });
    expect(vehicleInfo(hass, openwb, "now", fmt).targetSoc).toBeUndefined();
  });

  it("reads range, capacity and extra values for any wallbox", () => {
    const options = {
      wallbox_range_sensor: "sensor.range", wallbox_car_capacity_sensor: "sensor.cap",
      wallbox_car_extra_sensors: ["sensor.km", "sensor.date", "sensor.gone", "sensor.missing"],
    };
    const hass = hassOf({
      "sensor.range": ["433", { unit_of_measurement: "km" }],
      "sensor.cap": ["78800", { unit_of_measurement: "Wh" }],
      "sensor.km": ["26753", { unit_of_measurement: "km", friendly_name: "Auto Kilometerstand" }],
      "sensor.date": ["2027-01-01", { friendly_name: "Service" }],
      "sensor.gone": ["unavailable"],
    }, { "sensor.km": { name: "Kilometerstand" } });
    const info = vehicleInfo(hass, options, undefined, fmt);
    expect(info).toMatchObject({ name: undefined, range: { value: 433, unit: "km" }, capacityKwh: 78.8 });
    expect(info.extras.map((e) => [e.label, e.value])).toEqual([["Kilometerstand", "26753 km"], ["Service", "2027-01-01"]]);
    expect(vehicleEntityIds(options)).toContain("sensor.range");
  });
});

describe("Fahrzeug-Optik", () => {
  it("falls back to the default for unknown values", () => {
    expect(vehicleInfo(hassOf({}), { wallbox_car_style: "suv" }, undefined, fmt).style).toBe("suv");
    expect(vehicleInfo(hassOf({}), { wallbox_car_style: "ufo" }, undefined, fmt).style).toBe("hatch");
  });

  it("keeps the battery between the wheels for every type", () => {
    for (const id of CAR_STYLES) {
      const pack = packBox(id);
      expect(pack.w, id).toBeGreaterThan(150);
      expect(pack.x, id).toBeGreaterThan(portOf(id)[0]);
      expect(cablePath(id).endsWith(portOf(id).join(" ")), id).toBe(true);
    }
  });
});

describe("Fahrzeugszene", () => {
  it("follows charging, plug and charge level", () => {
    expect(vehicleScene("charging", undefined, 50)).toBe("charging");
    expect(vehicleScene("waiting", true, 50)).toBe("plugged");
    expect(vehicleScene("waiting", true, 100)).toBe("full");
    expect(vehicleScene("idle", false, 100)).toBe("parked");
    expect(vehicleScene("idle", undefined, 50)).toBe("parked");
  });

  it("estimates the time with charging losses", () => {
    expect(minutesToTarget(50, 80, 60, 10000)).toBe(120);
    expect(minutesToTarget(80, 80, 60, 10000)).toBeUndefined();
    expect(minutesToTarget(50, 80, undefined, 10000)).toBeUndefined();
    expect(minutesToTarget(50, 80, 60, 100)).toBeUndefined();
  });

  it("colours the particles by source and mixes them", () => {
    expect(particleTones({ sun: 100, battery: 0, grid: 0 })).toEqual(Array(6).fill("sun"));
    const half = particleTones({ sun: 50, battery: 50, grid: 0 });
    expect(half.filter((x) => x === "sun")).toHaveLength(3);
    expect(half.slice(0, 2)).toEqual(["sun", "bat"]);
    expect(particleTones(undefined)).toEqual(Array(6).fill("wb"));
  });
});
