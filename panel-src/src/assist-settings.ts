import { html, nothing, type TemplateResult } from "lit";

import type { SettingsCtx } from "./settings";

export interface AssistSentencesStatus {
  installed: { de: boolean; en: boolean };
  languages: string[];
}

export interface AssistSettingsCtx extends SettingsCtx {
  assistStatus?: AssistSentencesStatus;
  assistBusy?: boolean;
  assistNotice?: string;
  onAssistInstall: () => void;
}

export async function fetchAssistStatus(hass: SettingsCtx["hass"]): Promise<AssistSentencesStatus> {
  return hass.callWS<AssistSentencesStatus>({ type: "e3dc_maestro/assist_sentences_status" });
}

export async function installAssistSentences(hass: SettingsCtx["hass"]): Promise<AssistSentencesStatus> {
  return hass.callWS<AssistSentencesStatus>({ type: "e3dc_maestro/assist_sentences_install" });
}

export function assistSettingsSection(c: AssistSettingsCtx): TemplateResult {
  const { t } = c.i18n;
  const st = c.assistStatus;
  const lang = (c.hass.language || "de").startsWith("en") ? "en" : "de";
  const installed = st?.installed?.[lang as "de" | "en"];
  return html`<section class="settings-section assist-settings">
    <h3>${t("assistTitle")}</h3>
    <p class="sub">${t("assistLead")}</p>
    <div class="rows">
      <div class="row"><span>Deutsch</span><b>${st?.installed?.de ? t("assistInstalled") : t("assistMissing")}</b></div>
      <div class="row"><span>English</span><b>${st?.installed?.en ? t("assistInstalled") : t("assistMissing")}</b></div>
    </div>
    <ul class="assist-examples">
      <li>${t("assistExample1")}</li>
      <li>${t("assistExample2")}</li>
      <li>${t("assistExample3")}</li>
    </ul>
    <p class="hint">${t("assistAutomationHint")}</p>
    ${c.assistNotice ? html`<p class="hint ${c.assistNotice === c.i18n.t("assistError") ? "warn" : ""}">${c.assistNotice}</p>` : nothing}
    <div class="opt-actions">
      <button type="button" class="btn" ?disabled=${!c.isAdmin || c.assistBusy} @click=${() => c.onAssistInstall?.()}>
        ${t("assistInstall")}
      </button>
      ${installed === false ? nothing : html`<span class="hint">${t("assistInstalled")}</span>`}
    </motion.div>
  </section>`;
}