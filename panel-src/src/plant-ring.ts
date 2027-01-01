import type { Point, Trajectory } from "./transform";

/** Quarter hours of one local day. */
export const SLOTS = 96;

export interface RingSlot {
  pv?: number; // W
  soc?: number; // %
  grid?: number; // W, negative = import
  forecast: boolean;
}

export interface RingHistory {
  pv: Point[];
  soc: Point[];
  grid: Point[];
}

const dayStart = (now: number): number => new Date(now).setHours(0, 0, 0, 0);

/** Local wall-clock quarter, so the ring keeps its hours on a clock-change day. */
export const slotOf = (ts: number): number => {
  const d = new Date(ts);
  return d.getHours() * 4 + Math.floor(d.getMinutes() / 15);
};

const nextDay = (start: number): number => {
  const d = new Date(start);
  d.setDate(d.getDate() + 1);
  return d.getTime();
};

/** Mean per quarter of today. With `hold`, a quarter without a change keeps the last value. */
function quarters(points: readonly Point[] | undefined, from: number, to: number, hold: boolean): (number | undefined)[] {
  const sums = new Array<number>(SLOTS).fill(0);
  const counts = new Array<number>(SLOTS).fill(0);
  let last: number | undefined;
  const start = dayStart(from);
  for (const [ts, value] of points ?? []) {
    if (!Number.isFinite(value)) continue;
    if (ts < from) {
      if (ts >= start || hold) last = value;
      continue;
    }
    if (ts >= to) break;
    const slot = slotOf(ts);
    sums[slot] += value;
    counts[slot] += 1;
  }
  const begin = slotOf(from);
  const end = to - from >= 1 ? slotOf(to - 1) : begin - 1;
  const out = new Array<number | undefined>(SLOTS).fill(undefined);
  for (let i = begin; i <= end; i++) {
    if (counts[i]) out[i] = last = sums[i] / counts[i];
    else if (hold) out[i] = last;
  }
  return out;
}

/** Today from midnight to midnight: measured up to now, planned after that. */
export function ringSlots(history: RingHistory | undefined, traj: Trajectory | undefined, now = Date.now()): RingSlot[] {
  const from = dayStart(now);
  const end = nextDay(from);
  const past = (points: Point[] | undefined) => quarters(points, from, now + 1, true);
  const ahead = (points: Point[] | undefined) => quarters(points, now, end, false);
  const measured = { pv: past(history?.pv), soc: past(history?.soc), grid: past(history?.grid) };
  const planned = { pv: ahead(traj?.pv_points), soc: ahead(traj?.trajectory_points), grid: ahead(traj?.grid_points) };
  const current = slotOf(now);
  return Array.from({ length: SLOTS }, (_, i) => {
    const source = i <= current ? measured : planned;
    return { pv: source.pv[i], soc: source.soc[i], grid: source.grid[i], forecast: i > current };
  });
}

const CENTER = 300;

/** Point on the ring: midnight at the bottom, noon at the top. */
export function ringPoint(radius: number, hour: number): [number, number] {
  const angle = (hour / 24) * 2 * Math.PI + Math.PI / 2;
  return [CENTER + radius * Math.cos(angle), CENTER + radius * Math.sin(angle)];
}

const pair = ([x, y]: [number, number]): string => `${x.toFixed(1)} ${y.toFixed(1)}`;

/** Closed ring segment between two radii and two hours. */
export function ringSegment(inner: number, outer: number, fromHour: number, toHour: number): string {
  return `M${pair(ringPoint(inner, fromHour))}L${pair(ringPoint(outer, fromHour))}A${outer.toFixed(1)} ${outer.toFixed(1)} 0 0 1 ${pair(ringPoint(outer, toHour))}L${pair(ringPoint(inner, toHour))}A${inner.toFixed(1)} ${inner.toFixed(1)} 0 0 0 ${pair(ringPoint(inner, fromHour))}Z`;
}

export const RING = { pvIn: 208, pvOut: 276, socIn: 156, socOut: 198, gridIn: 118, gridOut: 146 } as const;

export interface RingPaths {
  pv: string;
  pvAhead: string;
  soc: string;
  socAhead: string;
  feed: string;
  feedAhead: string;
  draw: string;
  drawAhead: string;
  /** Largest PV value of the day in W. */
  pvPeak: number;
  gridPeak: number;
}

/** Joined paths per series, so the ring stays a handful of SVG nodes. */
export function ringPaths(slots: readonly RingSlot[]): RingPaths {
  const pvPeak = Math.max(0, ...slots.map((s) => s.pv ?? 0));
  const gridPeak = Math.max(0, ...slots.map((s) => Math.abs(s.grid ?? 0)));
  const out = { pv: "", pvAhead: "", soc: "", socAhead: "", feed: "", feedAhead: "", draw: "", drawAhead: "" };
  // Small floors keep noise from filling the ring on a dark or idle day.
  const pvScale = Math.max(500, pvPeak);
  const gridScale = Math.max(500, gridPeak);
  slots.forEach((slot, i) => {
    const h = i / 4;
    if (slot.pv !== undefined && slot.pv > 20) {
      const d = ringSegment(RING.pvIn, RING.pvIn + 2 + (slot.pv / pvScale) * (RING.pvOut - RING.pvIn - 2), h + 0.03, h + 0.22);
      out[slot.forecast ? "pvAhead" : "pv"] += d;
    }
    if (slot.soc !== undefined) {
      const level = Math.max(0, Math.min(100, slot.soc)) / 100;
      out[slot.forecast ? "socAhead" : "soc"] += ringSegment(RING.socIn, RING.socIn + 1 + level * (RING.socOut - RING.socIn - 1), h, h + 0.25);
    }
    if (slot.grid !== undefined && Math.abs(slot.grid) > 20) {
      const d = ringSegment(RING.gridIn, RING.gridIn + 1 + (Math.abs(slot.grid) / gridScale) * (RING.gridOut - RING.gridIn - 1), h + 0.03, h + 0.22);
      const key = slot.grid > 0 ? "feed" : "draw";
      out[slot.forecast ? (`${key}Ahead` as const) : key] += d;
    }
  });
  return { ...out, pvPeak, gridPeak };
}
