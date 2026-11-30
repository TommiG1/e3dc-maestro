import { describe, expect, it } from "vitest";
import type { Hass } from "./entities";
import { E } from "./entities";
import {
  activeAlertKeys,
  bannerVisible,
  parseBannerHidden,
  parseDismissed,
  pruneDismissed,
  type AlertKey,
} from "./alert-banner";

describe("pruneDismissed", () => {
  it("keeps only keys that are still active", () => {
    const dismissed = new Set<AlertKey>(["reserve_charge", "unreachable"]);
    expect([...pruneDismissed(dismissed, ["reserve_charge"])]).toEqual(["reserve_charge"]);
  });

  it("clears everything when alerts are gone", () => {
    const dismissed = new Set<AlertKey>(["reserve_charge"]);
    expect(pruneDismissed(dismissed, []).size).toBe(0);
  });
});

describe("bannerVisible", () => {
  it("hides when permanently disabled", () => {
    expect(bannerVisible(["unreachable"], new Set(), true)).toBe(false);
  });

  it("hides after dismiss until a new key appears", () => {
    const dismissed = new Set<AlertKey>(["reserve_charge"]);
    expect(bannerVisible(["reserve_charge"], dismissed, false)).toBe(false);
    expect(bannerVisible(["reserve_charge", "unreachable"], dismissed, false)).toBe(true);
  });

  it("shows again after the same alert cleared and returns", () => {
    let dismissed = new Set<AlertKey>(["reserve_charge"]);
    dismissed = pruneDismissed(dismissed, []);
    expect(bannerVisible(["reserve_charge"], dismissed, false)).toBe(true);
  });
});

describe("parseDismissed", () => {
  it("ignores unknown entries", () => {
    expect([...parseDismissed(["reserve_charge", "nope", 3])]).toEqual(["reserve_charge"]);
  });
});

describe("parseBannerHidden", () => {
  it("reads the stored flag", () => {
    expect(parseBannerHidden("1")).toBe(true);
    expect(parseBannerHidden("0")).toBe(false);
    expect(parseBannerHidden(null)).toBe(false);
  });
});

describe("activeAlertKeys", () => {
  const hassWith = (states: Record<string, string>): Hass =>
    ({ states: Object.fromEntries(Object.entries(states).map(([id, state]) => [id, { entity_id: id, state, attributes: {} }])) }) as unknown as Hass;

  it("reports a grid outage right after unreachable", () => {
    const hass = hassWith({ [E.reachable]: "off", [E.gridOutage]: "on" });
    expect(activeAlertKeys(hass)).toEqual(["unreachable", "grid_outage"]);
  });

  it("stays quiet while the grid is fine", () => {
    expect(activeAlertKeys(hassWith({ [E.reachable]: "on", [E.gridOutage]: "off" }))).toEqual([]);
  });

  it("accepts a dismissed grid outage from storage", () => {
    expect([...parseDismissed(["grid_outage"])]).toEqual(["grid_outage"]);
  });
});
