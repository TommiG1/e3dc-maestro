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

export type ProbeGroup = "readings" | "battery" | "messages" | "control";

export const PROBE_GROUPS: readonly { id: ProbeGroup; label: Key }[] = [
  { id: "readings", label: "probeGroupReadings" },
  { id: "battery", label: "probeGroupBattery" },
  { id: "messages", label: "probeGroupMessages" },
  { id: "control", label: "probeGroupControl" },
];

export interface ProbeClaim {
  text: string;
  state: "supported" | "refuted" | "open";
  /** Ids of the evidence, such as E3. */
  evidence: string[];
}

export interface ProbeView {
  status: "ready" | "asking" | "done";
  round: number;
  rounds: number;
  /** Complete text that goes to the AI next. */
  prompt: string;
  claims: ProbeClaim[];
  questions: string[];
  evidence: ServiceCaseSection[];
  /** Everything the AI has received so far. */
  sent: string[];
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
  /** Paragraph of the letter that adopted causes go in front of. */
  anchor: string;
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
  busy?: "build" | "ai" | "print" | "prepare" | "probe";
  /** Kinds of data the AI may see. */
  groups: ProbeGroup[];
  probe?: ProbeView;
  answers: string[];
  /** Stop after the current round. */
  probeStop?: boolean;
  /** Evidence that goes into the case. */
  add: string[];
  /** Causes already taken into the letter. */
  adopted: string[];
  notice?: Key;
}

export const localDay = (now = new Date()): string =>
  `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;

export const emptyServiceCase = (): ServiceCaseState => ({
  topic: "battery", day: localDay(), note: "", letter: "", hide: [],
  groups: PROBE_GROUPS.map((g) => g.id), answers: [], add: [], adopted: [],
});

/** Everything that belongs to one investigation, back to the start. */
export const noProbe = (): Partial<ServiceCaseState> => ({ probe: undefined, answers: [], add: [], adopted: [], probeStop: false });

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
  return { ...noProbe(), doc, builtNote: s.note, letter: doc.letter, hide: doc.sections.filter((x) => x.missing || x.optional).map((x) => x.id) };
}

export async function writeServiceCase(hass: Hass, s: ServiceCaseState): Promise<Partial<ServiceCaseState>> {
  if (!s.doc) return {};
  const { text } = await hass.callWS<{ text: string }>({
    type: "e3dc_maestro/service_case_ai", doc: s.doc.id, prompt: s.doc.prompt,
  });
  return { note: text };
}

/** Calculate the first evidence. Nothing goes to the AI yet. */
export async function prepareProbe(hass: Hass, s: ServiceCaseState): Promise<Partial<ServiceCaseState>> {
  if (!s.doc) return {};
  const probe = await hass.callWS<ProbeView>({ type: "e3dc_maestro/service_case_probe", doc: s.doc.id, groups: s.groups });
  return { ...noProbe(), probe };
}

/** One round with the AI, including the checks it asked for. */
export async function stepProbe(hass: Hass, s: ServiceCaseState): Promise<Partial<ServiceCaseState>> {
  if (!s.doc || !s.probe) return {};
  const probe = await hass.callWS<ProbeView>({
    type: "e3dc_maestro/service_case_probe_step", doc: s.doc.id,
    answers: s.probe.questions.map((_, n) => s.answers[n] ?? ""),
  });
  return { probe, answers: [] };
}

/** Put a cause into the letter and its evidence into the case. Internal details of the control stay out. */
export function adoptClaim(s: ServiceCaseState, claim: ProbeClaim, line: string): Partial<ServiceCaseState> {
  const anchor = s.doc?.anchor ?? "";
  const at = anchor ? s.letter.indexOf(anchor) : -1;
  const letter = at < 0 ? `${s.letter.trimEnd()}\n\n${line}` : `${s.letter.slice(0, at)}${line}\n\n${s.letter.slice(at)}`;
  const fits = (s.probe?.evidence ?? []).filter((e) => claim.evidence.includes(e.id) && !e.optional && !e.missing).map((e) => e.id);
  return { letter, add: [...new Set([...s.add, ...fits])], adopted: [...s.adopted, claim.text] };
}

/** Open the page that Home Assistant serves. The tab opens right on the click, otherwise browsers block it. */
export async function openServiceCase(hass: Hass, s: ServiceCaseState): Promise<Partial<ServiceCaseState>> {
  if (!s.doc) return {};
  const tab = inCompanionApp() ? null : window.open("", "_blank");
  try {
    const { path } = await hass.callWS<{ path: string }>({
      type: "e3dc_maestro/service_case_print", doc: s.doc.id, letter: s.letter, hide: s.hide, add: s.add,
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

const PROBE_ERRORS: Record<string, Key> = { ai_invalid: "probeInvalid", ai_failed: "probeFailed" };

export const serviceCaseError = (err: unknown, probing = false): Key => {
  const code = String((err as { code?: unknown } | null)?.code);
  return (probing ? PROBE_ERRORS[code] : undefined) ?? ERRORS[code] ?? "serviceCaseFailed";
};
