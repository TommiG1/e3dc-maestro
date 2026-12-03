import { svg, type TemplateResult } from "lit";

const SNOW = "#7dd3fc";

/** Kleine Schneeflocke am PV-Knoten, solange „Schnee auf den Modulen“ an ist. */
export function snowBadge(x: number, y: number, label: string, outline = false): TemplateResult {
  return svg`<g class="flow-snow" transform="translate(${x} ${y})" role="img" aria-label=${label}>
    <title>${label}</title>
    <circle r="13" fill=${outline ? "none" : "rgba(10,16,30,.94)"} stroke=${SNOW} stroke-width="1.6"/>
    <g transform="scale(0.62) translate(-12 -12)" fill="none" stroke=${SNOW} stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 2v20M4 7l16 10M20 7 4 17M9 4l3 2.4L15 4M9 20l3-2.4 3 2.4M2.5 10.5l3.6 0.4-1.2-3.4M21.5 13.5l-3.6-0.4 1.2 3.4"/>
    </g>
  </g>`;
}

/** Position oben rechts auf dem Rand eines runden Knotens. */
export function snowBadgePos(center: { x: number; y: number }, radius: number): { x: number; y: number } {
  const d = radius * 0.74;
  return { x: center.x + d, y: center.y - d };
}
