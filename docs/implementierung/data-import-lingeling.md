---
title: "Importer – Lesoil / lingeling"
---

# Importer – Lesoil / lingeling

## Was
Importer für Lesoil-Messungen (ein CSV pro Workload/Input) als **lokale Kopie im Abgabe-Artefakt**.

- Input (lokale Kopie im Artefakt):
  - `BachelorarbeitEZ/data/raw/lingeling/*.csv`
- Output:
  - `BachelorarbeitEZ/data/processed/lingeling.csv`
  - `BachelorarbeitEZ/data/processed/lingeling_metadata.json`

## Warum
- Lesoil liefert viele Workloads/Inputs und eignet sich gut, um RQ1 auch auf einem zweiten System zu prüfen.
- `lingeling` hat explizite `configurationID`, sodass Cross-Workload-Alignment möglich ist.

## Wie
### Code / Entry Point
- Implementiert in: `BachelorarbeitEZ/code/data_import/import_lingeling.py`

### Ausführen
Stand **2026-02-02**: Die Outputs unter `BachelorarbeitEZ/data/processed/` sind bereits im Repo vorhanden und werden vom Notebook direkt genutzt.

Wenn du den Importer erneut laufen lassen willst (z.B. nach Änderungen an der Transformationslogik), kannst du ihn direkt per CLI ausführen.

PowerShell (aus `Coding/`, mit venv-Python):

```bash
$env:PYTHONPATH="$PWD\BachelorarbeitEZ\code"
.\.venv\Scripts\python.exe -m data_import.import_lingeling --help
.\.venv\Scripts\python.exe -m data_import.import_lingeling
```

> Hinweis: Standardmäßig liest der Importer aus `BachelorarbeitEZ/data/raw/lingeling/*.csv` und schreibt nach `BachelorarbeitEZ/data/processed/`. Mit `--raw-dir/--out-csv/--out-metadata` kannst du Pfade überschreiben. Mit `--keep-zero-vectors` deaktivierst du das „Zero-Vektor → Missing“-Verhalten.

### Transformationslogik
- Für jede Datei:
  - `workload_id` = Dateiname ohne `.csv`
  - `configurationID` wird zu `config_id`
  - Metrikspalten bleiben erhalten: `conflicts`, `cps`, `reductions`
- Ergänze `system="lingeling"`, `source="lesoil"`.
- Typ-Casts:
  - `config_id` wird zu `int` geparst
  - Metriken werden numerisch geparst
  - Feature-Spalten werden „best-effort“ numerisch geparst
- Optional: **Zero-Vektor-Timeout-Encoding** wird als Missing behandelt (siehe unten) und in Metadaten dokumentiert.
- Feature-Spalten werden explizit als `meta["columns"]["feature_columns"]` gespeichert (wird von der Pipeline genutzt).

### Quality Checks (in Metadata dokumentieren)
- Anzahl Workloads (Anzahl Dateien)
- `config_id`-Coverage über Workloads (sind alle config_ids überall gemessen?)
- Duplikate je (`config_id`, `workload_id`)
- Häufigkeit von „Null-Vektoren“ (alle Metriken 0) als Indikator für Timeout/Fehler-Encoding (`zero_vector_rows_set_to_missing`)
- Pro Metrik: count/missing/min/median/max

## Reproduzierbarkeit
- Import deterministisch; Metadaten enthalten Pfadliste/Counts/Checks.

## Open Questions / Limitations
- **Null-Vektoren als Timeout-Encoding**: Standardmäßig werden Zeilen mit `conflicts=0 && cps=0 && reductions=0` als **Missing** interpretiert (Metriken werden auf leer/NA gesetzt) und die Anzahl wird in `lingeling_metadata.json` dokumentiert.
- Wenn du das deaktivieren willst: `--keep-zero-vectors`

