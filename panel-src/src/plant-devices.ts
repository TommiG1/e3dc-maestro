import { svg, type TemplateResult } from "lit";

/**
 * Own drawings of the device families. They follow the rough build (stand, tower, cabinet row)
 * so each system is recognisable, without logo, lettering or display of the maker.
 */
export const DEVICE_MODELS = ["s10e", "s10epro", "compact", "s10x", "s20x", "one"] as const;
export type DeviceModel = (typeof DEVICE_MODELS)[number];
export type DeviceChoice = DeviceModel | "auto";

export const DEVICE_NAMES: Record<DeviceModel, string> = {
  s10e: "S10 E",
  s10epro: "S10 E Pro",
  compact: "S10 Compact",
  s10x: "S10 X",
  s20x: "S20 X",
  one: "One",
};

export const SCENE_VIEWS = ["scene", "xray", "ring"] as const;
export type SceneView = (typeof SCENE_VIEWS)[number];

const MODEL_KEY = "e3dc-maestro.plant-model.v1";
const VIEW_KEY = "e3dc-maestro.plant-view.v1";

export const parseDeviceChoice = (raw: unknown): DeviceChoice =>
  (DEVICE_MODELS as readonly unknown[]).includes(raw) ? (raw as DeviceModel) : "auto";

export const parseSceneView = (raw: unknown): SceneView =>
  (SCENE_VIEWS as readonly unknown[]).includes(raw) ? (raw as SceneView) : "scene";

const read = (key: string): string | null => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};
const write = (key: string, value: string): void => {
  try {
    localStorage.setItem(key, value);
  } catch {
    // storage blocked: the choice still applies for this session
  }
};

export const loadDeviceChoice = (): DeviceChoice => parseDeviceChoice(read(MODEL_KEY));
export const saveDeviceChoice = (choice: DeviceChoice): void => write(MODEL_KEY, choice);
export const loadSceneView = (): SceneView => parseSceneView(read(VIEW_KEY));
export const saveSceneView = (view: SceneView): void => write(VIEW_KEY, view);

/** Drawing for the model RSCP reports. The library has no own name for S20 X and One. */
export function detectModel(reported: string | undefined): DeviceModel | undefined {
  const name = (reported ?? "").toLowerCase().replace(/[^a-z0-9]/g, "");
  if (!name) return undefined;
  if (name.includes("compact")) return "compact";
  if (name.startsWith("s20")) return "s20x";
  if (name.startsWith("s10x")) return "s10x";
  if (name.startsWith("s10epro")) return "s10epro";
  if (name.startsWith("s10")) return "s10e";
  if (name === "one" || name === "e3dcone") return "one";
  return undefined;
}

export const resolveModel = (choice: DeviceChoice, reported: string | undefined): DeviceModel =>
  choice === "auto" ? (detectModel(reported) ?? "s10x") : choice;

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Geometry relative to the floor centre; y grows downwards, so the device has negative y. */
export interface DeviceShape {
  dark: boolean;
  /** Window with the inverter phases. */
  inverter: Rect;
  /** Windows that hold the battery modules. */
  cells: Rect[];
  /** Modules drawn when the integration reports none. */
  modules: number;
  /** Where the PV line enters. */
  top: [number, number];
  /** Where house and grid leave. */
  side: [number, number];
}

const TOWER_SEGMENTS = 4;

export const DEVICE_SHAPES: Record<DeviceModel, DeviceShape> = {
  s10e: {
    dark: false,
    inverter: { x: -127, y: -296, w: 100, h: 102 },
    cells: [{ x: 59, y: -134, w: 90, h: 112 }],
    modules: 3,
    top: [-67, -330],
    side: [175, -90],
  },
  s10epro: {
    dark: true,
    inverter: { x: -137, y: -311, w: 114, h: 117 },
    cells: [
      { x: 59, y: -126, w: 100, h: 104 },
      { x: 59, y: -224, w: 100, h: 60 },
    ],
    modules: 3,
    top: [-70, -345],
    side: [185, -90],
  },
  compact: {
    dark: false,
    inverter: { x: -54, y: -322, w: 90, h: 92 },
    cells: [{ x: -54, y: -212, w: 90, h: 174 }],
    modules: 4,
    top: [-9, -345],
    side: [78, -150],
  },
  s10x: {
    dark: false,
    inverter: { x: -116, y: -276, w: 210, h: 62 },
    cells: [{ x: -116, y: -196, w: 210, h: 134 }],
    modules: 5,
    top: [-11, -300],
    side: [140, -130],
  },
  s20x: {
    dark: true,
    inverter: { x: -185, y: -290, w: 84, h: 226 },
    cells: [
      { x: -50, y: -290, w: 84, h: 226 },
      { x: 85, y: -290, w: 84, h: 226 },
    ],
    modules: 10,
    top: [-143, -310],
    side: [201, -150],
  },
  one: {
    dark: false,
    inverter: { x: 59, y: -329, w: 74, h: 112 },
    cells: [{ x: -136, y: -234, w: 106, h: 208 }],
    modules: TOWER_SEGMENTS,
    top: [105, -345],
    side: [165, -270],
  },
};

const MAX_PER_WINDOW = 10;

/** Modules per battery window. Earlier windows take the remainder; every window keeps one slot. */
export function spreadModules(count: number, windows: number): number[] {
  const total = Math.min(windows * MAX_PER_WINDOW, Math.max(windows, Math.round(count)));
  const base = Math.floor(total / windows);
  const rest = total % windows;
  return Array.from({ length: windows }, (_, index) => base + (index < rest ? 1 : 0));
}

/** Fill 0–1 of module `index`, so the whole stack rises from the bottom like one battery. */
export function moduleFill(soc: number | undefined, index: number, count: number): number {
  if (soc === undefined || !Number.isFinite(soc) || count < 1) return 0;
  return Math.max(0, Math.min(1, (Math.max(0, Math.min(100, soc)) / 100) * count - index));
}

export interface DeviceState {
  soc?: number;
  /** Share 0–1 of the inverter rating per phase; undefined keeps the phase track empty. */
  phases: readonly (number | undefined)[];
  flow: "charge" | "discharge" | "idle";
  /** Number of battery modules reported by the integration. */
  modules?: number;
}

const housing = (x: number, y: number, w: number, h: number, r: number, cls = "dev-body"): TemplateResult =>
  svg`<rect class=${cls} x=${x} y=${y} width=${w} height=${h} rx=${r}></rect>`;

const led = (x: number, y: number, h: number): TemplateResult =>
  svg`<rect class="dev-led" x=${x} y=${y} width="4" height=${h} rx="2"></rect>`;

const inverterWindow = (r: Rect, phases: DeviceState["phases"]): TemplateResult => {
  const pad = 8;
  const gap = r.w * 0.07;
  const w = (r.w - pad * 2 - gap * 2) / 3;
  const full = r.h - pad * 2;
  return svg`<rect class="dev-slot" x=${r.x} y=${r.y} width=${r.w} height=${r.h} rx="7"></rect>${[0, 1, 2].map((i) => {
    const x = r.x + pad + i * (w + gap);
    const h = Math.max(0, Math.min(1, phases[i] ?? 0)) * full;
    return svg`<rect class="dev-phase-track" x=${x} y=${r.y + pad} width=${w} height=${full} rx="3"></rect><rect class="dev-phase" x=${x} y=${r.y + pad + full - h} width=${w} height=${h} rx="3"></rect>`;
  })}`;
};

const cellWindow = (r: Rect, count: number, first: number, total: number, soc: number | undefined, gap = 5): TemplateResult[] => {
  const h = (r.h - gap * (count - 1)) / count;
  return Array.from({ length: count }, (_, i) => {
    const y = r.y + r.h - (i + 1) * h - i * gap;
    return svg`<rect class="dev-slot" x=${r.x} y=${y} width=${r.w} height=${h} rx="4"></rect><rect class="dev-cell" x=${r.x + 2} y=${y + 2} width=${(r.w - 4) * moduleFill(soc, first + i, total)} height=${Math.max(0, h - 4)} rx="3"></rect>`;
  });
};

const bodyOf = (model: DeviceModel): TemplateResult => {
  switch (model) {
    case "s10e":
      return svg`<path class="dev-base" d="M-80-166h26V-10h34v10h-94v-10h34z"></path>${housing(-155, -330, 176, 170, 20)}${led(-5, -296, 102)}${housing(45, -150, 130, 150, 9)}${led(159, -134, 112)}`;
    case "s10epro":
      return svg`<path class="dev-base" d="M-83-166h26V-10h34v10h-94v-10h34z"></path>${housing(-165, -345, 190, 185, 20)}${led(-1, -311, 117)}${housing(45, -142, 140, 142, 9)}${led(169, -126, 104)}${housing(45, -240, 140, 92, 9)}${led(169, -224, 60)}`;
    case "compact":
      return svg`${housing(-70, -18, 140, 18, 4, "dev-base")}${housing(-78, -345, 156, 327, 12)}${led(50, -322, 284)}`;
    case "s10x":
      return svg`${housing(-132, -46, 264, 46, 4, "dev-base")}${housing(-140, -300, 280, 258, 8)}${led(112, -276, 214)}`;
    case "s20x":
      return svg`${[-201, -66, 69].map((x) => svg`${housing(x + 4, -48, 124, 48, 3, "dev-base")}${housing(x, -310, 132, 266, 6)}${led(x + 112, -290, 226)}`)}`;
    case "one":
      return svg`<path class="dev-cable" d="M105-202v130H0"></path>${housing(-140, -14, 130, 14, 3, "dev-base")}${housing(-150, -246, 150, 232, 6)}${housing(-150, -280, 150, 32, 6)}${led(-18, -234, 208)}${housing(45, -345, 120, 145, 10)}${led(145, -329, 112)}`;
  }
};

/** Device drawing around the floor centre (0,0). */
export function deviceDrawing(model: DeviceModel, state: DeviceState): TemplateResult {
  const shape = DEVICE_SHAPES[model];
  const counts = spreadModules(state.modules || shape.modules, shape.cells.length);
  const total = counts.reduce((sum, n) => sum + n, 0);
  let first = 0;
  const cells = shape.cells.map((rect, index) => {
    const drawn = cellWindow(rect, counts[index], first, total, state.soc, model === "one" ? 12 : 5);
    first += counts[index];
    return drawn;
  });
  return svg`<g class="dev ${shape.dark ? "dark" : "light"} ${state.flow}">${bodyOf(model)}${inverterWindow(shape.inverter, state.phases)}${cells}</g>`;
}
