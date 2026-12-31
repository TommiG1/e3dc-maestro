import { describe, expect, it } from "vitest";

import { formatReportValue, monthlyReportError, shownMonth, socLines, type MonthlyReport, type ReportDay } from "./monthly-report";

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

  it("breaks the battery line at missing days", () => {
    const day = (soc: number | null) => ({ day: "2026-11-01", cost: 1, grid: 1, car: 0, soc }) as ReportDay;
    expect(socLines([day(100), day(50), day(null), day(20), day(0)])).toEqual(["0.00,0.00 25.00,50.00", "75.00,80.00 100.00,100.00"]);
    expect(socLines([day(null), day(40)])).toEqual([]);
    expect(socLines([])).toEqual([]);
  });

  it("maps backend errors to texts", () => {
    expect(monthlyReportError({ code: "ai_invalid" }, true)).toBe("aiReportInvalid");
    expect(monthlyReportError({ code: "ai_failed" }, true)).toBe("aiReportFailed");
    expect(monthlyReportError({ code: "ai_unavailable" }, true)).toBe("aiReportUnavailable");
    expect(monthlyReportError({ code: "no_data" }, true)).toBe("monthlyReportNoData");
    expect(monthlyReportError({ code: "unauthorized" }, true)).toBe("monthlyReportForbidden");
    expect(monthlyReportError(new Error("x"), true)).toBe("monthlyReportFailed");
    expect(monthlyReportError(new Error("x"), false)).toBe("monthlyReportLoadFailed");
  });
});
