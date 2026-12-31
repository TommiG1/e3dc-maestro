import { describe, expect, it } from "vitest";

import { nearestLevel, reservePrice, STATUS_LABEL, type AuditReserve } from "./audit";
import { makeI18n } from "./i18n";

const reserve: AuditReserve = {
  levels: [0, 20, 40, 80], winter: [0, 20, 50, 120], summer: [0, -3, 30, 90],
  winter_hours: [0, 2, 4, 8], summer_hours: [0, 3, 6, 12], now: [35, 15],
};

describe("audit", () => {
  it("puts the sliders on the nearest calculated level", () => {
    expect(nearestLevel(reserve.levels, 35)).toBe(2);
    expect(nearestLevel(reserve.levels, 0)).toBe(0);
    expect(nearestLevel(reserve.levels, 100)).toBe(3);
  });

  it("adds winter and summer and never shows a negative price", () => {
    expect(reservePrice(reserve, 2, 2)).toBe(80);
    expect(reservePrice(reserve, 0, 1)).toBe(0);
  });

  it("names every status and asks for a donation in both languages", () => {
    for (const lang of ["de", "en"]) {
      const { t } = makeI18n(lang);
      for (const key of Object.values(STATUS_LABEL)) expect(t(key).length).toBeGreaterThan(1);
      expect(t("reportDonateLink")).toContain("PayPal");
    }
  });
});
