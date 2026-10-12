# Data Import

Dieser Ordner enthält Importer, die Rohdaten einzelner Softwaresysteme in das
gemeinsame Format von `BachelorarbeitEZ` überführen.

Ausführung (jeweils aus `pipeline/`):

```bash
python -m data_import.import_<system> --help
```

Details zu Flags, Normalisierung und Validierung stehen in den jeweiligen
`import_*.py`-Modulen.

## Ziel

Die Rohdaten verschiedener Systeme sehen unterschiedlich aus. Die Importer
normalisieren diese Formate so, dass die spätere Pipeline systemunabhängig
arbeiten kann.

Jeder Importer schreibt unter `pipeline/data/processed/`:

- `<system>.csv` — verarbeitete Tabelle
- `<system>_metadata.json` — Spaltenrollen plus Provenance/Quality-Checks

## Gemeinsames Ziel-Format

Das Ergebnis eines Imports ist eine lange Tabelle mit mindestens:

- `system`, `source`, `workload_id`, `config_id`
- eine oder mehrere Target-/Metrik-Spalten
- Feature-Spalten fürs Modelltraining
- optional Kontextspalten nur für spätere Analysen (nicht als Features)

Die Schema-Definition liegt in `../utils/schema.py` (`ALLOWED_TARGETS`,
Validierung, Feature-/Context-Hilfen).

## Warum die Metadaten wichtig sind

Für die Pipeline entscheidend sind die Spaltenrollen:

- `columns.id_columns`
- `columns.metric_columns`
- `columns.feature_columns`
- optional `columns.context_columns`

`feature_columns` werden direkt aus den Metadaten übernommen. Fehlen sie oder
stimmen sie nicht, startet das Training nicht sauber.

`context_columns` (z. B. `workload_ladder`) werden nicht trainiert, aber in den
Experiment-Artefakten (Schritt 4) weitergereicht.

Zusätzlich enthalten die Metadaten Provenance (`raw_paths`, `schema_version`)
und `quality_checks`. Darin steckt jetzt auch die verbindliche Import-Provenance
für Datenbereinigung:

- unvollständige Messungen werden bereits beim Import verworfen
- Workloads mit weniger als `25` gültigen Messungen werden komplett verworfen
- betroffene `workload_id`s werden im Metadaten-Output explizit gelistet

Zusätzliche **reine Logging-Checks** (ohne Einfluss auf die geschriebene CSV)
laufen für PostgreSQL und XZ über `data_import/quality_checks.py`:

- **Feature-Duplikate über `config_id`:** Pro `config_id` wird ein Feature-Tupel
  gebildet; verschiedene `config_id`s mit identischem Tupel werden in
  `quality_checks.duplicate_feature_configs.duplicates` vollständig gelistet.
- **Nicht-positive Metriken:** Metriken müssen strikt `> 0` sein. Verstöße
  werden in `quality_checks.invalid_performance_metrics` gezählt; Details stehen
  in einer Sidecar-`.txt` (`<system>_invalid_metrics.txt`), deren Pfad in den
  Metadaten unter `violations_report_path` steht. Format pro Zeile:
  `<workload_id>__<config_id>:<metric_name>`.
- **Kombinierte Ausreißer (PostgreSQL und XZ):** Auf dem finalen gefilterten
  DataFrame wird pro `workload_id` und Metrik gezählt (logging-only, keine
  CSV-Änderung). Eine Messung zählt als `n_outliers` nur wenn **alle** drei
  Kriterien greifen: Modified Z-Score `|M_i| > 7`, Rank in den äußersten 1 %
  (unten/unten), und Median-Ratio `x/median < 0.1` oder `> 4`. Zusätzlich
  werden die drei Kriterien einzeln gezählt
  (`n_outliers_modified_z_score`, `n_outliers_pct_quantile`,
  `n_outliers_median_ratio`). Schwellen stehen unter `config`. Betroffene
  `(workload, config, metric)`-Paare stehen in `<system>_outliers.txt`
  (Pfad unter `outliers_report_path`); Format pro Zeile:
  `<workload_id>__<config_id>:<metric>`. Paare mit `MAD = 0` / `median = 0`
  werden übersprungen und unter `workloads_with_zero_mad` /
  `workloads_with_zero_median` als `<workload_id>:<metric>` gelistet.

Die Pipeline selbst soll danach **nicht mehr nachbereinigen**, sondern nur noch
darauf vertrauen, dass die Importer diesen Vertrag eingehalten haben.

## Enthaltene Importer

### `import_jump3r.py`

Mühlbauer-Daten für `jump3r` (`source`: `muehlbauer`). Target: `time`.

**Einheit von `time`:** Sekunden (Elapsed Real Time / Wall-Clock).
In `jump3r_metadata.json` unter `notes.units.time`: `"second"` (wie bei xz).

Beleg im Mühlbauer-Artefakt (nicht im Paper, sondern im Mess-Setup): Die
Laufzeiten werden mit GNU `/usr/bin/time --format "%e,..."` erhoben; `%e` ist
Elapsed Real Time in Sekunden. In denselben CSV-Headern stehen die
Nachbarspalten explizit als `cpu-kernel-seconds` / `cpu-user-seconds`
(Format `%S` / `%U`). Fundstellen u. a.:

- `Mühlbauer Arbeit/.../experiment_setup/jump3r/generate_tasks.py`
- `Mühlbauer Arbeit/.../experiment_setup/jump3r/run_scripts/*.sh`

Rohdaten:

- `pipeline/data/raw/jump3r/measurements.csv`
- `pipeline/data/raw/jump3r/sample.csv`

Konzept: Messungen und Konfigurationsoptionen werden über `config_id` gejoint;
boolesche Optionen werden auf `0/1` normalisiert.

Artefakte: `jump3r.csv`, `jump3r_metadata.json`

### `import_batik.py`

Mühlbauer-Daten für `batik` (`source`: `muehlbauer`). Target: `time`.

**Einheit von `time`:** Sekunden (Elapsed Real Time / Wall-Clock), analog zu
jump3r. In `batik_metadata.json` unter `notes.units.time`: `"second"`.

Mess-Setup (GNU `/usr/bin/time`, Format `%e`): u. a.
`Mühlbauer Arbeit/.../experiment_setup/batik/run_scripts/*.sh`.

Rohdaten (unmodified copy, CC BY-SA 4.0; siehe `data/raw/batik/README.md`):

- `pipeline/data/raw/batik/measurements.csv`
- `pipeline/data/raw/batik/sample.csv`

Konzept: wie jump3r — Join über `config_id`, Bool-Optionen → `0/1`, numerische
Optionen (`dpi`, `resolution`, `quality`, `indexed`) unverändert als Features.

Artefakte: `batik.csv`, `batik_metadata.json`

### `import_dconvert.py`

Mühlbauer-Daten für `dconvert` / DensityConverter (`source`: `muehlbauer`).
Target: `time`.

**Einheit von `time`:** Sekunden (Elapsed Real Time / Wall-Clock), analog zu
jump3r. In `dconvert_metadata.json` unter `notes.units.time`: `"second"`.

Rohdaten (unmodified copy, CC BY-SA 4.0; siehe `data/raw/dconvert/README.md`):

- `pipeline/data/raw/dconvert/measurements.csv`
- `pipeline/data/raw/dconvert/sample.csv`

Konzept: wie jump3r — Join über `config_id`, Bool-Optionen → `0/1`, numerische
Option `threads` unverändert als Feature.

Artefakte: `dconvert.csv`, `dconvert_metadata.json`

### `import_lingeling.py`

Lesoil-Daten für `lingeling` (`source`: `lesoil`).
Targets: `conflicts`, `cps`, `reductions`.

Rohdaten: `pipeline/data/raw/lingeling/*.csv`

Konzept: eine CSV pro Workload (Dateiname → `workload_id`);
`configurationID` → `config_id`. All-zero-Metrikvektoren werden standardmäßig
als fehlend behandelt (abschaltbar per CLI).

Artefakte: `lingeling.csv`, `lingeling_metadata.json`

### `import_postgresql.py`

Aggregierte PostgreSQL-Messungen mit Leiter-Struktur (`source`: `measurement`).
Targets: `throughput`, `energy_total`.

Rohdaten: `BachelorarbeitEZ/postgresql-messungen/.../aggregated_measurements.csv`
(Default-Pfad im Importer; per `--raw-csv` überschreibbar).

Konzept: übernimmt `workload_id`/`config_id`, mappt die Messspalten auf die
Targets, normalisiert die genutzten `pg_*`-Features numerisch (Bool/On-Off und
Memory-Angaben) und leitet `workload_ladder = <benchmark>_<ladder_id>` als
Kontextspalte ab.

Artefakte: `postgresql.csv`, `postgresql_metadata.json`,
`postgresql_invalid_metrics.txt` (Positiv-Regel; immer geschrieben, ggf. leer),
`postgresql_outliers.txt` (kombinierte Ausreißer; immer geschrieben, ggf. leer)

### `import_xz.py`

Aggregierte XZ-Messungen mit Leiter-Struktur (`source`: `measurement`).
Targets: `time`, `energy_total`.

Rohdaten: `BachelorarbeitEZ/xz-messungen/.../aggregated_measurements.csv`
(Default-Pfad im Importer; per `--raw-csv` überschreibbar).

Konzept: `corpus_variant` → `workload_id`; `config_id` und `workload_ladder`
kommen aus der Aggregation; Konfigurationsoptionen werden zu numerischen
Features, `workload_ladder` bleibt Kontextspalte.

Artefakte: `xz.csv`, `xz_metadata.json`,
`xz_invalid_metrics.txt` (Positiv-Regel; immer geschrieben, ggf. leer),
`xz_outliers.txt` (kombinierte Ausreißer; immer geschrieben, ggf. leer)

## Datenfluss in die Pipeline

Nach dem Import arbeitet die weitere Verarbeitung nur noch mit:

- `pipeline/data/processed/<system>.csv`
- `pipeline/data/processed/<system>_metadata.json`

Das ist die offizielle Schnittstelle zwischen Datenerhebung/Import und der
Analysepipeline.

## Für neue Systeme

Ein neuer Importer sollte:

1. Rohformat lesen
2. IDs und Targets auf das gemeinsame Schema abbilden
3. `feature_columns` (und ggf. `context_columns`) explizit in den Metadaten setzen
4. unvollständige Messungen und zu kleine Workloads direkt beim Import verwerfen
5. CSV + Metadaten unter `pipeline/data/processed/` schreiben

Wichtig ist nicht, dass jedes System gleich aussieht, sondern dass das
verarbeitete Ergebnis für `pipeline.py` gleich aussieht.
