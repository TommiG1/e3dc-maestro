/// <reference types="vite/client" />
import { LitElement, html, nothing, type TemplateResult } from "lit";
import type { I18n, Key } from "./i18n";

/** Christmas look on Live: from 23 to 26 December, local browser time. */
const FIRST_DAY = 23;
const LAST_DAY = 26;
const DISMISS_KEY = "e3dc-maestro.xmas-dismissed.v1";
/** Year in which the user turned the look off; next season starts on again. */
const OFF_KEY = "e3dc-maestro.xmas-off.v1";
/** "1" forces the season outside December (preview). */
const FORCE_KEY = "e3dc-maestro.xmas.v1";
const WISHES: Key[] = ["xmasWish1", "xmasWish2", "xmasWish3"];

export function isXmasSeason(now: Date): boolean {
  return now.getMonth() === 11 && now.getDate() >= FIRST_DAY && now.getDate() <= LAST_DAY;
}

/** Season running (or forced). Only then the off switch is shown at all. */
export function xmasSeason(now = new Date()): boolean {
  if (isXmasSeason(now) || import.meta.env.VITE_XMAS_PREVIEW === "1") return true;
  try {
    return localStorage.getItem(FORCE_KEY) === "1";
  } catch {
    return false;
  }
}

export function parseYearFlag(raw: string | null, year: number): boolean {
  return raw === String(year);
}

function loadYearFlag(key: string): boolean {
  try {
    return parseYearFlag(localStorage.getItem(key), new Date().getFullYear());
  } catch {
    return false;
  }
}

function saveYearFlag(key: string, on: boolean): void {
  try {
    if (on) localStorage.setItem(key, String(new Date().getFullYear()));
    else localStorage.removeItem(key);
  } catch {
    // storage blocked: the choice still applies for this session
  }
}

export const loadXmasOff = (): boolean => loadYearFlag(OFF_KEY);
export const saveXmasOff = (off: boolean): void => saveYearFlag(OFF_KEY, off);

/** Deterministic spread so the flakes do not jump on every render. */
const FLAKES = Array.from({ length: 42 }, (_, i) => ({
  x: (i * 37) % 100,
  size: 3 + ((i * 7) % 5),
  dur: 9 + ((i * 13) % 11),
  delay: -((i * 17) % 20),
  drift: ((i * 29) % 60) - 30,
  glyph: i % 6 === 0,
}));

export function xmasSnow(): TemplateResult {
  return html`<div class="xmas-snow" aria-hidden="true">
    ${FLAKES.map(
      (f) => html`<i
        class=${f.glyph ? "glyph" : ""}
        style="--x:${f.x}%;--s:${f.size}px;--d:${f.dur}s;--delay:${f.delay}s;--drift:${f.drift}px"
      >${f.glyph ? "❄" : nothing}</i>`,
    )}
  </div>`;
}

export function xmasLights(count = 14): TemplateResult {
  return html`<div class="xmas-lights" aria-hidden="true">${Array.from({ length: count }, () => html`<i></i>`)}</div>`;
}

const TREE = html`<svg class="xmas-tree" viewBox="0 0 64 80" aria-hidden="true">
  <rect x="28" y="66" width="8" height="10" rx="2" fill="#92400e" />
  <path d="M32 10 54 40H44L58 66H6L20 40H10Z" fill="#15803d" />
  <path d="M32 10 54 40H44L58 66H32Z" fill="#166534" />
  <path d="M18 46q14 8 30-2M14 58q18 8 38-2" fill="none" stroke="#fde68a" stroke-width="1.6" stroke-linecap="round" />
  <circle class="bauble" cx="24" cy="38" r="3" fill="#ef4444" />
  <circle class="bauble" cx="40" cy="44" r="3" fill="#38bdf8" style="animation-delay:-0.8s" />
  <circle class="bauble" cx="22" cy="56" r="3.2" fill="#fbbf24" style="animation-delay:-1.6s" />
  <circle class="bauble" cx="44" cy="60" r="3.2" fill="#ef4444" style="animation-delay:-2.2s" />
  <circle class="bauble" cx="33" cy="30" r="2.6" fill="#a78bfa" style="animation-delay:-1.1s" />
  <path class="star" d="M32 1l2.6 5.4 5.9.8-4.3 4.1 1 5.9L32 14.4l-5.2 2.8 1-5.9-4.3-4.1 5.9-.8Z" fill="#fde047" />
</svg>`;

/** Greeting card on Live. Closing hides it for the rest of this year's season. */
class MaestroXmasGreeting extends LitElement {
  i18n?: I18n;
  private hidden_ = loadYearFlag(DISMISS_KEY);
  private wish = WISHES[Math.floor(Math.random() * WISHES.length)];

  static properties = { i18n: { attribute: false } };

  createRenderRoot(): HTMLElement {
    return this;
  }

  private close = () => {
    saveYearFlag(DISMISS_KEY, true);
    this.hidden_ = true;
    this.requestUpdate();
  };

  protected render() {
    const t = this.i18n?.t;
    if (!t || this.hidden_) return nothing;
    return html`<div class="card xmas-card" role="note">
      ${TREE}
      <div class="xmas-copy">
        <h2>${t("xmasTitle")}</h2>
        <p>${t(this.wish)}</p>
        <p class="sub">${t("xmasSign")}</p>
      </div>
      <button type="button" class="icon-btn xmas-close" aria-label=${t("close")} title=${t("close")} @click=${this.close}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
      </button>
    </div>`;
  }
}

if (!customElements.get("maestro-xmas-greeting")) {
  customElements.define("maestro-xmas-greeting", MaestroXmasGreeting);
}
