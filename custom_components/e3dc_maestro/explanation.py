"""Phase → full-sentence explanation for the Maestro control engine.

Kept in its own module (no Home Assistant dependencies) so it can be
unit-tested directly. The sensor platform delegates to ``decision_explanation``
to populate the ``decision_explanation`` sensor state.
"""
from __future__ import annotations

from typing import Any

_NO_PV_W = 50.0  # sensors may report a few watts at night


def _f(value: Any, fmt: str = "{:.0f}", fallback: str = "—") -> str:
    """Format a possibly-None value with a fallback string."""
    if value is None:
        return fallback
    try:
        return fmt.format(value)
    except (TypeError, ValueError):
        return fallback


def _one_limit(label: str, value: float | None) -> str:
    """None = no limit set (free); <= 1 W = hard block; else a real cap."""
    if value is None:
        return f"{label} frei"
    if value <= 1:
        return f"{label} auf {value:.0f} W gesperrt"
    return f"{label} max. {value:.0f} W"


def _no_pv(state) -> bool:
    """True when PV is known to deliver nothing worth mentioning (night, snow)."""
    pv = getattr(state, "pv_power_instant", None)
    if pv is None:
        pv = getattr(state, "pv_power", None)
    return pv is not None and pv < _NO_PV_W


def limit_summary(dec) -> str:
    """One short sentence: which limits are free and which are blocked at 0 W."""
    if dec.power_mode not in (None, "normal"):
        return ""
    ch, dis = dec.charge_power_limit, dec.discharge_power_limit
    if ch is None and dis is None:
        return "Keine Limits gesetzt, Laden und Entladen sind frei."
    return f"{_one_limit('Laden', ch)}, {_one_limit('Entladen', dis)}."


def decision_explanation(coord) -> str:
    """Build a German full-sentence explanation for the current control phase.

    Covers all 17 phases in :data:`const.ALL_PHASES`. Uses dynamic values from
    the last decision, current state and parameters where helpful. Falls back
    to the engine's own ``reason`` field for any unknown phase so new phases
    won't crash the sensor. Result is truncated to 255 chars (HA state limit).
    """
    dec = getattr(coord, "last_decision", None)
    if dec is None:
        return "Noch keine Entscheidung getroffen."

    state = None
    data = getattr(coord, "data", None)
    if data and isinstance(data, dict):
        state = data.get("state")
    p = getattr(coord, "_params", None)
    phase = dec.phase

    if phase == "off":
        text = (
            "Maestro-Regelung ist deaktiviert – es werden keine Steuerbefehle "
            "an den E3DC gesendet."
        )
    elif phase == "manual":
        text = (
            "Manueller Modus aktiv: Maestro greift nicht ein und überlässt die "
            "Steuerung dem Anwender."
        )
    elif phase == "idle":
        soc = _f(getattr(state, "soc", None))
        pv = _f(
            (state.pv_power / 1000) if state and state.pv_power is not None else None,
            "{:.1f}",
        )
        load = _f(
            (state.house_power / 1000)
            if state and state.house_power is not None
            else None,
            "{:.1f}",
        )
        text = (
            f"Aktuell kein Eingriff nötig: SoC liegt mit {soc}% im "
            f"Zielkorridor (PV {pv} kW, Last {load} kW)."
        )
    elif phase == "emergency":
        soc = _f(getattr(state, "soc", None))
        thr = _f(getattr(p, "charge_threshold", None))
        cpl = _f(dec.charge_power_limit)
        text = (
            f"Notladung aktiv: SoC {soc}% liegt unter der Ladeschwelle {thr}% – "
            f"Batterie wird mit {cpl} W priorisiert geladen."
        )
    elif phase == "feed_in_limit":
        excess = _f(dec.feed_in_excess_w)
        text = (
            f"Einspeisedrosselung greift: PV-Überschuss überschreitet das "
            f"Einspeiselimit um {excess} W – Batterie nimmt den Überschuss auf, "
            "statt ihn ans Netz zu verlieren."
        )
    elif phase == "reserve_protection":
        soc = _f(getattr(state, "soc", None))
        if dec.power_mode == "charge":
            target = _f(dec.target_soc)
            power = _f(dec.charge_power_limit)
            text = (
                f"Notstromreserve: SoC {soc}% – "
                f"Batterie wird mit {power} W aus dem Netz bis {target}% geladen."
            )
        else:
            text = (
                f"Notstromreserve geschützt: Batterie-Entladung ist gesperrt, "
                f"bis SoC {soc}% wieder über die Reserveschwelle steigt."
            )
    elif phase == "evcc_pause" and dec.power_mode == "charge":
        target = _f(dec.target_soc)
        power = _f(dec.charge_power_limit)
        text = (
            f"Sofortladen aktiv: Der Akku lädt mit {power} W aus dem Netz bis "
            f"{target}% und gibt nichts an das Auto ab."
        )
    elif phase == "evcc_pause":
        mode = state.evcc_mode if state and state.evcc_mode else "now"
        text = (
            f"EVCC lädt das Auto gerade im Now-Modus ('{mode}') – "
            "Batterie-Entladung ist pausiert oder begrenzt, damit die "
            "Wallbox Vorrang hat."
        )
    elif phase == "ht_protection":
        text = (
            "Hochtarif-Schutz: Der SoC hat die HT-Reserve erreicht – Maestro "
            "sperrt die weitere Entladung, damit für den Rest des teuren "
            "Hochtarif-Fensters genug Kapazität erhalten bleibt. "
            "PV-Überschuss darf weiter in den Akku."
        )
    elif phase in ("grid_charge", "grid_hold") and dec.reason.startswith("Preisplan"):
        text = (
            f"{dec.reason}. Der Preisplan wertet die Preiskurve aus und lädt nur, "
            "wenn der Preisvorteil nach Verlusten und Verschleiß die "
            "Mindest-Preisspanne übersteigt."
        )
    elif phase == "grid_charge":
        target = _f(dec.target_soc)
        text = (
            f"Netzladung im günstigen Tarif-Slot: Der Akku wird aktiv aus dem "
            f"Netz auf {target}% geladen, um die Zeit bis zur PV-Deckung zu "
            "überbrücken. Begrenzt durch das Tagesbudget für Netzladung."
        )
    elif phase == "grid_hold":
        target = _f(dec.target_soc)
        text = (
            f"Günstiger Slot, Ziel {target}% erreicht: Die Entladung ist "
            "gesperrt, das Haus läuft aus dem günstigen Netz. So wird der Akku "
            "nicht entladen und kurz darauf wieder nachgeladen."
        )
    elif phase == "force_discharge":
        pw = _f(getattr(p, "force_discharge_power_w", None))
        text = (
            f"Manuelle Zwangs-Entladung über Dashboard-Schalter aktiv: "
            f"Batterie wird mit {pw} W entladen."
        )
    elif phase == "discharge_lock":
        raw_pw = getattr(p, "discharge_lock_power_w", None)
        try:
            limit_w = float(raw_pw) if raw_pw is not None else 0.0
        except (TypeError, ValueError):
            limit_w = 0.0
        if limit_w > 0:
            text = (
                f"Manuelle Entladesperre aktiv: Entladung auf höchstens "
                f"{_f(limit_w)} W begrenzt. PV-Überschuss darf weiter in den Akku."
            )
        else:
            text = (
                "Manuelle Entladesperre aktiv: Entladung gesperrt. "
                "PV-Überschuss darf weiter in den Akku."
            )
    elif phase == "morning_discharge":
        target = _f(dec.target_soc)
        text = (
            f"Morgen-Vorentladung läuft: Batterie wird auf den Tagesziel-SoC "
            f"({target}%) entladen, damit der erwartete PV-Ertrag heute noch "
            "eingespeichert werden kann."
        )
    elif phase == "astro_wait":
        text = (
            "Warten auf Sonne: Vor dem Astro-Sonnenaufgangsfenster wird nicht "
            "aktiv geladen, um Eigenverbrauch zu maximieren."
        )
    elif phase == "morning_cap":
        until = _f(getattr(p, "morning_cap_until_h", None))
        cap = _f(getattr(p, "morning_cap_soc", None))
        text = (
            f"Morgen-SoC-Cap aktiv: Ladung wird bis {until} Uhr auf {cap}% "
            "begrenzt, damit ab Sonnenaufgang noch Aufnahmekapazität für PV "
            "bleibt."
        )
    elif phase == "hard_soc_limit":
        limit = _f(getattr(p, "hard_soc_limit", None))
        text = (
            f"Akku-Schonung: Fester Max-SoC-Deckel von {limit}% erreicht – "
            "Maestro stoppt das Nachladen oberhalb dieser Grenze."
        )
    elif phase == "fast_floor":
        floor = _f(getattr(p, "fast_charge_floor_soc", None))
        if getattr(p, "charge_ramp_disabled", False):
            text = (
                f"Tagesrampe aus: Maestro bremst die Akkuladung nicht. Bis {_f(dec.target_soc)}% SoC "
                "nimmt der Akku den vollen PV-Überschuss auf."
            )
        elif _no_pv(state):
            text = (
                f"Schnelllade-Boden wartet auf PV: Unter {floor}% SoC nimmt der Akku den "
                "vollen PV-Überschuss auf, sobald die Sonne scheint. Aus dem Netz lädt er dafür nicht."
            )
        else:
            text = (
                f"Schnelllade-Boden aktiv: Unter {floor}% SoC wird mit vollem "
                "PV-Überschuss geladen, um schnell die Mindestreserve aufzubauen."
            )
    elif phase == "corridor":
        target = _f(dec.target_soc)
        cpl = _f(dec.target_charge_power)
        reason = dec.reason or ""
        low_yield = "[Schwacher-PV-Tag" in reason
        forecast_prio = "[Prognose unzureichend" in reason
        if low_yield:
            text = (
                f"Schwacher-PV-Tag: Ladeende-Ziel {target}% (übersteuert das "
                f"heutige Tages-Rampenziel) – Akku-Priorität aktiv, "
                f"max_charge {cpl} W – E3DC nutzt PV-Überschuss selbst "
                f"(nur PV, kein Netzbezug), solange die Restprognose den "
                "Ladebedarf nicht sicher deckt."
            )
        elif forecast_prio:
            text = (
                f"Restprognose (P10) deckt den Ladebedarf nicht: Ladeende-Ziel "
                f"{target}% (übersteuert das heutige Tages-Rampenziel) – "
                f"Akku-Priorität aktiv, max_charge {cpl} W – voller "
                "PV-Überschuss in den Akku statt Einspeisung."
            )
        elif dec.charge_power_limit is None:
            text = (
                f"Saisonaler Ladekorridor: Ziel-SoC {target}% – aktuell wird "
                "kein Ladelimit gesetzt, der E3DC lädt frei mit dem PV-Überschuss."
            )
        else:
            text = (
                f"Saisonaler Ladekorridor: Ziel-SoC {target}% – Ladeleistung wird "
                f"auf höchstens {_f(dec.charge_power_limit)} W begrenzt, um den "
                "Korridor planmäßig zu erreichen."
            )
    elif phase == "pv_delay":
        rem = _f(getattr(state, "pv_forecast_remaining_kwh", None), "{:.1f}")
        text = (
            f"Vorausschauende Ladeverzögerung: PV-Prognose ({rem} kWh Rest "
            "heute) reicht aus – Maestro verschiebt die Ladung auf später."
        )
    elif phase == "spreading":
        cpl = _f(dec.target_charge_power)
        text = (
            f"Zeitbasierte Ladeverteilung aktiv: Ladeleistung wird auf {cpl} W "
            "gestreckt, um den Ziel-SoC gleichmäßig über das Tagesfenster zu "
            "erreichen."
        )
    elif phase == "curtailment_guard":
        cpl = _f(dec.charge_power_limit)
        text = (
            f"Abregelschutz aktiv: Batterie nimmt PV-Überschuss mit {cpl} W "
            "auf, um Wechselrichter-Drosselung zu vermeiden."
        )
    else:
        text = f"Phase {phase}: {dec.reason}"

    # Make explicit whether limits are free (None) or really blocked (0/1 W).
    # Skipped where the phase text already names its own limit.
    if phase not in ("corridor", "emergency", "reserve_protection", "force_discharge",
                     "feed_in_limit", "curtailment_guard", "spreading", "off"):
        summary = limit_summary(dec)
        if summary:
            text = f"{text} {summary}"

    hp = getattr(coord, "_hp_last_explanation", None)
    if hp:
        combined = f"{text} {hp}"
        if len(combined) <= 255:
            text = combined
        else:
            budget = 255 - len(hp) - 2  # "… "
            if budget >= 20:
                text = text[:budget].rstrip(" .") + "… " + hp
            else:
                text = hp[:255]
        return text
    return text[:255]
