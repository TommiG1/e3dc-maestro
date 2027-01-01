"""Servicefall-Mappe: Messwerte zu einem Problem als Schreiben an Installateur oder Hersteller.

Die Mappe beschreibt nur, was gemessen wurde. Ob ein Defekt vorliegt, entscheidet der Empfänger.
Sie nennt keinen Produktnamen, aber ob die Anlage Vorgaben von außen bekommt.
Reines Python ohne Home-Assistant-Aufrufe. Die Werte sammelt ``coordinator_service_case``.
"""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
from html import escape
from typing import Any

from .audit import grid_events
from .audit_text import _NAMES

CASES = ("battery", "pv", "grid", "commands")
MAX_NOTE = 1500
MAX_LETTER = 6000
_MAX_LOG = 30
_SETTING_DAYS = 7
# Ab so vielen Stunden gilt ein Monat als vollständig.
_MONTH_COVERED = 0.9

_SECTIONS = {
    "battery": ("plant", "packs", "aging", "energy", "day", "events"),
    "pv": ("plant", "yield", "day", "events"),
    "grid": ("plant", "events", "day"),
    "commands": ("plant", "commands", "decisions", "settings", "day", "events"),
}
_SOURCES = {
    "plant": "s_plant", "packs": "s_device", "aging": "s_aging", "energy": "s_calc", "yield": "s_calc", "day": "s_calc",
    "events": "s_device", "commands": "s_commands", "decisions": "s_external", "settings": "s_external",
}
# Innere Angaben der Steuerung. Im Panel zunächst abgewählt.
_OPTIONAL = ("decisions", "settings")
_MAX_SPANS = 4

_T: dict[str, dict[str, str]] = {
    "de": {
        "battery": "Auffälligkeit am Akku", "pv": "Auffälligkeit beim PV-Ertrag",
        "grid": "Netz und Notstrom", "commands": "Steuerbefehle werden nicht umgesetzt",
        "plant": "Anlage", "packs": "Akkupacks heute", "aging": "Alterung der Akkumodule",
        "energy": "Akku in den letzten 30 Tagen", "yield": "PV-Ertrag je Monat",
        "events": "Meldungen des Geräts", "commands_s": "Ladegrenze heute",
        "decisions": "Externe Vorgaben am {day}", "settings": "Geänderte Einstellungen der externen Steuerung",
        "day": "Stundenmittel am {day}",
        "model": "Modell", "firmware": "Firmware", "capacity_set": "Akkukapazität (eingetragen)",
        "kwp": "PV-Leistung (eingetragen)", "inverter": "Wechselrichter (eingetragen)",
        "external": "Externe Vorgaben über RSCP", "derated": "PV-Abregelung gerade aktiv", "emergency": "Notstrom gerade aktiv",
        "yes": "ja", "no": "nein",
        "pack": "Pack", "soh": "Gesundheit", "cycles": "Ladezyklen", "temp_max": "Wärmste Zelle",
        "temp_min": "Kälteste Zelle", "voltage": "Spannung", "usable": "Nutzbare Kapazität",
        "module": "Modul", "rate": "Veränderung pro Jahr", "history_short": "noch zu wenig Verlauf",
        "charged": "Geladen", "discharged": "Entladen", "ratio": "Entladen im Verhältnis zu geladen",
        "measured": "Nutzbare Kapazität (berechnet)", "soc_start_end": "Ladestand zu Beginn und am Ende der 30 Tage",
        "month": "Monat", "this_year": "Ertrag", "last_year": "Jahr davor", "change": "Unterschied",
        "time": "Zeit", "message": "Meldung", "pv_w": "PV", "house_w": "Haus", "grid_w": "Netz",
        "battery_w": "Akku", "soc": "Ladestand",
        "signs": "Werte in Watt. Netz: positiv ist Einspeisung, negativ ist Bezug. Akku: positiv ist Laden, negativ ist Entladen.",
        "wanted": "Zuletzt gesendete Ladegrenze", "device": "Vom Gerät gemeldete Ladegrenze",
        "failures": "Fehlgeschlagene Befehle in Folge", "reason": "Grund", "limit": "Ladegrenze",
        "setting": "Einstellung", "old": "vorher", "new": "nachher", "on": "an", "off": "aus", "empty": "leer",
        "none": "Dazu liegen keine Werte vor.", "no_events": "Das Gerät hat keine Meldungen gespeichert.",
        "no_log": "Das Meldungsprotokoll des Geräts liegt nicht vor.",
        "undervoltage": "Unterspannung auf allen drei Phasen gemeldet am {days}.",
        "more": "Gezeigt sind die neuesten {n} von {all} Einträgen.",
        "f_packs": "Die Gesundheit der Akkupacks liegt laut Gerät zwischen {low} und {high}.",
        "f_pack": "Die Gesundheit der Akkupacks liegt laut Gerät bei {low}.",
        "f_modules": "Die Gesundheit der einzelnen Akkumodule liegt laut Gerät zwischen {low} und {high}.",
        "f_module": "Die Gesundheit der einzelnen Akkumodule liegt laut Gerät bei {low}.",
        "f_hot": "Die wärmste Zelle misst gerade {temp}.",
        "f_capacity": "Aus den Messwerten berechnet sind {measured} nutzbare Kapazität, eingetragen sind {set}.",
        "f_yield": "PV-Ertrag gegenüber dem Jahr davor: {change}. Anzahl der verglichenen Monate: {n}.",
        "f_grid": "Tage, an denen das Gerät Unterspannung auf allen drei Phasen gemeldet hat: {n}.",
        "f_limits": "Gesendet wurde eine Ladegrenze von {wanted}, das Gerät meldet {device}.",
        "f_failures": "Zuletzt in Folge fehlgeschlagene Steuerbefehle: {n}.",
        "subject": "Betreff: {case}", "hello": "Guten Tag,",
        "seen": "an meiner Anlage ist mir am {day} Folgendes aufgefallen:",
        "describe": "[Bitte hier kurz beschreiben, was aufgefallen ist.]",
        "facts": "Dazu habe ich diese Messwerte:",
        "please": "Die Einzelheiten stehen im Anhang. Bitte prüfen Sie, woran das liegt, und sagen Sie mir, wie es weitergeht.",
        "serial": "Seriennummer: ", "owner": "Name und Anschrift: ", "phone": "Telefon: ",
        "bye": "Mit freundlichen Grüßen",
        "footer": "Erstellt am {when}. Woher die Werte stammen, steht bei jedem Abschnitt. Sie sind keine Diagnose.",
        "s_plant": "Quelle: Angaben der Anlage und eingetragene Werte", "s_device": "Quelle: von der Anlage gemeldet",
        "s_calc": "Quelle: aus Messwerten berechnet",
        "s_aging": "Quelle: Gesundheit von der Anlage gemeldet, Veränderung daraus berechnet",
        "s_commands": "Quelle: gesendete Vorgaben und Rückmeldung der Anlage", "s_external": "Quelle: externe Steuerung",
        "n_limited": "Maestro hat am {day} {what}. Prüfe zuerst, ob das deine Beobachtung erklärt.",
        "n_charge": "das Laden begrenzt ({times})", "n_discharge": "das Entladen begrenzt ({times})", "and": " und ",
        "span": "{a} bis {b}", "n_more": "und weitere",
        "n_gap": "Das Protokoll von Maestro deckt den {day} nicht vollständig ab. Eine Begrenzung durch Maestro lässt sich für diesen Tag deshalb nicht ausschließen.",
        "print": "Drucken oder als PDF sichern", "page": "Servicefall",
    },
    "en": {
        "battery": "Battery issue", "pv": "Low PV yield", "grid": "Grid and backup power",
        "commands": "Control commands are not carried out",
        "plant": "System", "packs": "Battery packs today", "aging": "Battery module ageing",
        "energy": "Battery in the last 30 days", "yield": "PV yield per month",
        "events": "Device messages", "commands_s": "Charge limit today",
        "decisions": "External commands on {day}", "settings": "Changed settings of the external control",
        "day": "Hourly means on {day}",
        "model": "Model", "firmware": "Firmware", "capacity_set": "Battery capacity (as entered)",
        "kwp": "PV power (as entered)", "inverter": "Inverter (as entered)",
        "external": "External commands via RSCP", "derated": "PV curtailment active right now", "emergency": "Backup power active right now",
        "yes": "yes", "no": "no",
        "pack": "Pack", "soh": "Health", "cycles": "Charge cycles", "temp_max": "Warmest cell",
        "temp_min": "Coldest cell", "voltage": "Voltage", "usable": "Usable capacity",
        "module": "Module", "rate": "Change per year", "history_short": "not enough history yet",
        "charged": "Charged", "discharged": "Discharged", "ratio": "Discharged relative to charged",
        "measured": "Usable capacity (calculated)", "soc_start_end": "State of charge at the start and end of the 30 days",
        "month": "Month", "this_year": "Yield", "last_year": "Year before", "change": "Difference",
        "time": "Time", "message": "Message", "pv_w": "PV", "house_w": "House", "grid_w": "Grid",
        "battery_w": "Battery", "soc": "State of charge",
        "signs": "Values in watts. Grid: positive is export, negative is import. Battery: positive is charging, negative is discharging.",
        "wanted": "Last charge limit sent", "device": "Charge limit reported by the device",
        "failures": "Failed commands in a row", "reason": "Reason", "limit": "Charge limit",
        "setting": "Setting", "old": "before", "new": "after", "on": "on", "off": "off", "empty": "empty",
        "none": "There are no readings for this.", "no_events": "The device has no stored messages.",
        "no_log": "The device message log is not available.",
        "undervoltage": "Undervoltage on all three phases reported on {days}.",
        "more": "Showing the latest {n} of {all} entries.",
        "f_packs": "According to the device, the health of the battery packs is between {low} and {high}.",
        "f_pack": "According to the device, the health of the battery packs is {low}.",
        "f_modules": "According to the device, the health of the individual battery modules is between {low} and {high}.",
        "f_module": "According to the device, the health of the individual battery modules is {low}.",
        "f_hot": "The warmest cell currently reads {temp}.",
        "f_capacity": "The usable capacity calculated from the readings is {measured}, the entered value is {set}.",
        "f_yield": "PV yield compared with the year before: {change}. Number of months compared: {n}.",
        "f_grid": "Days on which the device reported undervoltage on all three phases: {n}.",
        "f_limits": "A charge limit of {wanted} was sent, the device reports {device}.",
        "f_failures": "Latest control commands failed in a row: {n}.",
        "subject": "Subject: {case}", "hello": "Hello,",
        "seen": "on {day} I noticed the following on my system:",
        "describe": "[Please describe briefly what you noticed.]",
        "facts": "I have these readings:",
        "please": "The details are attached. Please check what causes this and let me know how to proceed.",
        "serial": "Serial number: ", "owner": "Name and address: ", "phone": "Phone: ",
        "bye": "Kind regards",
        "footer": "Created on {when}. Each section states where its values come from. They are not a diagnosis.",
        "s_plant": "Source: system information and entered values", "s_device": "Source: reported by the system",
        "s_calc": "Source: calculated from readings",
        "s_aging": "Source: health reported by the system, change calculated from it",
        "s_commands": "Source: commands sent and the response of the system", "s_external": "Source: external control",
        "n_limited": "On {day} Maestro {what}. Check first whether that explains what you noticed.",
        "n_charge": "limited charging ({times})", "n_discharge": "limited discharging ({times})", "and": " and ",
        "span": "{a} to {b}", "n_more": "and more",
        "n_gap": "The Maestro log does not fully cover {day}. A limit set by Maestro can therefore not be ruled out for that day.",
        "print": "Print or save as PDF", "page": "Service case",
    },
}


@dataclass
class CaseInput:
    """Gesammelte Werte. Was fehlt, bleibt leer oder ``None``."""

    day: date
    now: datetime
    tz: tzinfo
    model: str = ""
    firmware: str = ""
    capacity_kwh: float | None = None
    measured_kwh: float | None = None
    installed_kwp: float | None = None
    inverter_w: float | None = None
    derated: bool | None = None
    emergency: bool | None = None
    # name, soh, cycles, tempMax, tempMin (°C), voltage (V), usableCapacity als (Wert, Einheit)
    packs: list[Mapping[str, Any]] = field(default_factory=list)
    # name, pack, soh, rate
    modules: list[Mapping[str, Any]] = field(default_factory=list)
    charged_kwh: float | None = None
    discharged_kwh: float | None = None
    soc_span: tuple[float, float] | None = None
    # (UTC-Stunde, kWh) aus zwei Jahren
    pv_hours: list[tuple[datetime, float]] = field(default_factory=list)
    device_log: list[Mapping[str, Any]] | None = None
    sent: Mapping[str, Any] = field(default_factory=dict)
    # pv, house, grid, battery, soc: UTC-Stunde -> Mittel
    hours: Mapping[str, Mapping[datetime, float]] = field(default_factory=dict)
    decisions: list[Mapping[str, Any]] = field(default_factory=list)
    settings: list[Mapping[str, Any]] = field(default_factory=list)
    # Die Anlage bekommt Vorgaben von außen, jetzt oder am gewählten Tag.
    external: bool = False
    # charge, discharge: Zeiten, in denen Maestro an dem Tag begrenzt hat
    limits: Mapping[str, list[tuple[datetime, datetime]]] = field(default_factory=dict)
    log_covers: bool = False


class _Doc:
    def __init__(self, inp: CaseInput, lang: str) -> None:
        self.i = inp
        self.lang = lang if lang in _T else "de"
        self.t = _T[self.lang]

    # ---------------------------------------------------------- Schreibweisen

    def num(self, value: float, digits: int = 0) -> str:
        text = f"{value:,.{digits}f}"
        if self.lang == "de":
            text = text.replace(",", " ").replace(".", ",").replace(" ", ".")
        return "0" if text in ("-0", "-0,0", "-0.0") else text

    def unit(self, value: float | None, unit: str, digits: int = 0) -> str:
        return "" if value is None else f"{self.num(value, digits)} {unit}"

    def date(self, day: date) -> str:
        return day.strftime("%d.%m.%Y" if self.lang == "de" else "%Y-%m-%d")

    def stamp(self, when: datetime) -> str:
        return when.astimezone(self.i.tz).strftime("%d.%m.%Y %H:%M" if self.lang == "de" else "%Y-%m-%d %H:%M")

    def change(self, percent: float) -> str:
        return f"{'+' if percent > 0 else ''}{self.num(percent)} %"

    def setting(self, value: Any) -> str:
        if isinstance(value, bool):
            return self.t["on" if value else "off"]
        if value is None or value == "":
            return self.t["empty"]
        if isinstance(value, (int, float)):
            return self.num(value, 0 if value == round(value) else 2)
        return str(value)

    # ------------------------------------------------------------- Abschnitte

    def section(
        self, sid: str, *, title: str | None = None, head: list[str] | None = None,
        rows: list[list[str]] | None = None, text: list[str] | None = None, missing: str | None = None,
    ) -> dict[str, Any]:
        """Ohne Zeilen und Text sagt der Abschnitt, dass Werte fehlen."""
        empty = not rows and not text
        return {
            "id": sid, "title": title or self.t[sid], "head": head or [], "rows": rows or [],
            "text": [missing or self.t["none"]] if empty else text or [], "missing": empty,
            "source": "" if empty else self.t[_SOURCES[sid]], "optional": sid in _OPTIONAL,
        }

    def plant(self) -> dict[str, Any]:
        i, t = self.i, self.t
        flag = {True: t["yes"], False: t["no"], None: ""}
        rows = [
            [t["model"], i.model], [t["firmware"], i.firmware],
            [t["capacity_set"], self.unit(i.capacity_kwh or None, "kWh", 1)],
            [t["kwp"], self.unit(i.installed_kwp or None, "kWp", 1)],
            [t["inverter"], self.unit(i.inverter_w or None, "W")],
            [t["derated"], flag[i.derated]], [t["emergency"], flag[i.emergency]],
            [t["external"], t["yes"] if i.external else ""],
        ]
        return self.section("plant", rows=[r for r in rows if r[1]])

    def packs(self) -> dict[str, Any]:
        t = self.t
        columns = (
            ("soh", t["soh"], "%", 1), ("cycles", t["cycles"], "", 0), ("usableCapacity", t["usable"], None, 1),
            ("voltage", t["voltage"], "V", 1), ("tempMax", t["temp_max"], "°C", 1), ("tempMin", t["temp_min"], "°C", 1),
        )
        used = [c for c in columns if any(p.get(c[0]) is not None for p in self.i.packs)]

        def cell(pack: Mapping[str, Any], column: tuple[str, str, str | None, int]) -> str:
            value, unit = pack.get(column[0]), column[2]
            if value is None:
                return ""
            if unit is None:
                value, unit = value
            return self.unit(value, unit, column[3]).strip()

        rows = [[str(p.get("name") or n), *(cell(p, c) for c in used)] for n, p in enumerate(self.i.packs, 1)]
        return self.section("packs", head=[t["pack"], *(c[1] for c in used)], rows=rows if used else [])

    @staticmethod
    def module_name(module: Mapping[str, Any]) -> str:
        """Gerätenamen der Module enthalten den Pack oft schon."""
        pack, name = str(module.get("pack") or ""), str(module.get("name") or "")
        return name if not pack or pack in name else f"{pack} {name}".strip()

    def aging(self) -> dict[str, Any]:
        t = self.t
        rows = [
            [
                self.module_name(m),
                self.unit(m["soh"], "%", 1),
                t["history_short"] if m.get("rate") is None else f"{'+' if m['rate'] > 0 else ''}{self.num(m['rate'], 1)} %",
            ]
            for m in self.i.modules
        ]
        return self.section("aging", head=[t["module"], t["soh"], t["rate"]], rows=rows)

    def energy(self) -> dict[str, Any]:
        i, t = self.i, self.t
        rows = [
            [t["charged"], self.unit(i.charged_kwh, "kWh")],
            [t["discharged"], self.unit(i.discharged_kwh, "kWh")],
            [t["measured"], self.unit(i.measured_kwh, "kWh", 1)],
        ]
        if i.charged_kwh and i.discharged_kwh:
            rows.insert(2, [t["ratio"], self.unit(i.discharged_kwh / i.charged_kwh * 100, "%")])
            if i.soc_span:
                # Der Unterschied steckt im Verhältnis, deshalb steht er daneben.
                rows.insert(3, [t["soc_start_end"], " / ".join(self.unit(v, "%") for v in i.soc_span)])
        return self.section("energy", rows=[r for r in rows if r[1]])

    def months(self) -> list[tuple[tuple[int, int], float, float]]:
        """Vollständige Monate mit ihrem Vorjahresmonat, älteste zuerst."""
        total: dict[tuple[int, int], float] = defaultdict(float)
        count: dict[tuple[int, int], int] = defaultdict(int)
        for hour, kwh in self.i.pv_hours:
            local = hour.astimezone(self.i.tz)
            total[local.year, local.month] += kwh
            count[local.year, local.month] += 1

        def whole(key: tuple[int, int]) -> bool:
            return count.get(key, 0) >= calendar.monthrange(*key)[1] * 24 * _MONTH_COVERED

        found = [
            (key, total[key], total[key[0] - 1, key[1]])
            for key in sorted(total)
            if whole(key) and whole((key[0] - 1, key[1]))
        ]
        return found[-12:]

    def yields(self) -> dict[str, Any]:
        t = self.t
        rows = [
            [
                f"{key[1]:02d}/{key[0]}", self.unit(now, "kWh"), self.unit(old, "kWh"),
                self.change((now / old - 1) * 100) if old > 0 else "",
            ]
            for key, now, old in self.months()
        ]
        return self.section("yield", head=[t["month"], t["this_year"], t["last_year"], t["change"]], rows=rows)

    def events(self) -> dict[str, Any]:
        i, t = self.i, self.t
        if i.device_log is None:
            return self.section("events", missing=t["no_log"])
        found = []
        for item in i.device_log:
            stamp = item.get("time")
            message = str(item.get("msg") or "").strip()
            if message and isinstance(stamp, (int, float)) and not isinstance(stamp, bool):
                found.append((stamp, message))
        found.sort(reverse=True)
        rows = [
            [self.stamp(datetime.fromtimestamp(stamp / 1000, timezone.utc)), message]
            for stamp, message in found[:_MAX_LOG]
        ]
        text = []
        days = grid_events(list(i.device_log), i.tz)
        if days:
            listed = ", ".join(self.date(date.fromisoformat(d)) for d in days[-10:])
            text.append(t["undervoltage"].format(days=listed))
        if len(found) > _MAX_LOG:
            text.append(t["more"].format(n=_MAX_LOG, all=len(found)))
        return self.section("events", head=[t["time"], t["message"]], rows=rows, text=text, missing=t["no_events"])

    def commands(self) -> dict[str, Any]:
        s, t = self.i.sent, self.t
        rows = [
            [t["wanted"], self.unit(s.get("wanted_w"), "W")],
            [t["device"], self.unit(s.get("device_w"), "W")],
            [t["failures"], self.num(s["failures"]) if s.get("failures") is not None else ""],
        ]
        return self.section("commands", title=t["commands_s"], rows=[r for r in rows if r[1]])

    def decisions(self) -> dict[str, Any]:
        t = self.t
        found = self.i.decisions
        rows = [
            [
                datetime.fromisoformat(str(d["at"])).astimezone(self.i.tz).strftime("%H:%M"),
                str(d.get("reason") or d.get("phase") or ""), self.unit(d.get("charge_w"), "W"),
                self.unit(d.get("battery_w"), "W"), self.unit(d.get("soc"), "%"),
            ]
            for d in found[-60:]
        ]
        text = [t["more"].format(n=60, all=len(found))] if len(found) > 60 else []
        return self.section(
            "decisions", title=t["decisions"].format(day=self.date(self.i.day)),
            head=[t["time"], t["reason"], t["limit"], t["battery_w"], t["soc"]], rows=rows, text=text,
        )

    def settings(self) -> dict[str, Any]:
        t = self.t
        names = _NAMES[self.lang]
        rows = [
            [
                self.stamp(datetime.fromisoformat(str(s["at"]))), names.get(s["key"], s["key"].replace("_", " ")),
                self.setting(s.get("old")), self.setting(s.get("new")),
            ]
            for s in self.i.settings
        ]
        return self.section("settings", head=[t["time"], t["setting"], t["old"], t["new"]], rows=rows)

    def day(self) -> dict[str, Any]:
        t, keys = self.t, ("pv", "house", "grid", "battery", "soc")
        used = [k for k in keys if any(self._on_day(h) for h in self.i.hours.get(k) or {})]
        hours = sorted({h for k in used for h in self.i.hours[k] if self._on_day(h)})
        rows = []
        for hour in hours:
            cells = []
            for key in used:
                value = self.i.hours[key].get(hour)
                cells.append("" if value is None else self.unit(value, "%") if key == "soc" else self.num(value))
            rows.append([hour.astimezone(self.i.tz).strftime("%H:%M"), *cells])
        head = [t["time"], *(t["soc" if k == "soc" else f"{k}_w"] for k in used)]
        return self.section(
            "day", title=t["day"].format(day=self.date(self.i.day)), head=head, rows=rows,
            text=[t["signs"]] if rows else [],
        )

    def _on_day(self, hour: datetime) -> bool:
        return hour.astimezone(self.i.tz).date() == self.i.day

    # -------------------------------------------------------------- Schreiben

    def findings(self, case: str) -> list[str]:
        i, t, out = self.i, self.t, []
        if case == "battery":
            # Packs können 100 % melden, während ihre Module gealtert sind: beides nennen.
            for items, one, many in ((i.packs, "f_pack", "f_packs"), (i.modules, "f_module", "f_modules")):
                health = [x["soh"] for x in items if x.get("soh") is not None]
                if health:
                    low, high = self.unit(min(health), "%", 1), self.unit(max(health), "%", 1)
                    out.append(t[one if low == high else many].format(low=low, high=high))
            temps = [p["tempMax"] for p in i.packs if p.get("tempMax") is not None]
            if temps:
                out.append(t["f_hot"].format(temp=self.unit(max(temps), "°C", 1)))
            if i.measured_kwh and i.capacity_kwh:
                out.append(t["f_capacity"].format(
                    measured=self.unit(i.measured_kwh, "kWh", 1), set=self.unit(i.capacity_kwh, "kWh", 1)
                ))
        elif case == "pv":
            months = self.months()
            old = sum(m[2] for m in months)
            if old > 0:
                percent = (sum(m[1] for m in months) / old - 1) * 100
                out.append(t["f_yield"].format(n=len(months), change=self.change(percent)))
        elif case == "grid":
            days = grid_events(list(i.device_log or []), i.tz)
            if days:
                out.append(t["f_grid"].format(n=len(days)))
        else:
            wanted, device = i.sent.get("wanted_w"), i.sent.get("device_w")
            if wanted is not None and device is not None:
                out.append(t["f_limits"].format(wanted=self.unit(wanted, "W"), device=self.unit(device, "W")))
            if i.sent.get("failures"):
                out.append(t["f_failures"].format(n=i.sent["failures"]))
        return out

    def notice(self, case: str) -> str:
        """Hinweis für den Nutzer. Er steht weder im Anschreiben noch auf der Druckseite oder im KI-Auftrag."""
        t, day = self.t, self.date(self.i.day)
        if case == "commands":
            return ""
        what = []
        for name in ("charge", "discharge"):
            spans = self.i.limits.get(name) or []
            if not spans:
                continue
            times = [
                t["span"].format(**{k: v.astimezone(self.i.tz).strftime("%H:%M") for k, v in zip("ab", span, strict=True)})
                for span in spans[:_MAX_SPANS]
            ]
            if len(spans) > _MAX_SPANS:
                times.append(t["n_more"])
            what.append(t[f"n_{name}"].format(times=", ".join(times)))
        out = [t["n_limited"].format(day=day, what=t["and"].join(what))] if what else []
        if not self.i.log_covers:
            out.append(t["n_gap"].format(day=day))
        return " ".join(out)

    def letter(self, case: str, note: str, findings: list[str]) -> str:
        t = self.t
        parts = [
            t["subject"].format(case=t[case]), t["hello"],
            f"{t['seen'].format(day=self.date(self.i.day))}\n{note.strip() or t['describe']}",
        ]
        if findings:
            parts.append("\n".join([t["facts"], *findings]))
        parts += [t["please"], "\n".join((t["serial"], t["owner"], t["phone"])), t["bye"]]
        return "\n\n".join(parts)


def build_case(inp: CaseInput, case: str, note: str, lang: str) -> dict[str, Any]:
    """Anschreiben und Belege. Jeder Abschnitt ist da, auch wenn Werte fehlen."""
    doc = _Doc(inp, lang)
    makers = {
        "plant": doc.plant, "packs": doc.packs, "aging": doc.aging, "energy": doc.energy, "yield": doc.yields,
        "events": doc.events, "commands": doc.commands, "decisions": doc.decisions, "settings": doc.settings,
        "day": doc.day,
    }
    findings = doc.findings(case)
    return {
        "case": case,
        "lang": doc.lang,
        "day": inp.day.isoformat(),
        "title": doc.t[case],
        "findings": findings,
        "notice": doc.notice(case),
        "letter": doc.letter(case, note[:MAX_NOTE], findings),
        # Vor diesem Absatz fügt das Panel übernommene Ursachen ein.
        "anchor": doc.t["please"],
        "sections": [makers[s]() for s in _SECTIONS[case]],
        "footer": doc.t["footer"].format(when=doc.stamp(inp.now)),
    }


def recent_settings(items: list[dict[str, Any]], day: date, tz: tzinfo) -> list[dict[str, Any]]:
    """Änderungen am Tag des Problems und in der Woche davor."""
    first = day - timedelta(days=_SETTING_DAYS)
    return [s for s in items if first <= datetime.fromisoformat(s["at"]).astimezone(tz).date() <= day]


# ------------------------------------------------------------------ Druckseite

_CSS = (
    "body{font:15px/1.5 system-ui,sans-serif;color:#111;background:#fff;max-width:820px;margin:0 auto;padding:24px}"
    "h1{font-size:22px}h2{font-size:17px;margin:28px 0 8px;break-after:avoid}"
    ".letter{white-space:pre-wrap;break-after:page}"
    "table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}"
    "th,td{text-align:left;vertical-align:top;padding:4px 10px 4px 0;border-bottom:1px solid #ccc;overflow-wrap:anywhere}"
    "tr{break-inside:avoid}thead{display:table-header-group}"
    ".source{margin:6px 0 0;font-size:12px;color:#444}"
    "footer{margin-top:28px;font-size:12px;color:#444}"
    "button{font:inherit;padding:10px 18px;margin-bottom:20px}"
    "@media print{button{display:none}body{padding:0;max-width:none}}"
)


def render_page(doc: Mapping[str, Any], letter: str, hide: set[str]) -> str:
    """Eigenständige Seite zum Drucken. Alle Inhalte werden maskiert."""
    t = _T[doc["lang"]]
    out = [
        f'<!DOCTYPE html><html lang="{doc["lang"]}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(t['page'])}: {escape(doc['title'])}</title><style>{_CSS}</style>"
        # Browser drucken die Adresse in die Kopfzeile. Sie enthält sonst den Namen der Integration.
        '<script>history.replaceState(null,"","/servicefall")</script></head><body>'
        f'<button type="button" onclick="window.print()">{escape(t["print"])}</button>'
        f'<div class="letter">{escape(letter[:MAX_LETTER])}</div><h1>{escape(doc["title"])}</h1>'
    ]
    for section in doc["sections"]:
        if section["id"] in hide:
            continue
        out.append(f"<section><h2>{escape(section['title'])}</h2>")
        if section["rows"]:
            out.append("<table>")
            if section["head"]:
                out.append("<thead><tr>" + "".join(f"<th>{escape(h)}</th>" for h in section["head"]) + "</tr></thead>")
            out.append("<tbody>")
            out += ["<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>" for row in section["rows"]]
            out.append("</tbody></table>")
        out += [f"<p>{escape(line)}</p>" for line in section["text"]]
        if section["source"]:
            out.append(f'<p class="source">{escape(section["source"])}</p>')
        out.append("</section>")
    out.append(f"<footer>{escape(doc['footer'])}</footer></body></html>")
    return "".join(out)


# ------------------------------------------------------------------------- KI

_AI_PROMPT = {
    "de": (
        "Formuliere die Beschreibung eines Problems an einer Photovoltaikanlage für den Installateur. "
        "Schreibe höflich, sachlich und in der Ich-Form, zwei bis fünf kurze Sätze, ohne Anrede und Gruß. "
        "Nutze nur die Angaben unten. Erfinde nichts, stelle keine Diagnose und behaupte keinen Defekt. "
        "Übernimm Zahlen unverändert und füge keine neuen hinzu.\n\nThema: {case}\n\nNotiz:\n{note}\n\nMesswerte:\n{facts}"
    ),
    "en": (
        "Write the description of a problem with a photovoltaic system for the installer. "
        "Be polite and factual, in the first person, two to five short sentences, without greeting or closing. "
        "Use only the information below. Do not invent anything, do not diagnose and do not claim a defect. "
        "Keep numbers unchanged and add no new ones.\n\nTopic: {case}\n\nNote:\n{note}\n\nReadings:\n{facts}"
    ),
}
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")


def ai_prompt(doc: Mapping[str, Any], note: str) -> str:
    """Der vollständige Auftrag. Genau dieser Text steht vorher im Panel."""
    return _AI_PROMPT[doc["lang"]].format(
        case=doc["title"], note=note.strip()[:MAX_NOTE], facts="\n".join(doc["findings"]) or "-"
    )


def ai_text(answer: Any, prompt: str) -> str | None:
    """Antwort säubern. ``None``, wenn sie leer ist oder Zahlen enthält, die nicht im Auftrag standen."""
    raw = answer.get("description") if isinstance(answer, dict) else None
    if not isinstance(raw, str):
        return None
    text = re.sub(r"\s+[–—]\s+", ", ", re.sub(r"\s+", " ", raw)).strip()
    if not text or len(text) > MAX_NOTE or not set(_NUMBER.findall(text)) <= set(_NUMBER.findall(prompt)):
        return None
    return text
