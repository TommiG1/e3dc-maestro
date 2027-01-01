/** One short sentence per setting. Shown after a second of hover or press. */
export const SETTING_TIPS: Record<string, { de: string; en: string }> = {
  grid_charge_strategy: {
    de: "Aus: nie aus dem Netz. Zeitfenster: in Tarif-Slots Klasse Niedrig. Preisschwelle: unter einem festen Preis. Dynamisch: Preisplan (startet im Schattenmodus), bei festem Tarif mit Modul 3 auch ohne Preis-Sensor. Experte: wie Dynamisch, mit eigenen Werten.",
    en: "Off: never from the grid. Time windows: in tariff slots class Low. Price threshold: below a fixed price. Dynamic: price plan (starts in shadow mode), also without a price sensor on a fixed tariff with Module 3. Expert: like Dynamic, with your own values.",
  },
  inverter_power: {
    de: "Gesamte WR-Leistung der Anlage inkl. zusätzlicher Erzeuger. Begrenzt die Entladung und skaliert die Last-Balken im Haus-Fluss.",
    en: "Total plant inverter power including additional producers. Caps discharge and scales the house-flow load bars.",
  },
  installed_kwp: {
    de: "Installierte PV-Leistung. Daraus vergleicht Maestro den Tagesertrag.",
    en: "Installed PV power. Maestro compares the day's yield against this.",
  },
  max_charge_power: {
    de: "Höchste Ladeleistung, die Maestro anfordern darf.",
    en: "Highest charge power Maestro may request.",
  },
  min_charge_power: {
    de: "Unter dieser Leistung startet Maestro keine Ladung.",
    en: "Maestro does not start charging below this power.",
  },
  feed_in_limit_percent: {
    de: "Anteil der Wechselrichterleistung, der höchstens ins Netz gehen darf.",
    en: "Share of inverter power that may be exported at most.",
  },
  charge_threshold: {
    de: "Unter diesem SoC lädt Maestro sofort aus dem Netz. 0 schaltet die Notladung aus.",
    en: "Below this SoC Maestro charges from the grid at once. 0 turns emergency charging off.",
  },
  advanced_corridor: {
    de: "Übersetzt die fehlende Strecke zum Ziel in eine Ladeleistung zwischen unterem und oberem Korridor, in Watt.",
    en: "Turns the gap to the target into a charge power between the lower and upper corridor, in watts.",
  },
  lower_corridor: {
    de: "Kleinste Ladeleistung im Korridor, in Watt. Darunter pausiert die Ladung, wenn die Pause an ist.",
    en: "Lowest charge power in the corridor, in watts. Charging pauses below it while the pause is on.",
  },
  upper_corridor: {
    de: "Größte Ladeleistung im erweiterten Korridor, in Watt.",
    en: "Highest charge power in the advanced corridor, in watts.",
  },
  charge_target: {
    de: "SoC, den der Akku bis zum Ladeende erreichen soll.",
    en: "SoC the battery should reach by the end of charging.",
  },
  winter_minimum_hour: {
    de: "Frist fürs Tagesziel am kürzesten Tag. Danach lädt Überschuss weiter.",
    en: "Deadline for the daily target on the shortest day. Surplus keeps charging after that.",
  },
  summer_maximum_hour: {
    de: "Wird von der Regelung nicht gelesen. Das Sommer-Ladeende steht im anderen Feld.",
    en: "The control logic does not read this. The summer end of charging is the other field.",
  },
  summer_charge_end: {
    de: "Frist fürs Tagesziel am längsten Tag. Dazwischen nach Tageslänge.",
    en: "Deadline for the daily target on the longest day. Other days fall in between by day length.",
  },
  hard_soc_limit_enabled: {
    de: "Harter Deckel: darüber lädt Maestro den Akku nicht weiter.",
    en: "Hard cap: Maestro will not charge the battery above it.",
  },
  hard_soc_limit: {
    de: "SoC, der mit dem harten Deckel nicht überschritten wird.",
    en: "SoC the hard cap will not go past.",
  },
  charge_ramp_disabled: {
    de: "Schaltet die Steuerung der Akkuladung ab: keine Tagesrampe, keine Ladeverteilung. Der Akku nimmt bis zum Ladeende-Ziel den vollen PV-Überschuss auf und ist im Sommer früh voll.",
    en: "Turns off battery charge control: no daily ramp, no spreading. The battery takes the full PV surplus up to the charge-end target and is full early in summer.",
  },
  fast_charge_floor_enabled: {
    de: "Unter diesem Ladestand nimmt der Akku den vollen PV-Überschuss, ohne Korridor-Drossel. Das gilt den ganzen Tag, sobald PV da ist. Die Entladung bleibt frei.",
    en: "Below this level the battery takes the full PV surplus, without the corridor throttle. This applies all day whenever PV is available. Discharge stays open.",
  },
  fast_charge_floor_soc: {
    de: "SoC, unter dem die Schnellladung greift.",
    en: "SoC below which fast charging applies.",
  },
  forward_looking_enabled: {
    de: "Plant die Ladung aus dem erwarteten Verbrauch der nächsten Stunden.",
    en: "Plans charging from the expected consumption of the next hours.",
  },
  forward_looking_max_soc: {
    de: "Obergrenze für die vorausschauende Ladung.",
    en: "Cap for look-ahead charging.",
  },
  pv_forecast_enabled: {
    de: "Verschiebt die Ladung, wenn die PV-Prognose den Bedarf deckt.",
    en: "Delays charging when the PV forecast covers the need.",
  },
  delay_min_soc: {
    de: "Unter diesem SoC verzögert weder die Prognose noch das Warten auf die Sonne die Ladung.",
    en: "Below this SoC neither the forecast nor waiting for the sun delays charging.",
  },
  pv_forecast_threshold_kwh: {
    de: "Ab dieser prognostizierten Energiemenge gilt der Tag als ergiebig genug.",
    en: "From this forecast energy the day counts as productive enough.",
  },
  pv_forecast_safety_factor: {
    de: "Die Prognose wird um diesen Faktor vorsichtiger gerechnet.",
    en: "The forecast is treated this much more cautiously.",
  },
  pv_bias_correction_enabled: {
    de: "Der Faktor kommt aus den letzten drei Wochen und braucht etwa eine Woche Messdaten. Stunden mit Einspeisegrenze und Schnee zählen nicht. Erst den Sensor „PV-Prognose Korrekturfaktor“ prüfen und nur einschalten, wenn wape_corrected deutlich unter wape_raw liegt. Bei Solcast-Dämpfung kann die Korrektur doppelt wirken.",
    en: "The factor comes from the last three weeks and needs about a week of data. Hours at the feed-in limit and snow do not count. Check the “PV forecast correction factor” sensor first and only turn on if wape_corrected is clearly below wape_raw. With Solcast damping, correction can stack.",
  },
  astro_enabled: {
    de: "Richtet Ladestart und Ladeende an Sonnenauf- und Untergang aus.",
    en: "Aligns charge start and end with sunrise and sunset.",
  },
  charge_start_sunrise_offset_h: {
    de: "Stunden nach Sonnenaufgang, ab denen geladen werden darf.",
    en: "Hours after sunrise before charging may start.",
  },
  charge_end_sunset_offset_h: {
    de: "Versatz des Ladeendes zum Sonnenuntergang. Negativ heißt vorher: -2 endet zwei Stunden vor Sonnenuntergang.",
    en: "Offset of the charge end from sunset. Negative means earlier: -2 ends two hours before sunset.",
  },
  morning_cap_enabled: {
    de: "Hält den SoC am Morgen unter einer Grenze, damit PV-Ertrag noch hineinpasst.",
    en: "Keeps the morning SoC under a limit so PV yield still fits.",
  },
  morning_cap_soc: {
    de: "SoC, den der Morning-Cap am Morgen nicht überschreitet.",
    en: "SoC the morning cap will not exceed.",
  },
  morning_cap_until_h: {
    de: "Lokale Stunde, bis zu der der Morning-Cap gilt.",
    en: "Local hour until which the morning cap applies.",
  },
  gentle_charge_enabled: {
    de: "Lädt mit einem Bruchteil der möglichen Leistung, schonender für den Akku. Nicht bei Akku-Priorität am schwachen PV-Tag.",
    en: "Charges at a fraction of the possible power, easier on the battery. Not during battery priority on a weak PV day.",
  },
  gentle_charge_factor: {
    de: "Obergrenze als Anteil der Max-Ladeleistung. 0,5 begrenzt auf die Hälfte. Liegt das berechnete Limit darunter, bleibt es unverändert.",
    en: "Upper limit as a share of max charge power. 0.5 caps at half. If the calculated limit is lower, it stays as it is.",
  },
  spreading_enabled: {
    de: "Verteilt die Ladung über das Fenster, statt in einem Rutsch voll zu laden.",
    en: "Spreads charging across the window instead of one full burst.",
  },
  spreading_target_soc: {
    de: "SoC, auf den die verteilte Ladung hinsteuert.",
    en: "SoC the spread charging aims for.",
  },
  low_yield_priority_enabled: {
    de: "An ertragsarmen Tagen wird der Akku früher und höher geladen.",
    en: "On low-yield days the battery is charged earlier and higher.",
  },
  low_yield_threshold: {
    de: "Unter diesem Anteil der Referenz gilt der Tag als ertragsarm.",
    en: "Below this share of the reference the day counts as low yield.",
  },
  low_yield_reference_kwh: {
    de: "Feste Tagesreferenz in kWh. 0 übernimmt den automatischen Wert.",
    en: "Fixed daily reference in kWh. 0 uses the automatic value.",
  },
  low_yield_reference_kwh_per_kwp: {
    de: "Erwartete kWh pro installiertem kWp für die automatische Referenz.",
    en: "Expected kWh per installed kWp for the automatic reference.",
  },
  curtailment_guard_enabled: {
    de: "Lädt den Akku, sobald die Einspeisung an der Abregelgrenze kratzt.",
    en: "Charges the battery once export nears the curtailment limit.",
  },
  curtailment_activation_w: {
    de: "Einspeiseleistung, ab der der Abregelschutz die Ladung startet.",
    en: "Export power at which curtailment protection starts charging.",
  },
  curtailment_release_w: {
    de: "Unter dieser Einspeisung lässt der Abregelschutz wieder los.",
    en: "Below this export, curtailment protection lets go again.",
  },
  two_tier_enabled: {
    de: "Lädt erst auf ein frühes Ziel und hebt es später am Tag an.",
    en: "Charges to an early target first and raises it later in the day.",
  },
  charge_target_late: {
    de: "Höheres SoC-Ziel für den späteren Teil des Tages.",
    en: "Higher SoC target for the later part of the day.",
  },
  late_charge_end_h: {
    de: "Stunde, ab der das spätere Ziel gilt.",
    en: "Hour from which the later target applies.",
  },
  lower_corridor_pause_enabled: {
    de: "Pausiert die Mindestladung, solange der SoC im unteren Korridor liegt.",
    en: "Pauses minimum charging while the SoC sits in the lower corridor.",
  },
  tariff_mode: {
    de: "Dein echter Vertrag. Fest: Kosten und PV-Ersparnis mit dem Bezugspreis; ein dynamischer Preis-Sensor erscheint daneben als Simulation. Dynamisch: Kosten und Ersparnis mit dem Preis-Sensor.",
    en: "Your real contract. Fixed: cost and PV savings use the buy price; a dynamic price sensor shows beside them as a simulation. Dynamic: cost and savings use the price sensor.",
  },
  dynamic_tariff_enabled: {
    de: "Schaltet die Auswertung des dynamischen Preises für Regelung und Simulation ein.",
    en: "Turns evaluation of the dynamic price on for control and simulation.",
  },
  fixed_buy_price: {
    de: "Echter Bezugspreis bei festem Tarif, in Euro pro kWh. Daraus werden die Hauptzahlen für Kosten und Ersparnis gerechnet.",
    en: "Real buy price on a fixed tariff, in euros per kWh. Main cost and savings figures use this.",
  },
  feed_in_price: {
    de: "Vergütung pro eingespeister kWh. Der Preisplan rechnet sie gegen den Bezug.",
    en: "Payment per exported kWh. The price plan weighs it against buying.",
  },
  battery_capex_eur: {
    de: "Anschaffungskosten des Akkus. Daraus rechnet der Preisplan den Verschleiß pro kWh.",
    en: "Battery purchase cost. The price plan turns it into wear per kWh.",
  },
  battery_total_cycles: {
    de: "Erwartete Lebensdauer in Zyklen. Mehr Zyklen bedeuten weniger Verschleiß pro kWh.",
    en: "Expected lifetime in cycles. More cycles mean less wear per kWh.",
  },
  cheap_threshold: {
    de: "Bis zu diesem Preis pro kWh gilt der Strom als günstig.",
    en: "Up to this price per kWh the electricity counts as cheap.",
  },
  max_grid_charge_kwh: {
    de: "Sicherheitsgrenze: Nach so vielen kWh aus dem Netz an einem Tag stoppt die Netzladung. Die Menge selbst bestimmen Ziel und Prognose. 0 = keine Grenze. Bei Dynamisch meist 0 lassen, sonst drosselt der Cap den Preisplan.",
    en: "Safety cap: grid charging stops after this many kWh from the grid in one day. Target and forecast decide the amount. 0 = no cap. For Dynamic leave at 0, or the cap throttles the price plan.",
  },
  low_slot_grid_charge_enabled: {
    de: "Lädt im günstigen Zeitfenster aktiv aus dem Netz, nicht nur per Preisplan.",
    en: "Actively charges from the grid in the cheap window, not only via the price plan.",
  },
  low_slot_target_soc: {
    de: "SoC, bis zu dem im günstigen Fenster aus dem Netz geladen wird.",
    en: "SoC up to which the cheap window charges from the grid.",
  },
  low_slot_forecast_based: {
    de: "Lädt so viel, wie der Akku bis zum nächsten günstigen Fenster braucht (Verbrauchs- und PV-Prognose, plus Reserve). Das Ziel ist dann nur die Obergrenze.",
    en: "Charges what the battery needs until the next cheap window (consumption and PV forecast, plus reserve). The target is then only a cap.",
  },
  low_slot_hold_discharge: {
    de: "Sperrt die Entladung im günstigen Fenster, solange Just-in-Time auf den Start wartet und sobald das Ziel erreicht ist.",
    en: "Blocks discharge in the cheap window while just-in-time waits for its start and once the target is reached.",
  },
  low_slot_grid_charge_jit: {
    de: "Verschiebt die Netzladung ans Ende des günstigen Fensters. Wartet, solange die Restzeit länger ist als die Ladedauer bis zum Ziel mit 80 % der maximalen Ladeleistung (plus kurzer Puffer). PV kann vorher nachladen; fehlt sie, startet die Netzladung rechtzeitig und lädt dann bis zum Ziel durch. Aus = sofort laden wie früher.",
    en: "Moves grid charging to the end of the cheap window. Waits while remaining time is longer than the duration to the target at 80 % of max charge power (plus a short buffer). PV can top up first; if not, charging still starts in time and then runs through to the target. Off = charge immediately as before.",
  },
  low_slot_grid_charge_even: {
    de: "Wirkt nur, wenn Just-in-Time aus ist. Lädt das günstige Fenster nicht mit voller Leistung, sondern so, dass das Ziel kurz vor Fensterende erreicht ist.",
    en: "Only applies with just-in-time off. Charges the cheap window not at full power but so that the target is reached shortly before the window ends.",
  },
  price_plan_enabled: {
    de: "Berechnet den Plan und zeigt ihn. Der Akku wird davon noch nicht gesteuert.",
    en: "Calculates the plan and shows it. It does not control the battery yet.",
  },
  price_plan_active: {
    de: "Setzt den Plan um: Netzladung in günstigen Slots und Halten der Entladung.",
    en: "Executes the plan: grid charging in cheap slots and holding discharge.",
  },
  price_plan_max_soc: {
    de: "Der Plan lädt aus dem Netz höchstens bis zu diesem SoC. Bei Dynamisch meist 100 %, damit der Plan nicht künstlich vor dem vollen Akku stoppt.",
    en: "The plan charges from the grid only up to this SoC. For Dynamic usually 100%, so the plan does not stop short of a full battery.",
  },
  price_plan_min_spread: {
    de: "Mindestabstand zwischen günstigem und teurem Preis, damit sich Netzladung lohnt.",
    en: "Minimum gap between cheap and expensive price for grid charging to pay off.",
  },
  price_plan_efficiency: {
    de: "Wirkungsgrad des Umwegs über den Akku. 0,9 heißt: 10 Prozent gehen verloren.",
    en: "Round-trip efficiency. 0.9 means 10 percent is lost.",
  },
  price_plan_safety_factor: {
    de: "Maestro rechnet den Verbrauch um diesen Faktor höher, damit der Akku nicht leerläuft. Gilt für den Preisplan (Experte) und für die prognosebasierte Netzladung in Zeitfenstern und unter Preisschwelle.",
    en: "Maestro assumes consumption this much higher so the battery does not run empty. Applies to the price plan (expert) and to forecast-based grid charging in time windows and below the price threshold.",
  },
  ht_enabled: {
    de: "Schaltet den Entladeschutz ein: im teuren Fenster Mindestreserve halten. Nicht dasselbe wie Modul-3-HT oder Tarif-Slots.",
    en: "Turns on discharge protection: keep a minimum reserve in the expensive window. Not the same as Module 3 HT or tariff slots.",
  },
  ht_sat: {
    de: "Der Entladeschutz gilt auch am Samstag.",
    en: "Discharge protection also applies on Saturday.",
  },
  ht_sun: {
    de: "Der Entladeschutz gilt auch am Sonntag.",
    en: "Discharge protection also applies on Sunday.",
  },
  ht_on: {
    de: "Stunde, ab der das Entladeschutz-Fenster gilt.",
    en: "Hour when the discharge-protection window starts.",
  },
  ht_off: {
    de: "Stunde, ab der das Entladeschutz-Fenster endet. Gleich wie der Beginn heißt: Entladeschutz den ganzen Tag.",
    en: "Hour when the discharge-protection window ends. Same as the start means: protection all day.",
  },
  ht_min: {
    de: "SoC, den der Entladeschutz im Winter nicht unterschreitet.",
    en: "SoC that discharge protection will not go below in winter.",
  },
  ht_sockel: {
    de: "SoC-Sockel im Sommer, am längsten Tag. Dazwischen rechnet Maestro nach der Tageslänge.",
    en: "SoC floor in summer, on the longest day. In between Maestro follows the day length.",
  },
  seasonal_reserve_enabled: {
    de: "Die Notstromreserve folgt der Jahreszeit, höher im Winter, niedriger im Sommer.",
    en: "The backup reserve follows the season, higher in winter, lower in summer.",
  },
  reserve_winter_percent: {
    de: "Notstromreserve zur Wintersonnenwende.",
    en: "Backup reserve at the winter solstice.",
  },
  reserve_equinox_percent: {
    de: "Notstromreserve im Sommer, am längsten Tag. Zur Tag-und-Nacht-Gleiche liegt der Wert etwa in der Mitte zwischen Winter und Sommer.",
    en: "Backup reserve in summer, on the longest day. At the equinox the value is roughly halfway between winter and summer.",
  },
  fixed_reserve_enabled: {
    de: "Ersetzt die saisonale und die adaptive Reserve durch einen festen SoC und lädt darunter aus dem Netz.",
    en: "Replaces the seasonal and the adaptive reserve with a fixed SoC and charges from the grid below it.",
  },
  fixed_reserve_soc: {
    de: "Fester SoC der Notstromreserve. Darunter ist die Entladung gesperrt.",
    en: "Fixed backup SoC. Discharge is blocked below it.",
  },
  adaptive_reserve_enabled: {
    de: "Ersetzt den saisonalen Wert durch einen aus dem Hausverbrauch der letzten Tage berechneten Wert, höchstens bis zur Obergrenze.",
    en: "Replaces the seasonal value with one calculated from the house consumption of recent days, up to the ceiling at most.",
  },
  storm_reserve_enabled: {
    de: "Hebt bei relevanter DWD-Warnung die Reserve an. Sinnvoll nur mit Notstrom am E3DC. Die Sensoren wählst du unter Sicherheit in den Zusatzoptionen.",
    en: "Raises the reserve on a relevant DWD warning. Only useful with E3DC backup power. Pick the sensors under Safety in the extra options.",
  },
  storm_reserve_soc: {
    de: "SoC der Unwetterreserve. Darunter ist die Entladung gesperrt, PV lädt weiter.",
    en: "Storm reserve SoC. Discharge is blocked below it; PV charging continues.",
  },
  storm_grid_charge_enabled: {
    de: "Lädt bei Unwetterwarnung aus dem Netz bis zur Unwetterreserve, nicht darüber.",
    en: "During a storm warning, charges from the grid up to the storm reserve, not beyond.",
  },
  seasonal_grid_charge_enabled: {
    de: "Lädt die aktive saisonale oder verbrauchsadaptive Notstromreserve bei Unterschreitung automatisch mit voller Ladeleistung aus dem Netz bis zum oberen Rand des Hysterese-Bands nach.",
    en: "Automatically recharges the active seasonal or consumption-adaptive emergency reserve from the grid at full charge power up to the top of the hysteresis band when SoC drops below the reserve.",
  },
  storm_min_level: {
    de: "Ab dieser Warnstufe greift die Reserve. Stufe 3 entspricht „Unwetter“ beim DWD.",
    en: "Reserve applies from this warning level. Level 3 is “severe weather” at DWD.",
  },
  storm_lead_hours: {
    de: "Wie viele Stunden vor Warnbeginn die Reserve schon gilt.",
    en: "How many hours before the warning starts the reserve already applies.",
  },
  outage_loads_enabled: {
    de: "Im Notstrom hält Maestro Wallbox und Wärmepumpe an. Ist der Schalter an, dürfen sie nach der Startverzögerung wieder laufen und ziehen dann Strom aus dem Akku.",
    en: "On backup power Maestro stops the wallbox and heat pump. With this switch on they may run again after the start delay and then draw from the battery.",
  },
  outage_loads_delay_min: {
    de: "So lange nach Beginn des Netzausfalls bleiben Wallbox und Wärmepumpe noch aus.",
    en: "How long after the grid outage starts the wallbox and heat pump stay off.",
  },
  evcc_enabled: {
    de: "Begrenzt die Entladung, während die Wallbox Sofortladen meldet (EVCC, openWB, go-e, …).",
    en: "Limits discharge while the wallbox reports instant charging (EVCC, openWB, go-e, …).",
  },
  evcc_discharge_limit_w: {
    de: "Höchste Entladung in Watt während Sofortladen, 0 sperrt sie ganz. Ist „Akku versorgt nur das Haus“ an, gilt dieser Wert nur als Rückfall, wenn die Wallbox keine Leistung meldet. Lass dann einen sinnvollen Wert stehen, etwa deinen üblichen Hausverbrauch.",
    en: "Highest discharge in watts during instant charging, 0 blocks it completely. With “Battery supplies only the house” on, this value is only the fallback when the wallbox reports no power. Keep a sensible value here, such as your usual house consumption.",
  },
  evcc_house_limit_enabled: {
    de: "Der Akku deckt während Sofortladen nur den Hausverbrauch, das Auto lädt aus PV und Netz. Braucht den Leistungssensor der Wallbox. Meldet er keine Leistung, gilt das feste Entlade-Limit als Rückfall. Lass dort deshalb einen sinnvollen Wert stehen, 0 sperrt die Entladung.",
    en: "During instant charging the battery only covers house consumption, the car charges from PV and grid. Needs the wallbox power sensor. If it reports no power, the fixed discharge limit applies as a fallback. So keep a sensible value there, 0 blocks discharging.",
  },
  evcc_grid_charge_enabled: {
    de: "Lädt den Akku während Sofortladen aus dem Netz bis zum Ladeende-Ziel, etwa wenn der Arbeitgeber das Auto bezahlt. Nur bei dynamischem Tarif.",
    en: "Charges the battery from the grid during instant charging up to the charge end target, e.g. when your employer pays for the car. Dynamic tariff only.",
  },
  wallbox_enabled: {
    de: "Maestro steuert den Ladestrom der Wallbox nach Überschuss.",
    en: "Maestro controls the wallbox current from surplus.",
  },
  wallbox_type: {
    de: "Welche Wallbox Maestro anspricht. Die Leistungswerte hängen davon ab.",
    en: "Which wallbox Maestro talks to. The power figures depend on it.",
  },
  wallbox_mode: {
    de: "Solar lädt nur aus Überschuss. Solar + Netz holt bei günstigem Strom den vollen Ladestrom aus dem Netz. Sofort lädt immer mit Höchststrom. Aus pausiert die Wallbox-Regelung.",
    en: "Solar charges from surplus only. Solar + grid pulls full charge current from the grid when power is cheap. Now always charges at maximum current. Off pauses wallbox control.",
  },
  wallbox_max_price: {
    de: "Unter dieser Grenze gilt Strom im Modus Solar + Netz als günstig. Der Preis kommt aus dem Preis-Sensor unter Netz und Tarif, die Netzladung-Strategie spielt dafür keine Rolle. Bei HT und NT liegt die Grenze zwischen beiden Preisen. Bei 0 lädt das Auto nur aus Überschuss.",
    en: "Below this limit, power is treated as cheap in Solar + grid mode. The price comes from the price sensor under Grid and tariff, whatever the grid-charging strategy is. With peak and off-peak prices, set the limit between the two. At 0 the car only charges from surplus.",
  },
  wallbox_battery_to_car: {
    de: "Bei Netzladung darf der Hausakku das Auto mitversorgen. Das gilt auch, wenn die Box in Solar + Netz noch lädt, während Maestro sie stoppt, etwa weil sie nach dem Anstecken von selbst gestartet ist. Aus ist der Standard, damit der Akku nur das Haus deckt und nicht ins Auto entlädt.",
    en: "While charging from the grid, the home battery may help power the car. This also applies while the box is still charging in Solar + grid as Maestro stops it, for example after it started on its own when plugged in. Off is the default so the battery only covers the house.",
  },
  wallbox_mode_reset: {
    de: "Nach dem Abstecken wechselt Maestro vom Modus Sofort zurück auf Solar, wenn der Schalter an ist.",
    en: "After unplugging, Maestro switches from Now back to Solar when this is on.",
  },
  wallbox_phases_entity: {
    de: "Optionaler Sensor für die Phasenzahl. Bei E3DC-Wallbox kann Maestro den RSCP-Sensor nutzen, sonst gilt der feste Wert unter Phasen.",
    en: "Optional sensor for the phase count. With an E3DC wallbox Maestro can use the RSCP sensor; otherwise the fixed value under Phases applies.",
  },
  wallbox_included_in_house: {
    de: "Nur anschalten, wenn der Hausverbrauchssensor die Wallbox schon mitzählt (z. B. openWB am EVU-Zähler). Bei einer originalen E3DC-Wallbox aus lassen: Ihr eigener Leistungsmesser steckt nicht im Hausverbrauch.",
    en: "Turn on only if the house consumption sensor already counts the wallbox (e.g. openWB at the utility meter). Leave it off for an original E3DC wallbox: its own power meter is not part of the house consumption.",
  },
  wallbox_min_current: {
    de: "Niedrigster Ladestrom. Darunter schaltet Maestro die Wallbox aus.",
    en: "Lowest charge current. Below it Maestro switches the wallbox off.",
  },
  wallbox_max_current: {
    de: "Höchster Ladestrom, den Maestro der Wallbox gibt.",
    en: "Highest charge current Maestro gives the wallbox.",
  },
  wallbox_min_surplus: {
    de: "Überschuss, ab dem die Wallbox laden darf. Nie weniger als die Leistung beim Mindeststrom (6 A auf 3 Phasen sind rund 4,1 kW).",
    en: "Surplus from which the wallbox may charge. Never less than the power at minimum current (6 A on 3 phases is about 4.1 kW).",
  },
  wallbox_current_entity: {
    de: "Nur generische Wallbox: Entität, in die Maestro den Ladestrom in Ampere schreibt.",
    en: "Generic wallbox only: entity Maestro writes the charge current in amps to.",
  },
  wallbox_priority_enabled: {
    de: "Wartet ein angestecktes Auto auf Solarstrom, bekommt es den Überschuss zuerst. Maestro begrenzt dafür die Akku-Ladung. Gilt in Solar und Solar + Netz, nicht bei Sofort.",
    en: "When a plugged-in car waits for solar power it gets the surplus first. Maestro limits battery charging for that. Applies in Solar and Solar + grid, not in Now.",
  },
  wallbox_priority_min_soc: {
    de: "Unter diesem Akku-Ladestand lädt der Akku wieder zuerst und das Auto wartet. Bei 80 % bekommt das Auto den Überschuss also erst, wenn der Akku mindestens 80 % hat.",
    en: "Below this battery level the battery charges first again and the car waits. At 80 % the car only gets the surplus once the battery is at least 80 %.",
  },
  wallbox_discharge_guard_enabled: {
    de: "Gibt die Akku-Entladung frei, solange das Auto lädt, damit kein Strom aus dem Netz kommt. Die Wallbox wird nicht gestoppt. Hält der Preisplan oder der HT-Schutz den Akku für teure Stunden zurück, bleibt die Entladung gesperrt. Bei Netzladung und während Maestro die Box in Solar + Netz stoppt, bleibt der Akku ebenfalls draußen, außer „Akku darf Auto mitversorgen“ ist an.",
    en: "Opens battery discharge while the car charges so nothing is drawn from the grid. The wallbox is not stopped. When the price plan or HT protection saves the battery for expensive hours, discharge stays locked. During grid charging and while Maestro is stopping the box in Solar + grid, the battery also stays out unless “Battery may supply the car” is on.",
  },
  wallbox_discharge_guard_threshold_w: {
    de: "Ab dieser Wallbox-Leistung gibt der Netzschutz die Akku-Entladung frei.",
    en: "Above this wallbox power the grid protection opens battery discharge.",
  },
  hp_enabled: {
    de: "Gibt die Wärmepumpe nur bei Überschuss und passendem Preis frei.",
    en: "Releases the heat pump only with surplus and a suitable price.",
  },
  hp_min_surplus: {
    de: "Überschuss, ab dem die Wärmepumpe laufen darf.",
    en: "Surplus from which the heat pump may run.",
  },
  hp_shadow: {
    de: "Maestro rechnet und erklärt, schaltet die Wärmepumpe aber nicht.",
    en: "Maestro calculates and explains but does not switch the heat pump.",
  },
  hp_surplus_delay_minutes: {
    de: "So lange muss der Überschuss am Stück anliegen, bevor die Wärmepumpe startet.",
    en: "How long the surplus must last before the heat pump starts.",
  },
  hp_off_surplus: {
    de: "Läuft die Wärmepumpe, bleibt sie an, solange der Überschuss mindestens diesen Wert hat.",
    en: "A running heat pump stays on while the surplus is at least this value.",
  },
  hp_subtract_battery: {
    de: "Zählt nur Überschuss, der nicht in den Akku fließt. Aus: PV minus Hausverbrauch.",
    en: "Counts only surplus that is not going into the battery. Off: PV minus house load.",
  },
  hp_max_price: {
    de: "Über diesem Strompreis bleibt die Wärmepumpe aus.",
    en: "Above this electricity price the heat pump stays off.",
  },
  hp_min_run_minutes: {
    de: "Mindestlaufzeit, damit die Wärmepumpe nicht taktet.",
    en: "Minimum runtime so the heat pump does not short-cycle.",
  },
  hp_min_pause_minutes: {
    de: "Mindestpause zwischen zwei Läufen der Wärmepumpe.",
    en: "Minimum pause between two heat-pump runs.",
  },
  morning_discharge_mode: {
    de: "Wie der Akku vor dem PV-Tag geleert wird: aus, passiv und active_house (nur Ladung sperren, Haus läuft über den Akku) oder active_grid (aktiv, auch ins Netz).",
    en: "How the battery is emptied before the PV day: off, passive and active_house (block charging only, battery covers the house), or active_grid (active, may export).",
  },
  morning_unload_soc: {
    de: "SoC, auf den die Vorentladung am Morgen hinuntergeht. Nie unter einem aktiven Schnellboden.",
    en: "SoC the morning pre-discharge goes down to. Never below an active fast-charge floor.",
  },
  modul3_tariff_slots: {
    de: "NT als Niedrig und HT als Hoch, nur in den gewählten Quartalen, ohne Kopie in die Slot-Liste. Geladen wird nur mit der Netzladung-Strategie „Zeitfenster“. Ersetzt den alten ht_*-Slot.",
    en: "NT as Low and HT as High, only in the selected quarters, not copied into the slot list. Charging needs the grid charging strategy “Time window”. Replaces the legacy ht_* slot.",
  },
  modul3_quarters: {
    de: "Außerhalb dieser Quartale gilt alles als Standardlast, auch für Netzladung über Modul-3-Slots und gespeicherte NT/HT-Kopien. Mindestens zwei Quartale.",
    en: "Outside these quarters everything is standard tariff, including grid charging via Module 3 slots and stored NT/HT copies. At least two quarters.",
  },
  morning_unload_start_soc: {
    de: "Erst oberhalb dieses SoC startet die Vorentladung.",
    en: "Pre-discharge starts only above this SoC.",
  },
  pre_discharge_offset_h: {
    de: "Stunden vor dem Ladestart, ab denen vorentladen wird.",
    en: "Hours before charge start when pre-discharge may begin.",
  },
  pre_discharge_max_power_w: {
    de: "Höchste Leistung der Vorentladung.",
    en: "Highest power of the pre-discharge.",
  },
  pre_discharge_tibber_auto: {
    de: "Entlädt morgens nur, wenn der Strompreis unter der Tibber-Schwelle liegt.",
    en: "Discharges in the morning only when the price is under the Tibber threshold.",
  },
  morning_grid_export_threshold: {
    de: "Unter diesem Preis darf die Vorentladung ins Netz gehen.",
    en: "Below this price the pre-discharge may export to the grid.",
  },
  regelung_aktiv: {
    de: "Hauptschalter. Aus heißt: Maestro sendet keine Limits mehr. Beim Ausschalten wählst du 1, 3, 6, 12 oder 24 Stunden oder dauerhaft. Die Stellung und die restliche Zeit bleiben nach einem Neustart.",
    en: "Master switch. Off means Maestro stops sending limits. Turning it off offers 1, 3, 6, 12 or 24 hours, or until turned on. The position and the time left survive a restart.",
  },
  auto_mode_enabled: {
    de: "Rechnet einmal täglich passende Regelparameter aus dem Verbrauchs- und PV-Verlauf aus. Braucht mindestens 7 Tage Daten.",
    en: "Works out fitting control parameters once a day from consumption and PV history. Needs at least 7 days of data.",
  },
  auto_mode_objective: {
    de: "Worauf die Auto-Optimierung achtet: Eigenverbrauch, Kosten oder CO₂.",
    en: "What the auto optimisation aims for: self-consumption, cost or CO₂.",
  },
  force_discharge: {
    de: "Entlädt den Akku mit der eingestellten Leistung, unabhängig vom Plan.",
    en: "Discharges the battery at the set power, ignoring the plan.",
  },
  force_discharge_power_w: {
    de: "Leistung der erzwungenen Entladung in Watt.",
    en: "Power of the forced discharge in watts.",
  },
  discharge_lock: {
    de: "Sperrt oder begrenzt die Entladung. PV darf weiter in den Akku. 0 W = voll sperren.",
    en: "Locks or limits discharge. PV may still charge the battery. 0 W = full lock.",
  },
  discharge_lock_power_w: {
    de: "Maximale Entladeleistung bei aktiver Entladesperre in Watt. 0 = voll sperren.",
    en: "Maximum discharge power while the discharge lock is on, in watts. 0 = full lock.",
  },
  soc_hysteresis_percent: {
    de: "SoC-Änderung, die Maestro ignoriert, damit die Regelung nicht pendelt.",
    en: "SoC change Maestro ignores so control does not hunt.",
  },
  reserve_release_margin: {
    de: "Abstand über der Reserve-Sperrgrenze, ab dem die Entladung nach dem Nachladen wieder freigegeben wird (fängt E3DC-SoC-Nachkorrekturen ab). Unter 3 % kann die Regelung nach dem Nachladen zwischen Laden und Entladen pendeln.",
    en: "Margin above the reserve hold level before discharge is released again after a grid top-up (absorbs upward E3DC SoC adjustments). Below 3 % control may alternate between charging and discharging after a top-up.",
  },
  charge_ramp_w_per_cycle: {
    de: "Wie schnell die Ladeleistung pro Takt ansteigen darf.",
    en: "How fast charge power may rise per cycle.",
  },
  update_interval: {
    de: "Sekunden zwischen zwei Regel-Durchläufen. Standard 30 s, möglich 10–120 s.",
    en: "Seconds between two control cycles. Default 30 s, range 10–120 s.",
  },
  watchdog_timeout: {
    de: "Nach diesen Sekunden ohne Kontakt hebt der Wechselrichter die Limits auf.",
    en: "After these seconds without contact the inverter clears the limits.",
  },
  debug: {
    de: "Schreibt ausführliche Regelentscheidungen ins Log.",
    en: "Writes detailed control decisions to the log.",
  },
  reset_stats: {
    de: "Setzt die Tageszähler zurück. Die Regelung selbst bleibt, wie sie ist.",
    en: "Resets the daily counters. Control itself stays as it is.",
  },
  clear_limits: {
    de: "Hebt die gesetzten Lade- und Entladelimits am Wechselrichter sofort auf.",
    en: "Clears the charge and discharge limits on the inverter immediately.",
  },
};

export const settingTip = (language: string, key: string): string | undefined => {
  const tip = SETTING_TIPS[key];
  if (!tip) return undefined;
  return language.toLowerCase().startsWith("de") ? tip.de : tip.en;
};
