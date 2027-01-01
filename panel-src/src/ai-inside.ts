import { css, html, type TemplateResult } from "lit";

import type { Hass } from "./entities";
import type { I18n } from "./i18n";

/** True once Home Assistant offers AI tasks and at least one AI can answer them. */
export function aiReady(hass: Pick<Hass, "states" | "services">): boolean {
  return (
    !!hass.services?.ai_task?.generate_data &&
    Object.entries(hass.states).some(([id, entity]) => id.startsWith("ai_task.") && !!entity && entity.state !== "unavailable")
  );
}

/** Tool icon with the flag that marks optional AI support. */
export const aiMast = (t: I18n["t"], icon: TemplateResult): TemplateResult =>
  html`<span class="ai-mast">${icon}<span class="ai-flag">${t("aiInside")}</span></span>`;

export const aiStatus = (t: I18n["t"], ready: boolean): TemplateResult =>
  html`<span class="ai-status"><i aria-hidden="true"></i>${t(ready ? "toolsAiReady" : "toolsAiNone")}</span>`;

export const aiInsideStyles = css`
  .tools-section + .tools-section { margin-top: 28px; }
  .tools-head {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 2px 12px;
    margin-bottom: 12px;
  }
  .tools-head h2 { margin: 0; color: var(--text); font-size: 17px; font-weight: 700; letter-spacing: -0.2px; }
  .tools-head p { flex: 1 1 260px; margin: 0; color: var(--muted); font-size: 13px; }
  .ai-status { display: inline-flex; align-items: center; gap: 7px; color: var(--text); font-size: 13px; }
  .ai-status i { box-sizing: border-box; width: 8px; height: 8px; border-radius: 50%; background: var(--ok); }
  .settings-tile .ai-mast {
    position: relative;
    display: grid;
    place-items: center;
    width: 48px;
    height: 48px;
    border-radius: var(--radius-sm);
    background: var(--accent-wash);
  }
  .settings-tile .ai-flag {
    position: absolute;
    inset-block-start: -5px;
    left: 38px;
    display: flex;
    align-items: center;
    height: 21px;
    padding: 0 15px 0 9px;
    border-radius: 3px 0 0 3px;
    background: var(--accent);
    color: #07131c;
    font-size: 11px;
    font-weight: 700;
    white-space: nowrap;
    clip-path: polygon(0 0, 100% 0, calc(100% - 7px) 50%, 100% 100%, 0 100%);
  }
  .settings-tile .ai-line { margin-top: auto; padding-top: 8px; color: var(--text); }
  .ai-off .ai-status i { border: 2px solid var(--muted); background: none; }
  .ai-off .ai-mast { background: var(--fill); }
  .ai-off .ai-flag { background: var(--switch-track); color: var(--text); }
`;
