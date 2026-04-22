---
title: "Importer – Mühlbauer / jump3r"
---

# Importer – Mühlbauer / jump3r

## Was
Importer für die Daten aus dem Mühlbauer-Referenzartefakt als **lokale Kopie im Abgabe-Artefakt**.

- Input (lokale Kopie im Artefakt):
  - `BachelorarbeitEZ/data/raw/jump3r/measurements.csv`
  - `BachelorarbeitEZ/data/raw/jump3r/sample.csv`
- Output:
  - `BachelorarbeitEZ/data/processed/jump3r.csv`
  - `BachelorarbeitEZ/data/processed/jump3r_metadata.json`

## Warum
- `jump3r` hat einen **klaren Join-Key** (`config_id`) und ist damit ein stabiler Start für RQ1.
- Der Importer bildet die Basis, um später konsistent CP/Evaluation laufen zu lassen und die Transformationen transparent zu dokumentieren.

## Wie
### Code / Entry Point
- Implementiert in: `BachelorarbeitEZ/code/data_import/import_jump3r.py`

### Ausführen
Stand **2026-02-02**: Die Outputs unter `BachelorarbeitEZ/data/processed/` sind bereits im Repo vorhanden und werden vom Notebook direkt genutzt.

Wenn du den Importer erneut laufen lassen willst (z.B. nach Änderungen an der Transformationslogik), kannst du ihn direkt per CLI ausführen.

PowerShell (aus `Coding/`, mit venv-Python):

```bash
$env:PYTHONPATH="$PWD\BachelorarbeitEZ\code"
.\.venv\Scripts\python.exe -m data_import.import_jump3r --help
.\.venv\Scripts\python.exe -m data_import.import_jump3r
```

> Hinweis: Standardmäßig werden die Default-Pfade im Artefakt genutzt (`BachelorarbeitEZ/data/raw/jump3r/*` → `BachelorarbeitEZ/data/processed/*`). Über `--measurements/--sample/--out-csv/--out-metadata` kannst du Pfade explizit überschreiben.

### Transformationslogik
- `measurements.csv` und `sample.csv` werden über `config_id` gejoint.
- `workload` wird zu `workload_id` normalisiert (falls noch nicht vorhanden).
- `time` bleibt als Zielmetrikspalte erhalten (kein Umbenennen zu `y`).
- Es werden Metadatenfelder ergänzt: `system="jump3r"`, `source="muehlbauer"`.
- Bool-/String-Optionen werden in der `sample.csv` nach **0/1** normalisiert (stabile Feature-Dtypes).
- Feature-Spalten werden explizit als `meta["columns"]["feature_columns"]` gespeichert (wird von der Pipeline genutzt).

### Quality Checks (in Metadata dokumentieren)
- Anzahl eindeutiger `workload_id`
- Duplikate je (`config_id`, `workload_id`)
- Missing Kombinationen `config_id×workload_id` (als `expected_pairs_config_workload` vs. `missing_pairs_config_workload`)
- Basic Stats für `time` (count/missing/min/median/max/mean)
- Anzahl Zeilen mit fehlenden Feature-Werten (`rows_with_any_missing_feature`)

## Reproduzierbarkeit
- Import ist deterministisch (keine Randomness).
- `*_metadata.json` enthält: Importdatum, absolute Quellpfade, Zeilen-/Spaltenanzahlen, Checks.

## Open Questions / Limitations
- Ob `time` in Sekunden vorliegt, ist im Dashboard-CSV nicht separat annotiert; wir behandeln die Einheit als „unknown“ und dokumentieren das in Metadaten.

