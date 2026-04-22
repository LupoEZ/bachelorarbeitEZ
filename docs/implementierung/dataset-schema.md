---
title: "Dataset-Schema"
---

# Dataset-Schema

## Was
Wir standardisieren alle importierten Messdaten auf eine **lange Tabelle** (ein Datensatz pro Messpunkt), die sich unabhängig vom System gleichartig verarbeiten lässt:

- **IDs**: `system`, `source`, `workload_id`, `config_id` (oder `config_signature`), optional `run_id`
- **Features (X)**: Konfigurationsoptionen als Spalten (binär oder numerisch)
- **Targets/Metriken (wide)**: Metriken bleiben als benannte Spalten erhalten (z.B. `time`, `cps`, `conflicts`, …). Die Pipeline wählt die Zielmetrik über `target_col`.
- **Meta**: optional `units`, `notes`

## Warum
- Mehrere Systeme haben **mehrere mögliche Zielmetriken**; eine generische Spalte `y` verschleiert, welche Metrik modelliert wurde.
- Für RQ1/RQ2 ist wichtig, dass Outputs eindeutig auf **System × Workload × Zielmetrik** referenzierbar sind.
- Ein einziges Schema reduziert Sonderfälle in der Pipeline (statt „pro System eigenes Datenmodell“).

## Wie
### Pflichtspalten
- `system`: z.B. `jump3r`, `lingeling`
- `source`: z.B. `muehlbauer`, `lesoil`
- `workload_id`: Workload-Bezeichner (aus CSV-Spalte oder Dateiname)
- `config_id`: Konfigurations-ID (falls vorhanden)

### Zielmetriken
- Metriken werden als eigene Spalten gehalten (wide).
- In der Pipeline wird je Run genau **eine** Zielmetrik gewählt: `target_col`.

#### System-spezifische Zielmetriken (observed im Artefakt)
Die erlaubten Zielmetriken sind im Code zentral definiert in `BachelorarbeitEZ/code/utils/schema.py` (`ALLOWED_TARGETS`). Aktuell:

- `jump3r`: `time`
- `lingeling`: `conflicts`, `cps`, `reductions`

### Datentypen (Default)
- IDs: `string`
- Features: `int`/`float` (binär als 0/1)
- Targets: `float`

## Outputs / Artefakte
- `data/processed/<system>.csv`: standardisiertes Dataset
- `data/processed/<system>_metadata.json`: Provenance + Quality Checks + Schema-Infos
  - Wichtig für die Pipeline: `columns.feature_columns` (explizite Feature-Liste, die für `X` genutzt wird)

## Open Questions / Limitations
- Ob wir zusätzlich ein „tidy“ Long-Format (`metric`, `value`) für Reporting/Plots ausgeben, entscheiden wir später (optional).

