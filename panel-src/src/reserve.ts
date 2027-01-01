import { E, isOn, num, type HassEntity } from "./entities";
import { effectiveReserve, type ReserveSource } from "./transform";

type States = Record<string, HassEntity | undefined>;

/** The reserve the control applies right now, read from the Maestro entities. */
export function reserveFromStates(
  states: States,
  fixedOn = isOn(states[E.fixedReserve]),
  fixed = num(states[E.fixedReserveSoc]) ?? 0,
): { soc: number; source: ReserveSource } | undefined {
  const storm = states[E.stormWarning]?.attributes;
  const stormSoc = storm?.reserve_soc;
  return effectiveReserve({
    fixedOn,
    fixed,
    seasonal: num(states[E.seasonalReserve]),
    adaptive: num(states[E.adaptiveReserve]),
    stormActive: storm?.reserve_active === true,
    stormSoc: typeof stormSoc === "number" && Number.isFinite(stormSoc) ? stormSoc : undefined,
  });
}
