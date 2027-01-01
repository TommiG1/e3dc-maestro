import { svg, type TemplateResult } from "lit";

/**
 * Fahrzeugtypen für die Wallbox-Karte: eigene Zeichnungen gängiger Klassen, ohne Marken und Logos.
 * Alle fahren nach rechts, der Boden liegt bei y = 252, der Ladeanschluss sitzt hinten.
 */
export const CAR_STYLES = ["hatch", "compact", "sedan", "fastback", "suv", "sport"] as const;
export type CarStyleId = (typeof CAR_STYLES)[number];

interface CarStyle {
  /** Umriss von der hinteren Schürze über das Dach bis zur vorderen, ohne Unterseite. */
  upper: string;
  glass: string;
  rear: number;
  front: number;
  /** Reifenradius. */
  r: number;
  spokes: "turbine" | "aero" | "star" | "multi";
  port: readonly [number, number];
  /** Dunkle Anbauteile wie Heckspoiler oder Schweller. */
  dark?: string;
  /** Heller Zierstreifen. */
  trim?: string;
  pillars: string;
  reflex: string;
  crease: string;
  doors: string;
  head: string;
  /** Lichtlinien vorne und hinten. */
  drl?: string;
  tail: string;
  tailLine?: string;
}

const STYLES: Record<CarStyleId, CarStyle> = {
  hatch: {
    upper: "M226 224 C219 224 216 216 214 208 C208 192 206 172 212 154 L226 126 L250 82 C255 73 262 70 274 68 C350 54 430 56 486 76 L578 126 C628 133 662 145 680 163 C690 175 692 194 688 210 C686 220 680 224 670 224",
    glass: "M264 117 L279 87 C283 80 290 78 301 76 C370 66 430 68 478 86 L548 124 C450 127 345 126 264 117 Z",
    rear: 284, front: 596, r: 39, spokes: "turbine", port: [258, 154],
    dark: "M234 77 C246 68 260 66 276 67 L268 81 L250 83 Z",
    pillars: "M398 70 L406 126",
    reflex: "M300 90 C350 80 420 80 466 94",
    crease: "M232 142 C340 130 540 134 668 158",
    doors: "M406 128 C410 150 409 168 402 182 M560 130 C562 146 558 158 550 168 M424 147 H446",
    head: "M636 147 C656 152 672 161 681 172 C668 165 652 160 634 157 Z",
    drl: "M662 184 L686 190",
    tail: "M211 156 L220 139 L246 137 L243 142 L224 145 L217 158 Z",
  },
  compact: {
    upper: "M240 224 C232 222 229 208 229 196 C228 180 229 168 232 158 L243 126 L262 86 C266 78 274 75 286 73 C350 66 420 68 464 83 C502 98 538 120 566 138 C608 143 642 152 660 168 C671 180 675 198 670 212 C668 220 662 224 652 224",
    glass: "M280 125 L295 93 C299 86 305 84 316 83 C372 77 420 79 456 91 C488 103 512 118 532 134 C440 136 342 134 280 125 Z",
    rear: 300, front: 586, r: 38, spokes: "star", port: [272, 152],
    dark: "M231 160 L243 126 L262 86 L276 84 L262 122 L250 146 Z M254 78 C262 69 276 67 290 69 L278 80 L260 84 Z",
    pillars: "M388 78 L393 134 M480 100 L468 135",
    reflex: "M312 97 C356 89 410 90 446 102",
    crease: "M256 158 C350 148 540 150 656 172",
    doors: "M393 136 C396 154 395 170 389 182 M540 138 C543 152 540 164 532 176 M410 152 H432",
    head: "M622 154 C640 158 654 165 661 174 C650 175 634 170 624 163 Z",
    drl: "M580 146 C606 148 624 152 636 156 M646 190 H668",
    tail: "M231 162 L238 143 L254 142 L250 158 Z",
  },
  sedan: {
    upper: "M220 224 C210 222 206 206 206 192 C206 176 207 164 211 152 C214 142 218 137 226 133 L250 129 C300 101 350 87 410 87 C452 87 488 99 526 121 C544 131 556 136 572 138 C626 141 666 151 686 168 C697 179 700 198 695 212 C693 220 687 224 677 224",
    glass: "M286 130 C330 104 368 95 410 95 C448 95 480 106 512 125 L524 133 C442 137 352 137 286 130 Z",
    rear: 308, front: 609, r: 37, spokes: "aero", port: [268, 158],
    pillars: "M402 92 L409 136",
    reflex: "M326 117 C364 104 430 102 474 117",
    crease: "M228 150 C340 142 540 144 676 166",
    doors: "M409 138 C412 156 411 170 405 182 M552 140 C555 154 552 166 545 176 M322 146 H344 M428 148 H450",
    head: "M644 152 C664 156 680 165 689 177 C674 174 656 167 642 159 Z",
    tail: "M208 162 C211 150 217 143 226 140 L254 139 L244 148 L222 152 Z",
  },
  fastback: {
    upper: "M212 224 C202 222 198 206 197 190 C197 174 199 158 204 147 C207 139 212 135 220 131 L238 125 C286 92 344 76 412 76 C466 76 508 94 548 120 C562 129 572 133 584 135 C640 140 684 150 703 168 C714 180 717 198 712 212 C710 220 704 224 693 224",
    glass: "M272 126 C314 98 364 86 413 86 C456 86 492 100 526 122 L540 131 C442 135 352 134 272 126 Z",
    rear: 304, front: 614, r: 39, spokes: "multi", port: [262, 156],
    trim: "M262 126 C308 94 362 82 413 82 C460 82 496 97 532 121",
    pillars: "M400 82 L407 134 M308 104 L322 133",
    reflex: "M330 110 C372 96 440 96 486 112",
    crease: "M218 148 C340 138 560 142 694 164",
    doors: "M407 136 C411 154 410 170 403 182 M566 136 C569 152 566 164 558 176 M322 145 H344 M428 147 H450",
    head: "M658 153 C680 157 697 165 706 177 C690 173 672 167 656 160 Z",
    drl: "M612 144 C640 147 660 151 676 156",
    tail: "M200 160 C203 148 208 141 216 138 L250 137 L240 145 L214 149 L207 160 Z",
  },
  suv: {
    upper: "M222 224 C212 222 208 206 206 192 C205 178 206 166 209 154 L216 126 L240 78 C245 69 253 66 266 64 C342 55 432 56 478 71 C508 83 534 102 556 120 C614 124 668 132 692 147 C702 156 706 180 703 206 C701 219 695 224 684 224",
    glass: "M258 114 L277 81 C281 75 287 74 297 73 C362 66 432 67 469 79 C494 90 512 103 530 118 C442 121 332 120 258 114 Z",
    rear: 300, front: 604, r: 42, spokes: "star", port: [256, 158],
    dark: "M352 206 H552 V224 H352 Z M228 72 C242 61 262 59 280 61 L268 75 L246 79 Z",
    trim: "M296 61 C350 55 420 55 462 63",
    pillars: "M394 68 L400 121 M306 74 L296 118",
    reflex: "M318 86 C364 78 424 79 458 90",
    crease: "M222 140 C340 130 550 132 690 156",
    doors: "M400 122 C404 148 403 172 398 200 M548 124 C552 146 549 168 542 192 M318 138 H342 M420 139 H444",
    head: "M650 145 L688 151 L690 157 L650 152 Z",
    drl: "M656 160 L692 166 M698 164 C701 176 701 190 699 202",
    tail: "M209 160 L217 133 L256 138 L253 145 L223 142 L217 161 Z",
  },
  sport: {
    upper: "M214 224 C203 222 199 210 198 196 C198 180 200 166 206 156 C210 150 216 147 226 144 L244 139 C296 111 344 95 404 94 C450 94 484 108 522 130 C532 136 542 139 554 139 C584 133 624 134 654 145 C684 155 704 168 711 184 C715 195 715 206 711 214 C709 220 703 224 692 224",
    glass: "M290 138 C330 112 364 103 405 103 C440 103 468 115 500 135 L508 141 C432 144 354 143 290 138 Z",
    rear: 306, front: 612, r: 41, spokes: "turbine", port: [256, 166],
    dark: "M360 214 H556 V224 H360 Z M700 200 L712 198 L710 212 L694 214 Z",
    pillars: "M398 99 L406 144",
    reflex: "M332 122 C368 110 430 110 466 124",
    crease: "M232 156 C286 140 340 148 384 168 M540 156 C590 146 640 150 690 172",
    doors: "M406 146 C410 162 409 176 403 190 M546 142 C550 158 547 172 540 186 M424 160 H446",
    head: "M660 152 C682 157 696 167 701 182 C688 181 674 173 662 163 Z",
    tail: "M203 166 C205 160 209 156 216 154 L262 150 L258 155 L220 160 L212 167 Z",
  },
};

const SILL = 224;
const GROUND = 252;

/** Umriss samt Radläufen; die Bögen folgen der Radgröße. */
export function bodyPath(s: Pick<CarStyle, "upper" | "rear" | "front" | "r">): string {
  const arch = s.r + 8;
  const half = Math.sqrt(arch ** 2 - (SILL - (GROUND - s.r)) ** 2);
  const cut = (x: number) => `L${(x + half).toFixed(1)} ${SILL} A${arch} ${arch} 0 1 0 ${(x - half).toFixed(1)} ${SILL}`;
  return `${s.upper} ${cut(s.front)} ${cut(s.rear)} Z`;
}

/** Spannt den Akku zwischen die Räder. */
export function packBox(id: CarStyleId): { x: number; y: number; w: number; h: number } {
  const { rear, front, r } = STYLES[id];
  const x = rear + r + 21;
  return { x, y: 187, w: front - r - 21 - x, h: 28 };
}

export function cablePath(id: CarStyleId): string {
  const [x, y] = STYLES[id].port;
  return `M84 168 C84 266 ${x - 104} 272 ${x - 76} 216 C${x - 60} ${y + 30} ${x - 36} ${y + 4} ${x} ${y}`;
}

export const portOf = (id: CarStyleId): readonly [number, number] => STYLES[id].port;

export const carStyle = (value: unknown): CarStyleId => CAR_STYLES.find((id) => id === value) ?? "hatch";

const SPOKES = { turbine: 5, star: 5, multi: 10, aero: 7 } as const;

function wheel(x: number, r: number, kind: CarStyle["spokes"]): TemplateResult {
  const y = GROUND - r;
  const rim = r - 8;
  const top = y - rim + 2;
  const shape = {
    turbine: `M${x - 3} ${y - 6} L${x - 11} ${top + 1} L${x - 3} ${top} L${x + 4} ${y - 6} Z M${x + 5} ${y - 5} L${x + 7} ${top + 1} L${x + 12} ${top + 3} Z`,
    star: `M${x - 5} ${y - 5} L${x - 8} ${top + 1} L${x + 8} ${top + 1} L${x + 5} ${y - 5} Z`,
    multi: `M${x - 2} ${y - 5} L${x - 3} ${top} L${x + 3} ${top} L${x + 2} ${y - 5} Z`,
    aero: `M${x - 7} ${y - 8} L${x - 12} ${top + 4} A${rim} ${rim} 0 0 1 ${x + 9} ${top + 2} L${x + 2} ${y - 9} Z`,
  }[kind];
  const count = SPOKES[kind];
  return svg`<g class="car-wheel">
    <circle class="tyre" cx=${x} cy=${y} r=${r}></circle>
    <circle class="rim" cx=${x} cy=${y} r=${rim}></circle>
    ${Array.from({ length: count }, (_, i) => svg`<path class="spoke" d=${shape} transform=${`rotate(${((i * 360) / count).toFixed(1)} ${x} ${y})`}></path>`)}
    <circle class="hub" cx=${x} cy=${y} r="4.5"></circle>
  </g>`;
}

/** Karosserie und Räder; ``inner`` liegt dazwischen (Akku). */
export function carBody(id: CarStyleId, inner?: TemplateResult): TemplateResult {
  const s = STYLES[id];
  return svg`<path class="car-body" d=${bodyPath(s)}></path>
    ${s.dark ? svg`<path class="car-spoiler" d=${s.dark}></path>` : svg``}
    <path class="car-glass" d=${s.glass}></path>
    <path class="car-pillar" d=${s.pillars}></path>
    ${s.trim ? svg`<path class="car-trim" d=${s.trim}></path>` : svg``}
    <path class="car-reflex" d=${s.reflex}></path>
    <path class="car-line" d=${s.crease}></path>
    <path class="car-line soft" d=${s.doors}></path>
    <path class="car-skirt" d=${`M${s.rear + s.r + 15} 222 H${s.front - s.r - 15}`}></path>
    <path class="car-head" d=${s.head}></path>
    ${s.drl ? svg`<path class="car-head drl" d=${s.drl}></path>` : svg``}
    <path class="car-tail" d=${s.tail}></path>
    ${inner ?? svg``}
    ${wheel(s.rear, s.r, s.spokes)}${wheel(s.front, s.r, s.spokes)}`;
}
