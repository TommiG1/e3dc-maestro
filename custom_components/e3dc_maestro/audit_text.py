"""Audit: fertige Sätze aus den Ergebnissen von ``audit.run_audit`` (de/en)."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime
from typing import Any

from .audit import MIN_GAIN_EUR, MIN_GAIN_KWH
from . import audit_text_more as more
from .audit_base import HOT_CELL, same_setting

AREAS = {
    "de": {"1": "Datenbasis", "2": "Anlagendaten", "3": "Notstrom und Reserven", "4": "Laden aus der Sonne"},
    "en": {"1": "Data", "2": "System data", "3": "Backup power and reserves", "4": "Charging from the sun"},
}

TITLES = {
    "de": {
        "1.1": "Pflichtsensoren", "1.2": "Energiebilanz", "1.3": "Tageszähler", "1.4": "PV-Zähler",
        "1.5": "Energiezähler", "1.6": "Verbraucher", "1.7": "Historie und Rechenmodell",
        "2.1": "Akkukapazität", "2.2": "Leistungsgrenzen", "2.3": "PV-Leistung", "2.4": "Einspeisegrenze",
        "2.5": "Standort", "3.1": "Preis der Reserve", "3.2": "Adaptive Reserve",
        "3.3": "Reserve aus dem Netz laden", "3.4": "Unwetterreserve", "3.5": "Netzstörungen",
        "3.6": "Vorbereitung auf Notstrom", "3.7": "Reserven untereinander", "4.1": "Ladeende",
        "4.2": "Notladung aus dem Netz", "4.3": "Tagesrampe und Korridor", "4.4": "Ladeverteilung",
        "4.5": "Abregelung", "4.6": "Platz am Morgen", "4.7": "Sonnenzeiten",
    },
    "en": {
        "1.1": "Required sensors", "1.2": "Energy balance", "1.3": "Daily counters", "1.4": "PV meter",
        "1.5": "Energy meters", "1.6": "Consumers", "1.7": "History and model",
        "2.1": "Battery capacity", "2.2": "Power limits", "2.3": "PV size", "2.4": "Feed-in limit",
        "2.5": "Location", "3.1": "Price of the reserve", "3.2": "Adaptive reserve",
        "3.3": "Charging the reserve from the grid", "3.4": "Storm reserve", "3.5": "Grid disturbances",
        "3.6": "Ready for backup power", "3.7": "Reserves among each other", "4.1": "Charge end",
        "4.2": "Emergency charging from the grid", "4.3": "Daily ramp and corridor", "4.4": "Charge spreading",
        "4.5": "Curtailment", "4.6": "Room in the morning", "4.7": "Sun times",
    },
}

_NAMES = {
    "de": {
        "soc_sensor": "Akkustand", "pv_power_sensor": "PV-Leistung", "house_power_sensor": "Hausverbrauch",
        "grid_power_sensor": "Netzleistung", "battery_power_sensor": "Akkuleistung",
        "pv": "PV", "house": "Hausverbrauch", "charge": "Akku geladen", "discharge": "Akku entladen",
        "sizing_pv_energy_sensor": "PV-Ertrag", "sizing_grid_import_energy_sensor": "Netzbezug",
        "sizing_grid_export_energy_sensor": "Einspeisung",
        "sizing_battery_charge_energy_sensor": "Akku geladen",
        "sizing_battery_discharge_energy_sensor": "Akku entladen",
        "max_charge_power": "Max. Ladeleistung", "inverter_power": "WR-Nennleistung",
        "grid_power_invert": "„Vorzeichen invertieren“ umschalten",
        "wallbox_included_in_house": "„Wallbox bereits im Hausverbrauchszähler enthalten“ umschalten",
        "additional_generation_sensor": "den Sensor für Zusatzerzeuger entfernen",
        "fixed_reserve_enabled": "Feste Notstromreserve", "seasonal_reserve_enabled": "Saisonale Notstromreserve",
        "adaptive_reserve_enabled": "Verbrauchsadaptive Reserve", "reserve_winter_percent": "Reserve Winter",
        "reserve_equinox_percent": "Reserve Sommer",
        "seasonal_grid_charge_enabled": "Saisonale Reserve aus dem Netz laden",
        "charge_target": "Ladeende SoC", "charge_threshold": "Ladeschwelle",
        "charge_ramp_disabled": "Tagesrampe aus", "fast_charge_floor_enabled": "Schnelllade-Boden",
        "lower_corridor_pause_enabled": "Korridor-Pause", "spreading_enabled": "Ladeverteilung",
        "two_tier_enabled": "Spät-Ladung", "curtailment_guard_enabled": "Abregelschutz",
        "morning_cap_enabled": "Morning-Cap", "morning_discharge_mode": "Vorentladungs-Modus",
        "astro_enabled": "Astro-Modus",
        "battery_capacity_kwh": "Nutzbare Akkukapazität", "feed_in_limit_percent": "Einspeisegrenze",
    },
    "en": {
        "soc_sensor": "battery level", "pv_power_sensor": "PV power", "house_power_sensor": "house consumption",
        "grid_power_sensor": "grid power", "battery_power_sensor": "battery power",
        "pv": "PV", "house": "house consumption", "charge": "battery charged", "discharge": "battery discharged",
        "sizing_pv_energy_sensor": "PV yield", "sizing_grid_import_energy_sensor": "grid imports",
        "sizing_grid_export_energy_sensor": "feed-in", "sizing_battery_charge_energy_sensor": "battery charged",
        "sizing_battery_discharge_energy_sensor": "battery discharged",
        "max_charge_power": "Max. charge power", "inverter_power": "Inverter rated power",
        "grid_power_invert": "toggle “Invert sign”",
        "wallbox_included_in_house": "toggle “Wallbox already included in house consumption meter”",
        "additional_generation_sensor": "remove the sensor for additional producers",
        "fixed_reserve_enabled": "Fixed backup reserve", "seasonal_reserve_enabled": "Seasonal backup reserve",
        "adaptive_reserve_enabled": "Consumption-adaptive reserve", "reserve_winter_percent": "Reserve winter",
        "reserve_equinox_percent": "Reserve summer",
        "seasonal_grid_charge_enabled": "Charge seasonal reserve from grid",
        "charge_target": "Charge end SoC", "charge_threshold": "Charge threshold",
        "charge_ramp_disabled": "Daily ramp off", "fast_charge_floor_enabled": "Fast charge floor",
        "lower_corridor_pause_enabled": "Corridor pause", "spreading_enabled": "Charge spreading",
        "two_tier_enabled": "Late charging", "curtailment_guard_enabled": "Curtailment guard",
        "morning_cap_enabled": "Morning-Cap", "morning_discharge_mode": "Pre-discharge mode",
        "astro_enabled": "Astro mode",
        "battery_capacity_kwh": "Usable battery capacity", "feed_in_limit_percent": "Feed-in limit",
    },
}

_PROBLEMS = {
    "de": {"missing": "liefert keinen Wert", "unit": "hat eine unerwartete Einheit", "stale": "wurde seit über einer Stunde nicht aktualisiert"},
    "en": {"missing": "has no value", "unit": "has an unexpected unit", "stale": "has not updated for more than an hour"},
}

# Schritte: Titel und Begründung
_STEPS = {
    "de": {
        "reserve_default": ("Notstromreserve auf 30 % im Winter und 15 % im Sommer senken", "Der Akku arbeitet dann, statt voll zu warten. Mach das nur, wenn dir die kürzere Notstromdauer reicht."),
        "reserve_grid_off": ("Reserve nur noch aus der Sonne füllen", "Der Akku lädt dann nicht mehr aus dem Netz nach. Nach trüben Tagen kann die Reserve niedriger sein als eingestellt."),
        "target_full": ("Ladeende SoC auf 100 % setzen", "Der Akku nimmt mittags mehr Sonne mit in den Abend. Hohe Ladestände altern den Akku etwas schneller."),
        "threshold_zero": ("Notladung aus dem Netz abschalten", "Dein E3DC schützt den Akku selbst vor Tiefentladung. Die Ladeschwelle holt bei dir vor allem Netzstrom."),
        "ramp_off": ("Tagesrampe ausschalten", "Der Akku nimmt die Sonne dann sofort auf und wartet nicht auf die Rampe."),
        "floor_on": ("Schnelllade-Boden einschalten", "Der untere Teil des Akkus füllt sich dann sofort mit voller Leistung."),
        "corridor_off": ("Korridor-Pause ausschalten", "Kleine Überschüsse landen dann im Akku statt im Netz."),
        "spreading_off": ("Ladeverteilung ausschalten", "Der Akku lädt dann, sobald Sonne da ist. An kurzen Tagen wird er so voller."),
        "spreading_on": ("Ladeverteilung mit Tagesrampe einschalten", "Dann bleibt mittags Platz im Akku, wenn deine Einspeisegrenze erreicht wird."),
        "late_on": ("Spät-Ladung einschalten", "Der Akku nutzt dann auch die Sonne am späten Nachmittag."),
        "late_off": ("Spät-Ladung ausschalten", "Sie bringt bei dir mehr Kosten als Nutzen."),
        "guard_on": ("Abregelschutz einschalten", "Er lädt den Akku genau dann, wenn sonst Sonne verloren ginge."),
        "guard_off": ("Abregelschutz ausschalten", "Er greift bei dir zu früh ein."),
        "morning_off": ("Morning-Cap ausschalten", "Der Deckel am Morgen kostet bei dir Ladung, ohne Abregelung zu verhindern."),
        "unload_off": ("Vorentladung am Morgen ausschalten", "Der entladene Strom fehlt dir später."),
        "astro_on": ("Astro-Modus einschalten", "Die Ladezeiten folgen dann der Sonne statt festen Uhrzeiten."),
        "astro_off": ("Astro-Modus ausschalten", "Feste Ladezeiten passen bei dir besser."),
    },
    "en": {
        "reserve_default": ("Lower the backup reserve to 30% in winter and 15% in summer", "The battery then works instead of waiting full. Only do this if the shorter backup time is enough for you."),
        "reserve_grid_off": ("Fill the reserve from the sun only", "The battery then no longer tops up from the grid. After dull days the reserve can be lower than configured."),
        "target_full": ("Set Charge end SoC to 100%", "The battery takes more sun into the evening. High charge levels age the battery a little faster."),
        "threshold_zero": ("Turn off emergency charging from the grid", "Your E3DC protects the battery from deep discharge itself. For you the charge threshold mainly draws grid power."),
        "ramp_off": ("Turn off the daily ramp", "The battery then takes the sun straight away and does not wait for the ramp."),
        "floor_on": ("Turn on the fast charge floor", "The lower part of the battery then fills at full power right away."),
        "corridor_off": ("Turn off the corridor pause", "Small surpluses then go to the battery instead of the grid."),
        "spreading_off": ("Turn off charge spreading", "The battery then charges as soon as there is sun. It gets fuller on short days."),
        "spreading_on": ("Turn on charge spreading with the daily ramp", "This keeps room in the battery at noon when you reach your feed-in limit."),
        "late_on": ("Turn on late charging", "The battery then also uses the late afternoon sun."),
        "late_off": ("Turn off late charging", "For you it costs more than it brings."),
        "guard_on": ("Turn on the curtailment guard", "It charges the battery exactly when sun would otherwise be lost."),
        "guard_off": ("Turn off the curtailment guard", "For you it steps in too early."),
        "morning_off": ("Turn off Morning-Cap", "The morning cap costs you charge without preventing curtailment."),
        "unload_off": ("Turn off the morning pre-discharge", "You miss the discharged power later."),
        "astro_on": ("Turn on Astro mode", "Charging times then follow the sun instead of fixed hours."),
        "astro_off": ("Turn off Astro mode", "Fixed charging times suit you better."),
    },
}

_T: dict[str, dict[str, str]] = {
    "de": {
        "per_year": "{v} pro Jahr", "in_days": "{v} in {days} Tagen", "grid_kwh": "{v} Netzstrom",
        "about": "rund {v}", "on": "an", "off": "aus", "and": " und ",
        "head_good": "Deine Einstellungen passen",
        "head_gain": "Mit {n} kannst du {gain} sparen",
        "one_step": "einem Schritt", "n_steps": "{n} Schritten",
        "sub_gain": "Maestro hat deine Anlage mit {days} gemessenen Tagen durchgerechnet, einmal mit den heutigen Einstellungen und einmal mit jeder Änderung.",
        "sub_good": "Maestro hat {days} gemessene Tage mit deinen und mit veränderten Einstellungen durchgerechnet. Keine Änderung bringt einen spürbaren Vorteil.",
        "sub_short": "Für eine Rechnung in Euro fehlen noch Messwerte. Die übrigen Prüfungen sind fertig.",
        "head_short": "Der erste Teil deines Audits ist fertig",
        "head_off": "Deine Messwerte brauchen zuerst einen Blick",
        "sub_off": "Die Simulation trifft deinen echten Netzbezug nicht gut genug. Deshalb nennt Maestro hier keine Ersparnis.",
        "no_euro": "Bei deinem Tarif fehlen gespeicherte Preise. Maestro rechnet deshalb in Kilowattstunden Netzstrom.",
        "control_off": "Die Regelung ist gerade ausgeschaltet. Das Audit rechnet so, als wäre sie an.",
        "counter_previous_year": "Gegenprobe mit dem Jahr davor: {v}.",
        "counter_efficiency": "Die Gegenprobe mit höheren Akkuverlusten bestätigt das: {v}.",
        "counter_plain": "Die Gegenprobe bestätigt das.",
        "method": "Grundlage sind deine stündlichen Messwerte aus Home Assistant und dieselbe Regellogik, die deinen Akku steuert. Je Umladung rechnet Maestro mit {eff} Wirkungsgrad{eff_src}. In der Jahresrechnung fehlen der Preisplan, die Prognosen von damals und die Steuerung von Auto und Wärmepumpe. Diese Bereiche prüft das Audit mit deinen Messwerten. Die Zahlen zeigen, was mit dem Wetter und Verbrauch dieses Zeitraums passiert wäre. Sie sind keine Garantie.",
        "eff_measured": ", gemessen an deinem Akku",
        "sensors_ok": "Alle {count} Pflichtsensoren liefern aktuelle Werte in der richtigen Einheit.",
        "sensors_bad": "Bitte prüfen: {list}.",
        "no_statistics": "Dafür fehlen Langzeitwerte der Sensoren in Home Assistant.",
        "balance_ok": "In {share} der Stunden passen Erzeugung, Verbrauch, Netz und Akku zusammen.",
        "balance_fix": "Nur in {share} der Stunden passen die Werte zusammen. Besser wird es, wenn du folgendes tust: {fix}. Dann wären es {better}.",
        "balance_open": "Nur in {share} der Stunden passen Erzeugung, Verbrauch, Netz und Akku zusammen. Prüfe, ob ein Zähler eine Wallbox oder einen Zusatzerzeuger doppelt oder gar nicht erfasst.",
        "counters_ok": "Die Tageszähler passen zu den gemessenen Leistungen der letzten 30 Tage.",
        "counters_off": "Tageszähler und Leistungsmessung weichen in den letzten 30 Tagen voneinander ab: {list}.",
        "counter_item": "{name} {counted} laut Zähler, {measured} aus der Leistung",
        "pv_double": "Der PV-Zähler liegt {extra} über dem, was Haus, Akku und Einspeisung aufgenommen haben. Vermutlich zählt ein Zusatzerzeuger doppelt.",
        "pv_unchecked": "Ob ein Erzeuger doppelt zählt, sieht Maestro erst mit einem eigenen Energiezähler für den Hausverbrauch.",
        "additional_none": "Der PV-Ertrag passt zu den übrigen Zählern. Ein Zusatzerzeuger ist nicht eingetragen.",
        "additional_no_total": "Für deinen Zusatzerzeuger fehlt der Gesamtzähler. Damit wird der Tagesertrag genauer.",
        "additional_ok": "Dein Zusatzerzeuger ist erfasst und wird nicht doppelt gezählt.",
        "meters_missing": "Diese Energiezähler fehlen: {list}. Ohne sie kann Maestro kein Jahr nachrechnen.",
        "meters_empty": "Die Energiezähler sind eingetragen, liefern aber keine vollständigen Tage.",
        "meters_gaps": "Auf {span} Tage kommen {gaps} mit Lücken. Diese Tage lässt die Rechnung aus.",
        "meters_ok": "Alle Energiezähler sind gesetzt und liefern lückenlose Tage.",
        "consumers_none": "Dein Haus braucht im Schnitt {day_kwh} am Tag, nachts läuft eine Dauerlast von {base_w}. Bisher ist kein einzelner Verbraucher eingetragen. Mit eigenen Messwerten siehst du, wohin der Strom geht.",
        "consumers_share": "Eingetragene Verbraucher: {count}. {rest} des Hausverbrauchs sind noch keinem Gerät zugeordnet. Nachts läuft eine Dauerlast von {base_w}.",
        "history_short": "Es liegen {days} vollständige Tage vor. Ab {needed} Tagen rechnet Maestro deine Einstellungen durch, ab rund elf Monaten für ein ganzes Jahr.",
        "model_ok": "{days} Tage nachgerechnet. Dein echter Netzbezug liegt im Bereich, den die Simulation vorhersagt.",
        "model_off": "Der echte Netzbezug liegt {fit} außerhalb dessen, was die Simulation für möglich hält. Meist stimmt dann ein Energiezähler nicht.",
        "settings_moved": "Die Simulation passt zu deinen Messwerten. Mit den heutigen Einstellungen hättest du aber {model} aus dem Netz gebraucht, gemessen wurden {real}. Die Einstellungen standen im Lauf der Zeit also anders.",
        "capacity_unknown": "Eingestellt sind {configured}. Eine Messung liegt noch nicht vor, sie entsteht nebenbei aus großen Lade- und Entladehüben.",
        "capacity_ok": "Eingestellt sind {configured}, gemessen {measured}. Das passt.",
        "capacity_off": "Eingestellt sind {configured}, gemessen {measured}. Trage den gemessenen Wert ein, dann stimmen Reserve, Ladeplanung und Prognose.",
        "device_unknown": "Dein E3DC meldet keine Leistungsgrenzen. Ein Vergleich ist deshalb nicht möglich.",
        "min_charge_high": "Die kleinste Ladeleistung steht auf {own}. Kleinere Überschüsse gehen damit ins Netz statt in den Akku.",
        "limits_off": "Einstellung und Gerät weichen ab: {list}. Ist das nicht gewollt, übernimm den Wert des Geräts.",
        "limit_item": "{name} {own}, Gerät {device}",
        "limits_ok": "Lade- und Wechselrichterleistung passen zu den Angaben des Geräts.",
        "kwp_low": "Eingestellt sind {own}, gemessen wurden im Stundenmittel schon {peak}. Der Wert ist zu klein, damit stimmen Einspeisegrenze und Prognose nicht.",
        "kwp_device": "Eingestellt sind {own}, dein E3DC nennt {device}. Wenn weitere Module angeschlossen sind, ist das in Ordnung.",
        "kwp_ok": "Eingestellt sind {own}. Das passt zu Gerät und gemessenem Ertrag.",
        "kwp_unknown": "Für einen Vergleich der {own} fehlen Geräteangabe und Messwerte.",
        "limit_exceeded": "Laut Einstellung sind höchstens {limit} Einspeisung erlaubt, gemessen wurden im Stundenmittel schon {peak}. Prüfe Einspeisegrenze und PV-Leistung.",
        "limit_device": "In Maestro stehen {own} Einspeisegrenze, im E3DC {device}. Beide Werte sollten gleich sein.",
        "limit_ok": "Bis zu {limit} dürfen ins Netz. Die höchste gemessene Stunde lag bei {peak}.",
        "location_unknown": "In Home Assistant ist kein Standort hinterlegt.",
        "location_off": "Der Standort in Maestro passt nicht zu deinem Zuhause in Home Assistant. Damit stimmen Sonnenzeiten und saisonale Reserve nicht.",
        "location_ok": "Der Standort passt, die Sonnenzeiten stimmen.",
        "reserve_none": "Du hältst keine Reserve vor. Bei einem Netzausfall hast du nur, was gerade im Akku ist. Unten siehst du, was eine Reserve kosten würde.",
        "reserve_price": "Deine Reserve von {level} kostet {price}. Im Winter überbrückt sie {hours} mit deinem mittleren Verbrauch.{alt}",
        "reserve_alt": " Mit 30 % im Winter und 15 % im Sommer wären es noch {default_hours}, dafür sparst du {gain}.",
        "between": "{low} bis {high}",
        "model_untrusted": "Nicht berechnet, weil die Simulation nicht zu deinen Zählern passt.",
        "need_history": "Dafür braucht Maestro mehr gemessene Tage.",
        "adaptive_off": "Die verbrauchsadaptive Reserve ist aus oder kommt nicht zum Zug.",
        "adaptive_stuck": "Die adaptive Reserve stand an {share} der Tage fest auf {soc}. Sie passt sich nicht an, sondern wirkt wie eine feste Reserve. Eine saisonale Reserve ist hier ehrlicher und lässt sich gezielt einstellen.",
        "adaptive_moves": "Die adaptive Reserve bewegt sich zwischen {low} und {high} und folgt deinem Verbrauch.",
        "reserve_grid_none": "Ohne Reserve gibt es hier nichts nachzuladen.",
        "reserve_grid_sun": "Deine Reserve füllt sich nur aus der Sonne. Das kostet keinen Netzstrom.",
        "reserve_grid_on": "Fällt der Akku unter die Reserve, lädt Maestro bis {hold} aus dem Netz nach. {sim}{booked}",
        "sim_kwh": "In der Simulation sind das {v}.", "sim_none": "In der Simulation kommt das nicht vor.",
        "booked": " Wirklich gebucht wurden zuletzt {v}.",
        "storm_available": "Deine Unwetterwarnung ist eingerichtet, die Unwetterreserve aber aus. Eingeschaltet hält Maestro bei Warnungen {soc} vor.",
        "storm_off": "Die Unwetterreserve ist aus.",
        "storm_no_sensor": "Die Unwetterreserve ist an, der Warnsensor liefert aber nichts. So greift sie nie.",
        "storm_no_effect": "Die Unwetterreserve steht auf {soc}, deine normale Reserve liegt schon bei {reserve}. Sie hat deshalb keine Wirkung.",
        "storm_hold_only": "Bei einer Warnung hält Maestro {soc} vor, füllt aber nicht aus dem Netz auf. Im Winter kann der Akku trotz Warnung leer sein.",
        "storm_ok": "Ab {hours} vor einem Unwetter hält Maestro {soc} vor und lädt dafür auch aus dem Netz.",
        "log_missing": "Das Geräteprotokoll ist in Home Assistant nicht verfügbar.",
        "log_quiet": "Im Geräteprotokoll steht keine Störung auf allen drei Phasen.",
        "log_events": "Dein E3DC hat Unterspannung auf allen drei Phasen gemeldet, zuletzt am {days}. Das kann ein kurzer Netzausfall gewesen sein. Betroffene Tage im Protokoll: {n}.{hours}",
        "log_hours": " Deine Reserve hätte im Winter {hours} gereicht.",
        "no_emergency_power": "Dein E3DC meldet keinen Notstromstatus.",
        "outage_no_target": "Bei einem Netzausfall schickt Maestro dir noch keine Nachricht. Trage dein Handy als Empfänger ein.",
        "outage_loads_on": "Bei einem Ausfall dürfen Wallbox und Wärmepumpe nach {minutes} wieder laufen. Sie leeren den Akku deutlich schneller.",
        "outage_ok": "Bei einem Ausfall bekommst du eine Nachricht, Wallbox und Wärmepumpe bleiben aus.",
        "reserve_fixed_wins": "Feste und saisonale Reserve sind beide an. Es gilt nur die feste mit {soc}. Schalte die andere aus, damit klar ist, was wirkt.",
        "adaptive_idle": "Die adaptive Reserve ist an, wirkt aber nur zusammen mit der saisonalen Reserve. Die ist aus.",
        "reserve_above_target": "Die Reserve steigt bis {reserve}, geladen wird aber nur bis {target}. Dein Akku gibt an solchen Tagen nichts mehr ab.",
        "device_reserve": "Im E3DC selbst ist ebenfalls eine Notstromreserve an. Es gilt immer die höhere von beiden.",
        "reserve_clean": "Die Reserven widersprechen sich nicht.",
        "charge_target": "Geladen wird bis {target}. An {full_share} der Tage wird der Akku in der Simulation voll.",
        "charge_4.2_off": "Maestro lädt nicht aus dem Netz, wenn der Akku leer wird.",
        "charge_4.2_on": "Unter {threshold} lädt Maestro aus dem Netz, in der Simulation {kwh}.",
        "charge_4.3_off": "Die Tagesrampe ist aus. Der Akku nimmt jeden Überschuss sofort auf, durch Bremsen geht nichts verloren.",
        "charge_4.5": "Durch deine Einspeisegrenze gehen in der Simulation {kwh} Sonnenstrom verloren.",
        "charge_4.5_none": "Du kommst deiner Einspeisegrenze nicht nahe. Es geht kein Sonnenstrom verloren.",
        "charge_4.6_off": "Morning-Cap und Vorentladung sind aus. Das passt, solange deine Einspeisegrenze selten erreicht wird.",
        "effect_gain": "„{name}“ bringt {v}.", "effect_loss": "„{name}“ würde {v} kosten.",
        "effect_none": "„{name}“ macht keinen spürbaren Unterschied.",
    },
    "en": {
        "per_year": "{v} per year", "in_days": "{v} in {days} days", "grid_kwh": "{v} of grid power",
        "about": "about {v}", "on": "on", "off": "off", "and": " and ",
        "head_good": "Your settings fit",
        "head_gain": "With {n} you can save {gain}",
        "one_step": "one step", "n_steps": "{n} steps",
        "sub_gain": "Maestro recalculated your system over {days} measured days, once with today's settings and once with each change.",
        "sub_good": "Maestro recalculated {days} measured days with your settings and with changed ones. No change brings a noticeable benefit.",
        "sub_short": "There are not enough readings yet for a calculation in euros. The other checks are done.",
        "head_short": "The first part of your audit is ready",
        "head_off": "Your readings need a look first",
        "sub_off": "The simulation does not match your real grid imports well enough. That is why Maestro shows no savings here.",
        "no_euro": "There are no stored prices for your tariff. Maestro therefore calculates in kilowatt hours of grid power.",
        "control_off": "Control is switched off right now. The audit calculates as if it were on.",
        "counter_previous_year": "Cross-check with the year before: {v}.",
        "counter_efficiency": "The cross-check with higher battery losses confirms this: {v}.",
        "counter_plain": "The cross-check confirms this.",
        "method": "This is based on your hourly readings from Home Assistant and the same rules that control your battery. Maestro assumes {eff} round-trip efficiency{eff_src}. The yearly calculation leaves out the price plan, past forecasts and the control of car and heat pump. The audit checks those areas with your readings. The figures show what would have happened with the weather and consumption of this period. They are not a guarantee.",
        "eff_measured": ", measured on your battery",
        "sensors_ok": "All {count} required sensors deliver current values in the right unit.",
        "sensors_bad": "Please check: {list}.",
        "no_statistics": "Home Assistant has no long-term values of these sensors.",
        "balance_ok": "Production, consumption, grid and battery add up in {share} of the hours.",
        "balance_fix": "The values add up in only {share} of the hours. It gets better if you do this: {fix}. That would make it {better}.",
        "balance_open": "Production, consumption, grid and battery add up in only {share} of the hours. Check whether a meter counts a wallbox or an additional producer twice or not at all.",
        "counters_ok": "The daily counters match the measured power of the last 30 days.",
        "counters_off": "Daily counters and power readings differ over the last 30 days: {list}.",
        "counter_item": "{name} {counted} by counter, {measured} from power",
        "pv_double": "The PV meter is {extra} above what house, battery and feed-in took. An additional producer is probably counted twice.",
        "pv_unchecked": "Maestro can only see whether a producer is counted twice with a separate energy meter for the house.",
        "additional_none": "The PV yield matches the other meters. No additional producer is set.",
        "additional_no_total": "Your additional producer has no total counter. With one, the daily yield gets more accurate.",
        "additional_ok": "Your additional producer is covered and not counted twice.",
        "meters_missing": "These energy meters are missing: {list}. Without them Maestro cannot recalculate a year.",
        "meters_empty": "The energy meters are set but deliver no complete days.",
        "meters_gaps": "{gaps} of {span} days have gaps. The calculation skips them.",
        "meters_ok": "All energy meters are set and deliver complete days.",
        "consumers_none": "Your house uses {day_kwh} a day on average, with a constant load of {base_w} at night. No single consumer is set yet. With their own readings you see where the power goes.",
        "consumers_share": "Consumers set: {count}. {rest} of the house consumption is not assigned to a device yet. The constant load at night is {base_w}.",
        "history_short": "There are {days} complete days. From {needed} days on Maestro recalculates your settings, from about eleven months on for a full year.",
        "model_ok": "{days} days recalculated. Your real grid imports are within the range the simulation predicts.",
        "model_off": "Your real grid imports are {fit} outside what the simulation considers possible. Usually an energy meter is wrong then.",
        "settings_moved": "The simulation matches your readings. With today's settings, however, you would have needed {model} from the grid, measured were {real}. So your settings were different over time.",
        "capacity_unknown": "Configured: {configured}. There is no measurement yet, it builds up from large charge and discharge swings.",
        "capacity_ok": "Configured: {configured}, measured: {measured}. That fits.",
        "capacity_off": "Configured: {configured}, measured: {measured}. Enter the measured value so that reserve, charge planning and forecast are right.",
        "device_unknown": "Your E3DC reports no power limits, so there is nothing to compare.",
        "min_charge_high": "The minimum charge power is {own}. Smaller surpluses go to the grid instead of the battery.",
        "limits_off": "Setting and device differ: {list}. If that is not on purpose, use the value of the device.",
        "limit_item": "{name} {own}, device {device}",
        "limits_ok": "Charge and inverter power match the device.",
        "kwp_low": "Configured: {own}, but the hourly average already reached {peak}. The value is too small, so feed-in limit and forecast are off.",
        "kwp_device": "Configured: {own}, your E3DC says {device}. That is fine if more modules are connected.",
        "kwp_ok": "Configured: {own}. That matches the device and the measured yield.",
        "kwp_unknown": "There is neither device data nor readings to compare {own} with.",
        "limit_exceeded": "The setting allows {limit} of feed-in at most, but the hourly average already reached {peak}. Check feed-in limit and PV size.",
        "limit_device": "Maestro uses a feed-in limit of {own}, the E3DC {device}. Both should be the same.",
        "limit_ok": "Up to {limit} may go to the grid. The highest measured hour was {peak}.",
        "location_unknown": "Home Assistant has no location set.",
        "location_off": "The location in Maestro does not match your home in Home Assistant. Sun times and seasonal reserve are off.",
        "location_ok": "The location fits, sun times are right.",
        "reserve_none": "You keep no reserve. In a power cut you only have what is in the battery at that moment. Below you see what a reserve would cost.",
        "reserve_price": "Your reserve of {level} costs {price}. In winter it lasts {hours} at your average consumption.{alt}",
        "reserve_alt": " With 30% in winter and 15% in summer it would still be {default_hours}, and you save {gain}.",
        "between": "{low} to {high}",
        "model_untrusted": "Not calculated because the simulation does not match your meters.",
        "need_history": "Maestro needs more measured days for this.",
        "adaptive_off": "The consumption-adaptive reserve is off or not in use.",
        "adaptive_stuck": "The adaptive reserve was stuck at {soc} on {share} of the days. It does not adapt but acts like a fixed reserve. A seasonal reserve is more honest here and easier to set.",
        "adaptive_moves": "The adaptive reserve moves between {low} and {high} and follows your consumption.",
        "reserve_grid_none": "Without a reserve there is nothing to top up.",
        "reserve_grid_sun": "Your reserve only fills from the sun. That costs no grid power.",
        "reserve_grid_on": "If the battery drops below the reserve, Maestro tops it up to {hold} from the grid. {sim}{booked}",
        "sim_kwh": "In the simulation that is {v}.", "sim_none": "In the simulation this does not happen.",
        "booked": " Recently booked: {v}.",
        "storm_available": "Your storm warning is set up but the storm reserve is off. When on, Maestro keeps {soc} during warnings.",
        "storm_off": "The storm reserve is off.",
        "storm_no_sensor": "The storm reserve is on, but the warning sensor delivers nothing. It will never trigger.",
        "storm_no_effect": "The storm reserve is {soc}, your normal reserve is already {reserve}. So it has no effect.",
        "storm_hold_only": "During a warning Maestro keeps {soc} but does not fill up from the grid. In winter the battery can be empty despite the warning.",
        "storm_ok": "From {hours} before a storm Maestro keeps {soc} and also charges from the grid for it.",
        "log_missing": "The device log is not available in Home Assistant.",
        "log_quiet": "The device log shows no disturbance on all three phases.",
        "log_events": "Your E3DC reported low voltage on all three phases, most recently on {days}. That may have been a short power cut. Days affected in the log: {n}.{hours}",
        "log_hours": " Your reserve would have lasted {hours} in winter.",
        "no_emergency_power": "Your E3DC reports no backup power status.",
        "outage_no_target": "Maestro does not message you in a power cut yet. Add your phone as a recipient.",
        "outage_loads_on": "In a power cut, wallbox and heat pump may run again after {minutes}. They drain the battery much faster.",
        "outage_ok": "In a power cut you get a message, and wallbox and heat pump stay off.",
        "reserve_fixed_wins": "Fixed and seasonal reserve are both on. Only the fixed one with {soc} counts. Turn the other off so it is clear what applies.",
        "adaptive_idle": "The adaptive reserve is on but only works together with the seasonal reserve, which is off.",
        "reserve_above_target": "The reserve goes up to {reserve}, but charging stops at {target}. On such days your battery gives nothing back.",
        "device_reserve": "The E3DC itself also has a backup reserve switched on. The higher of the two always applies.",
        "reserve_clean": "The reserves do not contradict each other.",
        "charge_target": "Charging goes up to {target}. In the simulation the battery gets full on {full_share} of the days.",
        "charge_4.2_off": "Maestro does not charge from the grid when the battery runs empty.",
        "charge_4.2_on": "Below {threshold} Maestro charges from the grid, {kwh} in the simulation.",
        "charge_4.3_off": "The daily ramp is off. The battery takes every surplus right away, nothing is lost by holding back.",
        "charge_4.5": "Your feed-in limit costs {kwh} of solar power in the simulation.",
        "charge_4.5_none": "You do not get close to your feed-in limit. No solar power is lost.",
        "charge_4.6_off": "Morning-Cap and pre-discharge are off. That fits as long as you rarely reach your feed-in limit.",
        "effect_gain": "“{name}” brings {v}.", "effect_loss": "“{name}” would cost {v}.",
        "effect_none": "“{name}” makes no noticeable difference.",
    },
}

# Einheit je Einstellung, sonst Prozent. ":" steht für eine Uhrzeit.
_UNITS = {
    "battery_capacity_kwh": "kWh", "max_charge_power": "W", "inverter_power": "W", "min_charge_power": "W",
}

# Die Bereiche 5 bis 11 stehen in ``audit_text_more``.
for _lang in ("de", "en"):
    AREAS[_lang] |= more.AREAS[_lang]
    TITLES[_lang] |= more.TITLES[_lang]
    _NAMES[_lang] |= more.NAMES[_lang]
    _STEPS[_lang] |= more.STEPS[_lang]
    _T[_lang] |= more.T[_lang]
_UNITS |= more.UNITS

_PCT = frozenset({
    "share", "better", "extra", "rest", "fit", "soc", "low", "high", "hold", "reserve",
    "target", "threshold", "full_share",
})


class _Text:
    """Baut Sätze für ein Ergebnis in einer Sprache."""

    def __init__(self, result: Mapping[str, Any], lang: str, current: Callable[[str], Any]) -> None:
        self.current = current
        self.lang = lang if lang in _T else "de"
        self.t = _T[self.lang]
        self.result = result
        self.euro = bool(result.get("euro"))

    def num(self, value: float, digits: int = 0) -> str:
        text = f"{value:,.{digits}f}"
        return text.translate(str.maketrans(",.", ".,")) if self.lang == "de" else text

    def pct(self, value: float) -> str:
        return f"{self.num(value)} %" if self.lang == "de" else f"{self.num(value)}%"

    def kwh(self, value: float) -> str:
        return f"{self.num(value, 1 if abs(value) < 20 else 0)} kWh"

    def watt(self, value: float) -> str:
        return f"{self.num(round(value, -1))} W"

    def hours(self, value: float) -> str:
        unit = ("Stunde" if round(value) == 1 else "Stunden") if self.lang == "de" else (
            "hour" if round(value) == 1 else "hours"
        )
        return self.t["about"].format(v=f"{self.num(value)} {unit}")

    def span(self, text: str) -> str:
        if self.result.get("full_year"):
            return self.t["per_year"].format(v=text)
        return self.t["in_days"].format(v=text, days=self.result["days"])

    def effect(self, eur: float | None, kwh: float) -> str:
        """Betrag je Zeitraum, in Euro oder ohne Preise in Netzstrom."""
        if self.euro and eur is not None:
            amount = f"{self.num(abs(eur))} €"
        else:
            amount = self.t["grid_kwh"].format(v=self.kwh(abs(kwh)))
        return self.t["about"].format(v=self.span(amount))

    def noticeable(self, eur: float, kwh: float) -> bool:
        return abs(eur) >= MIN_GAIN_EUR if self.euro else abs(kwh) >= MIN_GAIN_KWH

    def value(self, key: str, value: Any) -> str:
        """Eine Einstellung so, wie sie eingetragen wird."""
        if isinstance(value, bool):
            return self.t["on" if value else "off"]
        if value is None:
            return self.t["off"]
        if isinstance(value, (int, float)):
            unit = _UNITS.get(key, "%")
            if unit == "%":
                return self.pct(value)
            if unit == ":":
                return f"{int(value):02d}:{round(value % 1 * 60):02d}"
            digits = 0 if value == round(value) else 3 if unit == "€/kWh" else 1
            return f"{self.num(value, digits)} {unit}".strip()
        if key == "grid_charge_strategy":
            return more.STRATEGIES[self.lang].get(value, str(value))
        return self.t["off"] if value == "off" else str(value)

    def changes(self, wanted: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Neue Werte neben den heutigen. ``now`` geht zum Abgleich ans Übernehmen zurück."""
        return [
            {
                "key": k,
                "label": _NAMES[self.lang].get(k, k),
                "value": self.value(k, val),
                "before": self.value(k, now),
                "now": now,
                "done": same_setting(now, val),
            }
            for k, val in wanted.items()
            for now in (self.current(k),)
        ]

    def day(self, iso: str) -> str:
        d = date.fromisoformat(iso)
        return f"{d.day}.{d.month}.{d.year}" if self.lang == "de" else f"{d:%B} {d.day}, {d.year}"

    def check(self, item: Mapping[str, Any]) -> str:
        code, v, t, names = item["code"], dict(item["values"]), self.t, _NAMES[self.lang]
        if code == "charge":
            return self._charge(item["id"], v)
        if int(item["id"].split(".")[0]) >= 5:
            return self._more(code, v)
        fmt: dict[str, Any] = {k: self.pct(x) if k in _PCT and not isinstance(x, str) else x for k, x in v.items()}
        for key in ("configured", "measured", "day_kwh", "real", "model"):
            if isinstance(v.get(key), (int, float)):
                fmt[key] = self.kwh(v[key])
        if "base_w" in v:
            fmt["base_w"] = self.watt(v["base_w"])
        if "days" in v and isinstance(v["days"], list):
            fmt["n"] = len(v["days"])
            fmt["days"] = self.day(v["days"][-1])
            fmt["hours"] = t["log_hours"].format(hours=self.hours(v["hours"])) if v.get("hours") else ""
        elif isinstance(v.get("hours"), (int, float)):
            fmt["hours"] = self.hours(v["hours"])
        if code == "sensors_bad":
            fmt["list"] = ", ".join(f"{names[k]} {_PROBLEMS[self.lang][p]}" for k, p in v["problems"])
        elif code == "balance_fix":
            fmt["fix"] = names[v["key"]]
        elif code == "counters_off":
            fmt["list"] = ", ".join(
                t["counter_item"].format(name=names[n], counted=self.kwh(c), measured=self.kwh(m))
                for n, c, m in v["off"]
            )
        elif code == "meters_missing":
            fmt["list"] = ", ".join(names[k] for k in v["missing"])
        elif code == "limits_off":
            fmt["list"] = ", ".join(
                t["limit_item"].format(name=names[k], own=self.watt(own), device=self.watt(dev))
                for k, own, dev in v["off"]
            )
        elif code == "min_charge_high":
            fmt["own"] = self.watt(v["own"])
        elif code.startswith("kwp_"):
            fmt["own"] = f"{self.num(v['own'], 1)} kWp"
            fmt["device"] = f"{self.num(v.get('device') or 0.0, 1)} kWp"
            fmt["peak"] = f"{self.num(v.get('peak') or 0.0, 1)} kW"
        elif code == "limit_device":
            fmt |= {"own": self.pct(v["own"]), "device": self.pct(v["device"])}
        elif code in ("limit_ok", "limit_exceeded"):
            fmt |= {k: f"{self.num(v[k], 1)} kW" for k in ("limit", "peak")}
        elif code == "outage_loads_on":
            fmt["minutes"] = f"{self.num(v['minutes'])} {'Minuten' if self.lang == 'de' else 'minutes'}"
        elif code == "reserve_grid_on":
            fmt["sim"] = t["sim_kwh"].format(v=self.span(self.kwh(v["kwh"]))) if v["kwh"] >= 1 else t["sim_none"]
            fmt["booked"] = t["booked"].format(v=self.kwh(v["booked"])) if v["booked"] >= 1 else ""
        elif code == "reserve_price":
            low, high = fmt["low"], fmt["high"]
            fmt["level"] = high if low == high else t["between"].format(low=low, high=high)
            fmt["price"] = self.effect(v["price"], v["price_kwh"])
            better = (v["gain"] if self.euro else v["gain_kwh"]) > 0 and self.noticeable(v["gain"], v["gain_kwh"])
            fmt["alt"] = (
                t["reserve_alt"].format(
                    default_hours=self.hours(v["default_hours"]), gain=self.effect(v["gain"], v["gain_kwh"])
                )
                if better
                else ""
            )
        text = t[code].format(**fmt)
        return f"{text} {self._storm(v)}".strip() if item["id"] == "3.4" else text

    def _storm(self, v: Mapping[str, Any]) -> str:
        """Frühere Warnungen und Preis eines Warntags, soweit bekannt."""
        t, parts = self.t, []
        if v.get("seen_days"):
            code = "storm_seen" if v["warnings"] else "storm_seen_none"
            parts.append(t[code].format(warnings=v["warnings"], seen_days=v["seen_days"]))
            if v["warnings"] and v.get("start_soc") is not None:
                parts.append(t["storm_seen_soc"].format(start_soc=self.pct(v["start_soc"])))
        if (v.get("day_eur") or 0) >= 0.05:
            parts.append(t["storm_day"].format(v=self.eur(v["day_eur"])))
        return " ".join(parts)

    def eur(self, value: float) -> str:
        return f"{self.num(value, 2 if abs(value) < 10 else 0)} €"

    def _unit(self, key: str, value: Any) -> Any:
        """Wert nach der Endung seines Namens formatieren."""
        if key == "names_list":
            return ", ".join(_NAMES[self.lang][k] for k in value)
        if key == "zones":
            return ", ".join(z.upper() for z in value)
        if not isinstance(value, (int, float)):
            return value
        unit = key.rsplit("_", 1)[-1]
        if unit == "points":
            return self.num(abs(value), 1)
        formats: dict[str, Callable[[float], str]] = {
            "pct": self.pct, "kwh": self.kwh, "eur": self.eur, "w": self.watt, "h": self.hours, "n": self.num,
            "ct": lambda x: f"{self.num(x * 100, 1)} ct/kWh",
            "cent": lambda x: f"{self.num(x * 100, 1)} ct",
            "temp": lambda x: f"{self.num(x)} °C",
            "ykwh": lambda x: self.span(self.kwh(x)),
            "yeur": lambda x: self.span(self.eur(x)),
        }
        return formats[unit](value) if unit in formats else value

    def _more(self, code: str, v: Mapping[str, Any]) -> str:
        t = self.t
        fmt = {k: self._unit(k, x) for k, x in v.items()}
        if code == "stages":
            phases = more.PHASES[self.lang]
            fmt["top"] = ", ".join(f"{phases[ph]} {self.pct(share)}" for ph, share in v["top"])
        elif code == "care_limit":
            fmt["price"] = self.effect(v["gain"], v["gain_kwh"])
            better = (v["gain"] if self.euro else v["gain_kwh"]) > 0
            if not better or not self.noticeable(v["gain"], v["gain_kwh"]):
                code = "care_limit_free"
        elif code == "soh_ok" and fmt["worst_pct"] == fmt["best_pct"]:
            code = "soh_even"
        elif code == "sizing_pays":
            parts = [f"{self.num(v[k])} {t[k]}" for k in ("battery_n", "pv_n") if v[k]]
            fmt["what"] = t["and"].join(parts)
        parts = [t[code].format(**fmt)]
        if code == "stages" and v["never"]:
            parts.append(t["stages_never"].format(never=", ".join(_NAMES[self.lang][k] for k in v["never"])))
        elif code in ("soh_ok", "soh_even", "soh_spread"):
            parts += [t[c].format(**fmt) for c, k in (("soh_rate", "loss_points"), ("soh_eta", "eta")) if v.get(k)]
        elif code == "soc_time" and v.get("warm_temp") is not None:
            even = fmt["cold_temp"] == fmt["warm_temp"]
            parts.append(t["soc_temp_even" if even else "soc_temp"].format(**fmt))
            if v["warm_temp"] >= HOT_CELL:
                parts.append(t["soc_hot"])
        elif code == "base_load" and abs(v.get("change_points") or 0) >= 5:
            parts.append(t["base_more" if v["change_points"] > 0 else "base_less"].format(**fmt))
        return " ".join(parts)

    def _charge(self, check: str, v: Mapping[str, Any]) -> str:
        t = self.t
        lines: list[str] = []
        if check == "4.1":
            lines.append(t["charge_target"].format(target=self.pct(v["target"]), full_share=self.pct(v["full_share"])))
        elif check == "4.2":
            lines.append(
                t["charge_4.2_on"].format(threshold=self.pct(v["threshold"]), kwh=self.span(self.kwh(v["kwh"])))
                if v["threshold"] > 0
                else t["charge_4.2_off"]
            )
        elif check == "4.3" and v["ramp_off"]:
            lines.append(t["charge_4.3_off"])
        elif check == "4.5":
            lost = v["binding"] or v["kwh"] >= MIN_GAIN_KWH
            lines.append(t["charge_4.5"].format(kwh=self.span(self.kwh(v["kwh"]))) if lost else t["charge_4.5_none"])
        elif check == "4.6" and not v["active"]:
            lines.append(t["charge_4.6_off"])
        elif v.get("intro"):
            lines.append(t[v["intro"]].format(kwh=self.span(self.kwh(v["kwh"]))))
        for item in v["effects"]:
            name = _STEPS[self.lang][item["id"]][0]
            value = item["gain"] if self.euro else item["gain_kwh"]
            if not self.noticeable(item["gain"], item["gain_kwh"]):
                lines.append(t["effect_none"].format(name=name))
            else:
                key = "effect_gain" if value > 0 else "effect_loss"
                lines.append(t[key].format(name=name, v=self.effect(item["gain"], item["gain_kwh"])))
        return " ".join(lines)

    def step(self, step: Mapping[str, Any]) -> dict[str, Any]:
        title, why = _STEPS[self.lang][step["id"]]
        if step.get("counter_gain") is None:
            counter = self.t["counter_plain"]
        else:
            counter = self.t[f"counter_{step['counter']}"].format(
                v=self.t["about"].format(v=f"{self.num(step['counter_gain'])} €")
            )
        return {
            "id": step["id"],
            "check": step["check"],
            "wish": step["wish"],
            "title": title,
            "text": f"{why} {counter}",
            "gain": self.effect(step["gain"], step["gain_kwh"]),
            "changes": self.changes(step["changes"]),
        }

    def head(self) -> tuple[str, str]:
        r, t = self.result, self.t
        if "trusted" not in r:
            return t["head_short"], t["sub_short"]
        if not r["trusted"]:
            return t["head_off"], t["sub_off"]
        if not r["steps"]:
            return t["head_good"], t["sub_good"].format(days=r["days"])
        n = len(r["steps"])
        gain = self.effect(
            r["now"]["net"] - r["combined"]["net"], r["now"]["import"] - r["combined"]["import"]
        )
        steps = t["one_step"] if n == 1 else t["n_steps"].format(n=n)
        return t["head_gain"].format(n=steps, gain=gain), t["sub_gain"].format(days=r["days"])


def applied_title(ref: str, lang: str) -> str:
    """Überschrift einer übernommenen Änderung: ``step:<id>`` oder ``check:<nr>``."""
    lang = lang if lang in _T else "de"
    kind, _, item = ref.partition(":")
    return _STEPS[lang].get(item, (item,))[0] if kind == "step" else TITLES[lang].get(item, item)


def audit_view(
    result: Mapping[str, Any],
    lang: str,
    current: Callable[[str], Any] = lambda _key: None,
    applied: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Ergebnis mit fertigen Texten für das Panel. ``current`` liest eine Einstellung von jetzt."""
    text = _Text(result, lang, current)
    t = text.t
    headline, lead = text.head()
    notes = []
    if not result["control_active"]:
        notes.append(t["control_off"])
    if not result["euro"] and result.get("trusted"):
        notes.append(t["no_euro"])
    return {
        "created": result["created"],
        "days": result["days"],
        "full_year": result["full_year"],
        "euro": result["euro"],
        "headline": headline,
        "lead": lead,
        "notes": notes,
        "applied": [
            {
                "id": a["id"],
                "title": applied_title(a["ref"], lang),
                "at": a["at"],
                "changes": [
                    {"label": _NAMES[text.lang].get(k, k), "before": text.value(k, a["old"][k]),
                     "value": text.value(k, val)}
                    for k, val in a["new"].items()
                ],
                "undo": all(same_setting(current(k), val) for k, val in a["new"].items()),
            }
            for a in applied or []
        ],
        "outdated": any(datetime.fromisoformat(a["at"]) > datetime.fromisoformat(result["created"]) for a in applied or []),
        "now": result.get("now"),
        "combined": result.get("combined"),
        "steps": [text.step(step) for step in result["steps"]],
        "reserve": result["reserve"] if result.get("trusted") and result["euro"] else None,
        "areas": [
            {
                "id": area,
                "title": title,
                "checks": [
                    {
                        "id": c["id"],
                        "title": TITLES[text.lang][c["id"]],
                        "status": c["status"],
                        "text": text.check(c),
                        "keys": c["keys"],
                        "changes": text.changes(c.get("fix") or {}),
                    }
                    for c in result["checks"]
                    if c["id"].startswith(f"{area}.")
                ],
            }
            for area, title in AREAS[text.lang].items()
        ],
        "method": t["method"].format(
            eff=text.pct(result["efficiency"]),
            eff_src=t["eff_measured"] if result["efficiency_measured"] else "",
        ),
    }
