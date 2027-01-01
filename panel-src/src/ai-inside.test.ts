import { describe, expect, it } from "vitest";

import { aiReady } from "./ai-inside";
import type { Hass } from "./entities";

const hass = (state: string | undefined, service = true) =>
  ({
    states: state === undefined ? {} : { "ai_task.test": { state } },
    services: service ? { ai_task: { generate_data: {} } } : {},
  }) as unknown as Hass;

describe("aiReady", () => {
  it("accepts an AI that has not been used yet", () => {
    expect(aiReady(hass("unknown"))).toBe(true);
  });

  it("needs the service and an AI that is available", () => {
    expect(aiReady(hass("unknown", false))).toBe(false);
    expect(aiReady(hass(undefined))).toBe(false);
    expect(aiReady(hass("unavailable"))).toBe(false);
  });

  it("copes with missing services", () => {
    expect(aiReady({ states: {} })).toBe(false);
  });
});
