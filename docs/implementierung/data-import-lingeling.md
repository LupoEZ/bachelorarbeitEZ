---
title: "Importer – Lesoil / lingeling"
---

# Importer – Lesoil / lingeling

## Was
Importer für Lesoil-Messungen (ein CSV pro Workload/Input):

- Input (empfohlen):
  - `Coding/input_sensitivity/data/lingeling/*.csv`
- Output:
  - `Coding/BachelorarbeitEZ/data/processed/lingeling.csv`
  - `Coding/BachelorarbeitEZ/data/processed/lingeling_metadata.json`

## Warum
- Lesoil liefert viele Workloads/Inputs und eignet sich gut, um RQ1 auch auf einem zweiten System zu prüfen.
- `lingeling` hat explizite `configurationID`, sodass Cross-Workload-Alignment möglich ist.

## Wie
### Code / Entry Point
- Implementiert in: `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/data_import/import_lingeling.py`
- Ausführen (PowerShell, mit venv-Python):

```bash
$env:PYTHONPATH="c:\Users\ericz\Desktop\Bachelorarbeit\Coding\BachelorarbeitEZ\src"
& "c:\Users\ericz\Desktop\Bachelorarbeit\Coding\.venv\Scripts\python.exe" -m bachelorarbeit_ez.data_import.import_lingeling
```

### Transformationslogik
- Für jede Datei:
  - `workload_id` = Dateiname ohne `.csv`
  - `configurationID` wird zu `config_id`
  - Metrikspalten bleiben erhalten: `conflicts`, `cps`, `reductions`
- Ergänze `system="lingeling"`, `source="lesoil"`.

### Quality Checks (in Metadata dokumentieren)
- Anzahl Workloads (Anzahl Dateien)
- `config_id`-Coverage über Workloads (sind alle config_ids überall gemessen?)
- Häufigkeit von „Null-Vektoren“ (z.B. `conflicts=0`, `cps=0`) als Indikator für Timeout/Fehler-Encoding

## Reproduzierbarkeit
- Import deterministisch; Metadaten enthalten Pfadliste/Counts/Checks.

## Open Questions / Limitations
- **Null-Vektoren als Timeout-Encoding**: Standardmäßig werden Zeilen mit `conflicts=0 && cps=0 && reductions=0` als **Missing** interpretiert (Metriken werden auf leer/NA gesetzt) und die Anzahl wird in `lingeling_metadata.json` dokumentiert.
- Wenn du das deaktivieren willst: `--keep-zero-vectors`

