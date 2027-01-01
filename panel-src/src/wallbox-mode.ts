import type { Hass } from "./entities";
import type { ExternalModeId } from "./wallbox";

/** Wer den Lademodus gerade bestimmt; danach richten sich die Knöpfe in der Hero-Karte. */
export type ModeOwner = "maestro" | "openwb" | "e3dc";

export interface ModeSwitch {
  owner: ModeOwner;
  entityId: string;
  /** Aktive Option; fehlt, wenn die Wallbox gerade keinen wählbaren Modus meldet. */
  active?: string;
  available: boolean;
  options: { value: string; mode?: ExternalModeId }[];
}

const OPENWB_MODES: Record<string, ExternalModeId> = {
  "instant charging": "now",
  "pv charging": "solar",
  "eco charging": "eco",
  "target charging": "target",
  "scheduled charging": "target",
  "time charging": "time",
  stop: "off",
};

const gone = (state: string | undefined): boolean => state === undefined || state === "unavailable";

export function modeSwitch(
  hass: Pick<Hass, "states">,
  input: {
    controlEnabled: boolean;
    controller: string;
    maestroModeId?: string;
    /** z. B. ``openwb_chargepoint_4``. */
    openwb?: string;
    /** Sonnenmodus-Schalter der E3DC-Wallboxen. */
    sunModeIds: readonly (string | undefined)[];
  },
): ModeSwitch | undefined {
  const fromSelect = (owner: ModeOwner, id: string | undefined): ModeSwitch | undefined => {
    const entity = id ? hass.states[id] : undefined;
    const options = entity?.attributes.options;
    if (!id || !entity || !Array.isArray(options) || !options.length) return undefined;
    const values = options.filter((o): o is string => typeof o === "string");
    return {
      owner,
      entityId: id,
      active: values.find((value) => value === entity.state),
      available: !gone(entity.state),
      options: values.map((value) => ({ value, mode: owner === "openwb" ? OPENWB_MODES[value.toLowerCase()] : undefined })),
    };
  };

  if (input.controlEnabled) return fromSelect("maestro", input.maestroModeId);
  if (input.openwb) return fromSelect("openwb", `select.${input.openwb}_lademodus`);
  if (input.controller !== "e3dc") return undefined;
  const sun = input.sunModeIds.find((id) => id?.startsWith("switch.") && !gone(hass.states[id]?.state));
  if (!sun) return undefined;
  const state = hass.states[sun]?.state;
  return {
    owner: "e3dc",
    entityId: sun,
    active: state === "on" || state === "off" ? state : undefined,
    available: true,
    options: [{ value: "on", mode: "solar" }, { value: "off", mode: "mixed" }],
  };
}
