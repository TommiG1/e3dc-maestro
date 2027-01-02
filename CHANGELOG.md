# Changelog

Alle nennenswerten Änderungen an **E3DC Maestro** — aus Nutzersicht.

Neue Punkte bitte oben unter **[Unreleased]** ergänzen und beim Release in
einen eigenen Versionsabschnitt verschieben.

---

## [Unreleased]

---

## [0.8.0-beta.13] – Batteriegesundheit und Reserve-Fixes (2027-01-02)

Beta nach 0.8.0-beta.12. Ausführlich: [docs/release-notes/v0.8.0-beta.13.md](docs/release-notes/v0.8.0-beta.13.md).

### Neu
- **Batteriegesundheit unter Anlage → Batterie.** Maestro misst, wie viel Energie der Akku bei tiefen Entladungen wirklich abgibt, und sucht frühere Entladungen in der Langzeitstatistik. Das Diagramm zeigt den Median je Monat, den vom Gerät gemeldeten SOH und die Garantiegrenze, sobald du die Kapazität aus dem Datenblatt einträgst. Eine Einschätzung gibt es ab drei Vollmessungen im laufenden Betrieb. An der Regelung ändert sich dadurch nichts.

### Behoben
- **Saisonale Reserve gibt die Entladung um Mitternacht nicht mehr zu früh frei (Issue #76).** Die saisonale Notstromreserve sinkt im ersten Halbjahr jeden Tag ein kleines Stück. War die Entladung nach dem Nachladen der Reserve gesperrt, hob schon diese winzige Änderung die Sperre auf. Der Akku entlud sich bis zur Reserve und lud danach wieder aus dem Netz. Die Sperre bleibt jetzt bestehen, bis der eingestellte Abstand für die Entladefreigabe erreicht ist. Das gilt auch für die verbrauchsabhängige Reserve.
- **Entladesperre über der Notstromreserve übersteht einen Neustart.** Nach dem Nachladen der Reserve bleibt die Entladung gesperrt, bis der Akku ein Stück darüber liegt. Startete Home Assistant in dieser Zeit neu oder lud Maestro nach geänderten Einstellungen neu, fiel die Sperre weg. Der Akku entlud sich bis zur Reserve und lud danach wieder aus dem Netz. Maestro merkt sich den Stand jetzt dauerhaft.

### Geändert
- **Schnelllade-Boden zeigt nachts, dass er auf PV wartet (Issue #76).** Bisher stand auch ohne Sonne in der Erklärung, der Akku werde mit vollem PV-Überschuss geladen. Das klang nach einer Ladung aus dem Netz. An der Regelung ändert sich nichts.
- **Hinweis zur abweichenden Batteriekapazität nennt auch Alterung.** Liegt der gemessene Wert deutlich unter dem Neuzustand, verweist der Hinweis jetzt auf den Verlauf der Batteriegesundheit.

---

## [0.8.0-beta.12] – Preis-Sensor in Cent (2027-01-01)

Hotfix nach 0.8.0-beta.11. Ausführlich: [docs/release-notes/v0.8.0-beta.12.md](docs/release-notes/v0.8.0-beta.12.md).

### Behoben
- **Preis-Sensor in Cent wird richtig gerechnet.** Liefert der Preis-Sensor ct/kWh oder €/MWh, rechnet Maestro den aktuellen Preis jetzt in €/kWh um. Bisher galten 25 ct als 25 €, und Kosten, Ersparnis und Preisgrenzen stimmten nicht. Bereits aufgezeichnete Tage bleiben unverändert.

---

## [0.8.0-beta.11] – Anlagenbild, neuer Wallbox-Tab und Servicefall (2027-01-01)

Beta nach 0.8.0-beta.10. Ausführlich: [docs/release-notes/v0.8.0-beta.11.md](docs/release-notes/v0.8.0-beta.11.md).

### Neu
- **Servicefall unter Tools.** Stellt zu einem Problem mit Akku, PV-Ertrag, Netz oder Steuerbefehlen die passenden Messwerte zusammen, samt Anschreiben und Druckansicht für den Installateur. Bei jedem Abschnitt steht die Quelle. Maestro verschickt nichts.
- **Ursache mit der eigenen KI untersuchen.** Im Servicefall kann deine KI auf Wunsch Vermutungen aufstellen und Prüfungen aus einer festen Liste wählen, die Maestro mit deinen Messwerten nachrechnet. Du gibst frei, welche Bereiche sie sehen darf, und liest den ersten Auftrag vor dem Senden.
- **Warum-Fragen zu früheren Tagen.** Maestro merkt sich Entscheidungen und geänderte Einstellungen 30 Tage lang, auch über einen Neustart. Fragen wie „Warum gestern um 18 Uhr?“ oder „Warum am 2.1. um 7:15?“ greifen darauf zu.
- **Sofortladen: Akku versorgt nur das Haus.** Lädt eine openWB, evcc oder andere Wallbox sofort, kann die Entladung jetzt laufend dem Hausverbrauch folgen. Der Akku deckt das Haus, das Auto lädt aus PV und Netz. Bisher gab es nur die Sperre oder einen festen Wert. Der neue Schalter ist ab Werk aus und braucht den Leistungssensor der Wallbox.
- **Wallbox-Tab zeigt ein- oder dreiphasiges Laden.** Meldet ein Sensor die Phasenzahl, steht beim Laden farbig „Lädt 1-phasig“ oder „Lädt 3-phasig“. Bisher blieb der Hinweis immer grau.
- **Ladestrom auch bei selbst regelnder Wallbox.** Steuert zum Beispiel die openWB, zeigt der Strombalken im Wallbox-Tab jetzt den gemessenen Ladestrom. Dafür braucht Maestro einen Sensor für die Phasenzahl. Bisher blieb der Balken leer.
- **Lademodus in der Hero-Karte.** Die Knöpfe steuern das Gerät, das gerade regelt: Maestro, die openWB oder den Sonnenmodus der E3DC-Wallbox.
- **Dein Auto im Wallbox-Tab.** Ein animiertes Fahrzeug zeigt Akkustand, Stecker und Ladung. Sechs Fahrzeugtypen stehen zur Wahl, vom Kompaktwagen bis zum Sportwagen. Die Punkte im Ladekabel haben die Farbe der Stromquelle. Bei einer openWB kommen Name, Akkustand und Ladeziel automatisch, Reichweite, Akkugröße und bis zu vier weitere Fahrzeugwerte wählst du in den Einstellungen.
- **Ladevorgang, Stromherkunft und Wallbox-Modus.** Der Wallbox-Tab zeigt, wie viel seit dem Anstecken geladen wurde und wie viel davon aus Sonne, Akku und Netz kam, live und für den ganzen Ladevorgang. Dazu kommt der Modus, der an der Wallbox eingestellt ist. Das funktioniert mit openWB und E3DC-Wallbox gleich und ändert nichts an der Regelung.
- **Anlage als Bild.** Der Tab Anlage zeigt oben PV, Speicher, Haus und Netz rund um dein Gerät, mit laufenden Energieflüssen, Akkustand, Notstromreserve und Tageswerten. Du kannst zwischen Anlagenbild, Röntgenblick und Tagesring wechseln. Der Röntgenblick zeigt Messwerte an Wechselrichter und Batterie, zum Beispiel PV-Strings, Abregelung, Temperaturen und Zellspreizung. Der Tagesring zeigt den heutigen Tag aus Verlauf und Prognose.
- **Passende Zeichnung zu deinem Gerät.** Zur Wahl stehen S10 E, S10 E Pro, S10 Compact, S10 X, S20 X und One. Maestro erkennt das Modell, wenn das Gerät es meldet, sonst wählst du es selbst.
- **Tools mit KI auf einen Blick.** Der Tools-Bereich trennt jetzt zwischen „Berechnen und prüfen“ und „Mit KI-Unterstützung“. Monatsbericht und Servicefall tragen am Symbol die Fahne „AI inside“, und ein Satz sagt, was deine KI dort beiträgt. Beide arbeiten auch ohne KI. Ist noch keine eingerichtet, steht das daneben und die Fahne ist grau.
- **Abstand der Entladefreigabe einstellbar.** Nach dem Nachladen der Notstromreserve bleibt die Entladung gesperrt, bis der Akku ein Stück über der Reserve liegt. Dieser Abstand ist jetzt ein Regler unter Einstellungen → System, Standard bleiben 3 %. Danke an @blue-bean (PR 73).

### Geändert
- **Neue Reihenfolge in der Navigation.** Anlage und Wallbox stehen jetzt direkt unter Live, danach folgen Prognose, Preisplan, Entscheidung, Tools und Einstellungen. Das gilt auch für die Leiste auf dem Handy.
- **Hilfe zu den Berichten ergänzt.** Unter „Fragen und Antworten“ steht jetzt Schritt für Schritt, wie du eine KI für den KI-Bericht einrichtest und was hilft, wenn er nicht geschrieben wird.

### Behoben
- **Nachladen der Notstromreserve stoppt rechtzeitig.** Übersprang der Akkustand die Zielmarke, zum Beispiel von 31 auf 33 % bei 30 % Reserve, lud Maestro bis 35 % aus dem Netz weiter. Jetzt endet das Laden sofort, die Entladung bleibt wie bisher bis zur Freigabe gesperrt. Danke an @blue-bean (PR 74).
- **Zeitmessung für langsame Sensor-Updates erfasst jetzt jede Speicherbereinigung (Issue #67).** Bisher fehlten Läufe von Python, die beim Zusammenstellen der Prognosekurven auftraten, `full gc runs 0` war dort also nicht aussagekräftig. Die Protokollzeile `Slow state write` nennt jetzt Dauer und Anzahl der Läufe (`gc`) und die Rechenzeit (`cpu`). Sie erscheint auch dann, wenn sich am Sensor nichts geändert hat. An der Regelung ändert sich nichts.

---

## [0.8.0-beta.10] – Monatsbericht, KI-Bericht und Audit (2026-12-31)

Beta nach 0.8.0-beta.9. Ausführlich, mit Anleitung zur KI-Anbindung: [docs/release-notes/v0.8.0-beta.10.md](docs/release-notes/v0.8.0-beta.10.md).

### Neu
- **Monatsbericht unter Tools.** Am Ersten des Monats rechnet Maestro ab 6 Uhr den Vormonat aus deinen gespeicherten Messwerten: Kosten, Energie, Autarkie und PV-Prognose, dazu der Vergleich mit Vormonat und Vorjahr. Auffälligkeiten wie teure Netzladung oder ein besonders teurer Tag stehen als Sätze darunter. Den laufenden Monat und die zwölf Monate davor kannst du auch von Hand berechnen lassen.
- **Audit unter Tools.** Maestro prüft in 65 Punkten Messwerte, Anlagendaten, Notstromreserven, Laden aus der Sonne, Prognose, Tarif, Auto, Wärmepumpe, Akkugesundheit, die Regelung selbst und einen möglichen Ausbau. Dazu spielt es deine gemessenen Stunden der letzten zwölf Monate mit der echten Regellogik durch und zeigt, was eine Änderung gebracht hätte. Empfohlen wird nur, was auch in der Gegenprobe hilft. Mit zwei Reglern siehst du, was deine Notstromreserve im Winter und im Sommer kostet. Das Audit startet nur auf Knopfdruck.
- **Aus dem Audit direkt zur Einstellung.** „Zur Einstellung“ öffnet die passende Stelle und hebt sie hervor. Steht der bessere Wert fest, kannst du ihn mit „Übernehmen“ setzen. Vorher siehst du alten und neuen Wert und bestätigst, danach kannst du die Änderung rückgängig machen. Von allein ändert das Audit nichts.
- **Spendenhinweis in den Berichten.** Unter Monatsbericht, KI-Bericht und Audit steht jetzt, wie du das Projekt unterstützen kannst, wenn dir ein Bericht geholfen hat.
- **KI-Bericht zum Monatsbericht.** Auf Wunsch schreibt deine eigene KI aus dem Monatsbericht eine Analyse mit konkreten Schritten, zum Beispiel zu Dauerlast, Akku, Auto, Prognose, Tarif und Ausbau. Maestro rechnet alle Werte, legt die Rangfolge fest und prüft den Text. Der KI-Bericht ist ab Werk aus. Vor dem Einschalten siehst du genau, welche Werte an die KI gehen. Du brauchst Home Assistant ab 2025.7 und eine eingerichtete KI-Aufgabe.

### Behoben
- **Tarif-Zeitmaschine rechnet deinen dynamischen Tarif mit den echten Preisen.** Die gespeicherten Werte des Preis-Sensors wurden bisher nicht gelesen. Der aktuelle Tarif lief deshalb immer über Börsenpreis plus Aufschlag. Decken die gespeicherten Preise mindestens die Hälfte des Zeitraums ab, nutzt Maestro sie jetzt.

---

## [0.8.0-beta.9] – Preisplan rechnet bei langen Preisblöcken genau (2026-12-29)

Beta nach 0.8.0-beta.8. Ausführlich: [docs/release-notes/v0.8.0-beta.9.md](docs/release-notes/v0.8.0-beta.9.md).

### Behoben
- **Preisplan schätzt PV und Verbrauch bei Octopus mit Modul 3 richtig.** Gilt ein Preis über mehrere Stunden, las der Preisplan PV und Verbrauch nur in der Mitte dieses Blocks ab. Für 7:00 bis 17:15 Uhr zählte damit die Mittagssonne den ganzen Tag, und nachts wurde zu wenig geladen. Lange Preisblöcke werden jetzt in Viertelstunden berechnet. Das gilt für jeden Preis-Sensor mit solchen Blöcken.

---

## [0.8.0-beta.8] – Octopus-Preise im Preisplan, saisonale Reserve aus dem Netz laden (2026-12-29)

Beta nach 0.8.0-beta.7. Ausführlich: [docs/release-notes/v0.8.0-beta.8.md](docs/release-notes/v0.8.0-beta.8.md).

### Neu
- **Octopus Germany mit Modul 3 direkt als Preisquelle.** Der Sensor „Electricity Price with Variable Grid Fee“ liefert jetzt auch die Preise des ganzen Tages für den Preisplan. Bei Tarifen mit festen Zeiten wie Octopus Go plant Maestro damit über Mitternacht hinaus. Das Netzentgelt wird nicht doppelt gezählt, auch wenn „Modul 3 nutzen“ an ist.
- **Octopus Heat und Go ohne Modul 3 im Preisplan.** Aus dem Sensor „Electricity Price“ von Octopus Germany liest Maestro jetzt die festen Zeitfenster mit ihren Preisen und plant damit die nächsten 48 Stunden. Bisher fehlte dem Preisplan dort die Preiskurve.
- **Saisonale Notstromreserve aus dem Netz nachladen.** Der neue Schalter „Saisonale Reserve aus dem Netz laden“ füllt den Akku wieder auf, wenn er unter die saisonale oder adaptive Reserve fällt. Geladen wird mit voller Leistung bis zur SoC-Hysterese über der Reserve, bei 30 % und 2 % Hysterese also bis 32 %, unabhängig vom Strompreis und von der Grenze „Max. Netzladung/Tag“. Der Schalter steht unter Einstellungen → Sicherheit und in der Live-Ansicht unter „Akku-Steuerung“. Er ist ab Werk aus, dann bleibt alles wie bisher. Danke an @blue-bean für den Beitrag ([PR #72](https://github.com/TommiG1/e3dc-maestro/pull/72)).

### Behoben
- **Einrichtung scheitert nicht mehr am Standort.** Liefert Home Assistant die Koordinaten des Zuhauses als Text, brach Maestro mit „must be real number, not str“ ab. Die Werte werden jetzt in Zahlen umgewandelt.

---

## [0.8.0-beta.7] – Debug-Download mit Strompreis und Wallbox-Status (2026-12-24)

Beta nach 0.8.0-beta.6. Ausführlich: [docs/release-notes/v0.8.0-beta.7.md](docs/release-notes/v0.8.0-beta.7.md).

### Geändert
- **Debug-Download zeigt Preis und Wallbox.** Die Datei enthält jetzt den aktuellen Wert des Preis-Sensors, den Preis für Akku und Wallbox sowie den Wallbox-Status mit Begründung und Verlauf.

---

## [0.8.0-beta.6] – Regler ohne Verstellen beim Scrollen, Nachtladen mit HT und NT (2026-12-24)

Beta nach 0.8.0-beta.5. Ausführlich: [docs/release-notes/v0.8.0-beta.6.md](docs/release-notes/v0.8.0-beta.6.md).

### Behoben
- **Regler verstellen sich beim Scrollen nicht mehr.** Am Handy ändert ein Regler seinen Wert nur noch, wenn du klar seitwärts ziehst. Antippen und Scrollen lassen ihn stehen. Links ist mehr Abstand zum Rand.
- **Solar + Netz kennt den Strompreis bei jeder Netzladung-Strategie.** Bisher las die Wallbox den Preis-Sensor nur bei eingeschaltetem dynamischem Tarif. Mit der Strategie „Zeitfenster“ stand dort „kein Strompreis verfügbar“. Wer Preis-Sensor und Preisgrenze schon gesetzt hat, lädt das Auto jetzt unter der Grenze aus dem Netz.

### Geändert
- **Hilfe zum Nachtladen mit HT und NT.** Die Texte erklären, dass Solar + Netz einen Preis-Sensor braucht, und nennen Octopus Germany als Quelle.

---

## [0.8.0-beta.5] – Kein Entladeschub nach dem Nachladen der Reserve (2026-12-24)

Beta nach 0.8.0-beta.4. Ausführlich: [docs/release-notes/v0.8.0-beta.5.md](docs/release-notes/v0.8.0-beta.5.md).

### Behoben
- **Kurzer Entladeschub nach dem Nachladen der Notstromreserve (Issue #69).** Korrigiert der E3DC den Ladestand nach dem Laden um bis zu 2 % nach oben, bleibt die Entladung jetzt gesperrt. Sie wird erst 3 % über der Sperrgrenze wieder frei, bei 30 % Reserve und 2 % Hysterese also ab 35 %. Das gilt auch für die Unwetterreserve mit Netzladung.

### Geändert
- **Prognosesensor schlanker und Zeitmessung genauer (Issue #67).** Die Prognosekurven werden nur noch bei Änderungen neu gebaut. Die Protokollzeile `Slow state write` trennt jetzt das Lesen der Sensordaten vom Verteilen in Home Assistant und nennt Speicherbereinigungen von Python.

---

## [0.8.0-beta.4] – Notstromreserve bleibt im Normalbetrieb erhalten (2026-12-23)

Beta nach 0.8.0-beta.3. Ausführlich: [docs/release-notes/v0.8.0-beta.4.md](docs/release-notes/v0.8.0-beta.4.md).

### Geändert
- **Die feste Notstromreserve wird im Normalbetrieb nicht mehr unterschritten (Issue #69).** Maestro sperrt die Entladung jetzt um die SoC-Hysterese über der Reserve, bei 30 % und 2 % Hysterese also ab 32 %. Korrigiert der E3DC den Ladestand nach dem Entladen noch um 1 bis 2 % nach unten, bleibt die Reserve erhalten und es wird kein Netzstrom gekauft. Die Netzladung startet erst unter der Reserve und lädt bis zum oberen Rand des Puffers, höchstens bis 100 %. Das gilt auch für die Unwetterreserve mit Netzladung.

---

## [0.8.0-beta.3] – Kein Pendeln mehr an der festen Notstromreserve (2026-12-21)

Beta nach 0.8.0-beta.2. Ausführlich: [docs/release-notes/v0.8.0-beta.3.md](docs/release-notes/v0.8.0-beta.3.md).

### Behoben
- **Pendeln an der festen Notstromreserve (Issue #69).** Der Akku entlud bis zur Reserve, rutschte ein Prozent darunter und wurde mit voller Leistung aus dem Netz bis Reserve plus Hysterese geladen. Kurz danach gab Maestro die Entladung wieder frei, und das Spiel begann von vorn. Jetzt startet die Netzladung erst, wenn der Ladestand um die SoC-Hysterese unter die Reserve fällt, und lädt nur bis zur Reserve selbst. Schwankungen direkt an der Reserve kaufen keinen Netzstrom mehr. Das gilt auch für die Unwetterreserve mit Netzladung.
- **Reserve 100 %.** Maestro wollte bis 102 % laden und blieb dadurch dauerhaft in der Netzladung. Das Ziel liegt jetzt nie über der Reserve.

---

## [0.8.0-beta.2] – Zeitmessung für langsame Sensor-Updates (2026-12-20)

Beta nach 0.8.0-beta.1. Ausführlich: [docs/release-notes/v0.8.0-beta.2.md](docs/release-notes/v0.8.0-beta.2.md).

### Neu
- **Diagnose für die Warnung „Updating state ... took ... seconds" (Issue #67).** Dauert das Schreiben eines großen Sensors, zum Beispiel der SoC-Trajektorie, länger als 100 ms, schreibt Maestro eine Zeile ins Protokoll, die zeigt, wo die Zeit hängt. Sonst bleibt das Protokoll unverändert, an der Regelung ändert sich nichts.

---

## [0.8.0-beta.1] – Tools, Tarif-Zeitmaschine und Warum per Assist (2026-12-19)

Beta nach 0.7.2-beta.1. Ausführlich: [docs/release-notes/v0.8.0-beta.1.md](docs/release-notes/v0.8.0-beta.1.md).


### Neu
- **Tools.** In der Seitenleiste liegt Tools neben den Einstellungen. Darin rechnest du Mehr Akku oder PV und die Tarif-Zeitmaschine. Die Zeitmaschine rechnet deine letzten zwölf Monate gegen bis zu drei andere Tarife, fest, dynamisch oder mit Modul 3. Oben steht eine klare Aussage, was günstiger oder teurer wäre, dazu ein Monatsdiagramm in Grün und Rot. Alle Beträge sind Netto, die Einspeisevergütung ist abgezogen und pro Tarif aufgeschlüsselt. Wahlweise rechnet Maestro nur den Tarifwechsel oder zusätzlich mit einem nach Preisplan gesteuerten Akku. Für dynamische Tarife lädt Maestro die Börsenpreise einmalig nach Rückfrage von Energy-Charts (Fraunhofer ISE) und speichert sie lokal.
- **Warum per Sprachassistent.** Unter Einstellungen → System richtet ein Knopf fertige Sätze für Assist ein. Danach beantwortet Maestro Fragen wie „Warum lädt der Akku aus dem Netz?“. Die neue Aktion `e3dc_maestro.explain` liefert dieselbe Erklärung für Automationen und Push.

### Behoben
- **Tarif-Zeitmaschine, Laden.** Wenn Energy-Charts kurz mit 429 antwortet, versucht Maestro den Monat erneut und behält schon geladene Tage. Ein leerer Tarifname blockiert den Vergleich nicht mehr, und die Meldung kommt nicht mehr vom Sprachassistenten.

---

## [0.7.2-beta.1] – Preisplan lädt auch nach der Reserve-Nachladung (2026-12-19)

Beta nach 0.7.1. Ausführlich: [docs/release-notes/v0.7.2-beta.1.md](docs/release-notes/v0.7.2-beta.1.md).

### Behoben
- **Geplante Netzladung nach der Reserve-Nachladung.** Die Entladesperre im Hysterese-Band über der festen Reserve oder Unwetterreserve blockiert keine Netzladung von Preisplan, günstigem Slot oder EVCC-Sofortladen mehr (Issue #68).
- **Einspeisebegrenzung** behält bei ihrer internen Prüfung die laufende Reserve-Nachladung und Sperre bei.
- **Prognose** hält den Akku nach einer Reserve-Nachladung wie die Regelung auf Reserve plus Hysterese.

---

## [0.7.1] – Weihnachten auf Live (2026-12-17)

Kleines Release nach 0.7.0. Ausführlich: [docs/release-notes/v0.7.1.md](docs/release-notes/v0.7.1.md).

### Neu
- **Weihnachtliche Live-Ansicht.** Rund um die Feiertage zeigt Maestro auf Live eine kleine Überraschung. Ein Schalter oben neben Hell/Dunkel schaltet sie bei Bedarf aus.

---

## [0.7.0] – Netzausfall, Winter und Prognosen (2026-12-08)

Stabiles Release nach 0.6.0. Enthält 0.6.1-beta.1 bis beta.6 und die Notstrom-Änderungen danach. Ausführlich: [docs/release-notes/v0.7.0.md](docs/release-notes/v0.7.0.md).

### Neu
- **Netzausfall und Notstrom.** Rotes Band und Chip auf Live, Sensor `binary_sensor.e3dc_maestro_netzausfall_erkannt`, Push an gewählte Companion-Apps beim Ausfall und bei Rückkehr des Netzes.
- **Schnee auf den Modulen.** Schalter im Steuerungsmenü: Maestro plant heute und morgen mit 0 kWh PV. Geht von selbst aus, sobald die PV 20 Minuten lang mindestens die Hälfte der Prognose erreicht, spätestens nach sieben Tagen.
- **DWD-Unwetterreserve.** Ab Warnstufe 3 hebt Maestro die Notstromreserve vor dem Unwetter an. Netzladung dafür nur mit eigenem Schalter.
- **PV-Prognose-Korrektur.** Lernt die Abweichung von Solcast, Forecast.Solar oder Helios, zuerst nur als Diagnose-Sensor.
- **Netzladung gleichmäßig verteilen** (Expertenansicht, nur wenn Just-in-Time aus ist).
- **Warnung bei falscher Akkukapazität** unter Einstellungen → System → Reparaturen.
- **Hinweis auf der Preisplan-Seite**, wenn ein PV-Prognose-Sensor eingetragen ist, der Plan aber mit der Historie rechnet.

### Geändert
- **Notstrom hat Vorrang vor der Regelung.** Maestro hebt alle Lade- und Entladelimits auf, schon ab dem ersten Takt und auch bei Entladesperre, Notstromreserve oder Preisplan.
- **Wallbox und Wärmepumpe im Notstrom aus.** Der Schalter *Großverbraucher im Notstrom* erlaubt sie wieder, nach der *Notstrom Startverzögerung* (Standard 15 Minuten). Eine Wallbox im Modus Aus bleibt unberührt.
- **Akku hält, solange Just-in-Time wartet.** Die Entladung im günstigen Fenster ist schon vor dem Start der Netzladung gesperrt (Schalter „Entladung im low-Slot nach Ziel sperren“, Standard an).
- **Just-in-Time startet früher und lädt durch.** Die Startzeit rechnet mit 80 % der maximalen Ladeleistung.
- **Prognosebasierte Netzladung nutzt P10**, wenn der Sensor sie liefert.
- **Debug-Download** klappt am Rechner und in der Companion-App (Discussion #50).
- **Preisplan nennt den Verschleiß**, Preise mit vier Nachkommastellen, Schutz-Einstellungen aufgeräumt, Schnee in Entscheidung, Fluss und Tagesprognose.

### Behoben
- **Open-Meteo Solar Forecast** wird vom Preisplan gelesen (Attribut `watts`, Discussion #56).
- **Helios Forecast** liefert Stundenprofile über `watts`.
- **PV-Prognose-Sensoren** speichern ohne Neuladen der Integration.
- **Preise für morgen vor 12:45 Uhr** erscheinen blass als Prognose.
- **Entity-Felder** speichern keinen halb getippten Suchtext mehr, Meldungen „Gespeichert“ und Fehler stehen nicht mehr gleichzeitig da.
- **Wallbox-Hinweis** nennt den E3DC-Schalter „Ladepriorität“.

### Hinweise
- Wer das alte Verhalten im günstigen Fenster will, schaltet „Entladung im low-Slot nach Ziel sperren“ aus.
- Der Netzausfall-Push ist aus; Empfänger unter Einstellungen → Sicherheit wählen.

---

## [0.6.1-beta.6] – Debug-Download repariert (2026-12-05)

Beta nach 0.6.1-beta.5. Ausführlich: [docs/release-notes/v0.6.1-beta.6.md](docs/release-notes/v0.6.1-beta.6.md).

### Behoben
- **Debug herunterladen klappt wieder.** Am Rechner wieder über den Weg aus beta.4, in der Companion-App über einen signierten Link von Home Assistant. Eine nach dem Update noch offene alte Seite findet ihren Weg wieder (Discussion #50).
- **Fehlermeldung beim Download** rät zum Neuladen der Seite statt der Integration.

---

## [0.6.1-beta.5] – Schnee, Unwetter und bessere Prognosen (2026-12-05)

Beta nach 0.6.1-beta.4. Ausführlich: [docs/release-notes/v0.6.1-beta.5.md](docs/release-notes/v0.6.1-beta.5.md).

### Neu
- **Schnee auf den Modulen.** Schalter im Steuerungsmenü: Maestro plant heute und morgen mit 0 kWh PV. Geht von selbst aus, sobald die PV 20 Minuten lang mindestens die Hälfte der Prognose erreicht, spätestens nach sieben Tagen.
- **PV-Prognose-Korrektur.** Lernt die Abweichung von Solcast, Forecast.Solar oder Helios. Zuerst nur als Diagnose-Sensor, einschalten erst, wenn die korrigierte Trefferquote klar besser ist.
- **DWD-Unwetterreserve.** Ab Warnstufe 3 hebt Maestro die Notstromreserve vor dem Unwetter an. Netzladung dafür nur mit eigenem Schalter. Auch im Dialog Akku-Steuerung der Live-Ansicht.

### Verbessert
- **Debug-Log auch in der App.** Der Download läuft über Home Assistant statt über den Browser und klappt damit auch in der Companion-App (Discussion #50).
- **Preisplan nennt den Verschleiß** in der Meldung, wenn keine Netzladung geplant ist (Discussion #50).
- **Preise feiner einstellbar.** €/kWh-Eingaben mit vier Nachkommastellen (Discussion #48).
- **Schutz-Einstellungen aufgeräumt.** Unwetterreserve als eigener Abschnitt, adaptive Reserve als eine Karte.
- **Schnee in Entscheidung, Fluss und Tagesprognose.** Hinweis auf der Seite Entscheidung, Schneeflocke am PV-Knoten, Tagesprognose und Restprognose zeigen 0 kWh.

---

## [0.6.1-beta.4] – Akku hält im günstigen Fenster (2026-12-03)

Beta nach 0.6.1-beta.3. Ausführlich: [docs/release-notes/v0.6.1-beta.4.md](docs/release-notes/v0.6.1-beta.4.md).


### Geändert
- **Akku hält, solange Just-in-Time wartet.** Im günstigen Fenster sperrt Maestro die Entladung jetzt auch vor dem Start der Netzladung, nicht erst nach erreichtem Ziel. Das Haus läuft dann aus dem günstigen Netz, statt den Akku zu leeren und ihn später wieder aufzuladen. PV darf weiter laden. Gilt mit dem Schalter „Entladung im low-Slot nach Ziel sperren“ (Standard an).
- **Just-in-Time startet früher und lädt durch.** Die Startzeit rechnet mit 80 % der maximalen Ladeleistung, weil die Netzladung die volle Leistung selten erreicht. Einmal gestartet, lädt sie bis zum Ziel, statt bei ganzen SoC-Schritten wieder zu pausieren.
- **Prognosebasierte Netzladung nutzt P10.** Liefert die PV-Prognose eine pessimistische Schätzung (Solcast `pv_estimate10`), rechnet der Bedarf bis zum nächsten günstigen Fenster damit. Ohne P10 bleibt es bei P50 mit Abschlag.

### Neu
- **Netzladung gleichmäßig verteilen** (Expertenansicht, nur wenn Just-in-Time aus ist). Das günstige Fenster lädt mit der Leistung, die das Ziel kurz vor Fensterende erreicht, statt mit voller Leistung.
- **Warnung bei falscher Akkukapazität.** Maestro misst die nutzbare Kapazität aus großen SoC-Hüben und der Akkuenergie. Weicht der eingestellte Wert nach mindestens drei Messungen um mehr als 15 % ab, erscheint unter Einstellungen → System → Reparaturen ein Hinweis mit dem gemessenen Wert.

---

## [0.6.1-beta.3] – Open-Meteo-Prognose und Netzausfall (2026-12-02)

Beta nach 0.6.1-beta.2. Ausführlich: [docs/release-notes/v0.6.1-beta.3.md](docs/release-notes/v0.6.1-beta.3.md).

### Behoben
- **Open-Meteo Solar Forecast** wird jetzt vom Preisplan gelesen. Der Sensor liefert die Zeitreihe im Attribut `watts`, das Maestro bisher nicht kannte. Der Plan rechnete deshalb still mit der historischen PV-Kurve und lud den Akku zu voll (Discussion #56).

### Neu
- **Hinweis auf der Preisplan-Seite**, wenn ein PV-Prognose-Sensor eingetragen ist, der Plan aber mit der Historie rechnet.
- **Netzausfall auf Live.** Meldet das E3DC Notstrom, zeigt Live ein rotes Band „Netzausfall“ und einen Chip unter dem Energiefluss. Maestro bestätigt den Wechsel nach zwei Takten, damit kurzes Flackern nichts auslöst. Neuer Sensor `binary_sensor.e3dc_maestro_netzausfall_erkannt` für eigene Automationen, zum Beispiel um die Heizung abzuschalten.
- **Push bei Netzausfall.** Unter Einstellungen → Sicherheit → Netzausfall melden wählst du ein oder mehrere Companion-Apps. Sie bekommen beim Ausfall eine zeitkritische Nachricht mit Akkustand und beim Rückschalten ins Netz eine zweite. Ohne Auswahl gibt es keinen Push (Discussion zum Westnetz-Ausfall).

---

## [0.6.1-beta.2] – Entity-Felder und Wallbox-Hinweis (2026-11-28)

Beta nach 0.6.1-beta.1 mit zwei Korrekturen aus Discussion #50. Ausführlich: [docs/release-notes/v0.6.1-beta.2.md](docs/release-notes/v0.6.1-beta.2.md).

### Behoben
- **Entity-Felder** speichern keinen halb getippten Suchtext mehr; kein roter `unknown_entity`-Text beim Anklicken eines Vorschlags.
- **Meldungen** „Gespeichert“ und Fehler stehen nicht mehr gleichzeitig da.
- **Wallbox-Hinweis** nennt den E3DC-Schalter „Ladepriorität“.

---

## [0.6.1-beta.1] – Prognose-Sensoren, Helios und Preisprognose (2026-11-28)

Beta nach 0.6.0 mit drei Korrekturen aus Discussion #50. Ausführlich: [docs/release-notes/v0.6.1-beta.1.md](docs/release-notes/v0.6.1-beta.1.md).

### Behoben
- **PV-Prognose-Sensoren** speichern ohne Neuladen der Integration.
- **Helios Forecast** liefert Stundenprofile über `watts` im Feld Stundenprofil.
- **Preise für morgen vor 12:45 Uhr** erscheinen blass als Prognose.

---

## [0.6.0] – Wallbox, Modul 3 und Preisplan (2026-11-25)

Stabiles Release nach 0.5.8. Enthält 0.5.9-beta.1 bis beta.13 und 0.6.0-rc.1 bis rc.4. Fortlaufende Notes: [docs/release-notes/v0.6.0.md](docs/release-notes/v0.6.0.md).

### Neu
- **Wallbox-Tab** mit Lademodi (Solar, Solar + Netz, Sofort, Aus), Knöpfen, Überschuss-Diagramm, Vorrang, Netzschutz, empfohlenen Einstellungen und Verlauf.
- **Modul 3 nach Quartalen**, optional eigene Zeiten und Preise pro Quartal, Tarif-Slots live daraus.
- **Preisplan für feste Tarife** mit Modul 3 (Festpreis plus Netzentgelte).
- **Tagesrampe aus**, Phasenzahl zur Laufzeit, „Akku darf Auto mitversorgen“, Sofort nach Abstecken zurücksetzen.

### Behoben
- **Wallbox-Stopp** prüft echte Leistung und Ladestatus; kein Start ohne Auto; Akku bleibt beim Haus bis zum Stopp.
- **Preisplan hält** zwischen Ladeslots; Entladesperre blockiert geplante Netzladung nicht mehr.
- **SoC-Aussetzer** lösen keine Notladung; Astro weicht an schwachen PV-Tagen; Prognose ohne falsche Einspeisung.
- **Wallbox-Diagramm** zeigt den Regel-Überschuss; Leistung als Stufenlinie.

### Hinweise
- Hilfe und Handbuch sind für die Serie vervollständigt.
- Wer Modul 3 nutzt: Quartale, Zeiten und Preise prüfen. Wer den Preisplan mit festem Tarif fährt: Strategie „Dynamisch“ und „Preisplan steuert Akku“.

---

## [0.6.0-rc.4] – Wallbox-Diagramm und Lademodus-Knöpfe (2026-11-24)

Vierter Release Candidate für 0.6.0 mit Panel-Korrekturen aus Discussion #57. Ausführlich: [docs/release-notes/v0.6.0-rc.4.md](docs/release-notes/v0.6.0-rc.4.md).

### Geändert
- **Wallbox-Tab: Lademodus als Knöpfe.** Solar, Solar + Netz, Sofort und Aus stehen nebeneinander, der aktive Modus ist hervorgehoben. Das Dropdown entfällt (Discussion #57).

### Behoben
- **Wallbox-Diagramm zeigt den Überschuss, mit dem Maestro regelt.** Die Fläche ist jetzt PV minus Haus minus Akkuladung. Bisher zählte die Akkuladung als Überschuss, obwohl die Wallbox davon nichts bekam (Discussion #57).
- **Wallbox-Leistung als Stufenlinie.** Die geglättete Kurve zeigte lange Rampen, wo die Wallbox in Wirklichkeit stundenlang aus war (Discussion #57).

---

## [0.6.0-rc.3] – SoC-Aussetzer, Astro und Prognose (2026-11-23)

Dritter Release Candidate für 0.6.0 mit drei Korrekturen aus Discussion #42. Ausführlich: [docs/release-notes/v0.6.0-rc.3.md](docs/release-notes/v0.6.0-rc.3.md).

### Behoben
- **Kurze Aussetzer des SoC-Sensors lösen keine Notladung mehr aus.** Ein SoC-Sprung von mehr als 10 % innerhalb eines Takts muss im nächsten Takt bestätigt werden, bevor Maestro darauf reagiert.
- **Astro-Wartezeit weicht an schwachen PV-Tagen**, wie das Morning-Cap.
- **Prognose zeigt keine falsche Einspeisung mehr**, wenn der Akku beim Prognoselauf kurz entladen hat und PV-Überschuss da ist.

---

## [0.6.0-rc.2] – Preisplan und Entladesperre (2026-11-21)

Zweiter Release Candidate für 0.6.0 mit zwei Preisplan-Korrekturen aus Discussion #50 und Issue #62. Ausführlich: [docs/release-notes/v0.6.0-rc.2.md](docs/release-notes/v0.6.0-rc.2.md).

### Neu
- **Wallbox-Tab: Empfohlene Einstellungen.** Eine Karte beschreibt für drei Fälle genau, was du wo einstellst: E3DC-Wallbox mit Maestro-Regelung, openWB, go-e oder andere Wallbox mit Ladestrom über Maestro, und eine Wallbox, die selbst regelt. Jeder Schritt nennt zuerst den Ort (Einstellungen, Wallbox-Anbindung oder Schnellschalter im Tab) und dann die Einstellung. Der zur Einrichtung passende Fall ist aufgeklappt.

### Behoben
- **Preisplan: Akku entlädt nicht mehr zwischen zwei Ladeslots.** Sagte die Prognose für die aktuelle Viertelstunde PV-Überschuss voraus, konnte der Preisplan dort nie „Entladung halten“ setzen. Kam dann eine große Last oder weniger Sonne, deckte der Akku das Haus und wurde im nächsten günstigen Slot mit Verlust wieder aus dem Netz geladen. Jetzt hält Maestro auch in diesem Fall, sobald die Akku-Energie später mehr wert ist als der Strom jetzt. Ist Nachladen später deutlich günstiger, bleibt die Entladung frei (Discussion #50).
- **Entladesperre blockiert keine geplante Netzladung mehr.** Mit eingeschalteter Entladesperre lief eine vom Preisplan geplante Netzladung nicht an. Jetzt lädt der Preisplan trotz Sperre bis zu seinem Ziel, danach greift die Sperre wieder.

---

## [0.6.0-rc.1] – Wallbox-Stopp und Akku-Schutz (2026-11-21)

Erster Release Candidate für 0.6.0. Enthält alles seit 0.5.8 (0.5.9-Betas 1 bis 13) plus die Wallbox-Korrekturen aus Discussion #59. Die Release Notes fassen Wallbox, Modul 3, Preisplan und Regelung thematisch zusammen. Ausführlich: [docs/release-notes/v0.6.0-rc.1.md](docs/release-notes/v0.6.0-rc.1.md).

### Geändert
- **Wallbox-Tab: Vorrang-SoC direkt beim Schalter.** Ist der Wallbox-Vorrang an, steht „Vorrang ab Akku-SoC“ als Zahlenfeld gleich darunter. Die Erklärungen zu Vorrang, Netzschutz und „Akku darf Auto mitversorgen“ sagen jetzt, in welchen Modi sie gelten und wie Netzschutz und Akku-Mitversorgung zusammenspielen.

### Behoben
- **Wallbox stoppt auch, wenn die Box von selbst lädt.** Maestro prüft beim Abschalten die echte Wallbox-Leistung und den Ladestatus statt nur den eigenen letzten Befehl. Lädt die Box nach dem Anstecken selbst, sendet Maestro nach den 2 Minuten Hysterese erneut den Stopp und trägt ihn im Verlauf ein (Discussion #59). Dadurch versorgt der Hausakku das Auto nicht mehr stundenlang mit.
- **Kein Start und kein Toggle ohne Auto.** Ist kein Auto angesteckt (oder der Steckerstatus nicht verfügbar), startet Maestro die Wallbox nicht und drückt keinen Lade-Toggle. Bei der E3DC-Wallbox wird der Steckersensor aus e3dc_rscp automatisch genutzt.
- **Kein blinder Toggle nach dem HA-Neustart.** Maestro übernimmt zuerst den echten Zustand der Box und schaltet erst dann.
- **Akku versorgt das Auto auch bis zum Stopp nicht mit.** Lädt die Box im Modus Solar + Netz, obwohl Maestro sie gerade stoppen will, öffnet der Netzschutz den Akku nicht mehr fürs Auto, solange „Akku darf Auto mitversorgen“ aus ist. Der Akku deckt dann nur das Haus. Im reinen Solar-Modus bleibt der Netzschutz wie bisher.

## [0.5.9-beta.13] – Wallbox nur noch nach Preisgrenze (2026-11-19)

Beta nach 0.5.9-beta.12. Ausführlich: [docs/release-notes/v0.5.9-beta.13.md](docs/release-notes/v0.5.9-beta.13.md).

### Geändert
- **Wallbox Solar + Netz:** Günstig heißt nur noch Preis unter der Grenze. Preisplan-Slots zählen nicht mehr fürs Auto (Discussion #59). Bei Grenze 0 lädt nur noch Überschuss. Der Erklärsatz nennt den Preisgrund.

## [0.5.9-beta.12] – Morgen-Entladung, Sicherheit und Statistik-Korrekturen (2026-11-18)

Beta nach 0.5.9-beta.11. Ausführlich: [docs/release-notes/v0.5.9-beta.12.md](docs/release-notes/v0.5.9-beta.12.md).

### Geändert
- **Morgen-Vorentladung:** Passiv und active_house sperren nur die Ladung (kein IDLE mehr), nur active_grid entlädt aktiv. Das Fenster beginnt erst die eingestellten Stunden vor dem Ladestart.
- **Entlade-Obergrenze** kommt aus dem E3DC (RSCP). **Wallbox-Stopp** erst nach 2 Minuten unter dem Mindeststrom.

### Sicherheit
- Pause und Debug-Dump nur für Admins, Panel-Optionen für Nicht-Admins geschwärzt, nur noch ein Config-Eintrag.

### Behoben
- Verlorener Moduswechsel bei zusammengefassten Entscheidungen, Sofortladen-Standardwert, Eingabeprüfung der Reihenfolge, Energyforecast-Backoff, sicherere Entity-ID-Migration, PV-Zähler und PV-Ersparnis mit Wallbox, Warum-Texte, Akku-Berater, Regler im Einstellungs-Tab, Offset-Anzeige beim Sonnenuntergang.

## [0.5.9-beta.11] – Hotfix für die Auswahlfelder (2026-11-18)

Beta nach 0.5.9-beta.10. Ausführlich: [docs/release-notes/v0.5.9-beta.11.md](docs/release-notes/v0.5.9-beta.11.md).

### Behoben
- **Auswahlfelder wieder verfügbar.** Der neue Wallbox-Lademodus ließ sich nicht anlegen, dadurch fielen alle Maestro-Selects aus (Discussion #59).

---

## [0.5.9-beta.10] – Wallbox-Lademodi und Phasenzahl zur Laufzeit (2026-11-18)

Beta nach 0.5.9-beta.9. Ausführlich: [docs/release-notes/v0.5.9-beta.10.md](docs/release-notes/v0.5.9-beta.10.md).

### Neu
- **Lademodus für die Wallbox.** Solar, Solar + günstiges Netz (Preisgrenze oder Preisplan-Slot), Sofort und Aus, als Select im Wallbox-Tab (Discussion #59).
- **Phasenzahl zur Laufzeit.** Bei der E3DC-Wallbox automatisch aus e3dc_rscp, sonst über eine wählbare Entität.
- **Akku darf Auto mitversorgen.** Standardmäßig aus: bei Netzladung des Autos versorgt der Akku nur das Haus.
- **Sofort nach Abstecken zurücksetzen.** Der Modus Sofort springt nach dem Abstecken auf Solar.
- **Erklärung je Modus** im Wallbox-Tab.

---

## [0.5.9-beta.9] – Preisplan im Support-Dump (2026-11-18)

Beta nach 0.5.9-beta.8. Ausführlich: [docs/release-notes/v0.5.9-beta.9.md](docs/release-notes/v0.5.9-beta.9.md).

### Neu
- **Preisplan-Diagnose im Support-Dump.** Neuer Block `diagnostics` mit PV-Quelle und Restprognose, Verbrauchsquelle und Bilanz bis zum teuersten Slot (Discussion #56).
- **Debug-Log für den Preisplan.** Bei aktivem Debug eine Zeile pro Änderung der Plan-Entscheidung.

---

## [0.5.9-beta.8] – Modul 3 Preise pro Quartal (2026-11-16)

Beta nach 0.5.9-beta.7. Ausführlich: [docs/release-notes/v0.5.9-beta.8.md](docs/release-notes/v0.5.9-beta.8.md).

### Neu
- **Modul 3: Preise pro Quartal.** Neben den Zeiten kann jedes Quartal eigene NT-/ST-/HT-ct/kWh bekommen. Praktisch am Jahreswechsel: Im November Q1 mit dem neuen Preisblatt befüllen, Q4 behält die alten Werte bis zum 31.12. (Discussion #56).

---

## [0.5.9-beta.7] – Modul 3 pro Quartal und Preisplan für feste Tarife (2026-11-16)

Beta nach 0.5.9-beta.6. Ausführlich: [docs/release-notes/v0.5.9-beta.7.md](docs/release-notes/v0.5.9-beta.7.md).

### Neu
- **Modul 3: Zeiten pro Quartal.** Unter „Zeiten für“ bekommt jedes gewählte Quartal auf Wunsch eigene NT- und HT-Fenster. Die Preise bleiben für das ganze Jahr gleich, Quartale ohne eigene Zeiten nutzen die gemeinsamen (Discussion #56).
- **Preisplan für feste Tarife mit Modul 3.** Ohne Preis-Sensor rechnet der Preisplan (Strategie „Dynamisch“) mit dem Festpreis als Preis in der Standardzeit plus den Modul-3-Netzentgelten. Er lädt im NT oder vor dem HT nur so viel, wie die Prognose verlangt, und hält Akku-Energie für das HT zurück. In Quartalen ohne Modul 3 lädt und hält er nichts (Discussion #56).
- **Sofortladen: Akku aus dem Netz laden.** Neuer Schalter für Laden, das jemand anders bezahlt (zum Beispiel der Arbeitgeber). Während Sofortladen lädt Maestro den Hausakku mit voller Leistung aus dem Netz bis zum Ladeende-Ziel und sperrt danach die Entladung. Nur bei dynamischem Tarif.

---

## [0.5.9-beta.6] – Wallbox-Tab und Wallbox-Korrekturen (2026-11-15)

Beta nach 0.5.9-beta.5. Ausführlich: [docs/release-notes/v0.5.9-beta.6.md](docs/release-notes/v0.5.9-beta.6.md).

### Neu
- **Wallbox-Tab.** Eigener Tab in der Seitenleiste mit Zustand und Begründung, Überschuss-Skala, Ladestrom, Tageskurve, Schnellschaltern, Energie für Tag, Woche, Monat und Jahr sowie Aktionsverlauf. Die E3DC-Wallbox ist aus „Anlage“ hierher umgezogen.
- **Hinweis bei widersprüchlichen E3DC-Einstellungen** (Sonnenmodus, „Batterie vor Wallbox“, gesperrte Akku-Entladung), solange die Wallbox-Regelung in Maestro an ist.
- **Generische Wallbox:** neues Feld „Ladestrom setzen“ (number oder input_number).

### Korrigiert
- E3DC-Wallbox: Ladestrom über `set_wallbox_max_charge_current`, Start und Stopp über den Lade-Schalter, Wiederholung nach Fehlern ohne RSCP-Watchdog.
- Startschwelle nie unter der Leistung beim Mindeststrom (6 A auf 3 Phasen sind rund 4,1 kW).
- Wallbox-Vorrang drosselt den Akku erst, wenn das Auto auch starten kann. Darunter lädt der Akku normal (Discussion #57).
- Die Wärmepumpe zählt die Wallbox-Leistung nicht mehr als Überschuss (Discussion #57).
- Netzschutz gibt die Entladung nicht frei, solange Preisplan oder HT-Schutz den Akku zurückhalten.

---

## [0.5.9-beta.5] – Wallbox-Vorrang (2026-11-15)

Beta nach 0.5.9-beta.4. Ausführlich: [docs/release-notes/v0.5.9-beta.5.md](docs/release-notes/v0.5.9-beta.5.md).

### Neu
- **Wallbox-Vorrang.** Wartet ein angestecktes Auto auf Solarstrom, begrenzt Maestro die Akku-Ladung aus PV, damit der Überschuss zuerst bei der Wallbox ankommt statt in Akku oder Netz (Discussion #57). Opt-in über den Schalter „Wallbox-Vorrang“ und den Mindest-Akkustand „Wallbox-Vorrang ab Akku-SoC“ (Standard 20 %).

---

## [0.5.9-beta.4] – Modul 3 nach Quartalen (2026-11-14)

Beta nach 0.5.9-beta.3. Ausführlich: [docs/release-notes/v0.5.9-beta.4.md](docs/release-notes/v0.5.9-beta.4.md).

### Neu
- **Modul 3 nach Quartalen.** NT und HT gelten nur in den gewählten Quartalen (mindestens zwei), außerhalb ist alles Standardlast, wie im Preisblatt der Netzbetreiber. Zeiten gibst du als Uhrzeit in Viertelstunden ein. Mit „Tarif-Slots aus Modul 3 ableiten“ entstehen die Niedrig- und Hoch-Slots live aus Modul 3 und werden nicht mehr in die Slot-Liste kopiert (Discussion #56).

### Geändert
- „Slots füllen“ entfällt. Unveränderte Kopien werden beim Update automatisch auf Live-Slots umgestellt, die alte Liste wird gesichert. Gespeicherte Slots, die genau dem NT- oder HT-Fenster entsprechen, gelten nur noch in den gewählten Quartalen, damit im Sommer nicht versehentlich aus dem Netz geladen wird.
- Die Auto-Erkennung der E3DC-Sensoren (Quellen, Tageszähler, Zusatzerzeugung, Systemparameter) nutzt jetzt den `translation_key` von hacs-e3dc und fällt erst dann auf das Ende der Entity-ID zurück. Damit werden auch umbenannte oder übersetzte Entity-IDs gefunden, zum Beispiel mit hacs-e3dc 4.1.0-beta.1.

---

## [0.5.9-beta.3] – Morgen-Entladung und Schnellboden, Preisplan im Support-Dump (2026-11-14)

Beta nach 0.5.9-beta.2. Ausführlich: [docs/release-notes/v0.5.9-beta.3.md](docs/release-notes/v0.5.9-beta.3.md).

### Neu
- **Support-Dump mit Preisplan.** Der Debug-Download enthält jetzt den Preisplan mit allen Planzeilen (Preis, PV, Verbrauch, Netzbezug, SoC je Slot), Boden, Obergrenze, Faktoren und der Angabe, ob Maestro ein PV-Profil für heute und morgen lesen konnte (Discussion #50).

### Korrekturen
- **Morgen-Entladung nie unter dem Schnellboden.** Vorentladung und Schnelllade-Boden pendelten gegeneinander (59 % / 61 %). Das Entlade-Ziel ist jetzt mindestens so hoch wie ein aktiver Boden (Discussion #56).
- **Hinweis zu „In der Hauslast enthalten“.** Info-Text, Hilfe und Übersetzungen sagen jetzt, dass der Haken bei einer originalen E3DC-Wallbox aus bleibt, weil ihr eigener Leistungsmesser nicht im Hausverbrauch steckt.

---

## [0.5.9-beta.2] – Anlauf-Rampe nach „Akku halten“, Restprognose-Gate, PV-Tageszähler (2026-11-13)

Beta nach 0.5.9-beta.1. Ausführlich: [docs/release-notes/v0.5.9-beta.2.md](docs/release-notes/v0.5.9-beta.2.md).

### Korrekturen
- **Anlauf-Rampe nach „Akku halten“.** Nach einer Phase ohne Lade-Cap startete die Rampe bei 0 W, obwohl die E3DC offen lud. Der PV-Überschuss ging in der Anlaufzeit teilweise ins Netz statt in den Akku (Discussion #50).
- **Restprognose-Gate** rechnet gegen das Ladeende-Ziel statt gegen die Tagesrampe.
- **PV-Tageszähler** nach Mitternacht nicht mehr doppelt in der Langzeitstatistik; unmögliche Wallbox-Tagessprünge werden verworfen.

## [0.5.9-beta.1] – Tagesrampe aus und Korrektur Wallbox-Netzschutz (2026-11-09)

Beta nach 0.5.8. Ausführlich: [docs/release-notes/v0.5.9-beta.1.md](docs/release-notes/v0.5.9-beta.1.md).

### Neu
- **Tagesrampe aus** (Einstellungen › PV-Laden › Ladeform): schaltet die Steuerung der Akkuladung ab. Der Akku nimmt bis zum Ladeende-Ziel den vollen PV-Überschuss auf, ohne Tagesrampe und ohne Ladeverteilung (Discussion #50).

### Korrekturen
- **Wallbox-Netzschutz:** Info-Text und Hilfe beschreiben jetzt, was der Schalter tut. Er gibt die Akku-Entladung frei, solange das Auto lädt, und stoppt die Wallbox nicht.

## [0.5.8] – Warum?, Wallbox-Bilanz, Modulkapazität und Panel-Fixes (2026-11-09)

Stabiles Release. Enthält 0.5.8-beta.1 bis beta.6 sowie Warum v2 und die Hilfe-Übersicht. Ausführlich: [docs/release-notes/v0.5.8.md](docs/release-notes/v0.5.8.md).

### Neu
- **Warum?** Chat mit Themen, Klartext, Rückblick, Hilfe-Chip und Was-wäre-wenn-Reglern ohne Übernehmen.
- **Wallbox-Energie-Sensor** gemeinsam für Loads, Sizing und Energy-Dashboard, mit Autodetect.
- **Anlage → Akku:** „Nutzbar (netto)“ und Kapazität aus den Modulen (Farm, S10X).
- **Solcast Tag 3** optional für den 48-Stunden-Chart (nur Anzeige).

### Behoben
- **Wallbox-Bilanz:** Tagesenergie bevorzugt aus kWh-Zähler; Freeze-Schutz bei hängender Leistung.
- **Modul-SOH** auch ohne Gerätemeldung (Fallback auf berechneten hacs-e3dc-Wert).
- **Prognose-Zoom**, **Sidebar-Titel**, **Tablet-Menü** und **Energiefluss-Beschriftung**.
- **Einrichtung** bricht nicht mehr an `config_entry_id` in der RSCP-Reparatur ab.
- **Schonladung** als Leistungsdeckel statt Faktor auf das aktuelle Limit (Discussion #42).

### Hinweise
- Falsche Wallbox-Langzeitstatistik vor dem Zähler-Fix heilt das Update nicht automatisch.

---

## [0.5.8-beta.6] – Tablet Querformat und Energiefluss im Hochformat (2026-11-08)

Beta nach 0.5.8-beta.5. Ausführlich: [docs/release-notes/v0.5.8-beta.6.md](docs/release-notes/v0.5.8-beta.6.md).

### Korrekturen
- **Menü-Button im Querformat:** Der Button zurück zu Home Assistant erscheint auch, wenn die HA-Seitenleiste auf „Immer ausblenden“ steht (Discussion #49).
- **Energiefluss im Hochformat:** Lange Verbrauchernamen laufen nicht mehr unter Akku und Haus. Leistung und Name stehen auf zwei Zeilen (Discussion #49).

---

## [0.5.8-beta.5] – Prognose-Zoom und Sidebar-Titel (2026-11-08)

Beta nach 0.5.8-beta.4. Ausführlich: [docs/release-notes/v0.5.8-beta.5.md](docs/release-notes/v0.5.8-beta.5.md).

### Korrekturen
- **Prognose 6 / 12 / 24 / 48 h:** Die Brush-Zeitleiste folgt dem gewählten Fenster und der Zeitskala des Hauptcharts inklusive Ist-Verlauf (Issue #47).
- **Sidebar-Titel nach Neustart:** Eigener Name unter Darstellung bleibt erhalten, auch wenn der Config-Entry beim Start noch `SETUP_IN_PROGRESS` ist (Issue #47).

### Hinweise
- **Wallbox-Bilanz Bestand:** Ab 0.5.8-beta.3 stoppt Maestro neues Aufblasen. Bereits falsche Langzeitstatistik heilt das Update nicht automatisch.

---

## [0.5.8-beta.4] – Einrichtungsfehler bei älterem Home Assistant (2026-11-08)

Beta nach 0.5.8-beta.3. Ausführlich: [docs/release-notes/v0.5.8-beta.4.md](docs/release-notes/v0.5.8-beta.4.md).

### Korrekturen
- **Einrichtung brach ab** („unexpected keyword argument config_entry_id“), wenn hacs-e3dc Anlagen-Entities deaktiviert hatte und die Home-Assistant-Version den Parameter nicht kennt. Die Reparatur-Meldung wird jetzt kompatibel angelegt und kann die Einrichtung nicht mehr blockieren.

---

## [0.5.8-beta.3] – Wallbox-Bilanz aus Energiezähler (2026-11-08)

Beta nach 0.5.8-beta.2. Ausführlich: [docs/release-notes/v0.5.8-beta.3.md](docs/release-notes/v0.5.8-beta.3.md).

### Korrekturen
- **BilanzPuls Wallbox:** Tagesenergie kommt bevorzugt aus einem echten kWh-Zähler (openWB heute/gesamt oder E3DC energy-all). Ohne Zähler bleibt die Leistungsintegration, stoppt aber bei eingefrorener Leistung nach etwa 15 Minuten.

### Neu
- **Wallbox-Energie-Sensor** gemeinsam für Loads, Sizing und Energy-Dashboard, mit Autodetect beim Start.

---

## [0.5.8-beta.2] – Kapazität aus Modulen, Nutzbar netto (2026-11-07)

Beta nach 0.5.8-beta.1. Ausführlich: [docs/release-notes/v0.5.8-beta.2.md](docs/release-notes/v0.5.8-beta.2.md).

### Korrekturen
- **Anlage → Akku bei Farm und S10X:** Die Zeile Kapazität wird aus den Modulen berechnet (Nennkapazität in Ah mal Nennspannung, summiert). Dadurch stimmt sie bei Farm über alle Anlagen und auch beim S10X, dessen gemeldete installierte Kapazität 0 kWh zeigt (hacs-e3dc#45). Der Füllstand je Pack nutzt die Kapazität des jeweiligen Packs.

### Neu
- **Anlage → Akku:** Neue Zeile „Nutzbar (netto)“, berechnet aus der nutzbaren Kapazität (Ah) der Packs mal Modulspannung. Bei Farm als Summe aller Packs.

---

## [0.5.8-beta.1] – Module auch ohne gemeldeten SOH, Solcast Tag 3 (2026-11-07)

Beta nach 0.5.7. Ausführlich: [docs/release-notes/v0.5.8-beta.1.md](docs/release-notes/v0.5.8-beta.1.md).

### Korrekturen
- **Anlage → Akku:** Module erscheinen auch dann unter „Zellzustand“ und in der SOH-Prognose, wenn das Gerät keinen Modul-SOH meldet (z. B. bei Farm). Maestro nimmt dann den von hacs-e3dc berechneten Modul-SOH.

### Neu
- **Solcast Tag 3:** Optionaler Sensor für übermorgen füllt den 48-Stunden-Chart, ohne die Regelung zu beeinflussen.

### Hinweise
- Home Assistant neu starten; Browser hart neu laden.

---

## [0.5.7] – Setup-Hinweis zu deaktivierten RSCP-Entities, Wärmepumpe experimentell (2026-11-05)

Stabiles Release. Ausführlich: [docs/release-notes/v0.5.7.md](docs/release-notes/v0.5.7.md). Anlass: [Issue #45](https://github.com/TommiG1/e3dc-maestro/issues/45).

### Geändert
- **Setup und Optionen, Schritt Quell-Entities:** Ein Hinweis erklärt, dass „Unbekannte Entität“ meist eine in E3DC RSCP noch deaktivierte Entity bedeutet, und wo man sie aktiviert. Beim Ladezustand steht dabei, dass der Speicher-Sensor gemeint ist und nicht der Wallbox-Sensor.
- **Wärmepumpe ist als experimentell gekennzeichnet.** Der Schritt heißt „Wärmepumpe (experimentell)“ und empfiehlt den Schattenmodus als Einstieg.
- **README:** Hinweis zu deaktivierten E3DC-RSCP-Entities und zur experimentellen Wärmepumpen-Regelung.

---

## [0.5.6] – Watchdog-Meldung, Schnelllade-Boden und Regelleiter (2026-11-05)

Stabiles Release. Ausführlich: [docs/release-notes/v0.5.6.md](docs/release-notes/v0.5.6.md). Anlass: HACS-Review und [Discussion #42](https://github.com/TommiG1/e3dc-maestro/discussions/42).

### Behoben
- **Watchdog-Meldung:** Beide Watchdogs nutzen den `persistent_notification`-Helper statt `hass.components`. Vorher schlug der Aufruf fehl, und bei jedem Takt wurde das Limit erneut freigegeben.
- **Schnelllade-Boden** wird von Schonladung und Anlauf-Rampe nicht mehr gebremst.
- **Regelungsleiter:** „Schwacher PV-Tag“ leuchtet nur, wenn die Akku-Priorität in diesem Takt wirklich greift.
- **Sommer-Reserve:** Entity-IDs bleiben auch bei Neuinstallationen `…_aquinoktium`.

### Geändert
- **Hilfe zur Schonladung:** Der Faktor wirkt auf das Ladelimit der aktiven Phase, nicht auf die maximale Ladeleistung. Die Ausnahmenliste ist vollständig.

---

## [0.5.5] – HACS-tauglich, Wärmepumpe, Entladesperre und Portal-Historie (2026-11-05)

Stabiles Release. Enthält 0.5.5-beta.1 bis beta.9 sowie nachgezogene Hilfe. Ausführlich: [docs/release-notes/v0.5.5.md](docs/release-notes/v0.5.5.md).

### Neu
- **Portal-CSV-Historie** aus my.e3dc für Sizing und Verbrauchsprofil.
- **Manuelle Entladesperre** in Schnellsteuerung und Akku-Steuerung.
- **Wärmepumpe:** Mindestdauer, Aus-Schwelle, Überschuss ohne Akkuladung, Schattenmodus, Ereignisverlauf.
- **go-e Auto-Detect** und UI-Name **Sofortladen: Akku-Schutz**.
- **Reserve-Schnellzugriff** und Anzeige für saisonale/adaptive Reserve.

### Geändert
- **HACS-Review:** kein `www`-Copy, RSCP-Reparatur statt Registry-Eingriff, Asset-Hash im Executor.
- **Schonladung** bremst Akku-Priorität nicht mehr.
- **Reserve „Sommer“** statt Äquinoktium; Hilfe und Classic-Dashboards nachgezogen.
- **Verbrauchsprognose ohne Wallbox** bei „im Hausverbrauch enthalten“.

### Hinweise
- Neustart von Home Assistant und hartes Neuladen des Browsers.
- Optional `config/www/e3dc_maestro/` löschen.
- Wärmepumpe- und Prognose-Hinweise siehe Release Notes.

---

## [0.5.5-beta.9] – Wärmepumpe: Verlauf der Ereignisse im Panel (2026-11-04)

> **Beta.** Enthält 0.5.5-beta.8. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.9.md](docs/release-notes/v0.5.5-beta.9.md). Anlass: [Discussion #41](https://github.com/TommiG1/e3dc-maestro/discussions/41).

### Neu
- **Wärmepumpe: Verlauf der letzten Ereignisse.** Auf der Seite Entscheidung zeigt eine neue Karte die letzten 20 Wärmepumpen-Ereignisse mit Uhrzeit und Grund: Schalten durch Maestro, „würde einschalten“ im Schattenmodus und Schalten von außen (zum Beispiel durch die E3DC-Steuerung am Shelly). Der Verlauf steht auch als Attribut `hp_history` am Sensor der Entscheidungserklärung und im Support-Dump ([Discussion #41](https://github.com/TommiG1/e3dc-maestro/discussions/41)).

### Geändert
- **Debug-Log hält 200 statt 50 Zeilen.** Bei aktivem Debug-Log gingen ältere Einträge bisher nach wenigen Minuten verloren.

---

## [0.5.5-beta.8] – Akku-Priorität, Reserve-Anzeige und klarere Prognose-Felder (2026-11-04)

> **Beta.** Enthält 0.5.5-beta.7. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.8.md](docs/release-notes/v0.5.5-beta.8.md). Anlass: [Discussion #42](https://github.com/TommiG1/e3dc-maestro/discussions/42).

### Neu
- **Saisonale und adaptive Reserve im Schnellzugriff** („Akku-Steuerung“), inklusive Anzeige, welche Reserve gerade gilt.
- **Reserve in der Akku-Kachel.** Der gelbe Sockel und die Reserve-Zeile erscheinen auch bei saisonaler und verbrauchsadaptiver Notstromreserve, nicht nur bei der festen, mit Angabe der Quelle ([Discussion #42](https://github.com/TommiG1/e3dc-maestro/discussions/42)).

### Fixes
- **Schonladung bremst die Akku-Priorität nicht mehr.** Bei Schwacher-PV-Tag oder knapper Restprognose bleibt das volle Ladelimit bestehen, der Überschuss geht nicht mehr ins Netz ([Discussion #42](https://github.com/TommiG1/e3dc-maestro/discussions/42)).
- **Prognose-Felder eindeutig benannt.** „Prognose übermorgen“ heißt im Panel jetzt wie im HA-Dialog „Prognose morgen (Stundenprofil)“; die Kopfzeile zeigt nur Rest heute und morgen.
- **Reserve „Äquinoktium“ heißt jetzt Sommer** (Notstromreserve und Speicherreserve): Der Wert gilt am längsten Tag, dazwischen wird nach der Tageslänge interpoliert. Entity-IDs unverändert.
- **Adaptive Reserve korrekt beschrieben:** Sie ersetzt den saisonalen Wert und kann ihn auch senken.
- **Ladeende Sommermaximum:** Hinweis „derzeit ungenutzt“ jetzt auch in den Einstellungen unter Geräte und Dienste.

---

## [0.5.5-beta.7] – Wärmepumpe: ruhiger schalten und nachvollziehbar (2026-11-03)

> **Beta.** Enthält 0.5.5-beta.6. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.7.md](docs/release-notes/v0.5.5-beta.7.md). Anlass: [Discussion #41](https://github.com/TommiG1/e3dc-maestro/discussions/41).

### Neu
- **Mindestdauer für den Überschuss.** Die Wärmepumpe schaltet erst ein, wenn der Überschuss die eingestellte Zeit am Stück anliegt (Standard 5 Minuten). Kurzes Wegfallen einer Last löst nicht mehr aus. Der Preispfad wartet bewusst nicht. Neu: `number.e3dc_maestro_wp_uberschuss_dauer`.
- **Aus-Schwelle bei laufender Wärmepumpe.** Läuft sie, steckt ihr Verbrauch im Hausverbrauch. Bisher fiel der Überschuss dadurch nach dem Einschalten oft auf null, und die Wärmepumpe ging nach der Mindestlaufzeit wieder aus. Jetzt bleibt sie an, solange der Überschuss die Aus-Schwelle erreicht (Standard 0 W, also PV deckt Haus und Wärmepumpe). Neu: `number.e3dc_maestro_wp_aus_schwelle`.
- **Überschuss ohne Akkuladung zählen (Opt-in).** Bisher rechnete die Wärmepumpe mit PV minus Hausverbrauch. Das zählt auch Leistung, die gerade in den Akku fließt. Wer nur echten Überschuss will, schaltet das ein, dann zieht Maestro die Akkuladung ab, wie bei der Wallbox. Standard aus, das bisherige Verhalten bleibt. Neu: `switch.e3dc_maestro_wp_uberschuss_ohne_akkuladung`.
- **Schattenmodus für die Wärmepumpe.** Maestro rechnet und erklärt weiter, schaltet aber nicht. Gedacht zum Beobachten, bis die Einstellungen passen. Neu: `switch.e3dc_maestro_wp_schattenmodus`.
- **Entscheidung nachvollziehbar.** Schaltet Maestro die Wärmepumpe, steht der Grund mit Uhrzeit in der Entscheidungserklärung und im Debug-Log, zum Beispiel „12:00 Wärmepumpe eingeschaltet: Überschuss 3000 W ≥ 2000 W seit 6 min (Akku-Abzug aus).“ oder „… Preis 0.100 €/kWh ≤ 0.150“. Beim Ausschalten steht, ob die Aus-Schwelle oder das Zeitfenster der Grund war. Im Schattenmodus heißt es „würde einschalten“. Der Sensor hat dafür die Attribute `hp_running` und `hp_reason`.
- **Panel:** Unter Einstellungen → Wärmepumpe gibt es die neuen Zeilen Schattenmodus, Überschuss-Dauer, Aus-Schwelle und Überschuss ohne Akkuladung, jeweils mit Hilfetext. Beschreibung des Abschnitts, Lasten-Hilfe, Konzept-Hilfe und der Untertitel von „Regelung aktiv“ sind auf den neuen Stand gebracht.
- **Einrichtung:** Alle neuen Optionen stehen auch im Config-Flow der Wärmepumpe.
- **Übersetzungen:** Die neuen Schalter und Zahlen haben deutsche und englische Entity-Namen.

### Geändert
- **„Regelung aktiv“ gilt jetzt auch für die Wärmepumpe.** Ist der Hauptschalter aus, schaltet Maestro die Wärmepumpe nicht mehr. Bisher lief sie davon unabhängig weiter.
- **Echter Schaltzustand wird übernommen.** Ist ein Schalter als Entity konfiguriert, liest Maestro seinen Zustand in jedem Zyklus. Nach einem Neustart von Home Assistant oder wenn jemand von Hand schaltet, gilt der echte Zustand, und ein Hinweis steht im Debug-Log. Vorher startete Maestro immer mit „aus“ und konnte eine laufende Wärmepumpe danach nie mehr ausschalten.
- **Schalter-Domain:** Als Wärmepumpen-Schalter funktioniert jetzt auch ein `input_boolean`. Vorher war die Domain fest auf `switch` gesetzt.

### Korrekturen
- **Zeitfenster über Mitternacht.** Fenster wie 22:00 bis 06:00 haben nie gegriffen. Sie funktionieren jetzt.
- **Fehlendes Schaltziel.** Sind weder Schalter noch Service konfiguriert, warnt Maestro einmal im Log. Vorher brach die Schaltung jeden Zyklus ohne Hinweis ab.

### Hinweise
- **Geänderte Standardwerte nach dem Update.** Mit 5 Minuten Überschuss-Dauer und 0 W Aus-Schwelle schaltet die Wärmepumpe etwas später ein und läuft länger durch. Wer das alte Verhalten will, setzt Überschuss-Dauer auf 0 und die Aus-Schwelle auf den Mindestüberschuss.
- **Schattenmodus der Wärmepumpe.** Maestro arbeitet dabei mit einem virtuellen Zustand und übernimmt den echten Schalterzustand nicht. Fürs Beobachten reicht das. Läuft die Wärmepumpe gerade von Hand, kann die Erklärung davon abweichen. Der Schattenmodus der Wärmepumpe ist unabhängig vom Schattenmodus des Preisplans.
- **Nicht enthalten.** Die Wallbox hat weiterhin keine Mindestdauer und reagiert nicht auf „Regelung aktiv“. Das Planungschart zeigt die Wärmepumpe nicht, der Vergleich im Schattenmodus betrifft nur den Akku.

---

## [0.5.5-beta.6] – HACS-Review: Static Path, Repair, Event-Loop (2026-11-02)

> **Beta.** Enthält 0.5.5-beta.5. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.6.md](docs/release-notes/v0.5.5-beta.6.md).

### Geändert
- **Keine Dateien mehr in `config/www`.** Das Strategy-Modul des Classic-Dashboards wird nur noch über den eigenen Pfad `/e3dc_maestro/frontend/` ausgeliefert. Die Lovelace-Ressource wird beim nächsten Start automatisch von `/local/e3dc_maestro/…` darauf umgestellt. Ein zweiter Neustart ist nicht mehr nötig, auch wenn `config/www` vorher fehlte.
- **Reparatur statt Eingriff in E3DC RSCP.** Sind Anlagen-Entitäten in E3DC RSCP noch deaktiviert, zeigt Maestro unter Einstellungen → System → Reparaturen eine Liste und die Anleitung zum Aktivieren. Maestro aktiviert oder lädt fremde Entitäten und Integrationen nicht mehr selbst.
- **Frontend-Hash im Executor.** Strategy- und Panel-JS werden für den Cache-Bust nicht mehr synchron im Event Loop gelesen.

### Hinweise
- Der Ordner `config/www/e3dc_maestro/` wird nicht mehr gebraucht und kann gelöscht werden. Maestro lässt ihn in dieser Version bewusst unangetastet, damit gecachte alte Adressen (Browser, Companion App) weiter laden. Zeigt die Companion App den alten Stand, Frontend-Cache zurücksetzen.

---

## [0.5.5-beta.5] – Entladesperre (CI-Nachzug) (2026-11-02)

> **Beta.** Enthält 0.5.5-beta.4. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.5.md](docs/release-notes/v0.5.5-beta.5.md).

### Korrekturen
- **Entladesperre-Erklärung:** Typvergleich im Erklärungssensor behoben (CI).

---

## [0.5.5-beta.4] – Manuelle Entladesperre (2026-11-02)

> **Beta.** Enthält 0.5.5-beta.3. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.4.md](docs/release-notes/v0.5.5-beta.4.md).

### Neu
- **Entladesperre:** manueller Schalter in Schnellsteuerung und Akku-Steuerung, analog zur erzwungenen Entladung. Begrenzt die Entladeleistung (0 W = voll sperren), PV darf weiter laden. Leistung einstellbar.

---

## [0.5.5-beta.3] – Verbrauchsprognose ohne Wallbox (2026-10-31)

> **Beta.** Enthält 0.5.5-beta.1. Ersetzt die zurückgezogene 0.5.5-beta.2. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.3.md](docs/release-notes/v0.5.5-beta.3.md).

### Neu
- **go-eCharger Auto-Detect** für Leistungssensoren, wenn keine E3DC-/openWB-Wallbox erkannt wird.
- **Sofortladen: Akku-Schutz:** UI-Umbenennung der früheren „EVCC“-Bezeichnung (Keys/`evcc_*` Entity-IDs unverändert).

### Korrekturen
- **Verbrauchsprognose ohne Wallbox:** Bei gesetztem Wallbox-Leistungssensor und „im Hausverbrauch enthalten“ zieht Maestro die Wallbox auch aus dem gelernten Profil (Prognose, Preisplan, adaptive Reserve), rückwirkend im Lookback.
- Dashboard-YAML-Quoting für Anzeigenamen mit Doppelpunkt.

---

## [0.5.5-beta.1] – CSV-Historie aus dem my.e3dc-Portal (2026-10-31)

> **Beta.** Enthält 0.5.4. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.5-beta.1.md](docs/release-notes/v0.5.5-beta.1.md).

### Neu
- **Portal-CSV-Historie:** Leistungswerte aus my.e3dc (15‑Minuten, ein Jahr pro Export) landen in eigenen Langzeitstatistiken `e3dc_maestro:history_*`. Mehrere Jahresdateien auf einmal oder später ergänzen (Erweitern). Live-Sensoren bleiben unberührt. Sizing Advisor und Verbrauchsprofil nutzen die Historie automatisch. Optional zusätzliche Quellen im Energy Dashboard (Solar, Netz, Batterie), Netzformat je nach Home-Assistant-Version.

---

## [0.5.4] – Farm, Octopus Energy, Schwacher PV und Maestro News (2026-10-30)

Stabiles Release. Enthält 0.5.4-beta.1 bis beta.4 sowie Maestro News. Ausführlich: [docs/release-notes/v0.5.4.md](docs/release-notes/v0.5.4.md).

### Neu
- **Farm-Controller** bevorzugt für Anlagen-Scalars und Autodetect.
- **SOH-Prognose** bis 80 % unter Anlage → Batterie.
- **Octopus Energy-Preiskurve** (Day-Rate-Events / `current_rate`).
- **Maestro News** am Logo: Badge bei neuem Beitrag, Mehr für die letzten drei.

### Korrekturen
- **HT/NT-Schutz:** nur Entladung gesperrt; PV darf unter der Reserve weiter laden (#37).
- **Schwacher PV:** Solcast-Abwertungen am Vormittag/Mittag; Latch nur nach unten; Restprognose unabhängig von Verzögerung/Spreading; Quote = erzeugt + Rest-P50.

### Hinweise
- Neustart von Home Assistant und hartes Neuladen des Browsers.
- Farm-/Octopus-/Restprognose-Hinweise siehe Release Notes.

---

## [0.5.4-beta.4] – Schwacher PV / Solcast-Abwertung (2026-10-30)

Beta nach 0.5.4-beta.3. Ausführlich: [docs/release-notes/v0.5.4-beta.4.md](docs/release-notes/v0.5.4-beta.4.md).

### Korrekturen
- **Schwacher PV / Restprognose:** Solcast-Abwertungen am Vormittag/Mittag werden
  erkannt. Die Tagesprognose für den Schwacher-PV-Tag darf innerhalb des Tages
  nur noch nach unten nachziehen (kein Flackern zurück auf „guter Tag“). Die
  Restprognose (P50/P10) wird gelesen, sobald ein Sensor konfiguriert ist – auch
  wenn „PV-Prognose-Verzögerung“ aus ist. Das Restprognose-Gate (Akku-Priorität
  bei zu wenig Rest-PV) hängt nicht mehr an Verzögerung oder Spreading.
- **PV-Tag-Quote:** Erwarteter Tagesertrag = bereits erzeugt + Rest-P50 (sonst
  gelatchte Tagesprognose). Damit erkennt Maestro schwache Tage auch dann, wenn
  die Mitternachts-Tagesprognose noch „gut“ wirkt, der Rest aber eingebrochen ist.

### Hinweise
- Home Assistant neu starten.
- Keine Config-Änderung nötig; Restprognose-Sensor muss wie bisher konfiguriert sein.

---

## [0.5.4-beta.3] – HT/NT-Schutz: PV-Laden unter Reserve (2026-10-30)

Beta nach 0.5.4-beta.2. Ausführlich: [docs/release-notes/v0.5.4-beta.3.md](docs/release-notes/v0.5.4-beta.3.md).

### Korrekturen
- **HT/NT-Schutz:** Bei SoC ≤ HT-Reserve sperrt Maestro nur noch die Entladung
  (`NORMAL` + Entlade-Cap 0 W). Zuvor setzte die Phase `POWER_MODE_IDLE` und
  blockierte damit auch PV-Ladung – Überschuss ging ins Netz, obwohl die
  Reserve noch nicht gefüllt war (Discussion #37).

### Hinweise
- Home Assistant neu starten.
- Keine Config-Änderung nötig.

---

## [0.5.4-beta.2] – Octopus Energy-Preiskurve (2026-10-29)

Beta nach 0.5.4-beta.1. Ausführlich: [docs/release-notes/v0.5.4-beta.2.md](docs/release-notes/v0.5.4-beta.2.md).

### Neu
- **Octopus Energy-Preiskurve:** BottlecapDave-Events `current_day_rates` / `next_day_rates` (Attribut `rates` / `value_inc_vat`) und Sensor `current_rate` als Preisquelle; `next_day` wird automatisch mitgezogen. FAQ „Octopus Energy als Preisquelle“.

### Korrekturen
- Farm-Controller-Lookup und Panel-Tests vertragen Config-Entries ohne `data`.

### Hinweise
- Home Assistant neu starten; Browser hart neu laden.
- Octopus Day-Rate-Events in der Octopus-Integration aktivieren, dann Event oder `current_rate` unter Netz und Tarif wählen.

---

## [0.5.4-beta.1] – Farm-Controller und SOH-Prognose (2026-10-28)

Beta nach 0.5.3. Ausführlich: [docs/release-notes/v0.5.4-beta.1.md](docs/release-notes/v0.5.4-beta.1.md).

### Neu
- **SOH-Prognose** bis 80 % unter Anlage → Batterie (Long-term Statistics der Modul-SOH).

### Korrekturen
- **E3DC-Farm:** Anlagen-Scalars und Autodetect bevorzugen den Farm Controller statt Master/Slave.

### Hinweise
- Home Assistant neu starten; Browser hart neu laden.
- Bestehende Farm-Installationen: Quellsensoren und `max_charge_power` auf den Farm Controller prüfen.

---

## [0.5.3] – Zusätzliche Erzeuger dauerhaft abwählbar (2026-10-26)

Patch. Ausführlich: [docs/release-notes/v0.5.3.md](docs/release-notes/v0.5.3.md).

### Korrekturen
- Bewusst geleerte **Zusätzliche Erzeuger** / **Zusatz-Energie gesamt** bleiben leer nach Speichern und RSCP-Seed ([#34](https://github.com/TommiG1/e3dc-maestro/issues/34)).

### Hinweise
- Integration neu starten; Browser hart neu laden.

---

## [0.5.2] – Just-in-Time-Netzladung und Modul 3 (2026-10-26)

Stabiles Release. Enthält 0.5.2-beta.1 bis beta.4. Ausführlich: [docs/release-notes/v0.5.2.md](docs/release-notes/v0.5.2.md).

### Neu
- **Just-in-Time-Netzladung** ([#33](https://github.com/TommiG1/e3dc-maestro/issues/33)): im günstigen Fenster (Zeitfenster/Preisschwelle) erst laden, wenn die Restzeit knapp für Volllast bis zum Ziel reicht — PV zuerst.
- **Ostrom-** und **EPEX-Spot-Preiskurve**; **§14a Modul 3 (DE)** mit NT/ST/HT, optionaler Schicht und Tarif-Slots.
- Prognose-Ansichten **Bilanz / Strategie / Vergleich**; **Debug herunterladen** (Support-Dump) und voller Debug-Ringpuffer.

### Geändert
- Netz und Tarif klarer sortiert; Entladeschutz statt „Hochtarif“; Modul-3-Optionen ohne Reload.

### Korrekturen
- HT-Schutz bei prognosebasierter Netzladung nur noch auf dem Planungsboden (#27); geplante NT-Ladung nicht mehr „ohne Rechtfertigung“.
- Entladeschutz-Entity-IDs und Actions auf Name-Slug; Migration der Alt-IDs.

### Hinweise
- Neustart von Home Assistant und hartes Neuladen des Browsers.

---

## [0.5.2-beta.4] – Just-in-Time-Netzladung und Modul 3 (2026-10-25)

> **Beta.** Enthält 0.5.2-beta.3. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.2-beta.4.md](docs/release-notes/v0.5.2-beta.4.md).

### Neu
- **Just-in-Time-Netzladung** ([#33](https://github.com/TommiG1/e3dc-maestro/issues/33)): Schalter unter Netz und Tarif → Grenzen. Im günstigen Fenster (Zeitfenster/Preisschwelle) startet die Netzladung erst, wenn die Restzeit knapp für Volllast bis zum Ziel reicht — PV zuerst; ohne PV rechtzeitig mit max. Ladeleistung. Aus = sofort laden wie früher.
- **Ostrom-Preiskurve:** Melmager- (`data`/`date`, Cent→€) und oliverwehrens-Attribute (`prices`-Dict) werden für den Preisplan normalisiert. FAQ „Ostrom als Preis-Sensor“.
- **EPEX Spot (`ha_epex_spot`):** Attribut `price_per_kwh` in der Preiskurve erkannt — Total-Price-Sensor inkl. Aufschlag/MwSt. für E.ON-/LUOX-ähnliche Spot-Tarife.
- **§14a Modul 3 (DE):** variable Netzentgelte NT/ST/HT unter Netz und Tarif — Fenster und ct/kWh aus dem VNB-Preisblatt, optional Schicht auf die Preiskurve (mit Hinweis gegen Doppelzählung), MwSt. Aus/19 %/eigener Satz, Tarif-Slots aus Modul 3 füllen. FAQ „Modul 3 · variable Netzentgelte“.

### Behoben
- **Modul 3 Schalter:** Speichern löste einen Integrations-Reload aus (Option nicht auf MaestroParams) und brach die Cockpit-WebSocket-Verbindung — Schalter wirkte tot. Modul-3-/Preis-/Energyforecast-Optionen speichern jetzt ohne Reload.

### Geändert
- **Modul 3 MwSt.:** Aus / 19 % (DE) / eigener Satz (kein AT/CH-Preset — Modul 3 ist DE-only). Alter Schalter „19 % MwSt.“ wird als DE übernommen; Hinweise in UI/FAQ geschärft.
- **Netz und Tarif:** klarere Reihenfolge (Preisquelle → Netzladung → Tarif-Slots → Modul 3 → Entladeschutz → Kosten); „Hochtarif“ heißt jetzt Entladeschutz; Vertrag fest/dynamisch unter Kosten; Energyforecast und Modul 3 einklappbar.
- **Grenzen (Dynamisch):** Hinweis zu Max. Netzladung/Tag = 0 und Plan-Obergrenze = 100 % (nicht HT-Reserve).
- **Entladeschutz:** Fenster und Reserve nur sichtbar, wenn HT/NT-Schutz an ist.
- **Netzladung Aus:** Hinweis, dass Dynamisch zuerst nur im Schattenmodus simuliert und die Steuerung extra eingeschaltet werden muss.
- **Klarheit Netz und Tarif:** Strategie „Zeitfenster (Tarif-Slots)“; Entitätsnamen Entladeschutz statt HT; Slot-Mindestreserve nur bei Klasse Hoch; Kontext-Hinweis wenn Strategie nicht Zeitfenster.

---

## [0.5.2-beta.3] – Debug herunterladen und voller Ringpuffer (2026-10-25)

> **Beta.** Enthält 0.5.2-beta.2. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.2-beta.3.md](docs/release-notes/v0.5.2-beta.3.md).

### Neu
- **Debug herunterladen** im Cockpit (Entscheidung): redacted JSON-Support-Dump für Issues.
- Debug-Ringpuffer schreibt bei aktivem Debug **jeden Regelungstakt**; Einschalten loggt sofort.

### Dokumentation
- Schlankeres HACS-README; Handbuch-/Discussions-/Website-Badges; Issue-/PR-Vorlagen.

### Hinweise
- Home Assistant neu starten (Websocket `e3dc_maestro/debug_dump`), danach Browser hart neu laden.

---

## [0.5.2-beta.2] – Prognose-Ansichten und Preisplan-Ausrichtung (2026-10-24)

> **Beta.** Enthält 0.5.2-beta.1. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.2-beta.2.md](docs/release-notes/v0.5.2-beta.2.md).

### Neu
- Prognose-Ansichten **Bilanz / Strategie / Vergleich** (Vergleich nur im Schattenmodus), lokal gespeichert.
- Schattenmodus: erwarteter SoC, Plan-SoC und geplanter Netzbezug einzeln umschaltbar; Look-Präferenzen lokal.

### Korrekturen
- Plan-SoC und Preisplan-Streifen an Chart-Zeit und Apex-Plotmaße gekoppelt (Zoom, Einrückung, Slot-Breiten).

### Hinweise
- Browser hart neu laden für Panel und Hilfe.

---

## [0.5.2-beta.1] – HT-Schutz und Netzladung (#27) (2026-10-23)

> **Beta.** Enthält 0.5.1. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.2-beta.1.md](docs/release-notes/v0.5.2-beta.1.md).

### Korrekturen
- Bei prognosebasierter Netzladung sperrt der HT-Schutz nur noch auf dem Planungsboden (Ladeschwelle/Notstrom), nicht auf der höheren saisonalen/adaptiven HT-Reserve (#27).
- Geplante NT-Netzladung (`grid_charge`) gilt nicht mehr als „Netzladung ohne Rechtfertigung“.

### Hinweise
- Neustart von Home Assistant und hartes Neuladen des Browsers.

---

## [0.5.1] – Cockpit, Netzladung und Preisplan (2026-10-22)

Stabiles Release. Enthält 0.5.1-beta.1 bis beta.10. Ausführlich: [docs/release-notes/v0.5.1.md](docs/release-notes/v0.5.1.md).

### Neu
- **Netzladung-Strategie** (Aus / Zeitfenster / Preisschwelle / automatisch / Experte) statt verstreuter Schalter; prognosebasierter Bedarf bis zum nächsten günstigen Fenster (#26).
- **Hilfe** im Panel zu Seiten, Einstellungen und Regelungsleiter; FAQ.
- Live: **Heute / Tagesbilanz / Bilanzpuls**, Kalender, Blob-/Haus-Fluss, Zusatz-PV, Akku-Pack und Overlay, Auto-Strategie.
- Preisplan: Restwert am Horizontende, optional **Energyforecast**, **48‑h-Prognose**, erwarteter Plan-SoC.
- Wallbox **SoC/Stecker** im Fluss; Sidebar **E3DC Maestro Cockpit** (umbenennbar, #20).
- Tibber-Kurve ohne Template; Energie-Dashboard-Assistent; Einstellungs-Suche; Phasen-Gantt.

### Geändert
- Max. Netzladung/Tag nur noch Sicherheitsgrenze (0 = keine); Ladeschwelle neuer Installationen 0 %; Hauptschalter/Pause überstehen Neustart.
- PV-Laden und Netz/Tarif nach Aufgabe sortiert; Prozent-Regler mit Skala.

### Korrekturen
- Panel-Cache an Dateiinhalt; Debug-Log unter 255 Zeichen; Euro-Tageszähler; Autonomie schneller; Notstromreserve ≠ ungerechtfertigte Netzladung; Wallbox-Idle; diverse Prognose-/Fluss-Fixes.

### Hinweise
- Neustart von Home Assistant und hartes Neuladen des Browsers.

---

## [0.5.1-beta.10] – Wallbox-Anzeige und Sidebar-Titel (2026-10-22)

> **Beta.** Enthält 0.5.1-beta.9. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.10.md](docs/release-notes/v0.5.1-beta.10.md).

### Neu
- **Fahrzeug-SoC** und **Stecker-Status** an der Wallbox im Energiefluss (Anzeige, Speichern ohne Reload). Wallbox bleibt auch ohne Ladeleistung sichtbar.
- Sidebar-Default **E3DC Maestro Cockpit**; unter Darstellung optional umbenennbar (Issue #20).

### Korrekturen
- PV-Zusatz-Cluster, Overflow mit Zeitstempel-Skew, Wallbox-Idle ohne Phantom-Last (echte 0 W).

### Dokumentation
- Hilfe und README (DE/EN) an beta.7–9 und die neuen Anzeigen angeglichen.

### Hinweise
- Neustart von Home Assistant und hartes Neuladen des Browsers.

---

## [0.5.1-beta.9] – Energyforecast, 48‑h-Prognose und Plan-SoC (2026-10-22)

> **Beta.** Enthält 0.5.1-beta.8. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.9.md](docs/release-notes/v0.5.1-beta.9.md).

### Neu
- **Energyforecast.de** verlängert optional die Preiskurve hinter dem letzten Tibber-/aWATTar-Preis. API-Token und Marktzone unter Einstellungen → Netz und Tarif (eigener Block mit Kurzhinweis) oder Config-Flow. Hilfe: Netz und Tarif, Preisplan, FAQ „Energyforecast anbinden“. Echte Preise bleiben Quelle der Wahrheit; Prognose-Slots erscheinen im Preisplan blasser und sind im Tooltip gekennzeichnet. Netzentgelte im Energyforecast-Profil wie bei Tibber setzen (`total_ct_kwh`). Ohne Token bleibt der Restwert am Horizontende unverändert.
- **SoC-Prognose über 48 h** statt 24 h (Zoom 6/12/24/48). Mit Solcast-Morgenprofil für Tag 2; sonst wiederholt das Tagesprofil. Die Sensoren Min-/Max-SoC, Netzbezug und Autarkie bleiben bei den nächsten 24 h; Entity-IDs ändern sich nicht.

### Geändert
- **Preisplan-SoC in den Charts zeigt den erwarteten Verlauf.** Der Planer rechnet weiter vorsichtig (Verbrauch × Sicherheitsfaktor, PV × 0,8, historische PV zusätzlich × 0,7). Die Kurve spielt seine Entscheidungen aber mit erwartetem Verbrauch und erwarteter PV nach. Vorher blieb sie an Tagen mit knappem PV-Überschuss flach am Boden. Neues Slot-Feld `soc_expected_pct`; `soc_pct` bleibt die vorsichtige Rechnung.

### Korrekturen
- Prognose: Notladung unter der Ladeschwelle schießt nicht mehr um mehrere Prozent übers Ziel, und der Akku entlädt in der Vorschau nicht unter die Ladeschwelle. Vorher entstand ohne bekannte Preise für den Folgetag ein Sägezahn.

### Hinweise
- Neustart der Integration und hartes Neuladen des Browsers, damit Energyforecast, 48‑h-Prognose und Panel-Hilfe ankommen.

---

## [0.5.1-beta.8] – Preisplan: Restwert am Horizontende (2026-10-22)

> **Beta.** Enthält 0.5.1-beta.7. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.8.md](docs/release-notes/v0.5.1-beta.8.md).

### Geändert
- **Preisplan fährt den Akku am Ende der Preiskurve nicht mehr leer.** Bisher war Energie, die nach dem letzten bekannten Preis noch im Akku steckt, für den Plan wertlos. Endete die Kurve um Mitternacht, weil die Preise für morgen noch fehlten, lud er nur bis zum Abend. Jetzt zählt der Nachtbedarf bis zur ersten PV-Deckung (höchstens 24 h) zum günstigsten Preis der letzten vier Stunden der Kurve. Ist dieser Restpreis höher als die Ladekosten nach Wirkungsgrad und Mindestspanne, lädt der Plan den Nachtbedarf im günstigen Fenster mit. Der Sensor zeigt beide Werte als `terminal_need_kwh` und `terminal_price`.

### Hinweise
- Neustart der Integration, damit der neue Planer aktiv wird.

---

## [0.5.1-beta.7] – Cockpit: Fluss, Entscheidung und Energie-Dashboard (2026-10-21)

> **Beta.** Enthält 0.5.1-beta.6. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.7.md](docs/release-notes/v0.5.1-beta.7.md).

### Neu
- **Handy-Aufteilung und Anordnen** am Energiefluss (Knoten, Blob, Haus) ohne Überlapp; Positionen speicherbar.
- **Zusatz-PV-Knoten** (Fremd-WR / Additional) mit getrennten Tageschips und History aus Quellsensoren; Sensoren `additional_pv_power` und `pv_zusatz_heute`.
- **Strategie-Vorschau** auf Prognose (Schattenmodus-SoC, Eingriffs-Strip, klickbare Legende).
- **Phasen-Gantt** und **Regelungsleiter** auf Entscheidung.
- **Bilanzpuls Jahr**, **Einstellungs-Suche**, **Theme-Vorschau** und Hell/Dunkel in der Kopfzeile.
- **Energie-Dashboard-Assistent** mit Hinweisen zu Fremd-WR und Wallbox.

### Geändert
- Kompaktere **Prognose- und Preisplan-Charts** auf dem Handy.
- Hilfe: FAQ Netzladung trotz guter PV-Prognose; Prognose-Hilfe an Strategie-Vorschau.

### Korrekturen
- Prognose-Chart zeichnet Linien nach Serienwechsel wieder durchgehend.

### Hinweise
- Neustart der Integration und hartes Neuladen des Browsers, damit Sensoren und Panel ankommen.

---

## [0.5.1-beta.6] – Netzladung bis zum nächsten günstigen Fenster (2026-10-21)

> **Beta.** Enthält 0.5.1-beta.5. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.6.md](docs/release-notes/v0.5.1-beta.6.md).

### Geändert
- **Prognosebasierte Netzlademenge** rechnet den Bedarf vom Ende des aktuellen günstigen Fensters bis zum nächsten ([#26](https://github.com/TommiG1/e3dc-maestro/issues/26)), nicht mehr das Defizit des Kalendertags „morgen“. Live-Steuerung und Prognosekurve nutzen dieselbe Logik.
- **Max. Netzladung/Tag** ist nur noch eine Sicherheitsgrenze (**0 = keine**); Default und alter 3‑kWh-Standard werden auf 0 migriert. Der Preisplan plant ohne Tagesbudget.
- **Sicherheitsfaktor Verbrauch** gilt auch für prognosebasierte Netzladung bei Zeitfenster und Preisschwelle.

### Korrekturen
- **Saisonale Mindestreserve** wird nur noch übersprungen, wenn tatsächlich Netzladung ansteht.

### Hinweise
- Neustart oder Reload der Integration und hartes Neuladen des Browsers, damit das neue Panel ankommt.

---

## [0.5.1-beta.5] – Live-Fluss, Zeitraum und Akku-Overlay (2026-10-21)

> **Beta.** Enthält 0.5.1-beta.4. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.5.md](docs/release-notes/v0.5.1-beta.5.md).

### Neu
- **Blob- und Haus-Energiefluss.** Neben den Knoten wählbar; Last-Balken an der WR-Leistung, Mobile-Layout und mehr Bewegung im Blob.
- **Tageswerte und mehrere Zusatz-Erzeuger am Live-Fluss.** PV und Haus heute aus RSCP-Zählern plus Zusatz-PV – dieselbe Summe wie in der Tagesbilanz.
- **Globaler Kalender** für Tag, Woche, Monat und Jahr; Heute- und Bilanz-KPIs folgen dem Zeitraum.
- **Bilanzpuls** mit Tagesbilanzen für Woche und Monat (divergierende Balken, kumulative Linie).
- **Akku-Pack-Ansicht** und Forecast-Kachel für Peak, Sockel und Netzbezug als Uhrzeiten.
- **Akku-Steuerung im Overlay** (Entladung, Reserve, Auto) auf der Akku-Karte.
- **Kosten-Simulation** Fixpreis und dynamisch parallel; Alarm-Banner bestätigbar und unter Darstellung abschaltbar.

### Geändert
- **Notstromreserve** zählt nicht mehr als ungerechtfertigte Netzladung.
- **Forecast Idle-0 W** nach Ladestopp erzeugt keine Phantom-Ladeleistung mehr in der SoC-Trajektorie.
- **Zusatzverbraucher im Haus-Fluss** überdecken auf dem iPhone nicht mehr die Tageswerte.

### Hinweise
- Neustart oder Reload der Integration und hartes Neuladen des Browsers, damit das neue Panel ankommt.

---

## [0.5.1-beta.4] – Prognose-SoC und Preisplan-FAQ (2026-10-20)

> **Beta.** Enthält 0.5.1-beta.3. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.4.md](docs/release-notes/v0.5.1-beta.4.md).

### Geändert
- **Prognose zeigt Plan-SoC, wenn der Preisplan steuert.** Steuert der Preisplan den Akku, ersetzt die Kurve „SoC geplant“ die generische Trajektorie – dieselbe Rechnung wie auf der Preisplan-Seite.
- **Hilfe-FAQ zum Preisplan ergänzt.** Automatik-Defaults (Wirkungsgrad, Mindestspanne, kein Verschleiß), Halten ohne Netzladung und der Hinweis zur Prognose-Kurve stehen in der Hilfe.

### Hinweise
- Neustart oder Reload der Integration und hartes Neuladen des Browsers, damit das neue Panel ankommt.

---

## [0.5.1-beta.3] – Debug-Log und Preisplan-Diagnose (2026-10-20)

> **Beta.** Enthält 0.5.1-beta.2. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.3.md](docs/release-notes/v0.5.1-beta.3.md).

### Geändert
- **Debug-Log bleibt unter 255 Zeichen.** Lange Regelzeilen haben den Sensor-State gesprengt; Home Assistant hat ihn auf `unknown` gesetzt und Core-Fehler geloggt. Der State kürzt auf das Limit, die vollständigen letzten Zeilen stehen im Attribut `lines` (Panel liest die).
- **Preisplan-Seite ohne Chart erklärt sich.** Bei Zeitfenster oder Preisschwelle steht, dass es keinen Plan-Chart gibt, die Ladung aber trotzdem läuft. Nach Wechsel auf automatisch/Experte zeigt ein Spinner „wird berechnet…“; fehlen Preise, Profil oder Spielraum, steht der konkrete Grund.
- **Preisplan zeigt Rechenwerte.** Restbudget, Boden, Obergrenze, Wirkungsgrad, Mindestspanne, Verschleiß und Sicherheitsfaktor stehen in der Plan-Kachel, damit leere Charts und fehlende Nachtladung nachvollziehbar sind.

### Hinweise
- Neustart oder Reload der Integration und hartes Neuladen des Browsers, damit Panel und Sensor ankommen.

---

## [0.5.1-beta.2] – Hilfe, Netzladung und Pause (2026-10-19)

> **Beta.** Enthält 0.5.1-beta.1. In HACS Beta-Versionen anzeigen. Ausführlich: [docs/release-notes/v0.5.1-beta.2.md](docs/release-notes/v0.5.1-beta.2.md).

### Neu
- **Hilfe ausführlicher.** Jede Einstellung beschreibt, was sie tut und was sich am Akku, am Netz oder an der PV ändert. Fragen und Antworten sammeln die wiederkehrenden Fälle: keine Netzladung, Takten, Hochtarif mit Netzbezug, Überschuss trotz leerem Akku, Tibber, Neustart.
- **Hilfe im Panel.** Eigener Punkt in der Navigation und, auf schmalen Bildschirmen, ein Fragezeichen in der Kopfzeile. Die Anleitung liegt über der offenen Seite, mit Inhalt, Suche und Sprung zur passenden Stelle. Sie erklärt die Seiten, die Einstellungen und jede Stufe der Regelung.
- **PV-Laden nach Aufgabe.** Tagesziel, Zeitfenster, Ladeleistung und Sonderfälle stehen in eigenen Karten. Ladeende ist eine Frist, danach lädt Überschuss weiter. Die Prognose-Sensoren liegen zusammen.
- **Netzladung-Strategie.** Eine Auswahl ersetzt die verstreuten Schalter: Aus, Zeitfenster (HT/NT), Dynamisch unter Preisschwelle, Dynamisch automatisch, Dynamisch Experte. Automatisch rechnet fest mit Wirkungsgrad 0,90, Mindestspanne 0,03 €/kWh und Sicherheitsfaktor 1,15, ohne Verschleiß. Experte behält die eigenen Werte. Bestehende Preisplan-Nutzer erscheinen als Experte. Der erste Wechsel in den Plan startet im Schattenmodus.
- **Einstellungen folgen der Strategie.** Sichtbar sind nur Werte, die die Strategie liest, plus ein Satz mit den aktuellen Grenzen. Kosten & Auswertung steuern nicht, wann geladen wird. Die Expertenansicht gilt nur für diesen Browser.
- **Dieselben Blöcke auf der Preisplan-Seite**, zugeklappt, mit dem Strategienamen. Die Kachel Plan nennt die aktive Strategie.
- **Auto-Strategie auf Live.** Schalter, Ziel, prognostizierte Ersparnis und die Morgenkappe in Klartext. Die Zahl ist kein bereits gespartes Geld.
- **Live ohne Dauerlärm.** Entladung & Reserve zeigt Pillen nur, wenn etwas an ist. Heute und Tagesbilanz starten zugeklappt, der Zeitraum sitzt in der Heute-Zeile. Chips nur bei aktivem Zustand. Erreichbarkeit ist ein grüner oder roter Punkt hinter „Jetzt · aktualisiert live“. Vorausschau und Schattenmodus stehen als Satz unter dem Energiefluss.

### Geändert
- **Hauptschalter bleibt nach dem Neustart.** War die Regelung aus, geht sie nicht von allein wieder an. Beim Ausschalten gibt es 1, 3, 6, 12 oder 24 Stunden oder dauerhaft. Die Ablaufzeit übersteht einen Neustart. Die Pille **Regelung aktiv** / **Regelung aus** in der Kopfzeile öffnet dieselbe Auswahl, bei ausgeschalteter Regelung mit **Wieder einschalten**.
- **Ladeschwelle startet bei 0 %.** Eine neue Einrichtung lädt den Akku nicht aus dem Netz, nur weil der Ladestand unter 15 % liegt. Die Notladung bleibt aus, bis die Schwelle selbst gesetzt wird. Bestehende Installationen behalten ihren gespeicherten Wert.
- **Start.** Die Dashboard-Strategie nutzt wieder die vorhandene Cache-Adresse. Eine zweite Kopie ohne `hashlib` hat den Komponentenstart mit `NameError` abgebrochen.
- **Autonomie am Akku** erscheint nach etwa einer Minute, nicht erst nach 60 Messungen. Der Wert wird danach mit dem laufenden Verbrauchsfenster nachgeführt.
- **PV morgen** steht in der Kopfzeile und unter Statistik, sobald der Sensor gewählt ist. Vorausschauende Ladung und prognosebasierte Netzladung müssen dafür nicht an sein.
- **Aktualisierungsintervall.** `number/set_value` rief eine nicht vorhandene Methode auf. Der Takt wird jetzt über das vorhandene Intervall umgestellt.
- **Tageszähler in Euro** haben keine Geräteklasse `monetary` mehr. Die passt nicht zu `total_increasing`. Einheit und Zähler bleiben.
- **Panel- und Strategie-URL hängen am Dateiinhalt.** Nach Neustart oder Reload lädt Maestro das neue Skript ohne geleerten Browser- oder iPad-Cache.

### Hinweise
- NT-Fenster für „Zeitfenster (HT/NT)“ unter Tarif-Slots mit der Klasse „Niedrig“ anlegen. Die HT-Einstellungen erzeugen sie nicht.
- Neustart oder Reload der Integration, damit die neue Auswahl und die neue Skript-Adresse ankommen.

---

## [0.5.1-beta.1] – Tibber-Kurve und Prozent-Regler (2026-10-18)

> **Beta.** Enthält 0.5.0. In HACS Beta-Versionen anzeigen.

### Neu
- **Tibber-Preiskurve ohne Template.** Ist der Strompreis-Sensor der Tibber-Integration gewählt, holt Maestro die Stundenkurve selbst über `tibber.get_prices`. Der aktuelle Preis bleibt der Sensorstatus. Bei mehreren Wohnungen gilt `app_nickname`. Ein Abruf höchstens alle 15 Minuten; schlägt er fehl, bleibt die letzte Kurve liegen.
- **Prozentwerte: Regler und Eingabe.** Jede Einstellung in Prozent hat einen Schieberegler und daneben ein Zahlenfeld. Die Skala zeigt ganze Zahlen, Anfang und Ende liegen auf dem Raster. Das Zahlenfeld behält die feine Schrittweite.
- **Entladung und Reserve klappen zu.** Auf Live sind Erzwungene Entladung und Notstromreserve ein Paar, starten zugeklappt und nennen den vollen Namen plus Zustand. Die Regler bleiben einen Tipp entfernt.
- **Notstrom-Sockel im Akku-Ring.** Ist die Reserve an, ist der Sockel gelb, der Ladestand darüber in der gewohnten Farbe. Unter dem Ring steht der eingestellte Wert.

### Geändert
- **Aktualisierungsintervall lässt sich schreiben.** Der Wert kam nicht aus den Regelparametern, der Status blieb `unknown` und jede Eingabe verschwand. Er zeigt jetzt die Sekunden des Coordinators (Standard 30 s, 10–120 s) und stellt den Takt sofort um.
- **Sensorfelder nutzen die ganze Zeile.** Gewählte Entity-IDs werden nicht mehr auf einen kurzen Rest abgeschnitten. Lange IDs in der Trefferliste und in den Chips brechen um.
- **Heute, Woche und Monat** stehen kompakt unter dem Regler-Paar und gehören zu den Kacheln darunter. Die letzte Kachel lässt sich auf dem Handy vollständig hochschieben.

### Hinweise
- **Neustart nötig.** In der Home-Assistant-App den Frontend-Cache zurücksetzen und die App vollständig schließen.
- Der Preisplan braucht die Kurve. Ohne Tibber-Integration oder ohne passenden Strompreis-Sensor bleibt es bei Sensoren, die `raw_today` / `raw_tomorrow`, `today` / `tomorrow` oder `prices` schon mitbringen.

---

## [0.5.0] – Erstes stabiles Cockpit (2026-10-18)

> Stabiles Release. Enthält das Cockpit aus 0.4.0-beta.15 und die Punkte unten. Die Regelung ist unverändert.

### Neu
- **Das Cockpit reicht.** Onboarding, alle Einstellungen und der Betrieb laufen im Panel **Maestro**. Classic-Dashboard und Modernes Dashboard sind optional.
- **Das Cockpit ist kein Beta mehr.** Es erscheint nach dem Update als **Maestro** in der Seitenleiste. In HACS musst du dafür keine Beta-Versionen anzeigen.
- **Drei Looks:** Dunkel, Classic und myE3DC, unter Einstellungen → Darstellung. Die Wahl gilt in diesem Browser.
- **Maestro-Logo** in der Mitte des Energieflusses, in der Navigation und als Icon in HACS und Home Assistant.
- **Akku im Energiefluss** zeigt den Füllstand.
- **Zusätzliche Verbraucher gelten für die ganze Installation**, auf jedem Gerät, das das Cockpit öffnet. Auf dem Handy stehen sie als Liste unter dem Haus.

### Geändert
- **Hinweis zur Hausleistung wartet 10 Sekunden.** Er erscheint erst, wenn die enthaltenen Verbraucher mindestens 10 Sekunden um mehr als 50 W über der Hausleistung liegen, und verschwindet, sobald die Werte wieder passen.

### Hinweise
- **Neustart nötig**, wenn du von einer Version vor 0.5.0 kommst. Danach das Cockpit einmal hart neu laden.
- Wer 0.4.0-beta.15 schon laufen hat, bekommt mit diesem Release den neuen Look, das Logo, die gemeinsame Verbraucherliste und den verzögerten Hinweis.
- Der Preisplan, der den Akku steuert, bleibt als eigene Funktion gekennzeichnet. Das betrifft nicht das Cockpit.

---

## [0.4.0-beta.15] – Einrichtung im Cockpit (2026-10-18)

> **Beta.** Inhalt von beta.14 plus die Punkte unten. Die Regelung ändert sich beim Sperren der Entladung.

### Neu
- **Erste Schritte** stehen auf Live, solange etwas Pflichtiges fehlt: Anlage, Tarif, eingeschaltete Regelung und eine erste Entscheidung. Prognose, Notstromreserve und Verbraucher sind Hinweise. **Verstanden** blendet den fertigen Hinweis aus. Die Liste bleibt unter Einstellungen → Einrichtung.
- **Optionen ohne eigene Entität** lassen sich im Cockpit setzen: Quellen, Preis-Sensor, Prognose, Tarif-Slots und die Anbindung von Wallbox, EVCC und Wärmepumpe.
- **Zubau:** Schieber für zusätzlichen Akku und zusätzliche PV, dazu ein Jahres-Chart mit vermiedenem und bisherigem Netzbezug.

### Behoben
- **Entladesperre hebt das Ladelimit auf.** Beim Schutz der Reserve blieb ein altes Ladelimit auf der E3DC stehen, und PV-Überschuss ging ins Netz statt in den Akku.
- **Maestro startet wieder**, wenn beim Einrichten der Anlage der RSCP-Eintrag neu geladen wird.
- Der Zubau-Chart zeichnet sich neu, wenn du den Schieber bewegst.

### Hinweise
- **Neustart nötig.** Die neuen Panel-Befehle registriert Home Assistant beim Start.
- Aktualisieren über HACS (Beta-Versionen anzeigen aktivieren), danach Home Assistant neu starten.

---

## [0.4.0-beta.14] – Anlagen-Sensoren werden eingeschaltet (2026-10-18)

> **Beta.** Inhalt von beta.13 plus der Punkt unten. Die Regelung ist unverändert.

### Geändert
- **Sieben RSCP-Entitäten der Anlage schaltet Maestro beim Start ein**, wenn hacs-e3dc sie nur wegen des Standards deaktiviert hat: `system-derate-power`, `system-ac-maxpower`, `system-pv-derated`, `pset-limit-discharge-minimum`, `battery-module-soh-reported`, `system-rescue-battery-enabled`, `pset-powersaving-enabled`. Danach wird der RSCP-Eintrag einmal neu geladen, damit die Entitäten Zustände liefern. Eine Abschaltung, die du selbst gesetzt hast, bleibt aus. Fehlt eine Entität in der Registry, passiert nichts.

### Hinweise
- **Neustart nötig.** Die Aktivierung läuft im Setup der Integration.
- `additional-production` legt hacs-e3dc nur an, wenn eine externe Quelle vorhanden ist. `system-saved-errors` (Fehlermeldung in der Hero) ist [hacs-e3dc#373](https://github.com/torbennehmer/hacs-e3dc/pull/373) und noch nicht im Release von hacs-e3dc.
- Phasen L1–L3 liefert hacs-e3dc weiterhin nicht. Offen ist [hacs-e3dc#401](https://github.com/torbennehmer/hacs-e3dc/pull/401).
- Aktualisieren über HACS (Beta-Versionen anzeigen aktivieren), danach Home Assistant neu starten.

---

## [0.4.0-beta.13] – Anlage im Cockpit, Netzladung endet im Normalmodus (2026-10-18)

> **Beta.** Inhalt von beta.12 plus die Punkte unten. Die Regelung ändert sich beim Beenden einer Netzladung.

### Neu
- **Anlage im Cockpit:** eigene Kategorie in der Seitenleiste. Übersicht mit Hero-Karte, darunter Räume wie bei den Einstellungen: Netz, Akku, PV, Wallbox (nur wenn eine Wallbox existiert) und Einstellungen.
- **Hero:** Modus, Autarkie und Eigenverbrauch in einer Karte, dazu Modell, Seriennummer und Firmware. Eine Fehlermeldung erscheint nur, wenn der letzte gespeicherte RSCP-Eintrag jünger als 24 Stunden ist.
- **Phasen:** Haus, Netz und Wechselrichter als Gauge je Phase (L1–L3), darunter der Verlauf der letzten 24 Stunden. Negative Leistung ist grün. Fehlt eine Gruppe oder ist sie deaktiviert, fällt nur diese Karte weg. Es gibt keine Fehlermeldung.
- **Akku:** Packs mit Füllstand gegen den Kapazitätsanteil, Modul-Zustand aus dem vom Gerät gemeldeten State of Health, Lade- und Entladegrenzen.
- **Einstellungen der Anlage:** Powersave und Wetterregelung, sofern die Schalter existieren. Modus, Leistungsgrenzen und manuelles Laden setzt Maestro selbst und sind hier nicht noch einmal schaltbar.

### Geändert
- **Netzladung endet im Normalmodus.** `clear_power_limits` hebt einen aktiven Lade- oder Entlademodus der E3DC nicht auf. Wechselt die Regelung zurück auf Normal, setzt Maestro den Modus jetzt ausdrücklich auf Normal. Eine noch gesendete Ladegrenze wird abgeräumt, bevor nur noch die Entladung begrenzt wird.

### Hinweise
- **Neustart nötig.** Der Anlagen-Tab und die Modus-Korrektur stecken in der Integration. Ohne Neustart bleibt der Websocket-Handler und die Regelung auf dem alten Stand. Danach das Cockpit neu laden. Zeigt die Companion App noch die drei einzelnen Kacheln: Frontend-Cache zurücksetzen.
- **Phasen L1–L3 liefert hacs-e3dc (torbennehmer) nicht**, weder in `v4.0.0` noch in `v4.0.0-beta.2`. Offen ist [hacs-e3dc#401](https://github.com/torbennehmer/hacs-e3dc/pull/401). Ohne diese Sensoren zeigt Netz den übrigen Verbrauch und PV die übrigen Kennzahlen. Gauges und Verlauf fehlen dann still.
- **Diese RSCP-Entitäten sind in hacs-e3dc standardmäßig aus** und fehlen in der Anlage, bis sie aktiviert sind: `system-derate-power`, `system-ac-maxpower`, `system-pv-derated`, `pset-limit-discharge-minimum`, `battery-module-soh-reported`, `system-rescue-battery-enabled`, `pset-powersaving-enabled`. `additional-production` nur, wenn eine externe Quelle vorhanden ist. `system-saved-errors` (Fehlermeldung in der Hero) ist [hacs-e3dc#373](https://github.com/torbennehmer/hacs-e3dc/pull/373) und noch nicht im Release. E3DC liefert aktuelle Diagnosen mit normalem Zugang nicht. Ältere Einträge bleiben von der Karte weg.
- Aktualisieren über HACS (Beta-Versionen anzeigen aktivieren), danach Home Assistant neu starten.

---

## [0.4.0-beta.12] – Classic-Dashboard-Anmeldung nach dem Start (2026-10-17)

> **Beta.** Inhalt von beta.11 plus der Punkt unten. Die Regelung ist unverändert.

### Behoben
- **Classic-Dashboard: Timeout trotz geladenem Strategy-Modul.** Das Modul registrierte sich, bevor Home Assistant seine eigene Element-Registrierung einsetzt. Lovelace hat die Anmeldung dort nicht gesehen und nach 5 Sekunden aufgegeben. Die Anmeldung wird jetzt wiederholt, bis sie in der aktiven Registrierung steht.

### Hinweise
- Wie in beta.11: Das Strategy-Modul wird nach `config/www/e3dc_maestro/` kopiert und unter `/local/e3dc_maestro/` geladen. Die Kopie stimmt erst nach einem Neustart. Gab es `config/www` noch nicht, ist ein zweiter Neustart nötig.

---

## [0.4.0-beta.11] – Einstellungen im Cockpit, Classic-Dashboard ohne Timeout (2026-10-17)

> **Beta.** Inhalt von beta.10 plus die Punkte unten. Die Regelung ist unverändert.

### Neu
- **Einstellungen im Cockpit:** eigene Kategorie in der Seitenleiste des Panels. Kacheln wie eine Raumübersicht mit Symbol und Kurzbeschreibung, Tippen öffnet die Gruppe, Zurück führt zur Übersicht (auch per Browser-Zurück). Neun Gruppen in aufbauender Reihenfolge: Anlage; Ziel-SoC und Ladekorridor; Vorausschau und Zeitfenster; Wenig PV und Abregelung; Netz und Tarif; Hochtarif und Reserve; Wallbox, Wärmepumpe, Vorentladung; Steuerverhalten; Diagnose und Aktionen. Schalter, Zahlenfelder, Auswahllisten und Tasten direkt bedienbar; Statistik zurücksetzen fragt nach. Deaktivierte Entitäten werden markiert.
- **Schwellwerte im Preisplan:** Tarif, Netzladung im günstigen Fenster und Preisplan (Günstig-Schwelle, Ziel-SoC, Tagesbudget, Mindest-Preisspanne, SoC-Obergrenze, Wirkungsgrad, Verschleiß) lassen sich direkt unter Preisplan ändern. Dieselben Entitäten bleiben unter Einstellungen → Netz und Tarif.
- **Auto-Optimierung im Cockpit:** Schalter und Ziel stehen unter Einstellungen → Steuerverhalten.
- **Classic-Dashboard direkt aus dem Cockpit anlegen:** Kachel unter Einstellungen. Sie zeigt, ob Mushroom Cards und ApexCharts Card installiert sind, und legt das Dashboard per Klick unter dem Pfad `e3dc-maestro` an (nur Administratoren). Ein leeres Dashboard unter diesem Pfad wird eingerichtet, eines mit anderem Inhalt nie überschrieben. Die manuelle Anleitung über *Community dashboards* steht aufklappbar darunter.

### Geändert
- **Alle Einstellungen öffnen** im Steuerungs-Sheet führt zu den Einstellungen im Cockpit statt ins Classic-Dashboard.
- **Hilfetext korrigiert:** Das Classic-Dashboard baut sich bei jedem Öffnen aus der aktuellen Vorlage auf. Maestro-Updates kommen damit automatisch an; Löschen und neu anlegen ist nicht nötig, solange es nicht im Editor übernommen wurde.

### Behoben
- **Nettokosten für Woche und Monat:** Der nächtliche Rücksprung des Tageswerts zählte als Minusbetrag, angezeigt wurde praktisch nur ein Tag. Das Cockpit rechnet jetzt Bruttokosten minus Einspeiseerlös.
- **Fehlermeldungen sichtbar:** Lehnt Home Assistant eine Änderung unter Einstellungen oder Preisplan ab (z. B. Wert außerhalb des Bereichs), erscheint die Meldung oben im Cockpit. Bisher sprang das Feld kommentarlos zurück.
- **Zurück aus einer Einstellungsgruppe** nach direktem Aufruf per Link verlässt das Cockpit nicht mehr.
- Escape schließt das Steuerungs-Sheet. Gesperrter Browser-Speicher blockiert die Verbraucherliste nicht mehr.
- **Classic-Dashboard: Timeout beim ersten Laden** (`Timeout waiting for strategy element ll-strategy-dashboard-e3dc-maestro`): Lovelace wartet nur 5 Sekunden auf das Strategy-Modul. Das stand bisher als letzte Dashboard-Ressource in der Warteschlange und war über den Integrationspfad erst nach dem Start der Integration erreichbar. Maestro kopiert das Modul jetzt nach `config/www/e3dc_maestro/` (ausgeliefert unter `/local/…`, sobald Home Assistant läuft) und setzt die Ressource an die erste Stelle. Gibt es `config/www` noch nicht, bleibt bis zum nächsten Neustart der bisherige Pfad aktiv.

### Hinweise
- **Neustart nötig.** Das Strategy-Modul für das Classic-Dashboard wird nach `config/www/e3dc_maestro/` kopiert und unter `/local/e3dc_maestro/` ausgeliefert. Die Dateien liegen erst nach dem Neustart korrekt in `www`. Gab es `config/www` noch nicht, ist ein zweiter Neustart nötig, damit `/local` greift.
- `config/www/e3dc_maestro/` enthält nur Code und Dashboard-Layout und wird bei jedem Start überschrieben. Bitte dort nichts selbst ablegen.
- Aus beta.10 weiterhin gültig: Statistik zurücksetzen ist eine Entität (jetzt auch unter Einstellungen → Diagnose und Aktionen). Zeigt die Companion App den alten Stand, Frontend-Cache zurücksetzen.

---

## [0.4.0-beta.10] – Cockpit-Ausbau und feste Notstromreserve (2026-10-17)

> **Beta.** Inhalt von beta.9 plus die Punkte unten. Die feste Notstromreserve im Cockpit ändert die Regelung.

### Neu
- **Cockpit Live:** Gruppen Heute und Tagesbilanz, einklappbar, mit Kurzsumme. Zeitraum Heute, Woche, Monat über die Home-Assistant-Statistik. Erzwungene Entladung und feste Notstromreserve direkt auf dem Screen.
- **Prognose:** Phasenbeschriftung oben im Chart, Kennzahlen zur Datenqualität, CSV der Trajektorie.
- **Entscheidung:** Reserven, Ladefenster und Auto-Strategie, CSV der Timeline, einklappbares Debug-Log.
- **Schnellsteuerung:** Limits freigeben ganz oben. Wallbox-Typ, Vorentladung, Auto-Ziel und Tarif als Auswahl. Manuelles Laden mit Rückfrage.
- **Hinweis-Banner** oben, wenn der Wechselrichter nicht erreichbar ist, eine Sperre aktiv ist oder Netzladung ohne Rechtfertigung läuft.
- **Feste Notstromreserve:** Schalter plus Prozentwert. Solange er an ist, ersetzt er die saisonale und die verbrauchsadaptive Reserve. Liegt der SoC darunter, lädt Maestro mit maximaler Ladeleistung aus dem Netz bis zu diesem Wert und sperrt die Entladung. Ab dem Wert bleibt nur die Entladesperre. Der Preisplan nutzt denselben Boden. *Notstromreserve (aktuell)* zeigt den festen Wert.

### Behoben
- **Pendeln an der festen Notstromreserve:** Die SoC-Hysterese gilt in der Nähe der festen Reserve nicht mehr. Sonst sieht die Regelung den SoC in Sprüngen und wechselt zwischen Netzladung und freier Entladung.
- **Sägezahn in der Prognose:** Die 24-Stunden-Prognose rechnet in 15-Minuten-Schritten. An der festen Reserve lud sie dadurch eine ganze Viertelstunde mit voller Leistung und entlud danach wieder. Jetzt stoppt die simulierte Ladung und Entladung genau an der Reserve. Die echte Regelung war davon nicht betroffen.

### Hinweise
- Nach dem Update Home Assistant neu starten, damit Schalter und Prozentwert der festen Reserve angelegt werden.
- Statistik zurücksetzen bleibt eine Entität und ist nicht im Cockpit.

---

## [0.4.0-beta.9] – Verbraucher im Energiefluss, 24-h-Verlauf (2026-10-17)

> **Beta.** Inhalt von beta.8 plus die Panel-Erweiterungen unten. Die Regelung ist unverändert.

### Neu
- **Verbraucher im Energiefluss:** unter Steuerung → Anzeige bis zu sechs
  Leistungssensoren (Name, Symbol: Wallbox, Heizstab, Klimaanlage, Wärmepumpe
  oder Leistungsmesser). *Im Hausverbrauch* hängt am Hausknoten, *Separat
  gemessen* bekommt eine eigene Kante. Die vorkonfigurierte Wallbox kann
  übernommen werden. Die Liste liegt nur in diesem Browser.
- **Teilchen statt Striche:** aktive Kanten zeigen einen feinen Leuchtschimmer,
  Tempo und Anzahl folgen der Leistung.
- **24-Stunden-Verlauf:** Klick auf ein Symbol (PV, Netz, Haus, Akku oder
  Verbraucher) öffnet den Leistungsverlauf als Fenster.

### Hinweise
- Ein Sensor mit Zustand `unknown` zählt als vorhanden ohne Messwert (0 W).
  *Sensor nicht verfügbar* nur, wenn die Entity fehlt oder `unavailable` ist.

---

## [0.4.0-beta.8] – Maestro-Cockpit als Sidebar-Panel (2026-10-16)

> **Beta.** Inhalt von beta.7 plus das neue Panel. Die Regelung ist unverändert.

### Neu
- **Maestro-Cockpit:** eigenes Panel in der Seitenleiste (`/maestro-cockpit`),
  ohne Custom Cards. Vier Ansichten – **Live** (Energiefluss, Akku, Status,
  Tageswerte), **Prognose** (24-h-SoC-Trajektorie mit Phasen, Zoom und
  Ist-Verlauf), **Preisplan** (Preis je Slot nach Aktion, geplanter SoC) und
  **Entscheidung** (Phase mit Begründung, Limits Soll vs. gesendet,
  Phasenverlauf) – plus **Schnellsteuerung** für die wichtigsten Schalter und
  die erzwungene Entladung. Für alle Nutzer sichtbar, Deutsch/Englisch,
  Handy-Layout mit unterer Navigation. Anleitung im README.
- Das Panel findet seine Entitäten über die eindeutige ID (neuer
  WebSocket-Befehl `e3dc_maestro/panel_entities`); umbenannte Entitäten
  funktionieren weiter, fehlende oder deaktivierte werden im Panel benannt.

### Hinweise
- Classic- und Modernes Dashboard bleiben unverändert erhalten.
- Das Panel verträgt sich mit `apexcharts-card` auf anderen Dashboards
  (getrennte Chart-Bibliotheken).

---

## [0.4.0-beta.7] – Feste Entity-IDs, Einspeisebegrenzung stabil (2026-10-16)

> **Beta.** Inhalt von beta.6 plus die Fixes unten.

### Behoben
- **Entity-IDs mit Bereichs-Präfix** (z. B. `sensor.keller_e3dc_maestro_…`,
  wenn das Gerät in einem Bereich liegt): Dashboards verweisen fest auf
  `…e3dc_maestro_…` und zeigten „Entität nicht gefunden“. Alle Entitäten
  bekommen ihre ID jetzt fest als `<domain>.e3dc_maestro_<name>` (auch
  `sensor.e3dc_maestro_aktueller_soc`). Bestehende Installationen werden beim
  Start automatisch zurückbenannt, sofern die Ziel-ID frei ist.
- **Dashboard-Timeout nach Neustart** (`Timeout waiting for strategy element
  ll-strategy-dashboard-e3dc-maestro`): Das Strategy-JS war erst erreichbar,
  wenn `e3dc_rscp` verbunden war – auf einem Testsystem ~24 s, in denen die
  Oberfläche schon lud und das Modul mit 404 scheiterte. `e3dc_rscp` ist keine
  Manifest-Abhängigkeit mehr; der Config-Entry wartet stattdessen selbst darauf.
  **Teil-Fix:** Auf einem Live-System sank das 404-Fenster nach Frontend-Start
  von ~58 s auf ~33–50 s; das Lovelace-Limit liegt bei 5 s. Siehe PR #19.
- **Einspeisebegrenzung pendelte im Regeltakt** zwischen `feed_in_limit` und
  der Folgephase (Korridor/Spreading): Die Phase regelt die Einspeisung genau
  auf das Limit und wurde dann mangels Überschuss sofort beendet, die
  Folgephase lud weniger, die Einspeisung stieg wieder über das Limit.
  Gehalten wird jetzt über den Überschuss ohne Akkuladung und nur, solange die
  übrige Kaskade ihn nicht selbst aufnimmt.

---

## [0.4.0-beta.6] – Netzladung im Tiefpreis ohne künstliche Bremse (2026-10-10)

> **Beta.** Inhalt von beta.5 plus Follow-up zu
> [#15](https://github.com/TommiG1/e3dc-maestro/issues/15):
> Schnelllade-Boden, Morning-Cap, Astro-Wait, Schonladung und Anlauf-Rampe
> blockieren eine bewusst angeforderte Netzladung nicht mehr. Entspricht dem
> Stable-Fix 0.3.30; gilt zusätzlich für die Preisplan-Netzladung.

### Behoben
- **Schnelllade-Boden blockierte NT-Netzladung**
  ([#15](https://github.com/TommiG1/e3dc-maestro/issues/15) Follow-up):
  Unter dem Floor-SoC endete die Entscheidung in `fast_floor`
  (`POWER_MODE_NORMAL`, nur PV) und verhinderte `grid_charge`. Morgen-Cap und
  Astro-Wait hatten denselben Effekt. Jetzt weichen alle drei, solange
  Netzlade-Ziel und Tagesbudget offen sind.
- **Schonladung und Anlauf-Rampe** drosselten `grid_charge` (NT-Slot und
  Preisplan). Beide greifen für diese Phase nicht mehr – volle Leistung im
  Tiefpreis-Fenster.

### Geändert
- Gemeinsame Phasenliste `_FULL_POWER_PHASES` für Rampe und Schonladung
  (inkl. `grid_charge`).
- Dashboard-Hilfe: Schnelllade-Boden, Morning-Cap, Astro-Wait und Schonladung
  beschreiben den Vorrang der Netzladung.

---

## [0.3.30] – Fix: Netzladung im low-Slot ohne künstliche Bremse (Issue #15) (2026-10-10)

### Behoben
- **Schnelllade-Boden / Morning-Cap / Astro-Wait blockierten die aktive
  Netzladung im low-Slot**
  ([#15](https://github.com/TommiG1/e3dc-maestro/issues/15) Follow-up):
  Solange Ziel und Tagesbudget offen sind, weichen diese Phasen. Schonladung
  und Anlauf-Rampe greifen für `grid_charge` nicht mehr.

---

## [0.4.0-beta.5] – Preisplan steuert + stabile Dashboard-Charts (2026-10-10)

> **Beta mit echter Steuerung** (Inhalt von beta.4) **plus** stabiler Apex-Chart.
> Standardmäßig ist die Preisplan-Steuerung **aus** – wer nichts einschaltet,
> merkt keinen Unterschied außer dem Dashboard-Fix. Enthält außerdem den Fix
> aus 0.3.29.

### Behoben
- **Apex-Chart im Dashboard:** Der Verlaufs-Chart (PV/Haus/Netz/Akku/SoC) nutzte
  installationsabhängige Platzhalter-Entity-IDs (`sensor.e3dc_pv_power`,
  `sensor.e3dc_house_power`, `sensor.e3dc_grid_power`,
  `sensor.e3dc_battery_power`, `sensor.e3dc_soc`), die nach jedem
  Dashboard-Update wieder auf "Entity not available" zurückfielen. Neue
  stabile Maestro-Mirror-Sensoren (`sensor.e3dc_maestro_pv_power`,
  `_house_power`, `_grid_power`, `_battery_power`, analog zum bestehenden
  `sensor.e3dc_maestro_aktueller_soc`) spiegeln die in der Konfiguration
  hinterlegten Quell-Sensoren — beide Dashboards (Classic und Modern)
  funktionieren jetzt ohne manuelle Anpassung, installationsunabhängig.
- Lade-/Entlade-Schwingen im günstigen Slot
  ([#15](https://github.com/TommiG1/e3dc-maestro/issues/15)) – siehe
  0.3.29 unten (neue Option „Entladung im low-Slot nach Ziel sperren“).

### Neu
- **Preisplan steuert den Akku** (neuer Schalter
  `switch.e3dc_maestro_preisplan_steuert_akku`, auch im Dashboard Tab „Netz &
  Tarif“ und in den Einstellungen unter Tarif & Kosten). Setzt „Preisplan
  berechnen“ voraus (bisher „Preisplan (Schattenmodus)“, Entity-ID
  `switch.e3dc_maestro_preisplan_schattenmodus` bleibt unverändert).
  - **Netzladung jetzt:** Phase `grid_charge` (Grund „Preisplan: …“), maximale
    Ladeleistung bis zum geplanten Ziel-SoC, begrenzt durch **Max.
    Netzladung/Tag**, die **Ziel-SoC-Obergrenze** und einen aktiven
    Max-SoC-Deckel.
  - **Entladung halten:** neue Phase `grid_hold`. Die Entladung wird gesperrt,
    das Haus läuft aus dem Netz, um Akku-Energie für teurere Slots zu sparen.
    PV-Überschuss lädt weiter.
  - **Vorrang:** Notfallladung, Einspeisebegrenzung, EVCC-Sperre und
    Abregelschutz stehen vor dem Plan. Der Plan darf unter die Notstromreserve
    laden, sperrt aber nie die Ladung.
  - **Fail-safe:** Ist der Plan älter als 20 Minuten (Preis-Sensor ausgefallen,
    keine Preise mehr), regelt Maestro wie gewohnt ohne Plan.
  - Sensor `sensor.e3dc_maestro_preisplan`: Attribut `controlling` zeigt, ob der
    Plan gerade steuern darf (`shadow_mode` = Gegenteil).
- Neue Phase `grid_hold` in Dashboard (Classic + Modern), Phasen-Glossar und
  Erklärungs-Sensor.
- Stabile Power-Mirror-Sensoren für Dashboards (siehe oben unter Behoben).

### Geändert
- Hilfeseite „Preisplan“, README und Dashboard-Texte beschreiben jetzt
  Einrichtung, Reihenfolge der Prioritäten und Fehlersuche für den steuernden
  Betrieb.
- Schalter „Preisplan berechnen“ (vorher „Preisplan (Schattenmodus)“).
- Classic- und Modern-Dashboard: Apex-/Power-Karten nutzen die Maestro-Mirror-
  Entity-IDs statt roher E3DC-Platzhalter.

---

## [0.4.0-beta.4] – Preisplan steuert jetzt echt (dynamisches Laden) (2026-10-10)

> **Beta mit echter Steuerung.** Anders als beta.1–3 kann der Preisplan den Akku
> jetzt tatsächlich laden und sperren. Standardmäßig **aus** – wer nichts
> einschaltet, merkt keinen Unterschied. Enthält außerdem den Fix aus 0.3.29.

### Neu
- **Preisplan steuert den Akku** (neuer Schalter
  `switch.e3dc_maestro_preisplan_steuert_akku`, auch im Dashboard Tab „Netz &
  Tarif“ und in den Einstellungen unter Tarif & Kosten). Setzt „Preisplan
  berechnen“ voraus (bisher „Preisplan (Schattenmodus)“, Entity-ID
  `switch.e3dc_maestro_preisplan_schattenmodus` bleibt unverändert).
  - **Netzladung jetzt:** Phase `grid_charge` (Grund „Preisplan: …“), maximale
    Ladeleistung bis zum geplanten Ziel-SoC, begrenzt durch **Max.
    Netzladung/Tag**, die **Ziel-SoC-Obergrenze** und einen aktiven
    Max-SoC-Deckel.
  - **Entladung halten:** neue Phase `grid_hold`. Die Entladung wird gesperrt,
    das Haus läuft aus dem Netz, um Akku-Energie für teurere Slots zu sparen.
    PV-Überschuss lädt weiter.
  - **Vorrang:** Notfallladung, Einspeisebegrenzung, EVCC-Sperre und
    Abregelschutz stehen vor dem Plan. Der Plan darf unter die Notstromreserve
    laden, sperrt aber nie die Ladung.
  - **Fail-safe:** Ist der Plan älter als 20 Minuten (Preis-Sensor ausgefallen,
    keine Preise mehr), regelt Maestro wie gewohnt ohne Plan.
  - Sensor `sensor.e3dc_maestro_preisplan`: Attribut `controlling` zeigt, ob der
    Plan gerade steuern darf (`shadow_mode` = Gegenteil).
- Neue Phase `grid_hold` in Dashboard (Classic + Modern), Phasen-Glossar und
  Erklärungs-Sensor.

### Geändert
- Hilfeseite „Preisplan“, README und Dashboard-Texte beschreiben jetzt
  Einrichtung, Reihenfolge der Prioritäten und Fehlersuche für den steuernden
  Betrieb.
- Schalter „Preisplan berechnen“ (vorher „Preisplan (Schattenmodus)“).

### Behoben
- Lade-/Entlade-Schwingen im günstigen Slot
  ([#15](https://github.com/TommiG1/e3dc-maestro/issues/15)) – siehe
  0.3.29 unten (neue Option „Entladung im low-Slot nach Ziel sperren“).

---

## [0.3.29] – Fix: Lade-/Entlade-Schwingen im günstigen Slot (Issue #15) (2026-10-10)

### Behoben
- **Lade-/Entlade-Schwingen bei aktiver Netzladung im low-Slot**
  ([#15](https://github.com/TommiG1/e3dc-maestro/issues/15)): War das
  Netzlade-Ziel (z. B. 90 %) erreicht, hörte Maestro nur mit dem Laden auf. Das
  Haus entlud den Akku sofort wieder unter das Ziel, einige Minuten später lud
  Maestro erneut aus dem Netz nach – im Dauertakt. Jetzt sperrt Maestro nach
  Erreichen des Ziels im `low`-Slot die **Entladung** (neue Phase `grid_hold`,
  „Ziel erreicht (halten)“). Das Haus läuft aus dem günstigen Netz, der Akku
  bleibt auf Ziel-SoC. PV-Überschuss darf weiter laden; ein aktiver
  **Max-SoC-Deckel** (Hard-SoC-Limit) blockiert die Ladung weiterhin.

### Neu
- Option **Entladung im low-Slot nach Ziel sperren** (Einstellungen → Tarif &
  Kosten, Standard **an**). Ausschalten stellt das alte Verhalten wieder her.
  Bei prognosebasierter Netzlade-Menge ohne Bedarf (Ziel 0 %) wird nichts
  gesperrt.

---

## [0.4.0-beta.3] – Korridor-Pause & Akku-Vorrang ohne P10 (2026-10-10)

### Behoben
- **Korridor-Pause schickte PV-Überschuss ins Netz statt in den Akku**
  ([#16](https://github.com/TommiG1/e3dc-maestro/issues/16)):
  - Mit ausgeschaltetem Spreading sperrt die Korridor-Pause die Ladung nicht
    mehr auf 0 W, sondern gibt die maximale Ladeleistung frei. Der E3DC lädt
    weiterhin nur aus PV-Überschuss, nimmt ihn aber sofort mit. Mit aktivem
    Spreading bleibt die Sperre (Glättung).
  - An einem Schwacher-PV-Tag greift auch die Korridor-Pause nach dem
    Überschuss-Deckel nicht mehr (die erste Korridor-Pause war hier schon
    ausgenommen).
  - Liefert der Prognose-Anbieter kein P10 (z. B. Forecast.Solar), wird die
    P50-Restprognose mit Abschlag (× 0,7) bewertet. Die Akku-Priorität wird
    dadurch nicht mehr bei knapp ausreichender Prognose freigegeben.

### Geändert
- Modern-Dashboard: Badge-Hinweis trennt Heute (Schwacher-PV-Tag / niedriger
  SoC) und Morgen (Energiedefizit) klarer; Forecast-Max/Netzbezug sind keine
  Badge-Trigger mehr.

---

## [0.4.0-beta.2] – Preisplan-Karte & Einstellungen im Dashboard (2026-10-09)

### Neu
- Classic-Dashboard (Tab „Netz & Tarif“): Karte „Preisplan“ mit Schalter,
  Empfehlung, Begründung und Diagramm (Preiskurve, Netzladung/Halten, SoC).
  Beta.1 enthielt die Karte nur im Modern-Dashboard.

### Geändert
- Preisplan: Standard-Wirkungsgrad 0,85 → **0,90**, Mindest-Preisspanne 8 ct →
  **3 ct** (Verluste und Verschleiß werden separat eingerechnet). Bereits
  gespeicherte Werte bleiben unverändert.

### Neu
- **Dynamisches Laden im Dashboard einstellbar** (Tab „Netz & Tarif“, Classic und
  Modern): Tarif-Modus (Select), Dynamische Tarife, Strompreis Bezug,
  Einspeisevergütung, Akku-Anschaffungskosten, Akku-Lebensdauer, Günstig-Schwelle,
  Max. Netzladung/Tag, aktive Netzladung im low-Slot (+ Ziel-SoC,
  prognosebasierte Menge) sowie alle Preisplan-Werte (Ziel-SoC-Obergrenze,
  Mindest-Preisspanne, Wirkungsgrad, Sicherheitsfaktor) als Entitäten. Nur der
  Preis-Sensor bleibt in den Einstellungen.
- **Anleitung zum Preisplan:** Hilfeseite „Preisplan“ (Button „Hilfe zum Preisplan“
  unter dem Preisplan-Abschnitt, Classic und Modern) mit Voraussetzungen im Config
  Flow, Einstellungen, Diagramm-Erklärung und FAQ; README-Abschnitt; Hinweis in der
  Preisplan-Option des Config Flows.
- Preisplan-Chart in zwei Karten geteilt (Preise/Halten/Laden und geplanter SoC),
  weil die SoC-Linie sonst gegen die Preis-Achse gezeichnet wurde.
- Live-Änderung von „Dynamische Tarife“ und „Günstig-Schwelle“ wirkt jetzt auch
  mit gespeicherten Tarif-Slots sofort (ohne Neuladen).

---

## [0.4.0-beta.1] – Preisplan im Schattenmodus (Issue #14) (2026-10-09)

> **Beta / nur Anzeige:** Der Preisplan berechnet und zeigt, was sich anhand der
> Preiskurve lohnen würde – er **steuert nichts**. Standardmäßig aus.

### Neu
- **Preisplan (Schattenmodus):** Neuer Sensor `sensor.e3dc_maestro_preisplan`
  und Schalter `switch.e3dc_maestro_preisplan_schattenmodus`. Aus der Preiskurve
  des Preis-Sensors (`raw_today`/`raw_tomorrow`, Float-Listen `today`/`tomorrow`
  oder Tibber-Format `prices`, jeweils 1 h oder 15 min), der PV-Prognose und dem
  Verbrauchsprofil plant ein Optimierer (dynamische Programmierung) je Preis-Slot
  **Netzladung** und **Entladung halten** (Energie für teurere Slots sparen).
  Berücksichtigt Wirkungsgrad, Akku-Verschleiß, Einspeisevergütung,
  Mindest-Preisspanne, Boden (max. aus Ladeschwelle und Notstromreserve),
  Obergrenze, Ladeleistung und Tagesbudget. Der Plan reicht bis zum Ende der
  bekannten Preise (max. 48 h).
- Sensor-Attribute: `message`, `charge_now`, `hold_now`, `target_soc_pct`,
  `total_grid_charge_kwh`, `expected_saving_eur`, `known_until`, `plan_slots`
  (je Slot Preis, Netzladung, Halten, SoC, Bezug mit/ohne Plan).
- Neue Optionen (Tarif-Schritt): Preisplan aktivieren, Ziel-SoC-Obergrenze,
  Mindest-Preisspanne, Wirkungsgrad, Verbrauchs-Sicherheitsfaktor. Preisquelle
  ist der bestehende „Preis-Sensor“.
- Dashboard (Modern, Tab „Netz & Tarif“): Karte „Preisplan“ mit Preiskurve,
  Netzladung/Halten-Fenstern und geplantem SoC.

### Geändert
- **Max. Netzladung/Tag:** Die Obergrenze der Number-Entity
  `number.e3dc_maestro_max_netzladung_tag` ist nicht mehr fest 20 kWh, sondern
  mindestens das Doppelte der konfigurierten Akkukapazität (nie unter 20 kWh).

---

## [0.3.28] – Fix: Notstromreserve blockierte Laden & externe Steuerung (Issue #13) (2026-10-09)

### Behoben
- **Notstromreserve (§4) sperrte mehr als nur die Entladung:** Unterhalb der
  (saisonalen oder verbrauchsadaptiven) Notstromreserve setzte Maestro
  `power_mode=IDLE` — das ist beim E3DC ein harter manueller Modus, der
  zusätzlich zur eigentlich gewollten Entlade-Sperre auch jede Ladung und
  das E3DC-Eigenmanagement (inkl. externer Steuerungen wie EVCC) blockierte.
  Jetzt wird wie bei der EVCC-Now-Pause nur noch die Entladung über
  `discharge_power_limit=0` gesperrt (`power_mode=NORMAL`), PV- und
  Netzladung bleiben frei.
- **Aktive Netzladung im low-Slot unterhalb der Reserve:** Ist
  **Aktive Netzladung im low-Slot** eingeschaltet und läuft gerade ein
  `low`-Slot, darf die Notstromreserve das gezielte Nachladen aus dem Netz
  nicht mehr verhindern — die Reserve-Schutzphase (§4) weicht jetzt vor der
  Netzladung (§6.97), analog zum Schwacher-PV-Tag-Fix in 0.3.27.
- **Prognose-Simulation:** Die SoC-Vorhersage (`forecast.py`) respektiert in
  der Simulation jetzt `discharge_power_limit` (z. B. aus Notstromreserve
  oder EVCC-Now-Pause), statt die Entladung bei einem Hausdefizit immer frei
  zu rechnen.

---

## [0.3.27] – Fix: Schwacher-PV-Tag blockierte aktive Netzladung im low-Slot (2026-10-09)

### Behoben
- **Akku-Priorität vs. Netzladung:** An einem Schwacher-PV-Tag griff die
  PV-Überschuss-Priorität (§6.96) schon bei minimaler Resteinstrahlung
  (`pv_power > 0`, z. B. ein paar Watt an einem bewölkten Tag) und verließ
  `decide()` vor §6.97 — dadurch wurde die bewusst vom Nutzer eingeschaltete
  **Aktive Netzladung im low-Slot** tagsüber dauerhaft übersprungen, obwohl
  genau dafür gedacht (Zeit bis zur PV-Deckung an schwachen Tagen aus einem
  günstigen Tarif-Fenster überbrücken). Die Akku-Priorität weicht jetzt der
  aktiven Netzladung, wenn `low_slot_grid_charge_enabled` an ist und gerade
  ein `low`-Tarif-Slot läuft.

---

## [0.3.26] – Modern-Dashboard: Corner-Glow & SoC-Hero (2026-10-07)

### Changed
- **Corner-Glow global:** `base_card`, KPI, Power/PV/Haus, Money, Status-Chips und
  Action-Tiles nutzen `variables.accent` für Glow- und Icon-Farbe (Room-Card-Stil).
- **SoC-Hero:** Akkustand mit großem Prozentwert, Meta-Zeile (Ziel · Autonomie) und
  Progress-Ring ums Batterie-Icon statt zentriertem Donut.
- **Phase-Hero:** Live-Badge oben rechts, Phasen-Icon im Glow unten links — ohne Überlappung.
- **SoC-Sensor:** Dashboard-Platzhalter `sensor.e3dc_soc` →
  `sensor.e3dc_maestro_aktueller_soc` (Maestro-Sensor, unabhängig vom e3dc_rscp-Namen).
- Modern-Dashboard (#11): Schnellsteuerungs-Icons vergrößert (`size` / `--mdc-icon-size`
  56 px, inkl. `img_cell`). Reine CSS-`width` wirkte in button-card nicht zuverlässig.
- Prognose-Chart (#11): Netz-Prognose zeigt Einspeisung nach unten (−) und Bezug nach oben,
  analog zum Leistungs-Chart und typischen E3DC-Sensoren. Die Sensor-Attribute bleiben
  bei der Maestro-Konvention (+ = Einspeisung); nur die Chart-Anzeige wird gespiegelt.

### Behoben
- SoC-Karte: kaputtes Layout (Ring rechts, Text über dem Kreis) durch ein einziges
  HTML-`custom_field`.
- Corner-Glow: abgeschnittene Icons (SoC-Ring, Aktive Eingriffe) durch sanftere Positionierung.
- Phase-Hero: Symbol und „Live“-Badge überlappten sich nicht mehr.
- Phase-Hero / Cockpit: fehlende Phasen-Labels ergänzt (`fast_floor` → „Schnelllade-Boden“,
  `hard_soc_limit`, `morning_discharge`, `curtailment_guard`, …); Untertitel fällt auf
  die lesbare `reason` zurück statt auf den Enum-Rohwert.

---

## [0.3.25] – Akku-Prognose ohne Sprung bei „Jetzt“ (#9) (2026-10-05)

### Behoben
- Prognose-Chart (Issue #9): Die Akku-Prognose setzt die aktuell laufende Ladung/Entladung
  fort und klingt nach ca. 1 h auf den simulierten Wert ab, statt bei „Jetzt“ zu springen
  (`battery_anchor_w`).
- Prognose-Simulation: Vorzeichen von `grid_power` an die Maestro-Konvention angepasst
  (+ = Einspeisung, − = Bezug); ein Defizit wurde zuvor als Einspeisung gewertet.

---

## [0.3.24] – Prognose-Chart: ±24 h, Legende, Skala (#9) (2026-10-03)

### Changed
- Prognose-Chart (Issue #9): letzte plus nächste 24 h statt Kalendertag,
  Ist-Linien bis „Jetzt", Prognose-Serien nicht in der Legende (Klick blendet
  Ist und Prognose gemeinsam aus), Haus wieder braun, feste Leistungsskala
  (−4…16 kW) mit gemeinsamer Nulllinie zu 0 % SoC (YAML anpassbar).
  Der Chart bleibt bei den fünf Größen aus Issue #9 (PV, Haus, Netz, Akku, SoC).
  Extra-Verbraucher (Wallbox, Heizstab, …) bleiben in den bestehenden Karten;
  sie würden die Hauskurve überlagern und die Legende unbrauchbar machen.

---

## [0.3.23] – Prognose-Chart bis Tagesende (Issue #9) (2026-10-03)

### Added
- Classic- und Modern-Dashboard: neue Karte „Leistungen & SoC – Verlauf und Prognose" (Issue #9).
  Zeigt Ist-Verlauf (durchgezogen) und Maestro-Prognose (gepunktet) für PV, Haus,
  Netz, Akku und SoC. Der Sensor `forecast_trajectory` liefert dafür die neuen
  Attribute `pv_points`, `house_points`, `grid_points`, `battery_points`.

### Changed
- 24-h-Prognose nutzt jetzt die konfigurierte Solcast-/Forecast.Solar-Tagesprognose
  (heute und morgen) auch dann, wenn der Schalter „PV-Prognose-Verzögerung" aus ist.
  Die Regelung ist davon nicht betroffen (nur Anzeige-Prognose).
- Der aktuell gemessene Hausverbrauch wird in die Prognose eingeblendet und klingt
  innerhalb von ca. 2 h auf das Durchschnittsprofil ab (`consumption_anchor_w`).
- Die Prognose wechselt zum Folgetag-Profil bei lokaler Mitternacht
  (`day2_from_calendar`).
- Der Prognose-Chart zeigt einen Hinweis, auf welcher Datenbasis die Prognose beruht.

---

## [0.3.22] – Schwacher PV-Tag: keine Lade-Verzögerung mehr (2026-09-30)

### Behoben
- **Schwacher PV-Tag: Ladung wurde morgens weiter verzögert.** Nach v0.3.19
  wich nur der Morning-Cap dem gelatchten schwachen PV-Tag. `pv_delay`
  („Ladung verzögert, Sonne kommt noch“) und die Korridor-Pause hingen weiter
  an der Restprognose-Freigabe der Akku-Priorität. Beide weichen jetzt ebenfalls
  am gelatchten schwachen PV-Tag; sonnige Tage bleiben unverändert.
- **Englische Oberfläche (#5, #6, #8):** Config-Flow und Optionen haben
  vollständige englische Übersetzungen (`strings.json`, `translations/en.json`).
- **Modern-Dashboard (#5, #6, #8):** Power-Flow-Card-Plus-Felder auf das
  aktuelle Schema migriert; Überlappung und Umbruch im Phase-Hero behoben.

---

## [0.3.19] – Morning-Cap weicht auch am gelatchten schwachen PV-Tag (2026-09-23)

### Behoben
- **Morning-Cap vs. schwacher PV-Tag (Restlücke):** In v0.3.18 weicht der
  Morning-Cap der *aktuellen* Akku-Priorität. Die Priorität wird aber
  freigegeben, sobald die Restprognose den Bedarf rechnerisch deckt – typisch
  an Tagen mit sonnigem Vormittag und bewölktem Nachmittag. Dann blockiert der
  Cap wieder (1 W), der Vormittags-Überschuss geht ins Netz, und der Akku wird
  nachmittags nicht mehr voll. Morning-Cap weicht jetzt am **gelatchten**
  schwachen PV-Tag (Tagesprognose), unabhängig vom Restprognose-Release.
  Sonnige Tage behalten den Cap unverändert.

### Nach dem Update
HA neu starten. Auf schwachen PV-Tagen sollte die Phase morgens nicht mehr auf
`morning_cap` hängen bleiben, solange der Tag als schwacher PV-Tag erkannt ist.

---

## [0.3.18] – Morning-Cap weicht Akku-Priorität; Dashboard-Strategy; Wallbox-Netzschutz (2026-09-17)

### Behoben
- **Morning-Cap vs. Schwacher-PV-Tag:** An Tagen mit Akku-Priorität (schwache
  Tagesprognose bzw. unzureichende Restprognose) blockierte der Morning-Cap das
  Laden trotzdem (1 W-Limit), obwohl das Dashboard bereits „Akku-Ladung
  priorisiert“ anzeigte. Folge: Vormittags-Überschuss ging ins Netz, der Akku
  blieb niedrig und konnte nachmittags bei Bewölkung nicht mehr voll werden.
  Morning-Cap weicht jetzt der Akku-Priorität – analog zum Abregelschutz.
- **Timeout beim Öffnen des Community-Dashboards:** Lovelace wartet nur 5 Sekunden
  auf `ll-strategy-dashboard-e3dc-maestro`. Das Strategy-Modul wurde bisher nur
  als Extra-JS im Frontend-HTML geladen – bei gecachtem Frontend oft zu spät oder
  gar nicht. Es wird jetzt zusätzlich als Lovelace-Dashboard-Resource
  (JavaScript-Modul) registriert.

### Neu
- **Wallbox-Netzschutz:** Solange die Wallbox über der Schwelle lädt, hält Maestro
  die Akku-Entladung offen (kein künstliches Entlade-Limit), damit Defizite aus
  dem Hausakku gedeckt werden statt aus dem Netz. Schalter + Schwellenwert als
  Entities.

### Nach dem Update
HA neu starten, danach Browser hart neu laden (Cmd/Ctrl+Shift+R). Unter
Einstellungen → Dashboards → Ressourcen sollte
`/e3dc_maestro/frontend/e3dc-maestro-strategy.js` als JavaScript-Modul stehen.
Bei Lovelace im YAML-Modus den Eintrag dort manuell ergänzen (`type: module`).

---

## [0.3.17] – Dashboard: Akku-Priorität korrekt vom Ganztags-Flag getrennt (2026-08-28)

### Behoben
- **Irreführende Status-Meldungen im Dashboard:** Nach der v0.3.16-Bedarfsprüfung
  konnte das Dashboard weiterhin "Akku-Ladung priorisiert" anzeigen, obwohl das
  neue Gate (`battery_priority`) die Priorität bereits freigegeben hatte – die
  Status-Chips, die Warnzeile unter der Entscheidungserklärung und der
  "Eingriffe aktiv"-Zähler hingen alle am alten Ganztags-Flag
  `binary_sensor.e3dc_maestro_schwacher_pv_tag`, das nur die Tagesprognose
  widerspiegelt und nie mehr gegen den tatsächlichen Bedarf geprüft wird.
- **Neuer Binärsensor `binary_sensor.e3dc_maestro_akku_prioritat_aktiv`**
  (gebunden an `last_decision.battery_priority`) zeigt den tatsächlich aktiven
  Priorität-Status. Beide Dashboards (Classic & Modern) verwenden ihn jetzt für
  alle Live-Status-Anzeigen; `schwacher_pv_tag` bleibt als reiner
  Tages-Kontext-Sensor ("heute als PV-schwach erkannt") in den
  Diagnose-/Einstellungslisten erhalten und ist dort entsprechend beschriftet.

### Nach dem Update
HA neu starten oder Integration neu laden, danach Browser hart neu laden
(Cmd/Ctrl+Shift+R). Das Community-Dashboard ist eine Lovelace-Strategy und
übernimmt die Änderung automatisch.

---

## [0.3.16] – Schwacher-PV-Tag-Logik: Bedarfsprüfung statt Ganztags-Flag (2026-08-28)

### Geändert – Schwacher-PV-Tag-Logik: Bedarfsprüfung statt Ganztags-Flag

**Verhaltensändernd.** Die Schwacher-PV-Tag-Priorität (voller PV-Überschuss in
den Akku statt Spreading/Korridor-Pause) wurde bisher als Ganztags-Flag aus
dem Verhältnis Tagesprognose/Referenz-Sommertag abgeleitet und danach nie mehr
gegen den tatsächlichen Restbedarf geprüft. Das führte dazu, dass der Akku an
einem als "schwach" markierten Tag auch dann noch mit voller Leistung
weitergeladen wurde, wenn die Restprognose den Bedarf bis zum Ladeende-SoC
längst um ein Vielfaches deckte (Feldfall 28.08.2026: SoC 85 %, Restbedarf
2,7 kWh, P10-Restprognose 21,9 kWh, trotzdem 9000 W Ladeleistung).

- **Bedarfsprüfung als Gate:** Neue Kennzahl `low_yield_coverage_ratio()`
  (Restprognose ÷ Restbedarf bis Ladeende-SoC × Sicherheitsfaktor) deaktiviert
  die Priorität, sobald die Deckung ausreicht. Hysterese (Freigabe ab
  Deckungsgrad 1,0, Wiedereinstieg erst unter 0,85) verhindert Phasen-Pendeln.
  Ohne jede Restprognose bleibt das Altverhalten unverändert (Gate schließt,
  keine Regression für Installationen ohne PV-Prognose-Sensor).
- **Ziel-Konsistenz:** Im Prioritäts-Zweig zeigen `target_soc` und der
  Reason-Text jetzt das tatsächlich verfolgte Ladeende-SoC statt des an
  diesem Tick übersteuerten Tages-Rampenziels – behebt den Widerspruch
  "Ziel 67 %" bei einer Ladung, die tatsächlich bis 100 % läuft.
- **Diagnose:** Neues Attribut `low_yield_coverage` am
  `sensor.e3dc_maestro_decision_explanation` sowie im Reason-Text der
  Priorität.
- **Saisonal normierte Referenz (opt-in):** Neuer Parameter
  `low_yield_reference_seasonal` skaliert die kWp-Baseline-Referenz über die
  Tageslänge (Faktor 0,3–1,0 zwischen Winter- und Sommersonnenwende), damit
  `binary_sensor.e3dc_maestro_schwacher_pv_tag` im Winter nicht praktisch
  jeden Tag als "schwach" markiert. Standardmäßig aus – bestehende
  Installationen ändern sich nicht ohne explizite Aktivierung.
- **Ramp-Bypass entkoppelt:** Der sanfte Leistungsanlauf (A2) wird jetzt nur
  noch übersprungen, wenn die Priorität in diesem Tick tatsächlich aktiv war
  (`decision.battery_priority`), nicht mehr für den ganzen Tag über das
  Ganztags-Flag `low_yield_day_active`.
- **Zurückgestellt:** Eine zeitbasierte Dosierung im Übergangsband
  (Deckungsgrad 0,85–1,0) wurde bewusst nicht umgesetzt – `max_charge_power`
  ist an einem echt trüben Tag richtig, weil kurze Wolkenlücken sofort
  mitgenommen werden. Erst bei beobachteter Oszillation im Feld nachrüsten.

---

## [0.3.15] – Aktive Netzladung im low-Slot (NT-Fenster) (2026-08-28)

**Feature.** Follow-up zu [#2](https://github.com/TommiG1/e3dc-maestro/issues/2):
Ein `low`-Slot kann den Akku jetzt aktiv aus dem Netz nachladen — für klassische
NT-Verträge, um die Zeit bis zur PV-Deckung zu überbrücken.

### Neu
- **Aktive Netzladung im `low`-Slot (NT-Fenster):** Neue Phase `grid_charge`.
  Ist die Option **Aktive Netzladung im low-Slot** aktiviert, lädt Maestro in
  einem `low`-Tarif-Fenster **aktiv aus dem Netz** bis zum eingestellten
  **Netzlade-Ziel (% SoC)** — unabhängig vom Tarif-Modus. Damit überbrückt ein
  klassischer NT-Vertrag die Zeit bis zur PV-Deckung, statt später im teureren
  Normaltarif nachladen zu müssen (Follow-up zu
  [#2](https://github.com/TommiG1/e3dc-maestro/issues/2)). Die aus dem
  Netz geladene Energie ist durch das Tagesbudget **Max. Netzladung/Tag (kWh)**
  begrenzt (dieses wird jetzt erstmals in der Engine ausgewertet).
- **Prognosebasierte Netzlade-Menge (Option):** Mit **Netzlade-Menge
  prognosebasiert** lädt Maestro im `low`-Slot nur so viel nach, wie laut
  morgiger PV-/Verbrauchsprognose nötig ist (Defizit = Verbrauch − PV), statt
  stur bis zum festen Ziel-SoC. Der Ziel-SoC wirkt dann als Obergrenze; ohne
  Prognosedaten gilt weiterhin der feste Ziel-SoC.
- Neuer Binärsensor **Netzladung aktiv** (`binary_sensor.e3dc_maestro_netzladung_aktiv`).
- **Dashboard:** Neue Phase `grid_charge` in Classic- und Modern-Dashboard
  (Status-Chip „Netzladung", Phasen-Label/Farbe, Glossar) sowie im Tarif-Slots-
  Block. Das Community-Dashboard ist eine Lovelace-Strategy und aktualisiert
  sich automatisch – nach dem Update genügt **HA-Neustart + Browser-Hard-Refresh**
  (Cmd/Ctrl+Shift+R), kein Neu-Anlegen nötig.

### Doku
- Tarif-Slot-Beschreibung korrigiert: `low` ist ein günstiges Fenster mit
  optionaler aktiver Netzladung; `high` = Akku deckt Haus bis zur Reserve,
  darunter Entladesperre (die alte Formulierung „high = entladen sperren" war
  seit dem HT-Floor-Fix in v0.3.14 irreführend).

### Hinweis
Bislang war die `low`-Klasse rein passiv (sie hob nur das PV-Überschuss-Ceiling
auf, und das auch nur bei `tariff_mode=dynamic`). Nachts wurde daher gar keine
Netzladung ausgelöst. Wer das bisherige Verhalten will, lässt die neue Option
einfach deaktiviert (Standard).

---

## [0.3.14] – HT-Schutz Entladelogik korrigiert (2026-08-25)

**Bugfix.** Der HT-Schutz hat die Akku-Entladung im Hochtarif genau verkehrt
herum geregelt. Die Entladung wurde gesperrt, solange der SoC **über** der
HT-Reserve lag — also gerade dann, wenn der Akku das Haus versorgen sollte.
Erst wenn der Akku fast leer war, wurde entladen. Folge: voller Akku und
teurer Netzbezug im Hochtarif-Fenster (siehe [#2](https://github.com/TommiG1/e3dc-maestro/issues/2)).

### Behoben
- **Floor-Semantik wie bei der Notstromreserve:** Im `high`-Slot versorgt der
  Akku jetzt das Haus und entlädt bis zur HT-Reserve. Erst wenn der SoC die
  Reserve erreicht, stoppt die Entladung, damit für den Rest des teuren
  Fensters genug Kapazität bleibt. Netzladung findet im `high`-Slot weiterhin
  nicht statt.

### Doku
- README, Erklärungssensor und Dashboard-Hilfetexte auf die korrigierte
  Floor-Semantik angepasst (`high` = Entladung nur bis zur Reserve).

### Nach dem Update
HA neu starten oder Integration neu laden. Bestehende Konfiguration bleibt
unverändert; die HT-Reserve-Parameter wirken jetzt wie beschrieben als Floor.

---

## [0.3.13] – Dynamisches P10-Prognose-Gate für Spreading (2026-08-21)

**Feature / Bugfix.** Spreading darf nicht mehr drosseln, wenn die konservative
PV-Restprognose den Ladebedarf nicht deckt — sonst speist die Anlage ein,
während der Akku leer bleibt.

### Neu
- **Prognose-Gate (P10):** Vergleicht die pessimistische Rest-PV-Prognose
  (`estimate10` am konfigurierten Solcast-/Forecast-Sensor) mit dem
  Restbedarf × Sicherheitsfaktor. Ist P10 unzureichend, pausiert Spreading
  und Maestro priorisiert den Akku (voller PV-Überschuss statt Einspeisung)
- Gemeinsame **Akku-Priorität** aus Schwacher-PV-Tag **oder** unzureichender
  P10-Prognose
- Neuer Sensor **PV-Restprognose (P10)** inkl. Attributen P50-Rest und
  Sicherheitsfaktor
- Dashboard: P10/P50 in „Ladeverteilung“, Hilfetext zum Prognose-Gate

### Verhalten
- Fehlt P10 an der Prognosequelle → Fallback auf P50
- Ohne Forecast-Daten oder bei deaktiviertem Forecast/Spreading → Gate inaktiv
  (bisheriges Spreading bleibt unverändert)

### Nach dem Update
HA neu starten oder Integration neu laden, Browser hard-refreshen. Bestehende
Classic-Dashboards werden **nicht** überschrieben — zum Erneuern: Dashboard
löschen und über Community dashboards neu anlegen (oder YAML neu importieren).

---

## [0.3.12] – Community-Dashboard & Forecast-Härten (2026-07-18)

**Feature / Qualität.** Classic-Dashboard ohne YAML-Copy-Paste; 48‑h-Forecast
korrekt; Aktorik und HA-Integration robuster.

### Dashboard neu hinzufügen (Classic)

Voraussetzungen: **Home Assistant ≥ 2026.5**, HACS-Frontend
[Mushroom Cards](https://github.com/piitaya/lovelace-mushroom) und
[ApexCharts Card](https://github.com/RomRider/apexcharts-card).

1. Integration auf **v0.3.12** aktualisieren (HACS) und **HA neu starten**
   (oder Integration neu laden)
2. Browser **hart neu laden** (damit das Strategy-Modul geladen wird)
3. **Einstellungen → Dashboards → Dashboard hinzufügen**
4. Unter **Community dashboards** **E3DC Maestro** wählen
5. Vorgeschlagenen Titel **E3DC Maestro** und Icon bestätigen → Anlegen

Der URL-Pfad muss **`e3dc-maestro`** lauten (Hilfe-Links). Den Titel im Dialog
nicht umbenennen, bevor der Slug gesetzt ist.

Bereits angelegte Dashboards werden durch Updates **nicht** überschrieben.
Zum Erneuern: altes Dashboard löschen und wie oben neu anlegen.

**Fallback** (ältere HA-Version ohne Community-Picker): YAML manuell aus
[`dashboards/maestro_dashboard.yaml`](dashboards/maestro_dashboard.yaml)
importieren, Titel **E3DC Maestro**.

**Modern-Dashboard** bleibt manueller Import
([`dashboards/maestro_dashboard_modern.yaml`](dashboards/maestro_dashboard_modern.yaml))
wegen installationsabhängiger Roh-Entity-IDs.

### Weitere Änderungen
- **Bugfix Auto-Optimizer 48 h:** Tag-2 = Kalender-**morgen**; Fallback auf
  Morgen-Sensor; `ignore_date` nur noch bei eintägigen Sensoren
- Forecast mit aktiven Auto-Parametern, Solcast-Tagesprofil, Executor; Retry
  nach Optimizer-Fehlern
- RSCP-/Aktor-Aufrufe serialisiert im Hintergrund (Polling blockiert nicht)
- Diagnose-Entitäten als `EntityCategory.DIAGNOSTIC`; Geräte-`sw_version` aus
  Manifest; HA Diagnostics-Plattform
- CI (pytest/ruff/hassfest), Dashboard-Validator, Glossar an `decide()`-Priorität
- Auto-Optimierung: realistischerer Akku-Verschleiß über Durchsatz
- interne Modularisierung (Tarif, Selectors, PV-Parser)

### Nach dem Update
HA neu starten oder Integration neu laden, Browser hard-refreshen, dann
Dashboard wie oben anlegen bzw. prüfen.

---

## [0.3.11] – Lade-Cap blieb hängen (2026-06-21)

**Bugfix.** An sonnigen Tagen konnte der Akku stundenlang nur mit einem
winzigen Limit (z. B. 51 W) laden, obwohl Maestro intern schon ~2 kW
wollte — der Überschuss ging ins Netz.

### Behoben
- Maestro vergleicht Soll-Werte jetzt mit dem **zuletzt an die E3DC
  gesendeten** Cap (vorher konnte der Debounce Updates blockieren)
- Kein „Mini-Cap-Snapshot“ mehr im erweiterten Korridor, der die echte
  Spreading-Rate überdeckt
- Nach Phasenwechseln holt das Cap schneller zum echten Bedarf auf
- Beim Laden wird die Entladung für den Hausverbrauch explizit freigegeben

### Neu / sichtbarer
- Sensoren **Gesendetes Lade-/Entlade-Limit** (Soll vs. tatsächlich gesendet)
- Anzeigenamen: „Aktives …-Limit“ → **Soll-…-Limit** (Entity-IDs unverändert)
- Dashboard: Soll/Gesendet-Kacheln, orange Markierung bei Drift

### Nach dem Update
Integration neu laden oder HA neu starten, Dashboard im Browser hard-refreshen.

---

## [0.3.10] – Falscher SoC auf der Geräte-Seite (2026-06-12)

**Bugfix.** Auf der HA-Geräte-Seite von Maestro konnte das Batterie-Icon
**100 %** zeigen, obwohl der echte SoC z. B. 87 % war.

### Ursache & Fix
Forecast-Sensoren (Min/Max-SoC) hatten fälschlich `device_class: battery`.
Neu: **`sensor.e3dc_maestro_aktueller_soc`** ist der einzige Maestro-Sensor
mit Batterie-Klasse und zeigt den echten SoC.

Danke an **Florian** für den Hinweis.

### Nach dem Update
Integration neu laden oder HA neu starten.

---

## [0.3.9] – Schwacher-PV-Tag: Akku zuerst (2026-06-09)

**Feature.** An bewölkten Tagen (Tagesprognose deutlich unter dem
Referenz-Ertrag) priorisiert Maestro die **Akku-Ladung vor Einspeisung**:
kein Spreading/Korridor-Drosseln — der E3DC nutzt den PV-Überschuss selbst
(`NORMAL` + festes Lade-Cap).

### Einrichtung
In den Integrations-Optionen unter **PV-Prognose** den Sensor
„Prognose heute – Tagessumme kWh“ setzen (z. B. Solcast). Ohne Sensor
greift die Erkennung nicht.

### Neu (Auszug)
- Schalter / Binärsensor „Schwacher-PV-Tag“
- Sensoren für Tagesprognose, Referenz-Ertrag und Quote
- Schwelle und Referenz-Parameter als Number-Entities

Feature ist standardmäßig **an**; ohne Prognose-Sensor passiert nichts.

---

## [0.3.8] – Ungewolltes Vollladen in der Pause (2026-05-28)

**Bugfix.** In der Korridor-Pause konnten Limits freigegeben werden —
manche E3DC-Setups luden dann mit **vollem PV-Überschuss**, obwohl Maestro
pausieren wollte. Die Pause blockiert die Ladung jetzt aktiv (Entladung
bleibt frei).

---

## [0.3.7] – Battery & PV Sizing Advisor (2026-05-14)

**Feature.** Neuer **Sizing Advisor**: aus deinen HA-Historiedaten
abschätzen, was zusätzliche Batteriekapazität und/oder mehr PV bringen
würde (Einsparung, Amortisation).

Zusätzlich: **Navigationsmenü** im Options-Dialog — Bereiche direkt
anwählen statt 14 Schritte hintereinander.

### Nach dem Update
Energie-Sensoren für den Advisor in den Optionen prüfen (Auto-Detect
hilft). Analyse im Dashboard-Tab starten.

---

## [0.3.6] – Adaptive Reserve & Korridor-Pause (2026-05-13)

**Bugfix.**
- Adaptive Reserve konnte Entladung ab ~90 % SoC sperren — Max-Deckel
  jetzt sinnvoller (Standard 35 %) und im UI einstellbar
- Korridor-Pause greift auch mit erweitertem Korridor bei kleinem
  Überschuss korrekt
- Dashboard: tote/falsche Entity-Verweise bereinigt

Danke an **@roedi02** im HA-Community-Forum.

---

## [0.3.5] – Schnelllade-Boden & erweiterter Korridor

**Feature** (beide optional, standardmäßig aus):

- **Schnelllade-Boden:** Unter einem SoC-Boden (z. B. 40 %) mit vollem
  PV-Überschuss laden, danach normale Tagesrampe
- **Erweiterter Ladekorridor:** Ladeleistung proportional zum Abstand
  zum Tagesziel (unten/oben konfigurierbar)

Keine Migration nötig — neue Entities erscheinen automatisch.

---

## [0.3.4] – Korridor-Bypass & Auto-Tuning

- Nach Erreichen des Ladeende-Ziels unnötige Netzeinspeisung vermeiden
  (Korridor-Bypass / Phase 7d)
- Auto-Optimizer feiner abgestimmt
- Hard-SoC-Limit und PV-Verzögerung klarer im Dashboard getrennt

---

## [0.3.3] – Forecast bei leerem Akku

**Bugfix.** Die 24‑h-SoC-Prognose verbuchte Netzbezug falsch, wenn der
Akku leer war — Forecast und Auto-Optimierung sind dadurch stimmiger.

---

## [0.3.2] – Pause lud trotzdem voll

**Bugfix.** In PV-Verzögerung, Korridor-Pause und Spreading-Pause wurden
Limits freigegeben → E3DC lud mit vollem Überschuss. Diese Phasen setzen
jetzt aktiv `max_charge = 0` (Hausversorgung aus dem Akku bleibt möglich).

---

## [0.3.1] – Wallbox, Auto-Detect & Spreading-Schutz

**Qualitäts-Release.**

- Wallbox-Verbrauch vom Hausverbrauch trennbar (openWB/EVCC/E3DC)
- Auto-Erkennung für RSCP-Sensoren, Systemparameter, openWB und EVCC
- Option „Vorzeichen Netzleistung invertieren“ (fix für `Netzbezug heute = 0`)
- Spreading wird per Migration standardmäßig aktiviert (weniger
  0/max-Lade-Bursts) — jederzeit wieder abschaltbar

### Nach dem Update
Einmal den Konfigurations-Wizard durchlaufen lassen. Wenn Netzbezug
weiterhin 0 ist: Quell-Sensor auf `*_transfer_to_from_grid` und Invert
aktivieren (Auto-Detect schlägt das vor).

---

## [0.3.0] – Vorausschauende Auto-Optimierung

**Feature.**
- Auto-Optimierung mit bis zu **48 h** Horizont und echten PV-Prognosen
  (Solcast / Forecast.Solar)
- feinere Prognose-Auflösung (15/30 min) — wichtig für 70 %-Einspeisegrenzen
- Kosten/Erlöse bleiben über HA-Neustarts erhalten
- Lizenz: **MIT → AGPL-3.0**

In vielen Setups reicht die Auto-Optimierung allein; Extra-Features
(Vorentladung, Spreading, Morning-Cap, …) nur bei Bedarf zuschalten.
