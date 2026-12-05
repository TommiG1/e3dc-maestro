# Entwurf – noch kein Release

- **Notstrom hat Vorrang vor der Regelung.** Läuft dein E3DC im Notstrom, nimmt Maestro alle Lade- und Entladelimits zurück und überlässt dem Gerät den Inselbetrieb. Eine Entladesperre, eine Notstromreserve oder der Preisplan können den Akku dann nicht mehr bremsen. Sobald das Netz wieder da ist, regelt Maestro wie gewohnt weiter.
- **Wallbox und Wärmepumpe bleiben im Notstrom aus.** Damit der Akku das Haus möglichst lange versorgt, hält Maestro beide beim Netzausfall an. Willst du trotzdem laden oder heizen, schaltest du unter Sicherheit *Großverbraucher im Notstrom* ein. Maestro startet sie dann nicht sofort nach dem Umschalten, sondern erst nach der Startverzögerung, standardmäßig 15 Minuten nach Beginn des Ausfalls.
