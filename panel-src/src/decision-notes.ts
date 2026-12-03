import type { Fmt } from "./format";
import type { Translate } from "./i18n";

/** Text for the Entscheidung page when snow-on-panels mode is active. */
export function snowDecisionNote(
  snowOn: boolean,
  since: string | undefined,
  t: Translate,
  fmt: Pick<Fmt, "dayTime">,
): string | undefined {
  if (!snowOn) return undefined;
  const base = t("decisionSnowActive");
  if (!since) return base;
  const parsed = Date.parse(since);
  if (!Number.isFinite(parsed)) return base;
  return `${base} ${t("decisionSnowSince", { t: fmt.dayTime(since) })}`;
}
