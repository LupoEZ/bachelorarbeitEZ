---
title: "Importer – Mühlbauer / jump3r"
---

# Importer – Mühlbauer / jump3r

## Was
Importer für die Daten aus dem Mühlbauer-Referenzartefakt (Dashboard-Resources):

- Input:
  - `Coding/Mühlbauer Arbeit/.../dashboard/resources/jump3r/measurements.csv`
  - `Coding/Mühlbauer Arbeit/.../dashboard/resources/jump3r/sample.csv`
- Output:
  - `Coding/BachelorarbeitEZ/data/processed/jump3r.csv`
  - `Coding/BachelorarbeitEZ/data/processed/jump3r_metadata.json`

## Warum
- `jump3r` hat einen **klaren Join-Key** (`config_id`) und ist damit ein stabiler Start für RQ1.
- Der Importer bildet die Basis, um später konsistent CP/Evaluation laufen zu lassen und die Transformationen transparent zu dokumentieren.

## Wie
### Code / Entry Point
- Implementiert in: `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/data_import/import_jump3r.py`
- Ausführen (PowerShell, mit venv-Python):

```bash
$env:PYTHONPATH="c:\Users\ericz\Desktop\Bachelorarbeit\Coding\BachelorarbeitEZ\src"
& "c:\Users\ericz\Desktop\Bachelorarbeit\Coding\.venv\Scripts\python.exe" -m bachelorarbeit_ez.data_import.import_jump3r
```

### Transformationslogik
- `measurements.csv` und `sample.csv` werden über `config_id` gejoint.
- `workload` wird zu `workload_id` normalisiert.
- `time` bleibt als Zielmetrikspalte erhalten (kein Umbenennen zu `y`).
- Es werden Metadatenfelder ergänzt: `system="jump3r"`, `source="muehlbauer"`.

### Quality Checks (in Metadata dokumentieren)
- Anzahl eindeutiger `config_id` in `sample` vs. in `measurements`
- Anzahl eindeutiger `workload_id`
- Duplikate je (`config_id`, `workload_id`)
- Missing Kombinationen `config_id×workload_id` (falls messungsseitig unvollständig)
- Basic Stats für `time` (min/median/max, missing, negatives)

## Reproduzierbarkeit
- Import ist deterministisch (keine Randomness).
- `*_metadata.json` enthält: Importdatum, absolute Quellpfade, Zeilen-/Spaltenanzahlen, Checks.

## Open Questions / Limitations
- Ob `time` in Sekunden vorliegt, ist im Dashboard-CSV nicht separat annotiert; wir behandeln die Einheit als „unknown“ und dokumentieren das in Metadaten.

