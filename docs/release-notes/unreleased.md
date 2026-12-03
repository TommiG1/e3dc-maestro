# Entwurf – noch kein Release

## Neu

- **Schnee auf den Modulen.** Neuer Schalter im Steuerungsmenü. Liegt Schnee auf dem Dach, liefert die PV-Prognose trotzdem volle Werte, und Maestro verlässt sich auf Sonnenstrom, der nicht kommt. Mit dem Schalter rechnet Maestro für heute und morgen mit 0 kWh PV: Preisplan, Netzladung, Vorentladung und vorausschauende Ladung planen dann für ein leeres Dach. Der Schalter geht von selbst aus, sobald die gemessene PV 20 Minuten lang mindestens die Hälfte der Prognose erreicht, spätestens nach sieben Tagen. Dann gibt es eine Benachrichtigung in Home Assistant.
- **PV-Prognose-Korrektur.** Maestro lernt aus den letzten Wochen, wie weit Solcast, Forecast.Solar oder Helios bei dir danebenliegen, und zeigt den Korrekturfaktor zuerst nur als Diagnose-Sensor. Erst wenn die korrigierte Trefferquote klar besser ist als die Rohprognose, schaltest du die Korrektur an. Stunden mit Schnee oder nahe der Einspeisegrenze fließen nicht ein.
- **DWD-Unwetterreserve.** Wenn ein Gewitter, Sturm, starker Schneefall oder Glatteis angekündigt ist, hält Maestro mehr Energie für den Notstrom im Akku. Dafür wählst du unter Sicherheit die Sensoren der Home-Assistant-Integration „DWD Unwetterwarnungen“ und schaltest die Unwetterreserve ein. Ab Warnstufe 3 hebt Maestro die Reserve schon einige Stunden vor Beginn an (Standard sechs) und hält sie bis eine Stunde nach dem Ende. Darunter ist die Entladung gesperrt, die PV lädt weiter. Aus dem Netz lädt Maestro nur, wenn du den eigenen Schalter dafür einschaltest. Das lohnt sich nur, wenn dein E3DC Notstrom kann.

## Verbessert

- **Preise feiner einstellbar.** Alle Eingaben in €/kWh lassen sich jetzt mit vier Nachkommastellen eintragen (Schritt 0,0001), etwa für feste Tarife oder Preisgrenzen (Hinweis aus Discussion #48).
- **Entscheidung bei Schnee.** Ist „Schnee auf den Modulen“ aktiv, sagt die Seite Entscheidung jetzt ausdrücklich, dass Maestro bis zum Abtauen ohne PV-Prognose plant und seit wann der Schalter an ist.
- **Schneeflocke im Fluss.** Ist „Schnee auf den Modulen“ aktiv, ersetzt eine Schneeflocke das Sonnensymbol im PV-Knoten des Flusses. In der City-Ansicht sitzt sie am Dach. Die Zeile „PV Prognose Rest heute“ zeigt dann ebenfalls 0 kWh statt des Rohwerts aus dem Prognose-Sensor.
- **Tagesprognose bei Schnee.** Der Sensor PV-Tagesprognose zeigt bei aktivem Schneeschalter 0 kWh bzw. den schon erzeugten Ertrag, nicht mehr den alten Solcast-Wert.
