import { inCompanionApp } from "./csv";
import type { Hass } from "./entities";
import type { Key } from "./i18n";

export type ServiceCaseId = "battery" | "pv" | "grid" | "commands";

export const SERVICE_CASES: readonly { id: ServiceCaseId; label: Key }[] = [
  { id: "battery", label: "serviceCaseBattery" },
  { id: "pv", label: "serviceCasePv" },
  { id: "grid", label: "serviceCaseGrid" },
  { id: "commands", label: "serviceCaseCommands" },
];

export interface ServiceCaseSection {
  id: string;
  title: string;
  head: string[];
  rows: string[][];
  text: string[];
  missing: boolean;
  source: string;
  /** Internal details of the control, left out unless ticked. */
  optional: boolean;
}

export interface ServiceCaseDoc {
  id: string;
  case: ServiceCaseId;
  title: string;
  letter: string;
  sections: ServiceCaseSection[];
  footer: string;
  /** Only for the user: limits Maestro itself set on that day. Never printed or sent. */
  notice: string;
  /** An AI task exists in Home Assistant. */
  ai: boolean;
  /** Complete text that goes to the AI. */
  prompt: string;
}

export interface ServiceCaseState {
  topic: ServiceCaseId;
  day: string;
  note: string;
  doc?: ServiceCaseDoc;
  /** Note the document was built with. */
  builtNote?: string;
  letter: string;
  hide: string[];
  busy?: "build" | "ai" | "print";
  notice?: Key;
}

export const localDay = (now = new Date()): string =>
  `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;

export const emptyServiceCase = (): ServiceCaseState => ({
  topic: "battery", day: localDay(), note: "", letter: "", hide: [],
});

export const noteChanged = (s: ServiceCaseState): boolean => !!s.doc && s.note !== s.builtNote;

/** Sections without readings and internal details of the control start unticked. */
export async function buildServiceCase(hass: Hass, s: ServiceCaseState): Promise<Partial<ServiceCaseState>> {
  const doc = await hass.callWS<ServiceCaseDoc>({
    type: "e3dc_maestro/service_case_build",
    case: s.topic,
    day: s.day,
    note: s.note,
    lang: (hass.language || "de").startsWith("de") ? "de" : "en",
  });
  return { doc, builtNote: s.note, letter: doc.letter, hide: doc.sections.filter((x) => x.missing || x.optional).map((x) => x.id) };
}

export async function writeServiceCase(hass: Hass, s: ServiceCaseState): Promise<Partial<ServiceCaseState>> {
  if (!s.doc) return {};
  const { text } = await hass.callWS<{ text: string }>({
    type: "e3dc_maestro/service_case_ai", doc: s.doc.id, prompt: s.doc.prompt,
  });
  return { note: text };
}

/** Open the page that Home Assistant serves. The tab opens right on the click, otherwise browsers block it. */
export async function openServiceCase(hass: Hass, s: ServiceCaseState): Promise<Partial<ServiceCaseState>> {
  if (!s.doc) return {};
  const tab = inCompanionApp() ? null : window.open("", "_blank");
  try {
    const { path } = await hass.callWS<{ path: string }>({
      type: "e3dc_maestro/service_case_print", doc: s.doc.id, letter: s.letter, hide: s.hide,
    });
    const signed = await hass.callWS<{ path: string }>({ type: "auth/sign_path", path });
    if (tab) {
      tab.location.href = signed.path;
    } else {
      const link = document.createElement("a");
      link.href = signed.path;
      link.target = "_blank";
      link.click();
    }
  } catch (err) {
    tab?.close();
    throw err;
  }
  return {};
}

const ERRORS: Record<string, Key> = {
  unauthorized: "serviceCaseForbidden",
  expired: "serviceCaseExpired",
  ai_unavailable: "serviceCaseAiNone",
  ai_busy: "serviceCaseAiBusyElse",
  ai_invalid: "serviceCaseAiInvalid",
  ai_failed: "serviceCaseAiFailed",
};

export const serviceCaseError = (err: unknown): Key =>
  ERRORS[String((err as { code?: unknown } | null)?.code)] ?? "serviceCaseFailed";
