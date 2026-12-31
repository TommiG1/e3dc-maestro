import { css, html, type TemplateResult } from "lit";

import type { Key } from "./i18n";

const DONATE_URL = "https://www.paypal.com/paypalme/tommigraf";

/** Closing card of every report: a request, never a condition. */
export const donateHint = (t: (key: Key) => string): TemplateResult => html`<aside class="card donate-hint">
  <div><b>${t("reportDonateTitle")}</b><p>${t("reportDonateBody")}</p></div>
  <a class="btn donate-btn" href=${DONATE_URL} target="_blank" rel="noopener noreferrer">${t("reportDonateLink")}</a>
</aside>`;

export const donateHintStyles = css`
  .donate-hint { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 20px; }
  .donate-hint div { flex: 1 1 280px; display: grid; gap: 4px; }
  .donate-hint b { color: var(--text); font-size: 15px; font-weight: 650; }
  /* Eigenes Orange in jedem Theme, dunkle Schrift für guten Kontrast. */
  .donate-hint .donate-btn {
    padding: 12px 22px; border-color: #c96a00; background: #ff9f1c; color: #1f1300;
    font-size: 15px; font-weight: 700; text-decoration: none;
  }
  .donate-hint .donate-btn:hover { background: #ffb347; }
  .donate-hint a:focus-visible { outline: 2px solid var(--text); outline-offset: 2px; }
`;
