import { describe, expect, it } from "vitest";
import { isXmasSeason, parseYearFlag } from "./xmas";

describe("isXmasSeason", () => {
  it("starts on 23 December and ends after the 26th", () => {
    expect(isXmasSeason(new Date(2026, 11, 22, 23, 59))).toBe(false);
    expect(isXmasSeason(new Date(2026, 11, 23, 0, 0))).toBe(true);
    expect(isXmasSeason(new Date(2026, 11, 26, 23, 59))).toBe(true);
    expect(isXmasSeason(new Date(2026, 11, 27, 0, 0))).toBe(false);
  });

  it("ignores the same days in other months", () => {
    expect(isXmasSeason(new Date(2026, 10, 24))).toBe(false);
  });
});

describe("parseYearFlag", () => {
  it("only applies in the year it was set", () => {
    expect(parseYearFlag("2026", 2026)).toBe(true);
    expect(parseYearFlag("2025", 2026)).toBe(false);
    expect(parseYearFlag(null, 2026)).toBe(false);
  });
});
