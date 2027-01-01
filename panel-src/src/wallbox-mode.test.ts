import { describe, expect, it } from "vitest";
import type { Hass } from "./entities";
import { modeSwitch } from "./wallbox-mode";

const MAESTRO = "select.e3dc_maestro_wallbox_lademodus";
const OPENWB = "select.openwb_chargepoint_4_lademodus";
const SUN = "switch.wallbox_sun_mode";
const hassOf = (states: Record<string, [string, string[]?]>): Pick<Hass, "states"> =>
  ({ states: Object.fromEntries(Object.entries(states).map(([id, [state, options]]) => [id, { entity_id: id, state, attributes: { options }, last_changed: "" }])) });
const all = hassOf({
  [MAESTRO]: ["solar", ["solar", "solar_grid", "now", "off"]],
  [OPENWB]: ["PV Charging", ["Instant Charging", "PV Charging", "ECO Charging", "Target Charging", "Stop"]],
  [SUN]: ["off"],
});
const input = { controlEnabled: false, controller: "generic", maestroModeId: MAESTRO, openwb: "openwb_chargepoint_4", sunModeIds: [SUN] };

describe("modeSwitch", () => {
  it("drives Maestro while its wallbox control is on, also with an openWB", () => {
    expect(modeSwitch(all, { ...input, controlEnabled: true })).toMatchObject({ owner: "maestro", entityId: MAESTRO, active: "solar" });
  });

  it("drives openWB when it regulates itself", () => {
    const s = modeSwitch(all, input)!;
    expect(s).toMatchObject({ owner: "openwb", entityId: OPENWB, active: "PV Charging", available: true });
    expect(s.options.map((o) => o.mode)).toEqual(["now", "solar", "eco", "target", "off"]);
  });

  it("marks nothing during openWB standby but stays usable", () => {
    const s = modeSwitch(hassOf({ [OPENWB]: ["unknown", ["Instant Charging", "PV Charging"]] }), input)!;
    expect([s.active, s.available]).toEqual([undefined, true]);
    expect(modeSwitch(hassOf({ [OPENWB]: ["unavailable", ["PV Charging"]] }), input)!.available).toBe(false);
  });

  it("drives the sun mode of an E3DC wallbox", () => {
    const e3dc = { ...input, controller: "e3dc", openwb: undefined };
    expect(modeSwitch(all, e3dc)).toMatchObject({ owner: "e3dc", entityId: SUN, active: "off" });
    expect(modeSwitch(hassOf({ [SUN]: ["unavailable"] }), e3dc)).toBeUndefined();
  });

  it("offers nothing when nobody known regulates", () => {
    expect(modeSwitch(all, { ...input, openwb: undefined })).toBeUndefined();
    expect(modeSwitch(hassOf({}), input)).toBeUndefined();
  });
});
