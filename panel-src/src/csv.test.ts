import { describe, expect, it } from "vitest";
import { csvText } from "./csv";

describe("csv helpers", () => {
  it("escapes commas", () => {
    expect(csvText([["a,b", "c"]])).toBe('"a,b",c');
  });
});
