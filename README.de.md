[🇬🇧 English](README.md) | 🇩🇪 Deutsch

<p align="center">
  <img src="icon.png" alt="E3DC Maestro" width="88" height="88">
</p>

<h1 align="center">E3DC Maestro</h1>

<p align="center">
  <strong>Dein E3DC. Verständlich gesteuert — in Home Assistant.</strong><br>
  Lokal · erklärbar · ohne Cloud-Zwang<br>
  <sub>Ein Produkt von GlowDash</sub>
</p>

<p align="center">
  <a href="https://glowdash.de/maestro/docs/"><img src="https://img.shields.io/badge/Handbuch-glowdash.de%2Fmaestro%2Fdocs-D1A85C?style=for-the-badge" alt="Handbuch"></a>
  <a href="https://github.com/TommiG1/e3dc-maestro/discussions"><img src="https://img.shields.io/badge/GitHub-Discussions-238636?style=for-the-badge&logo=github&logoColor=white" alt="GitHub Discussions"></a>
  <a href="https://www.paypal.com/paypalme/tommigraf"><img src="https://img.shields.io/badge/Spenden-PayPal-00457C?style=for-the-badge&logo=paypal&logoColor=white" alt="Spenden via PayPal"></a>
  <br>
  <a href="https://glowdash.de/maestro/"><img src="https://img.shields.io/badge/Website-glowdash.de%2Fmaestro-101214?style=for-the-badge" alt="Website"></a>
  <a href="https://github.com/TommiG1/e3dc-maestro/releases"><img src="https://img.shields.io/github/v/release/TommiG1/e3dc-maestro?style=for-the-badge&label=Release&color=101214" alt="Release"></a>
</p>

![Maestro-Cockpit — Live](Screenshots/cockpit_01_live.png)

<p align="center">
  <img src="Screenshots/cockpit_06_mobil.png" alt="Maestro mobil" width="260">
</p>

<p align="center"><em>Alles in der Sidebar. Ohne Custom Cards — Desktop und Handy.</em></p>

**E3DC Maestro** bringt Regelung, Prognose und Tarif unter ein Dach: das Maestro-Cockpit. Du siehst, was passiert — und warum.

> **📖 Handbuch** — Einrichtung, Cockpit, Regellogik und FAQ:  
> **[glowdash.de/maestro/docs](https://glowdash.de/maestro/docs/)**  
> (gleiche Kapitelstruktur wie die Hilfe `?` im Panel)

> **Dieses Projekt lebt von Spenden.** Maestro bleibt kostenlos und Open Source.  
> Wenn es dir zu Hause hilft: [Spenden via PayPal](https://www.paypal.com/paypalme/tommigraf) — danke.

---

## Was du bekommst

| | |
|---|---|
| **Live-Energiefluss** | PV, Netz, Haus, Akku und Verbraucher — plus Tagesbilanz |
| **48h-Prognose** | Vorausschauendes Laden und SoC-Trajektorie |
| **Preisplan & Tarife** | Dynamische Tarife, Zeitfenster, Netzladung — nachvollziehbar |
| **Modul 3 (§14a, DE)** | NT/ST/HT aus dem Netzbetreiber-Preisblatt, nur in den gültigen Quartalen, auf Wunsch mit eigenen Zeiten und Preisen pro Quartal, mit Uhrzeit in Viertelstunden. Geladen wird über die Strategie „Zeitfenster“ oder prognosebasiert über den Preisplan, der bei festem Tarif mit Festpreis plus Netzentgelt rechnet |
| **Monatsbericht** | Am Ersten jedes Monats: Kosten, Energie, Autarkie und Auffälligkeiten, verglichen mit Vormonat und Vorjahr |
| **KI-Bericht** | Auf Wunsch schreibt deine eigene KI aus dem Monatsbericht eine Analyse mit konkreten Schritten. Ab Werk aus. [So richtest du die KI ein](https://github.com/TommiG1/e3dc-maestro/blob/main/docs/release-notes/v0.8.0-beta.10.md#ki-bericht) |
| **Audit** | Prüft deine Einstellungen in 65 Punkten und rechnet mit deinen Messwerten aus, was eine Änderung gebracht hätte. Bessere Werte kannst du nach einer Bestätigung direkt übernehmen. Läuft ohne KI |
| **Entscheidung erklären** | Warum gerade diese Phase aktiv ist |
| **Schnellsteuerung** | Reserve, Pause, Overrides direkt im Panel, dazu ein Schnee-Schalter, der die PV-Prognose auf 0 setzt und bei Sonne von selbst ausgeht |
| **PV-Prognose-Korrektur** | Lernt Ist gegen Soll je UTC-Stunde, Diagnose-Sensor mit Trefferquoten, optionaler Schalter (aus) zum Anwenden auf Rest- und Tagesprognose |
| **Unwetterreserve** | DWD-Warnsensoren: bei Gewitter, Sturm, Schnee oder Glatteis hebt Maestro die Reserve in der Vorlaufzeit an |
| **Lokal** | Priorisierte Phasen, Abregelschutz, Wallbox- und WP-Logik |
| **Wallbox** | Eigener Tab mit Lademodi (Solar, Solar + Netz, Sofort, Aus), Überschuss-Diagramm, Vorrang vor dem Hausakku, Netzschutz, Verlauf und Energiebilanz sowie empfohlenen Einstellungen je Wallbox-Typ |

---

## In drei Schritten startklar

Maestro setzt **[E3DC RSCP](https://github.com/torbennehmer/hacs-e3dc)** voraus. Ohne sie keine Steuerung.

### 1. E3DC RSCP einrichten

[torbennehmer/hacs-e3dc](https://github.com/torbennehmer/hacs-e3dc) installieren und verbinden.

> **AI360 muss aus sein.** Sonst überschreibt E3DC externe Ladebefehle.

> **Deaktivierte Entities prüfen.** E3DC RSCP liefert einige Entities standardmäßig deaktiviert, zum Beispiel Batterie-Nettoänderung, Netzübertragung und Zusatzerzeugung. Zeigt Maestro im Setup „Unbekannte Entität“, aktiviere sie unter Einstellungen → Geräte & Dienste → E3DC Remote Storage Control Protocol → Gerät → „Entitäten nicht angezeigt“.

### 2. Maestro installieren

**HACS (bis HA 2026.10):** Custom Repository `https://github.com/TommiG1/e3dc-maestro` → Integration → Download → Neustart.

**Marketplace (ab HA 2026.11):** Einstellungen → Marketplace → Maestro.

### 3. Cockpit öffnen

Integration hinzufügen → **Maestro** in der Seitenleiste. Onboarding inklusive.

---

## Einblicke

| Prognose | Preisplan | Entscheidung |
|:---:|:---:|:---:|
| ![Prognose](Screenshots/cockpit_02_prognose.png) | ![Preisplan](Screenshots/cockpit_03_preisplan.png) | ![Entscheidung](Screenshots/cockpit_04_entscheidung.png) |

---

## Voraussetzungen

Home Assistant ≥ 2024.1 · E3DC RSCP aktiv · getestet u. a. mit S10E / S10E Pro · PV-Prognose optional · KI-Bericht optional, ab Home Assistant 2025.7 mit eingerichteter KI-Aufgabe.

**Experimentell:** Die Wärmepumpen-Regelung ist neu und noch wenig auf echten Anlagen erprobt. Starte mit dem **Schattenmodus**: Maestro berechnet und erklärt dann die Entscheidungen, schaltet aber nichts.

**Handbuch:** [glowdash.de/maestro/docs](https://glowdash.de/maestro/docs/) · Website: [glowdash.de/maestro](https://glowdash.de/maestro/) · [Discussions](https://github.com/TommiG1/e3dc-maestro/discussions) · [Issues](https://github.com/TommiG1/e3dc-maestro/issues) · [Releases](https://github.com/TommiG1/e3dc-maestro/releases)

**E3DC Maestro** von Thomas Graf / GlowDash · Open Source ([AGPL-3.0](LICENSE)) · Basis: [E3DC RSCP](https://github.com/torbennehmer/hacs-e3dc) von Torben Nehmer
