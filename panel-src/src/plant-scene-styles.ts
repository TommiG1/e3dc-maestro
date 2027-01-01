import { css } from "lit";

export const plantSceneStyles = css`
  :host {
    --dev-light: #dfe5ee;
    --dev-light-rim: #aab4c4;
    --dev-dark: #364257;
    --dev-dark-rim: #66748c;
    --dev-base: #28323f;
    --dev-slot: #0a101c;
  }
  :host([theme="classic"]),
  :host([theme="e3dc"]) {
    --dev-light: #ffffff;
    --dev-light-rim: #a9b3bf;
    --dev-dark: #3a434e;
    --dev-dark-rim: #1e252b;
    --dev-base: #555f6b;
    --dev-slot: #e4e9ee;
  }
  .scene-card {
    margin-bottom: var(--gap-block);
  }
  .scene-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 10px;
  }
  .scene-head .look-seg {
    flex: 0 1 420px;
  }
  .scene {
    display: block;
    width: 100%;
    height: auto;
    max-height: 72vh;
    font-family: inherit;
  }
  .scene text {
    font-variant-numeric: tabular-nums;
  }
  .sc-label {
    font-size: 13px;
    font-weight: 600;
    fill: var(--muted);
  }
  .sc-value {
    font-size: 29px;
    font-weight: 750;
    letter-spacing: -0.5px;
    fill: var(--text);
  }
  .sc-value.small {
    font-size: 21px;
  }
  .sc-value.warn {
    fill: var(--warn);
  }
  .sc-sub,
  .sc-tiny {
    font-size: 13px;
    font-weight: 500;
    fill: var(--muted);
  }
  .sc-tiny {
    font-size: 12px;
  }
  .sc-name,
  .sc-state {
    font-size: 15px;
    font-weight: 700;
    fill: var(--text);
  }
  .sc-state.charge {
    fill: var(--bat);
  }
  .sc-state.discharge {
    fill: var(--grid-out);
  }
  .sc-floor,
  .sc-track {
    fill: var(--glass-strong);
  }
  .sc-soc {
    fill: var(--bat);
  }
  .sc-reserve {
    fill: var(--warn);
  }
  .sc-wire,
  .sc-glow,
  .sc-flow {
    fill: none;
    stroke-width: 5;
    stroke-linecap: round;
  }
  .sc-wire {
    stroke: var(--stroke-strong);
  }
  .sc-glow {
    opacity: 0.28;
  }
  .sc-flow {
    stroke-dasharray: 2 16;
    animation: sc-flow 1.4s linear infinite;
  }
  .sc-flow.mid {
    animation-duration: 0.9s;
  }
  .sc-flow.fast {
    animation-duration: 0.5s;
  }
  .sc-flow.rev {
    animation-direction: reverse;
  }
  .scene.still .sc-flow {
    animation: none;
  }
  @keyframes sc-flow {
    to {
      stroke-dashoffset: -18;
    }
  }
  .sc-panels path {
    fill: var(--glass);
    stroke: var(--faint);
    stroke-width: 1.5;
  }
  .sc-panels.on path {
    fill: color-mix(in srgb, var(--pv) 26%, transparent);
    stroke: var(--pv);
  }
  .sc-panels .grid-line,
  .sc-panels.on .grid-line {
    fill: none;
    stroke-width: 0.8;
    opacity: 0.6;
  }
  .sc-house path {
    fill: color-mix(in srgb, var(--house) 18%, transparent);
    stroke: var(--house);
    stroke-width: 2;
    stroke-linejoin: round;
  }
  .sc-house .door,
  .sc-mast {
    fill: none;
  }
  .sc-mast {
    stroke-width: 2;
    stroke-linejoin: round;
  }
  .sc-hit {
    cursor: pointer;
    outline: none;
  }
  .sc-area {
    fill: transparent;
    stroke: transparent;
    stroke-width: 1.5;
  }
  .sc-hit:hover > .sc-area {
    fill: var(--glass);
  }
  .sc-hit:focus-visible > .sc-area {
    stroke: var(--accent);
  }
  .sc-lead {
    fill: none;
    stroke: var(--muted);
    stroke-width: 1.2;
    opacity: 0.6;
  }
  .sc-dot {
    fill: var(--bg);
    stroke: var(--text);
    stroke-width: 2;
  }

  .dev-body {
    stroke-width: 1.2;
  }
  .dev.light .dev-body {
    fill: var(--dev-light);
    stroke: var(--dev-light-rim);
  }
  .dev.dark .dev-body {
    fill: var(--dev-dark);
    stroke: var(--dev-dark-rim);
  }
  .dev-base {
    fill: var(--dev-base);
    stroke: var(--dev-dark-rim);
  }
  .dev-cable {
    fill: none;
    stroke: var(--dev-dark-rim);
    stroke-width: 5;
  }
  .dev-slot {
    fill: var(--dev-slot);
    stroke: var(--dev-dark-rim);
    stroke-width: 0.7;
  }
  .dev-phase-track {
    fill: var(--glass-strong);
  }
  .dev-phase {
    fill: var(--house);
  }
  .dev-cell {
    fill: var(--bat);
    opacity: 0.88;
  }
  .dev-phase,
  .dev-cell {
    transition:
      width 0.5s ease,
      height 0.5s ease,
      y 0.5s ease;
  }
  .scene.still .dev-phase,
  .scene.still .dev-cell {
    transition: none;
  }
  .dev-led {
    fill: var(--faint);
  }
  .dev.charge .dev-led {
    fill: var(--bat);
  }
  .dev.discharge .dev-led {
    fill: var(--grid-out);
  }

  .device-picker {
    margin-bottom: 14px;
  }
  .device-options {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(118px, 1fr));
    gap: 10px;
  }
  .device-option {
    padding: 10px 8px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--stroke);
    background: var(--glass);
    color: var(--text);
    font: inherit;
    text-align: center;
    cursor: pointer;
  }
  .device-option.on {
    border-color: var(--accent);
    box-shadow: inset 0 0 0 1px var(--accent);
  }
  .device-option svg {
    display: block;
    width: 100%;
    height: 84px;
    margin-bottom: 6px;
  }
  .device-option b,
  .device-option span {
    display: block;
    font-size: 13px;
  }
  .device-option span {
    color: var(--muted);
    font-size: 11.5px;
    line-height: 1.3;
  }

  .scene-tiles {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: var(--gap-block);
    margin-bottom: var(--gap-block);
  }
  .scene-tile {
    padding: 14px 16px;
  }
  .scene-tile span,
  .scene-tile small {
    display: block;
    color: var(--muted);
    font-size: 12px;
  }
  .scene-tile b {
    display: block;
    font-size: 20px;
    font-weight: 750;
    font-variant-numeric: tabular-nums;
  }
  .scene-tile.warn b {
    color: var(--warn);
  }

  .ring-wrap {
    display: grid;
    grid-template-columns: minmax(0, 1.6fr) minmax(200px, 1fr);
    gap: 24px;
    align-items: center;
  }
  .ring-track {
    fill: none;
    stroke: var(--glass);
  }
  .ring-base {
    fill: none;
    stroke: var(--stroke-strong);
  }
  .ring-pv {
    fill: var(--pv);
  }
  .ring-soc {
    fill: var(--bat);
  }
  .ring-feed {
    fill: var(--grid-out);
  }
  .ring-draw {
    fill: var(--grid-in);
  }
  .scene .ahead {
    opacity: 0.32;
  }
  .ring-hit {
    fill: transparent;
  }
  .ring-hit:hover {
    fill: var(--glass-strong);
  }
  .ring-hour {
    font-size: 15px;
    font-weight: 600;
    fill: var(--muted);
  }
  .ring-now {
    stroke: var(--text);
    stroke-width: 2;
    pointer-events: none;
  }
  .ring-soc-value {
    font-size: 46px;
    font-weight: 800;
    letter-spacing: -1px;
    fill: var(--text);
  }
  .ring-key {
    display: grid;
    grid-template-columns: 12px 1fr;
    column-gap: 10px;
    margin-bottom: 18px;
  }
  .ring-key i {
    width: 10px;
    height: 10px;
    margin-top: 4px;
    border-radius: 3px;
    background: var(--bat);
  }
  .ring-key.pv i {
    background: var(--pv);
  }
  .ring-key.feed i {
    background: var(--grid-out);
  }
  .ring-key.draw i {
    background: var(--grid-in);
  }
  .ring-key span,
  .ring-key small {
    color: var(--muted);
    font-size: 13px;
  }
  .ring-key b,
  .ring-key small {
    grid-column: 2;
  }
  .ring-key b {
    font-size: 24px;
    font-weight: 750;
  }

  .xray-list {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px 12px;
    margin: 8px 0 18px;
  }
  .xray-list span,
  .xray-list small {
    display: block;
    color: var(--muted);
    font-size: 12px;
  }
  .xray-list b {
    font-size: 18px;
  }
  .xray-list .warn b {
    color: var(--warn);
  }
  @media (max-width: 960px) {
    .scene {
      max-height: none;
    }
    .scene-head .look-seg {
      flex-basis: 100%;
    }
    .ring-wrap {
      grid-template-columns: 1fr;
    }
    .scene-tiles {
      grid-template-columns: 1fr 1fr;
    }
    .scene.ring .sc-sub {
      font-size: 20px;
    }
    .ring-hour {
      font-size: 22px;
    }
  }
  @media (max-width: 960px) and (min-width: 561px) {
    .scene {
      max-width: 520px;
      margin: 0 auto;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .dev-phase,
    .dev-cell {
      transition: none;
    }
  }
`;
