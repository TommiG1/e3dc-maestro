import { describe, expect, it } from "vitest";
import { makeFmt } from "./format";
import { makeI18n } from "./i18n";
import { snowDecisionNote } from "./decision-notes";

describe("snowDecisionNote", () => {
  const i18n = makeI18n("de");
  const fmt = makeFmt("de");

  it("returns undefined when snow mode is off", () => {
    expect(snowDecisionNote(false, undefined, i18n.t, fmt)).toBeUndefined();
  });

  it("includes base text when active without since", () => {
    const note = snowDecisionNote(true, undefined, i18n.t, fmt);
    expect(note).toBe(i18n.t("decisionSnowActive"));
  });

  it("appends since when attribute is valid ISO", () => {
    const since = "2026-12-03T10:15:00+01:00";
    const note = snowDecisionNote(true, since, i18n.t, fmt);
    expect(note).toContain(i18n.t("decisionSnowActive"));
    expect(note).toContain(fmt.dayTime(since));
  });
});