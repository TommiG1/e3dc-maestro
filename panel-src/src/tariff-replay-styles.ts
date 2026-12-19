import { css } from "lit";

export const tariffReplayStyles = css`
  .tariff-replay {
    --cheaper: color-mix(in srgb, var(--ok) 85%, var(--text));
    --dearer: color-mix(in srgb, var(--grid-in) 82%, var(--text));
    --secondary: color-mix(in srgb, var(--muted) 74%, var(--text));
    --caution: var(--warn);
    container-type: inline-size;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--gap-block);
    font-size: 14px;
    line-height: 1.45;
    font-variant-numeric: tabular-nums;
    overflow-wrap: anywhere;
  }
  :host(:is([theme="classic"], [theme="e3dc"])) .tariff-replay {
    --cheaper: #08754d;
    --dearer: #b22b38;
    --caution: #895000;
  }
  .tariff-replay .less { --tone: var(--cheaper); }
  .tariff-replay .more { --tone: var(--dearer); }
  .tariff-replay .same { --tone: var(--text); }
  .tariff-replay svg {
    width: 1.25em;
    height: 1.25em;
    flex: none;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.9;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .tariff-replay h3, .tariff-replay h4 {
    margin: 0;
    font-size: 17px;
    font-weight: 650;
    letter-spacing: -0.02em;
    color: var(--text);
    text-transform: none;
  }
  .tariff-replay h4 { font-size: 15px; }
  .tariff-replay p, .tariff-replay h3 span, .tariff-replay h4 span {
    color: var(--secondary);
    margin: 0;
    font-weight: 400;
  }
  .tariff-replay p { font-size: 13px; }
  .tariff-replay :is(button, select, input[type="checkbox"]):enabled, .tr-editor summary { cursor: pointer; }
  .tariff-replay :is(button, summary, input, select):focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .tariff-replay :disabled { cursor: not-allowed; opacity: 0.55; }
  .tr-head, .tr-detail, .tr-actions, .tr-legend {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px 16px;
    justify-content: space-between;
  }
  .tr-results, .tr-months, .tr-editor fieldset {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  .tr-results .seg button {
    min-height: 38px;
    padding: 6px 14px;
    font-size: 13px;
  }
  .tr-results .seg button:hover { color: var(--text); }
  .tr-overview {
    display: grid;
    grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
    align-items: center;
    gap: 24px;
  }
  .tr-verdict {
    border: 1px solid color-mix(in srgb, var(--tone) 26%, transparent);
    border-radius: var(--radius-sm);
    padding: clamp(16px, 2.1cqi, 28px);
    align-self: stretch;
    display: grid;
    align-content: center;
    gap: 8px;
    background:
      radial-gradient(ellipse at 0 0, color-mix(in srgb, var(--tone) 13%, transparent), transparent 85%),
      color-mix(in srgb, var(--tone) 3%, transparent);
  }
  .tr-verdict > b { font-size: 16px; font-weight: 550; }
  .tariff-replay strong {
    display: flex;
    align-items: center;
    gap: 6px;
    color: var(--tone);
    font-weight: 650;
  }
  .tr-verdict strong {
    font-size: clamp(25px, 3.15cqi, 44px);
    line-height: 1.12;
    letter-spacing: -0.045em;
    gap: 0.25em;
    text-wrap: balance;
  }
  .tr-verdict strong svg { width: 1em; height: 1em; }
  .tr-verdict p { font-size: 14px; }
  .tr-costs { display: grid; gap: 5px; }
  .tr-costs h4 { padding-inline: 12px; }
  .tr-costs > p { padding-inline: 12px; margin-top: -8px; }
  .tr-receipts {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px 16px;
  }
  .tr-receipts h3, .tr-receipts > p { grid-column: 1 / -1; }
  .tr-receipt {
    display: grid;
    gap: 8px;
    padding: 14px 16px;
    border-radius: var(--radius-sm);
    background: var(--glass);
    border: 1px solid var(--stroke);
  }
  .tr-receipt > div {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    align-items: baseline;
  }
  .tr-receipt span { color: var(--secondary); font-size: 13px; }
  .tr-receipt b { font-variant-numeric: tabular-nums; }
  .tr-receipt .credit b { color: var(--cheaper); }
  .tr-receipt .net {
    margin-top: 4px;
    padding-top: 8px;
    border-top: 1px solid var(--stroke);
    font-weight: 650;
  }
  .tr-month-split { display: grid; justify-content: stretch; gap: 6px; }
  .tr-month-split span { color: var(--secondary); }
  .tr-cost {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: baseline;
    gap: 2px 12px;
    padding: 9px 12px;
    background: var(--glass);
    border: 1px solid transparent;
    border-radius: var(--radius-sm);
    color: var(--text);
    font: inherit;
    text-align: left;
  }
  .tr-cost > b { justify-self: end; font-size: 17px; }
  .tr-cost small {
    display: inline-block;
    background: color-mix(in srgb, var(--cheaper) 11%, transparent);
    color: var(--cheaper);
    border-radius: 6px;
    font-size: 12px;
    font-weight: 600;
    padding: 2px 7px;
    margin-left: 4px;
  }
  .tr-cost > :last-child {
    grid-column: 1 / -1;
    justify-self: end;
    font-size: 13px;
  }
  .tr-cost > span:last-child { color: var(--secondary); }
  button.tr-cost::before {
    content: "";
    grid-row: 1;
    grid-column: 1;
    width: 12px;
    height: 12px;
    align-self: center;
    border: 1px solid var(--muted);
    border-radius: 50%;
  }
  button.tr-cost span { grid-area: 1 / 1; padding-left: 23px; }
  button.tr-cost:hover, button.tr-cost[aria-pressed="true"] { border-color: var(--accent-line); }
  button.tr-cost[aria-pressed="true"]::before {
    background: var(--accent);
    border-color: var(--accent);
    box-shadow: inset 0 0 0 3px var(--bg);
  }
  .tr-notes { border-top: 1px solid var(--stroke); padding-top: 12px; }
  .tr-notes p + p { margin-top: 6px; }
  .tariff-replay p.tr-warning {
    color: var(--caution);
    background: color-mix(in srgb, var(--caution) 8%, transparent);
    border-radius: var(--radius-sm);
    padding: 10px 14px;
  }

  /* Cost changes share one zero line. Credits remain signed in the readout. */
  .tr-legend { font-size: 13px; color: var(--secondary); }
  .tr-legend b { color: var(--tone); margin-left: 4px; }
  .tr-legend span::before {
    display: inline-block;
    content: "";
    width: 9px;
    height: 9px;
    background: var(--tone);
    margin-right: 6px;
    border-radius: 3px;
  }
  .tr-chart {
    --plot: clamp(128px, 16cqi, 200px);
    display: grid;
    grid-template-columns: auto repeat(12, minmax(0, 1fr));
    margin-top: 6px;
    font-size: 12px;
    color: var(--secondary);
  }
  .tr-axis {
    display: grid;
    grid-template-rows: 1fr 0 1fr;
    height: var(--plot);
    padding-right: 10px;
    text-align: right;
    white-space: nowrap;
  }
  .tr-axis span { align-self: start; transform: translateY(-50%); }
  .tr-axis span:last-child { align-self: end; transform: translateY(50%); }
  .tr-month {
    min-width: 0;
    border: none;
    padding: 0 0 4px;
    font: inherit;
    background: transparent;
    color: inherit;
    border-radius: 6px;
    transition: background 150ms;
  }
  .tr-month:hover, .tr-month[aria-pressed="true"] {
    background: color-mix(in srgb, var(--tone) 10%, transparent);
    color: var(--text);
  }
  .tr-month[aria-pressed="true"] { box-shadow: inset 0 -2px var(--tone); }
  .tr-month > span {
    display: flex;
    position: relative;
    justify-content: center;
    height: var(--plot);
    margin-bottom: 9px;
    border-block: 1px dashed var(--stroke-strong);
    background: linear-gradient(var(--muted), var(--muted)) center / 100% 1px no-repeat;
  }
  .tr-month i {
    position: absolute;
    bottom: 50%;
    width: min(52%, 42px);
    min-height: 2px;
    background: linear-gradient(to top, color-mix(in srgb, var(--tone) 50%, transparent), var(--tone));
    border-radius: 5px 5px 0 0;
  }
  .tr-month.less i { top: 50%; transform: rotate(180deg); }
  .tr-month.same i { min-height: 0; }
  .tr-detail {
    font-size: 13px;
    background: var(--glass);
    padding: 12px 14px;
    border-radius: var(--radius-sm);
  }
  .tr-detail span { color: var(--secondary); }
  .tr-detail b { color: var(--text); margin-left: 4px; }

  /* Editor */
  .tariff-replay .tr-editor { padding-block: 0; }
  .tr-editor summary {
    display: flex;
    align-items: center;
    gap: 10px;
    padding-block: 14px;
    font-weight: 600;
    list-style: none;
  }
  .tr-editor summary::-webkit-details-marker { display: none; }
  .tr-editor summary:hover, .tr-editor summary svg:first-child { color: var(--accent); }
  .tr-editor summary svg:last-child { margin-left: auto; }
  .tr-editor[open] summary svg:last-child { transform: rotate(180deg); }
  .tr-editor fieldset {
    border: none;
    min-width: 0;
    margin: 0;
    padding: 0 0 var(--pad-card);
  }
  .tr-current, .tr-offer {
    display: grid;
    gap: 10px;
    padding: 16px;
    border-radius: var(--radius-sm);
    background: var(--glass);
    border: 1px solid var(--stroke);
  }
  .tr-current { background: color-mix(in srgb, var(--accent) 6%, transparent); }
  .tr-fields {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    align-items: end;
  }
  .tr-fields > * { display: grid; gap: 6px; min-width: 0; }
  .tr-fields span { color: var(--secondary); font-size: 13px; }
  .tr-fields b { display: flex; align-items: center; min-height: 44px; }
  .tr-fields :is(input, select) {
    box-sizing: border-box;
    width: 100%;
    min-width: 0;
    height: 44px;
    padding-inline: 12px;
    border-radius: 9px;
    border: 1px solid var(--stroke-strong);
    background: var(--field);
    color: var(--text);
    font: inherit;
    font-size: 16px;
  }
  .tr-fields :is(input, select):hover { border-color: var(--accent-line); }
  .tr-check, .tr-remove {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 36px;
    background: none;
    padding: 0;
    border: none;
    font: inherit;
    font-size: 13px;
    color: var(--secondary);
  }
  .tr-remove:hover { color: var(--dearer); }
  .tr-check input { width: 17px; height: 17px; margin: 0; accent-color: var(--accent); }
  .tr-actions .btn { min-height: 44px; justify-content: center; }
  .tr-progress progress { display: block; accent-color: var(--accent); width: 100%; margin-top: 10px; }

  @container (max-width: 750px) {
    .tr-overview { grid-template-columns: minmax(0, 1fr); gap: 16px; }
    .tr-receipts { grid-template-columns: minmax(0, 1fr); }
    .tr-verdict strong { font-size: clamp(24px, 6.8cqi, 34px); }
    .tr-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .tr-detail { display: grid; grid-template-columns: minmax(0, 1fr) auto; }
    .tr-months .tr-detail strong { grid-area: 1 / 2; }
    .tr-detail span { display: flex; gap: 4px; justify-content: space-between; grid-column: 1 / -1; }
    .tr-detail b { margin: 0; white-space: nowrap; }
  }
  @container (max-width: 580px) {
    .tariff-replay .card { padding-inline: 14px; }
    .tr-results .seg { width: 100%; }
    .tr-results .seg button { padding: 6px; }
    .tr-chart { font-size: clamp(9px, 2.7cqi, 12px); }
    .tr-axis { padding-right: 4px; }
    .tr-current, .tr-offer { padding: 12px; }
    .tr-actions .btn { flex: 1 1 auto; }
    .tr-fields { gap: 10px; }
    .tr-fields b { min-height: 24px; }
    .tr-costs h4 { padding-inline: 0; }
    .tr-legend { width: 100%; gap: 4px; }
    .tr-legend span { display: flex; align-items: center; width: 100%; }
    .tr-legend b { margin-left: auto; }
    .tr-cost small { display: block; width: fit-content; margin: 4px 0 0; }
  }
  @container (max-width: 320px) {
    .tr-fields { grid-template-columns: minmax(0, 1fr); }
    .tr-month:nth-of-type(even) b { visibility: hidden; }
    .tr-detail { grid-template-columns: 1fr; }
    .tr-months .tr-detail strong { grid-area: auto; }
  }
`;
