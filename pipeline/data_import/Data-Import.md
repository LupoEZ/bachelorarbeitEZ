# Data Import

Dieser Ordner enthält Importer, die Rohdaten einzelner Softwaresysteme in das
gemeinsame Format von `BachelorarbeitEZ` überführen.

## Ziel

Die Rohdaten verschiedener Systeme sehen unterschiedlich aus. Die Importer
normalisieren diese Formate so, dass die spätere Pipeline systemunabhängig
arbeiten kann.

Jeder Importer schreibt:

- ein verarbeitetes CSV unter `BachelorarbeitEZ/pipeline/data/processed/`
- eine Metadaten-Datei als JSON unter `BachelorarbeitEZ/pipeline/data/processed/`

## Gemeinsames Ziel-Format

Das Ergebnis eines Imports ist eine lange Tabelle mit mindestens diesen
Informationen:

- `system`
- `source`
- `workload_id`
- `config_id`
- eine oder mehrere Target-Spalten
- alle Feature-Spalten, die das Modell später nutzen soll
- optional zusätzliche Kontextspalten, die nur für spätere Analysen mitgeführt werden

Die genaue Schema-Definition liegt in `../utils/schema.py`.

## Warum die Metadaten wichtig sind

Neben dem CSV wird immer auch eine Metadaten-Datei geschrieben.
Für die Pipeline ist besonders wichtig:

- `columns.id_columns`
- `columns.metric_columns`
- `columns.feature_columns`
- optional `columns.context_columns`

Die Pipeline übernimmt `feature_columns` direkt aus diesen Metadaten.
Wenn diese Information fehlt oder falsch ist, kann das Training nicht sauber
starten.
Optionale `context_columns` werden dagegen nicht für das Modelltraining genutzt,
aber in Schritt 4/5 an die Artefakte weitergereicht.

## Enthaltene Importer

### `import_jump3r.py`

Importiert die Mühlbauer-Daten für `jump3r`.

Erwartete Rohdaten:

- `pipeline/data/raw/jump3r/measurements.csv`
- `pipeline/data/raw/jump3r/sample.csv`

Konzept:

- `measurements.csv` enthält Messungen pro `(workload, config_id)`
- `sample.csv` enthält die Konfigurationsoptionen pro `config_id`
- der Importer joint beides auf `config_id`
- boolesche Optionen werden auf `0/1` normalisiert

Artefakte:

- `pipeline/data/processed/jump3r.csv`
- `pipeline/data/processed/jump3r_metadata.json`

### `import_lingeling.py`

Importiert die Lesoil-Daten für `lingeling`.

Erwartete Rohdaten:

- `pipeline/data/raw/lingeling/*.csv`

Konzept:

- jede CSV-Datei repräsentiert einen Workload
- der Dateiname wird zu `workload_id`
- `configurationID` wird zu `config_id`
- Metriken wie `conflicts`, `cps` und `reductions` werden numerisch normalisiert
- optional werden Nullvektoren der Metriken als fehlende Werte behandelt

Artefakte:

- `pipeline/data/processed/lingeling.csv`
- `pipeline/data/processed/lingeling_metadata.json`

### `import_postgresql.py`

Importiert aggregierte PostgreSQL-Messungen mit Leiter-Struktur.

Erwartete Rohdaten:

- `BachelorarbeitEZ/postgresql-messungen/.../aggregated_measurements.csv`

Konzept:

- übernimmt `workload_id` und `config_id` direkt aus der Aggregation
- bildet Targets auf `throughput` und `energy_total` ab
- normalisiert die PostgreSQL-Features `pg_*` auf numerische Werte
- leitet `workload_ladder` als `<benchmark>_<ladder_id>` ab
- schreibt `workload_ladder` als optionale Kontextspalte in die Processed-Daten

Artefakte:

- `pipeline/data/processed/postgresql.csv`
- `pipeline/data/processed/postgresql_metadata.json`

### `import_xz.py`

Importiert aggregierte XZ-Messungen mit Leiter-Struktur.

Erwartete Rohdaten:

- `BachelorarbeitEZ/xz-messungen/.../aggregated_measurements.csv`

Konzept:

- nutzt `corpus_variant` als `workload_id`
- übernimmt `config_id` und `workload_ladder` direkt aus der Aggregation
- bildet Targets auf `time` und `energy_total` ab
- übernimmt die XZ-Konfigurationsoptionen als numerische Feature-Spalten
- schreibt `workload_ladder` als optionale Kontextspalte in die Processed-Daten

Artefakte:

- `pipeline/data/processed/xz.csv`
- `pipeline/data/processed/xz_metadata.json`

## Datenfluss in die Pipeline

Nach dem Import arbeitet die weitere Verarbeitung nur noch mit:

- `<system>.csv`
- `<system>_metadata.json`

Diese beiden Dateien sind die offizielle Schnittstelle zwischen
Datenerhebung/Import und der eigentlichen Analysepipeline.

## Für neue Systeme

Ein neuer Importer sollte dieselben Aufgaben erfüllen:

- Rohformat lesen
- IDs und Targets auf das gemeinsame Schema abbilden
- Feature-Spalten sauber festlegen
- optionale Analyse-Kontextspalten explizit markieren
- CSV und Metadaten schreiben

Wichtig ist nicht, dass jedes System gleich aussieht, sondern dass das
verarbeitete Ergebnis für `pipeline.py` gleich aussieht.
