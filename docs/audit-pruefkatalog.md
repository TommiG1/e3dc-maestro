# Prüfkatalog für das Maestro-Audit

Entwurf vom 31.12.2026. Der Katalog ist für alle Anlagen gleich, die Ergebnisse sind je Anlage eigene. Jede Prüfung nennt die Einstellungen, die sie abdeckt.

## So wird geprüft

| Art | Bedeutung | Ergebnis im Bericht |
| --- | --- | --- |
| **R** Rechnen | Maestro spielt die eigene Regellogik mit den gemessenen Stundenwerten durch und vergleicht Varianten | Euro, kWh, Zyklen pro Jahr |
| **M** Messen | Auswertung echter Verläufe: Hat die Funktion getan, was sie soll? | Quote, Anzahl, Dauer |
| **P** Plausibilität | Einstellung gegen Gerät, Vertrag und andere Einstellungen halten | Passt, Ändern, Aufräumen |
| **W** Wunsch | Hängt davon ab, was die Person möchte. Das Audit zeigt den Preis der Wahl | Regler mit Kosten |

Eine Prüfung läuft nur, wenn Funktion, Gerät und Daten vorhanden sind. Fehlt etwas, steht im Bericht, was fehlt.

## 1. Datenbasis und Messwerte

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 1.1 | Sind alle Pflichtsensoren da, aktuell und in der richtigen Einheit? | P, M | `soc_sensor` `pv_power_sensor` `house_power_sensor` `grid_power_sensor` `battery_power_sensor` |
| 1.2 | Geht die Energiebilanz je Stunde auf? Stimmt das Vorzeichen am Netz? | M | `grid_power_invert` |
| 1.3 | Passen Tageszähler und Leistungswerte zusammen? | M | `battery_charged_today_sensor` `battery_discharged_today_sensor` `pv_production_today_sensor` `house_consumption_today_sensor` |
| 1.4 | Sind Zusatzerzeuger vollständig erfasst und nicht doppelt gezählt? | M | `additional_generation_sensor` `additional_energy_total_sensor` |
| 1.5 | Sind die Zähler für Ausbaurechner und Energie-Dashboard gesetzt und lückenlos? | P, M | `sizing_pv_energy_sensor` `sizing_house_energy_sensor` `sizing_house_from_balance` `sizing_import_from_energy_dashboard` `sizing_grid_import_energy_sensor` `sizing_grid_export_energy_sensor` `sizing_battery_charge_energy_sensor` `sizing_battery_discharge_energy_sensor` `sizing_wallbox_energy_sensor` `sizing_heat_pump_energy_sensor` |
| 1.6 | Welche Großverbraucher fehlen in der Anzeige? Wie groß ist der unerklärte Rest? | M | `flow_consumers` |
| 1.7 | Reicht die Historie? Trifft die Simulation den echten Netzbezug? | M | `sizing_analysis_days` |

## 2. Anlagendaten

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 2.1 | Eingestellte Akkukapazität gegen die gemessene, auch unterhalb der heutigen Warnschwelle von 15 % | M | `battery_capacity_kwh` |
| 2.2 | Lade-, Entlade- und Wechselrichterleistung gegen die Grenzen des Geräts | P | `max_charge_power` `min_charge_power` `inverter_power` |
| 2.3 | PV-Leistung gegen Geräteangabe und höchsten gemessenen Ertrag | P, M | `installed_kwp` |
| 2.4 | Einspeisegrenze gegen Gerät und real höchste Einspeisung | P, M | `feed_in_limit_percent` |
| 2.5 | Standort plausibel für die Sonnenzeiten? | P | `astro_latitude` `astro_longitude` |

## 3. Notstrom und Reserven

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 3.1 | Preis und Notstromdauer jeder Reservehöhe, getrennt nach Sommer und Winter | R, W | `fixed_reserve_enabled` `fixed_reserve_soc` `seasonal_reserve_enabled` `reserve_winter_percent` `reserve_equinox_percent` |
| 3.2 | Passt sich die adaptive Reserve wirklich an oder hängt sie dauerhaft an einer Grenze? | R, M | `adaptive_reserve_enabled` `adaptive_reserve_lookback_days` `adaptive_reserve_min_days` `adaptive_reserve_safety_factor` `adaptive_reserve_min_soc` `adaptive_reserve_max_soc` |
| 3.3 | Kosten der Netzladung in die Reserve und wiederholtes Nachladen | R, M | `seasonal_grid_charge_enabled` `soc_hysteresis_percent` |
| 3.4 | Unwetterreserve: Zahl der Warnungen, erreichter Ladestand bei Beginn, Kosten, Vorlauf | M, W | `storm_warning_sensor` `storm_warning_advance_sensor` `storm_reserve_enabled` `storm_reserve_soc` `storm_grid_charge_enabled` `storm_min_level` `storm_lead_hours` |
| 3.5 | Netzausfälle und Netzstörungen im Geräteprotokoll. Wie lange hätte der Akku gereicht? | M | Geräteprotokoll, Notstromstatus |
| 3.6 | Notstromfall vorbereitet: Benachrichtigung, Abwurf und Rückkehr großer Verbraucher | P | `outage_notify_targets` `outage_loads_enabled` `outage_loads_delay_min` |
| 3.7 | Doppelte oder widersprüchliche Reserven, auch zur Reserve im E3DC selbst | P | Abschnitt 3 und E3DC-Notstromreserve |

## 4. Laden aus der Sonne

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 4.1 | Ladeende-Ziel und Ladezeiten: Wird der Akku voll, wenn er voll sein soll? | R, M | `charge_target` `winter_minimum_hour` `summer_maximum_hour` `summer_charge_end` |
| 4.2 | Notladung aus dem Netz: aus, sinnvoll oder teurer Dauerläufer? | R, M | `charge_threshold` |
| 4.3 | Tagesrampe, Schnellladeboden und Ladekorridor: Geht PV durch Bremsen verloren? | R | `charge_ramp_disabled` `fast_charge_floor_enabled` `fast_charge_floor_soc` `advanced_corridor` `lower_corridor` `upper_corridor` `lower_corridor_pause_enabled` |
| 4.4 | Ladeverteilung und spätes Nachladen | R | `spreading_enabled` `spreading_target_soc` `two_tier_enabled` `charge_target_late` `late_charge_end_h` |
| 4.5 | Abregelung: verlorene kWh ohne Eingriff, Wirkung des Abregelschutzes | R, M | `curtailment_guard_enabled` `curtailment_activation_w` `curtailment_release_w` |
| 4.6 | Morgens Platz lassen: Deckel und Vorentladung. Bringt es Geld oder kostet es Ladung? | R | `morning_cap_enabled` `morning_cap_soc` `morning_cap_until_h` `morning_discharge_mode` `morning_unload_soc` `morning_unload_start_soc` `pre_discharge_offset_h` `pre_discharge_max_power_w` `pre_discharge_safety_factor` `pre_discharge_tibber_auto` `morning_grid_export_threshold` |
| 4.7 | Sonnenzeiten statt fester Uhrzeiten | R | `astro_enabled` `charge_end_sunset_offset_h` `charge_start_sunrise_offset_h` |

## 5. Prognose

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 5.1 | Sind alle Prognosetage hinterlegt, und liefern sie Stundenwerte? | P | `pv_forecast_sensor` `pv_forecast_today_sensor` `tomorrow_pv_sensor` `pv_forecast_sensor_day2` `pv_forecast_sensor_day3` |
| 5.2 | Wie gut ist die PV-Prognose, roh und korrigiert? | M | `pv_bias_correction_enabled` |
| 5.3 | Verzögertes Laden: gewonnene Einspeisung gegen zu leere Abende | R | `pv_forecast_enabled` `pv_forecast_threshold_kwh` `pv_forecast_safety_factor` `delay_min_soc` |
| 5.4 | Schwacher PV-Tag: Wie oft erkannt, wie oft zu Recht? | M, R | `low_yield_priority_enabled` `low_yield_threshold` `low_yield_reference_kwh` `low_yield_reference_kwh_per_kwp` |
| 5.5 | Vorausschauende Ladung und Defizit von morgen | R, M | `forward_looking_enabled` `forward_looking_max_soc` |
| 5.6 | Verbrauchsprofil und Autarkieprognose gegen den echten Tag | M | intern gelernt |
| 5.7 | Vergessener Schneeschalter | P | `pv_snow_since` |

## 6. Tarif und Netzladung

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 6.1 | Stimmen Preise und Tarifart überall überein, auch im Ausbaurechner? | P | `tariff_mode` `fixed_buy_price` `feed_in_price` `dynamic_tariff_enabled` `sizing_electricity_price_eur_kwh` `sizing_feed_in_price_eur_kwh` |
| 6.2 | Fest, dynamisch oder Zeitfenster: Was wäre im letzten Jahr am günstigsten gewesen? | R | Tarif-Zeitmaschine |
| 6.3 | Preisquelle aktuell, vollständig, echter Vertragspreis? | P, M | `price_sensor` `energyforecast_token` `energyforecast_market_zone` |
| 6.4 | Modul 3: vollständig ausgefüllt? Netto oder brutto? Ersparnis gegen Standard | P, R | `modul3_enabled` `modul3_add_to_curve` `modul3_vat` `modul3_vat_percent` `modul3_apply_vat` `modul3_zones` `modul3_quarters` `modul3_tariff_slots` `modul3_slots_migrated` |
| 6.5 | Netzladung im günstigen Fenster: Gewinn nach Verlust und Verschleiß, passende Menge und Uhrzeit | R, M | `grid_charge_strategy` `cheap_threshold` `max_grid_charge_kwh` `low_slot_grid_charge_enabled` `low_slot_target_soc` `low_slot_forecast_based` `low_slot_hold_discharge` `low_slot_grid_charge_jit` `low_slot_grid_charge_even` `tariff_slots` |
| 6.6 | Preisplan: geplante gegen echte Ersparnis, beste Mindestspanne, Schatten- oder Steuerbetrieb | R, M | `price_plan_enabled` `price_plan_active` `price_plan_max_soc` `price_plan_min_spread` `price_plan_efficiency` `price_plan_safety_factor` |
| 6.7 | Hochtarif: Hält der Akku durch, und ist der Schutz nötig? | R, M | `ht_enabled` `ht_on` `ht_off` `ht_min` `ht_sockel` `ht_sat` `ht_sun` |
| 6.8 | Netzladung ohne Grund: Menge und Kosten | M | Kennzeichnung von Maestro |

## 7. Auto

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 7.1 | Wallbox richtig angebunden, Auto im Hausverbrauch richtig verrechnet? | P, M | `wallbox_enabled` `wallbox_type` `wallbox_provider` `wallbox_power_sensor` `wallbox_energy_sensor` `wallbox_soc_sensor` `wallbox_plug_entity` `wallbox_included_in_house` `wallbox_current_entity` `wallbox_service_on` `wallbox_service_off` |
| 7.2 | Strom, Phasen und Mindestüberschuss: Startet das Auto zu spät oder taktet es? | R, M | `wallbox_min_current` `wallbox_max_current` `wallbox_phases` `wallbox_phases_entity` `wallbox_min_surplus` |
| 7.3 | Woher kommt der Autostrom: Sonne, Akku oder Netz? Was brächte Verschieben? | M, R | `wallbox_mode` `wallbox_max_price` `wallbox_mode_reset` |
| 7.4 | Speist der Hausakku das Auto? Verlust und Verschleiß | R, M | `wallbox_battery_to_car` `wallbox_discharge_guard_enabled` `wallbox_discharge_guard_threshold_w` |
| 7.5 | Auto oder Hausakku zuerst | R, W | `wallbox_priority_enabled` `wallbox_priority_min_soc` |
| 7.6 | evcc oder openWB: Modus erkannt, Entladegrenze wirksam, keine Doppelsteuerung | P, M | `evcc_enabled` `evcc_charging_entity` `evcc_mode_entity` `evcc_now_value` `evcc_discharge_limit_w` `evcc_house_limit_enabled` `evcc_grid_charge_enabled` |

## 8. Wärmepumpe

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 8.1 | Richtig angebunden, oder läuft sie vergessen im Schattenmodus? | P | `hp_enabled` `hp_switch_entity` `hp_service_on` `hp_service_off` `hp_shadow` |
| 8.2 | Schwellen und Zeiten: Solaranteil, Takten, verpasste Überschüsse | R, M | `hp_min_surplus` `hp_subtract_battery` `hp_off_surplus` `hp_surplus_delay_minutes` `hp_time_start` `hp_time_end` `hp_min_run_minutes` `hp_min_pause_minutes` |
| 8.3 | Preisgrenze passend zum Tarif | R, P | `hp_max_price` |

## 9. Akkugesundheit

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 9.1 | Alterung je Modul, Unterschiede zwischen den Packs, Zeitpunkt für 80 % | M | SoH-Prognose |
| 9.2 | Zeit bei sehr hohem und sehr niedrigem Ladestand, Zelltemperatur, Zellspannungen | M | Messwerte der Packs |
| 9.3 | Schonung: Was kosten Deckel und langsames Laden? | R, W | `hard_soc_limit_enabled` `hard_soc_limit` `gentle_charge_enabled` `gentle_charge_factor` |
| 9.4 | Verschleißkosten: Lohnt jede Netzladung auch danach noch? | R | `battery_capex_eur` `battery_total_cycles` |

## 10. Regelung und Betrieb

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 10.1 | Regelung aus oder pausiert, Handbetrieb vergessen? | P | `regelung_aktiv` `regelung_pause_until` `force_discharge_power_w` `discharge_lock_power_w` |
| 10.2 | Setzt der E3DC die Befehle um? Vergleich von Soll, gesendet und gemessen | M | gesendete Limits |
| 10.3 | Takt, Rampe und Phasenwechsel: Schwingt die Regelung? | M | `update_interval` `charge_ramp_w_per_cycle` |
| 10.4 | Ausfallsicherheit und Erreichbarkeit | P, M | `watchdog_timeout` |
| 10.5 | Welche Regelstufe lief wie lange? Welche eingeschaltete Funktion kam nie zum Zug? | M | alle Regelstufen |
| 10.6 | Automatik: echte Ersparnis gegen den Handbetrieb, passendes Ziel | R, W | `auto_mode_enabled` `auto_mode_objective` |
| 10.7 | Funktionen, die sich gegenseitig aufheben, und halb eingerichtete Funktionen | P | alle Schalter |
| 10.8 | E3DC-eigene Regelungen, die mitreden: Stromsparen, Wetterregelung, SG Ready, Wallbox | P | Schalter von `e3dc_rscp` |

## 11. Verbrauch und Ausbau

| Nr. | Prüfung | Art | Einstellungen |
| --- | --- | --- | --- |
| 11.1 | Grundlast und Verbrauchssprünge zum Vorjahr, Ersparnis je 100 Watt | M, R | Messwerte |
| 11.2 | Mehr PV, mehr Akku oder stärkerer Wechselrichter: Bis zu welchem Preis lohnt es sich? | R | `sizing_battery_price_eur_kwh` `sizing_pv_price_eur_per_kwp` `sizing_inverter_upgrade_price_eur` `sizing_round_trip_efficiency` `sizing_max_battery_sweep_kwh` `sizing_battery_step_kwh` `sizing_max_pv_expansion_kwp` `sizing_pv_step_kwp` |
| 11.3 | PV-Ertrag gegen Vorjahr und je String: Verschattung, Schmutz, Ausfall | M | Stringwerte von `e3dc_rscp` |

Ohne Prüfung bleiben `ai_report_enabled`, `ai_report_entity` und `sidebar_title`. Sie betreffen nur Bericht und Anzeige. `summer_maximum_hour` liest die Regelung nicht mehr, das Audit weist nur darauf hin. `max_discharge_power` kommt vom Gerät und gehört zu 2.2. `low_yield_reference_seasonal` ist im Code vorhanden, aber nicht einstellbar.

## Was das Audit am Ende daraus macht

1. **Beste Kombination:** Einzelwirkungen lassen sich nicht addieren. Das Audit rechnet deshalb die besten Einzelschritte zusammen noch einmal.
2. **Rangfolge:** nach Euro, Sicherheit und Aufwand. Höchstens fünf Empfehlungen stehen oben, der Rest folgt in der Übersicht.
3. **Gegenprobe:** dieselbe Rechnung mit dem Vorjahr und mit veränderten Annahmen. Kippt das Ergebnis, gibt es keine Empfehlung.
4. **Nachkontrolle:** Nach einer Umstellung vergleicht Maestro nach vier Wochen Prognose und Wirklichkeit.

## Technische Grundlage

`forecast.simulate_next_24h` ruft die echte Regellogik `decide()` auf. `year_replay.run_year` hängt die Tage aneinander, damit läuft ein ganzes Jahr in etwa zwei Sekunden je Variante (auf einem Mac gemessen). `audit.run_audit` rechnet damit alle Varianten, `audit_text` baut die Sätze.

**Umgesetzt sind alle elf Bereiche mit 65 Prüfungen.** Die Bereiche 1 bis 4 stehen in `audit.py`, 5 bis 11 in `audit_more.py`. Dazu gehören Akkuverluste, Einspeisegrenze und Abregelschutz in der Simulation, die Rangfolge, die beste Kombination und die Gegenprobe mit dem Vorjahr oder mit höheren Akkuverlusten.

Jeder Befund nennt seine Einstellungen. „Zur Einstellung“ springt dorthin. Schritte und eindeutige Befunde (`changes` und `fix`) lassen sich nach einer Bestätigung übernehmen und wieder rückgängig machen. Die Werte kommen dabei nur aus dem gespeicherten Ergebnis, geprüft wird gegen den Stand, den der Dialog gezeigt hat.

Einige Punkte prüft Maestro nur so weit, wie Daten da sind:

- 3.4: Warnungen zählen nur, solange der Recorder sie aufhebt, meist zehn Tage
- 4.1: gerechnet wird das Ladeende zwei Stunden früher und später, 4.6 mit den Höhen 30, 50 und 70 %
- 5.3 und 5.5: geprüft werden Einrichtung und Nutzen im Alltag. Einen Betrag gibt es nicht, weil die Prognosen von damals fehlen
- 6.5 und 6.7: Beträge gibt es nur mit bekannten Preisunterschieden, also mit Preissensor oder Modul 3. Prognosebasierte Netzladung bekommt keinen Betrag
- 6.2, 6.6 und 11.2: nutzen den letzten Lauf von Tarif-Zeitmaschine und Ausbaurechner
- 7.3 und 8.2: Herkunft des Stroms je Stunde geschätzt, nicht gemessen
- 10.3: die letzten sieben Tage, 10.5 die 70 Tage des Tagebuchs
- 11.3: Vergleich mit dem Vorjahr für die ganze Anlage. Einzelne Strings und Wetterdaten sind nicht enthalten

In der Simulation fehlen noch:

- der Preisplan, den rechnet bisher die Tarif-Zeitmaschine mit eigener Akkulogik
- Wallbox, evcc und Wärmepumpe
- die damalige Prognose. Maestro hebt Prognosewerte nur 35 Tage auf
- der Verlauf der Regelstufen über mehr als 70 Tage
- Leistung über der Wechselrichtergrenze und Strom, den die Einspeisegrenze damals schon abgeregelt hat. Beides taucht in den Zählern nicht auf
