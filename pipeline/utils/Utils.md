# Utils

Dieser Ordner bündelt die gemeinsamen Grundlagen der Pipeline.
Er enthält keine fachliche Analyse, sondern die Bausteine, auf die mehrere
Module zugreifen.

## Zweck des Ordners

Die Dateien in `utils/` lösen drei wiederkehrende Aufgaben:

- gemeinsames Datenschema definieren
- Pfade innerhalb des Artefakts konsistent ableiten
- kleine I/O-Helfer für JSON und Zeitstempel bereitstellen

## `schema.py`

`schema.py` definiert das gemeinsame Vokabular für verarbeitete Datensätze.

Wichtige Inhalte:

- feste Namen für Kernspalten wie `system`, `source`, `workload_id`, `config_id`
- erlaubte Target-Spalten pro System
- leichte Validierung für verarbeitete Datensätze
- Zugriff auf `feature_columns` aus den Importer-Metadaten

Dieses Modul ist die wichtigste Brücke zwischen `data_import/` und
`pipeline.py`.

### Warum das wichtig ist

Die Pipeline soll nicht systemspezifisches Wissen verstreut enthalten.
Stattdessen wird hier zentral festgelegt:

- welche Targets ein System haben darf
- welche ID-Spalten erwartet werden
- woher die Modell-Features kommen

## `project_paths.py`

Dieses Modul kapselt die Pfadlogik des Projekts.

Es stellt sicher, dass Notebook und Skripte ihre Ein- und Ausgabepfade relativ
zum Artefakt finden, statt mit hartcodierten absoluten Pfaden zu arbeiten.

Wichtige Einsatzorte:

- Processed Datasets unter `pipeline/data/processed/`
- Ergebnisordner unter `pipeline/results/<system>/...`
- Ableitung von `Coding/`, `BachelorarbeitEZ/` und `pipeline/`

## `io_utils.py`

Dieses Modul enthält kleine Hilfsfunktionen für:

- UTC-Zeitstempel
- Verzeichnis-Erzeugung
- Schreiben von JSON-Dateien

Diese Funktionen werden vor allem genutzt, um reproduzierbare Artefakte wie
`run_metadata.json` oder Import-Metadaten konsistent zu schreiben.

## Datenfluss-Sicht

Aus Entwicklersicht ist `utils/` kein separater Verarbeitungsschritt,
sondern die gemeinsame Infrastruktur unter den eigentlichen Modulen:

- `data_import/` nutzt `schema.py`, um Ausgaben zu validieren
- `orchestration.ipynb` nutzt `project_paths.py`, um Datensätze und
  Ergebnisordner zu finden
- `pipeline.py` nutzt `schema.py` und `io_utils.py`, um Runs korrekt
  auszuführen und Artefakte zu schreiben

Wenn du verstehen willst, warum verschiedene Module dieselben Spaltennamen,
Targets und Pfadkonventionen verwenden, dann beginnt die Antwort meistens hier.
