import { describe, expect, it } from "vitest";

import { formatReportValue, monthlyReportError, shownMonth, type MonthlyReport } from "./monthly-report";

const report = (month: string, partial: boolean) => ({ month, partial }) as MonthlyReport;

describe("monthly report", () => {
  it("prefers the picked month, then the newest finished report", () => {
    const months = ["2026-12", "2026-11", "2026-10"];
    const reports = { "2026-12": report("2026-12", true), "2026-10": report("2026-10", false) };
    expect(shownMonth({ months, reports }, "2026-11")).toBe("2026-11");
    expect(shownMonth({ months, reports })).toBe("2026-10");
    expect(shownMonth({ months, reports: {} })).toBe("2026-11");
    expect(shownMonth({ months, reports: {} }, "2020-01")).toBe("2026-11");
  });

  it("formats units and missing values", () => {
    expect(formatReportValue(84.2, "eur", "de")).toBe("84,20 €");
    expect(formatReportValue(0.2948, "ct", "de")).toBe("29,5 ct/kWh");
    expect(formatReportValue(1234.4, "kwh", "de")).toBe("1.234 kWh");
    expect(formatReportValue(12.4, "signedPct", "en")).toBe("+12 %");
    expect(formatReportValue(null, "kwh", "de")).toBe("–");
  });

  it("maps backend errors to texts", () => {
    expect(monthlyReportError({ code: "no_data" }, true)).toBe("monthlyReportNoData");
    expect(monthlyReportError({ code: "unauthorized" }, true)).toBe("monthlyReportForbidden");
    expect(monthlyReportError(new Error("x"), true)).toBe("monthlyReportFailed");
    expect(monthlyReportError(new Error("x"), false)).toBe("monthlyReportLoadFailed");
  });
});
