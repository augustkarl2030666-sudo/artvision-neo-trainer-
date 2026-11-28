# DartVision NEO Trainer

**Stand 28.11.2026 · 0.1.0 · Automatisches visuelles Trainings-Simulationstool für Windows**

Eigenständiges Offline-Werkzeug neben DartVision NEO 0.1. Es macht die Trainingsarbeit
sichtbar und messbar: eigenes Scheibenfoto kalibrieren, Treffer und simulierte
Match-Darts darüber zeichnen, Streumodelle spielen lassen, Heatmaps erzeugen und
SHA-gebundene Trainingsdatensätze exportieren.

**Komplett offline. Keine Internet-, Mikrofon- oder Kameraberechtigung. Keine Uploads.**

## Funktionen

- **Scheibe & Kalibrierung** — Foto laden (z. B. das eigene Blade-6-Foto), automatische
  Erkennung von Mitte und Doppelring, Feinkalibrierung per Mausklick, Hintergrund
  transparent freistellen, alles mit SHA-256 im lokalen Offline-Cache.
- **Match-Simulation** — 501/301/701 (Double In/Out), Count-Up, Around the Clock,
  Cricket, Shanghai, Halve It. Spieler mit einstellbarer Streuung, intelligente
  Checkout-Zielwahl, Partie wird Dart für Dart auf die Scheibe gezeichnet,
  Treffer-Heatmap und Statistiken (3-Dart-Ø, First 9, Darts).
- **Ziel-Training** — zufällige Zielfelder (T20, D16, Bull, …), Treffer per Mausklick,
  laufende Trefferquote und Abweichung.
- **Trainingsdatensätze** — synthetische Frames mit Soll-Labels, Rausch-/Skalierungs-
  und Perspektiv- (Keystone-)Variation, Export als ZIP mit manifest.json; Bild- und
  Label-Hashes sind gebunden, Import prüft Integrität automatisch. Detector-Auswertung
  liefert Wert-/Ring-/Sektor-Genauigkeit je Ring.
- **Perspektiv-Treue** — Frames mit Keystone-Verzerrung speichern eine Homographie im
  Label; die Auswertung rechnet Sollpunkte damit zurück statt nur affin. Im
  Live-Prüfstand (`tools/live_demo.py`) bleibt die Wert-Genauigkeit so auch bei
  Keystone-Verzerrung bei 100 % (affiner Detector-Pfad fällt dagegen ab):

  | Keystone | affiner Detector | mit Homographie |
  |---------:|-----------------:|----------------:|
  |      0 % |          100,0 % |         100,0 % |
  |      3 % |           66,7 % |         100,0 % |
  |      6 % |           61,1 % |         100,0 % |
- **Offline-Cache** — alle Bilder, Kalibrierungen und Datensätze unter
  `%USERPROFILE%\.dartvision-trainer-cache`, mit Integritätsprüfung und Löschen.

## Windows: Setup-EXE bauen (ein Klick)

Voraussetzungen: Python 3.10+ im PATH. Optional Inno Setup 6 für die Setup-EXE.

```bat
tools\build_all.bat
```

Ergebnis:
- portabel: `dist\DartVisionTrainer\DartVisionTrainer.exe`
- Installer: `dist\installer\DartVisionTrainer-Setup.exe` (nur mit Inno Setup)

Der Build führt zuerst die komplette Unit-Testsuite aus und bricht bei Fehlern ab.
Jeder Lauf schreibt `evidence/<Datum>/build-<Zeit>/receipt.json` mit EXE-SHA-256 —
gleiche Belegphilosophie wie `build-apk.py` im Hauptprojekt. Prüfstufen nie
ausschalten.

Manuell:

```bat
python -m pip install -r requirements.txt
python tools\build_exe.py
iscc tools\installer.iss
```

## Ohne Installation ausprobieren

```bash
python -m pip install -r requirements.txt
python -m trainer.app            # GUI
python -m trainer.app --demo     # Headless-Simulation + demo-simulation.png
python samples/make_sample.py    # synthetisches Beispielfoto
python -m pytest tests -q        # Tests
```

## Ehrliche Grenzen (Alpha)

- Der automatische Detector ist eine **farb- und formbasierte Heuristik**. Er ist
  kein freigegebener Scheiben- oder Dartspitzen-Detector des Hauptprojekts und
  ersetzt keine reale Kalibrierung am Gerät.
- Simulierte Darts sind **Modellwerte aus dem Streumodell**, nie Belege echter
  Treffer. Es findet keinerlei Punktebuchung in der NEO-App statt.
- Der Modusumfang hier ist eine eigene, erweiterbare Registry
  (`trainer/scoring.py`); die 17 Modi der NEO-App bleiben dort normativ.
- Reale Kamerabilder, ARCore und automatische Wertung bleiben Aufgabe des
  Hauptprojekts.

## Datenschutz

Alle Daten bleiben lokal im Nutzerprofil. Es werden keine Personen erkannt oder
gespeichert; das Werkzeug fragt keine Netzwerkberechtigung an. Empfehlung: nur
Scheibenfotos ohne Personen importieren.

## Struktur

```
trainer/   Kern: board, detector, scoring, simulation, dataset, replay, cache, homography, render, gui
tools/     live_demo.py (Prüfstand), build_exe.py, installer.iss, build_all.bat
tests/     69 Unit-Tests (pytest)
samples/   make_sample.py, sample-board.png
```

## Release-Prüfstand

`python3 tools/release_check.py` führt alle 9 Abnahmetore in einem Lauf aus und
schreibt `evidence/release/RELEASE-BERICHT.md` (PASS/FAIL je Tor, SHA-256 der
Kernmodule, Grenzen der Belege): Unit-Tests, Lint, Engine (8 Modi × Seeds mit
Sieger), Detector-Präzision (normal + 23° gedreht + Dart-Verdeckungen),
Datensatz-Integrität, Homographie-Sweeps (Keystone 0–15 %, Rotation 0–30°,
Tor: 100 % bei moderaten, ≥ 95 % bei Extrembereichen), Performance
(< 600 ms/Frame), Kompilierung, Paket-Konsistenz. Aktueller Stand: **9/9 GRÜN**.
Alle Belege sind synthetisch; simulierte Treffer sind keine echten Treffer-Belege.

## Änderungshistorie

- **0.1.5** — EXE-Start gefixt: PyInstaller-Einstiegspunkt ist jetzt `run.py`
  (Projektstamm); zuvor brach die gebaute EXE mit `ImportError: attempted
  relative import` beim Start ab (Installation an sich war erfolgreich).
  2 Einstiegs-Regressionstests. 69/69 Unit-Tests.
- **0.1.4** — Release-Prüfstand `tools/release_check.py`: 9 Abnahmetore in einem
  Lauf mit belegbasiertem RELEASE-BERICHT; Engine-Stresstest (alle Modi × Seeds
  mit Sieger, auch 3 Spieler) als Unit-Tests; saubere Abhängigkeitsprüfung im
  EXE-Bau (pyflakes ohne Befunde). 67/67 Unit-Tests, Prüfstand 9/9 GRÜN.
- **0.1.3** — Rotations-Augmentierung (`rotation_deg`, Homographie trägt die
  Drehung mit; Homographie-Pfad 100 % Wert-Genauigkeit bis 30° Drehung und
  20 % Keystone, affin bricht ein). Detector: flächengewichtetes Radiusprofil
  vektorisiert (2,3 s → 0,4 s je Frame, ~6×), Kantenradius-Messung gegen
  Draht-Kerben (Render-Radius 0,1 % Fehler), Kandidaten-Suche mit Stride 2,
  Feinjustierung mit voller Auflösung; robust bei gedrehter Scheibe und
  Dart-Verdeckungen. Datensatz: Skalierung und Drehung erfolgen um den
  Scheibenmittelpunkt — dezentrierte Scheiben bleiben bei Rotation vollständig
  im Bild (vorher bis 40 px abgeschnitten). 65/65 Unit-Tests.
- **0.1.2** — Regel-Fixes in der Engine: `mode` je Spielklasse gesetzt (Zielwahl war
  in allen Nicht-X01-Moden blind), Around the Clock zählt T/D-Treffer und crasht
  nicht mehr bei Fehlwürfen, Shanghai erkennt S/D/T der Runde, Halve It wertet
  T/D-Treffer als Treffer und Ziel 25 ist anspielbar, numpy-RNG-Kompatibilität.
  60/60 Unit-Tests, Stresstest 21/21 (alle 8 Modi × 7 Seeds mit Sieger).
- **0.1.1** — Perspektiv-Augmentierung mit Homographie-Labels; Keystone-Sweep im
  Prüfstand: 100 % Wert-Genauigkeit bis 6 % Verzerrung (affin 61 %). Lesbare
  Dart-Labels (skalierbarer Font-Fallback), Besuchs-Raster 4×7.
- **0.1.0** — Erster Stand: GUI (5 Tabs), 8 Spielmodi, Detector + Freistellung,
  SHA-gebundene Datensätze, Windows-EXE/Setup-Bau.
