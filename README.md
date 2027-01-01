🇬🇧 English | [🇩🇪 Deutsch](README.de.md)

<p align="center">
  <img src="icon.png" alt="E3DC Maestro" width="88" height="88">
</p>

<h1 align="center">E3DC Maestro</h1>

<p align="center">
  <strong>Your E3DC. Clearly controlled — in Home Assistant.</strong><br>
  Local · explainable · no cloud required<br>
  <sub>A GlowDash product</sub>
</p>

<p align="center">
  <a href="https://glowdash.de/maestro/docs/"><img src="https://img.shields.io/badge/Handbook-glowdash.de%2Fmaestro%2Fdocs-D1A85C?style=for-the-badge" alt="Handbook"></a>
  <a href="https://github.com/TommiG1/e3dc-maestro/discussions"><img src="https://img.shields.io/badge/GitHub-Discussions-238636?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Discussions"></a>
  <a href="https://www.paypal.com/paypalme/tommigraf"><img src="https://img.shields.io/badge/Donate-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Donate via PayPal"></a>
  <br>
  <a href="https://glowdash.de/maestro/"><img src="https://img.shields.io/badge/Website-glowdash.de%2Fmaestro-101214?style=for-the-badge" alt="Website"></a>
  <a href="https://github.com/TommiG1/e3dc-maestro/releases"><img src="https://img.shields.io/github/v/release/TommiG1/e3dc-maestro?style=for-the-badge&label=Release&color=101214" alt="Release"></a>
</p>

![Maestro Cockpit — live](Screenshots/cockpit_01_live.png)

<p align="center">
  <img src="Screenshots/cockpit_06_mobil.png" alt="Maestro on phone" width="260">
</p>

<p align="center"><em>Everything in the sidebar. No custom cards — desktop and phone.</em></p>

**E3DC Maestro** puts control, forecast and tariff under one roof: the Maestro Cockpit. You see what happens — and why.

> **📖 Handbook** — setup, cockpit, control logic and FAQ:  
> **[glowdash.de/maestro/docs](https://glowdash.de/maestro/docs/)**  
> (same chapter structure as Help `?` in the panel)

> **This project is donation-funded.** Maestro stays free and open source.  
> If it helps your home: [Donate via PayPal](https://www.paypal.com/paypalme/tommigraf) — thank you.

---

## What you get

| | |
|---|---|
| **Live energy flow** | PV, grid, house, battery and loads — plus daily balance |
| **48 h forecast** | Forward-looking charging and SoC trajectory |
| **Price plan & tariffs** | Dynamic tariffs, windows, grid charging — traceable |
| **Module 3 (§14a, DE)** | NT/ST/HT from the grid operator price sheet, only in the valid quarters, optionally with own times and prices per quarter, times in quarter hours. Charging via the “Time window” strategy or forecast-based via the price plan, which uses fixed price plus grid fee on a fixed tariff |
| **Monthly report** | On the first of each month: cost, energy, self-sufficiency and anything unusual, compared with the previous month and last year |
| **AI report** | If you like, your own AI turns the monthly report into an analysis with concrete steps. Off by default. [How to set up the AI (German)](https://github.com/TommiG1/e3dc-maestro/blob/main/docs/release-notes/v0.8.0-beta.10.md#ki-bericht) |
| **Audit** | Checks your settings in 65 points and uses your readings to work out what a change would have saved. You can apply better values directly after confirming them. Works without AI |
| **Decision explained** | Why this rule phase is active |
| **Quick controls** | Reserve, pause, overrides in the panel |
| **Local** | Prioritised phases, curtailment guard, wallbox & heat-pump logic |
| **Wallbox** | Own tab with charging modes (Solar, Solar + grid, Now, Off), surplus chart, priority over the home battery, grid guard, history and energy totals, plus recommended settings per wallbox type |

---

## Ready in three steps

Maestro needs **[E3DC RSCP](https://github.com/torbennehmer/hacs-e3dc)**. Without it there is no control.

### 1. Set up E3DC RSCP

Install and connect [torbennehmer/hacs-e3dc](https://github.com/torbennehmer/hacs-e3dc).

> **AI360 must be off.** Otherwise E3DC overrides external charge commands.

> **Check disabled entities.** E3DC RSCP ships some entities disabled by default, for example battery net change, grid transfer and additional production. If Maestro shows "Unknown entity" during setup, enable them under Settings → Devices & services → E3DC Remote Storage Control Protocol → device → "entities not shown".

### 2. Install Maestro

**HACS (until HA 2026.10):** Custom repository `https://github.com/TommiG1/e3dc-maestro` → Integration → Download → restart.

**Marketplace (from HA 2026.11):** Settings → Marketplace → Maestro.

### 3. Open the Cockpit

Add the integration → **Maestro** in the sidebar. Onboarding included.

---

## More views

| Forecast | Price plan | Decision |
|:---:|:---:|:---:|
| ![Forecast](Screenshots/cockpit_02_prognose.png) | ![Price plan](Screenshots/cockpit_03_preisplan.png) | ![Decision](Screenshots/cockpit_04_entscheidung.png) |

---

## Requirements

Home Assistant ≥ 2024.1 · E3DC RSCP running · tested with S10E / S10E Pro among others · PV forecast optional · AI report optional, needs Home Assistant 2025.7 with an AI task.

**Experimental:** Heat pump control is new and not yet widely tested on real systems. Start with **shadow mode**: Maestro then calculates and explains its decisions but switches nothing.

**Handbook:** [glowdash.de/maestro/docs](https://glowdash.de/maestro/docs/) · Website: [glowdash.de/maestro](https://glowdash.de/maestro/) · [Discussions](https://github.com/TommiG1/e3dc-maestro/discussions) · [Issues](https://github.com/TommiG1/e3dc-maestro/issues) · [Releases](https://github.com/TommiG1/e3dc-maestro/releases)

**E3DC Maestro** by Thomas Graf / GlowDash · Open Source ([AGPL-3.0](LICENSE)) · Built on [E3DC RSCP](https://github.com/torbennehmer/hacs-e3dc) by Torben Nehmer
