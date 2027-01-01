import { afterEach, describe, expect, it, vi } from "vitest";

import { buildServiceCase, emptyServiceCase, localDay, noteChanged, openServiceCase, serviceCaseError, writeServiceCase, type ServiceCaseDoc } from "./service-case";
import type { Hass } from "./entities";

const section = (id: string, missing: boolean, optional = false) => ({ id, title: id, head: [], rows: [], text: [], missing, optional });
const doc = { id: "d1", case: "pv", letter: "Brief", prompt: "P", ai: true, sections: [section("plant", false), section("yield", true), section("settings", false, true)] } as unknown as ServiceCaseDoc;
const hassWith = (callWS: unknown) => ({ language: "de-AT", callWS }) as unknown as Hass;

afterEach(() => vi.unstubAllGlobals());

describe("service case", () => {
  it("uses the local calendar day", () => {
    expect(localDay(new Date(2027, 0, 2, 0, 30))).toBe("2027-01-02");
  });

  it("builds the document and leaves out missing and internal sections", async () => {
    const callWS = vi.fn().mockResolvedValue(doc);
    const patch = await buildServiceCase(hassWith(callWS), { ...emptyServiceCase(), topic: "pv", day: "2027-01-01", note: "N" });
    expect(callWS).toHaveBeenCalledWith({ type: "e3dc_maestro/service_case_build", case: "pv", day: "2027-01-01", note: "N", lang: "de" });
    expect(patch).toMatchObject({ letter: "Brief", hide: ["yield", "settings"], builtNote: "N" });
  });

  it("sends the shown prompt and marks the letter as outdated", async () => {
    const callWS = vi.fn().mockResolvedValue({ text: "Neu" });
    const state = { ...emptyServiceCase(), doc, note: "N", builtNote: "N" };
    expect(noteChanged(state)).toBe(false);
    const patch = await writeServiceCase(hassWith(callWS), state);
    expect(callWS).toHaveBeenCalledWith({ type: "e3dc_maestro/service_case_ai", doc: "d1", prompt: "P" });
    expect(noteChanged({ ...state, ...patch })).toBe(true);
  });

  it("opens the signed page and closes the tab when that fails", async () => {
    const tab = { location: { href: "" }, close: vi.fn() };
    vi.stubGlobal("window", { open: () => tab });
    vi.stubGlobal("navigator", { userAgent: "Mozilla" });
    const state = { ...emptyServiceCase(), doc, letter: "L", hide: ["yield"] };
    const callWS = vi.fn().mockResolvedValueOnce({ path: "/api/x" }).mockResolvedValueOnce({ path: "/api/x?authSig=1" });
    await openServiceCase(hassWith(callWS), state);
    expect(callWS).toHaveBeenNthCalledWith(1, { type: "e3dc_maestro/service_case_print", doc: "d1", letter: "L", hide: ["yield"] });
    expect(tab.location.href).toBe("/api/x?authSig=1");
    await expect(openServiceCase(hassWith(vi.fn().mockRejectedValue({ code: "expired" })), state)).rejects.toBeTruthy();
    expect(tab.close).toHaveBeenCalledOnce();
  });

  it("maps errors to texts", () => {
    expect(serviceCaseError({ code: "ai_invalid" })).toBe("serviceCaseAiInvalid");
    expect(serviceCaseError(new Error("x"))).toBe("serviceCaseFailed");
  });
});
