import { describe, expect, it } from "vitest";
import { formatEurKwh } from "./format";

describe("formatEurKwh", () => {
  it("shows four decimals when needed", () => {
    expect(formatEurKwh(0.2624, "de")).toBe("0,2624");
  });

  it("strips trailing zeros", () => {
    expect(formatEurKwh(0.25, "de")).toBe("0,25");
    expect(formatEurKwh(0.262, "en")).toBe("0.262");
  });
});