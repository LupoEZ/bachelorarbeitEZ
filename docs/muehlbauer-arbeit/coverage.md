# Coverage / Traceability

## Budgets (verwendete Defaults)
Da das Artefakt groß ist (viele generierte Skripte/Artefakte), wurde eine Triage mit konservativen Defaults durchgeführt:
- `BUDGET_FULL_READ_FILES = 25`
- `BUDGET_SKIM_FILES = 80`

## Excluded (Globs + Begründung)
Die folgenden Bereiche wurden inhaltlich nicht vollständig gelesen, weil sie überwiegend:
- generiert sind (tausende Dateien),
- binär sind (z.B. `.jar`),
- oder nicht zentral für die Dashboard-basierte Reproduktion sind.

Excluded (konzeptionell):
- `**/experiment_setup/**/run_scripts/**` (sehr viele generierte `*.sh`)
- `**/experiment_setup/**/coverage_scripts/**` (sehr viele generierte `*.sh`)
- `**/*.jar` (Binary Artefakte)
- `**/*.zip` (z.B. `artifact_excluding_raw_coverage.zip`, sehr groß)

## Inspected in full (Observed)
Top-level Doku/Metadaten:
- `icse22_supplementary-main/README.md`
- `icse22_supplementary-main/INSTALL.md`
- `icse22_supplementary-main/REQUIREMENTS.md`
- `icse22_supplementary-main/STATUS.md`
- `icse22_supplementary-main/LICENCSE.md`

Dashboard Entry Points / Kernmodule:
- `dashboard/app.py`
- `dashboard/Dockerfile`
- `dashboard/requirements.txt`
- `dashboard/lib/load.py`
- `dashboard/lib/analyses.py`

Workload-Provenance:
- `data/workload_sources.csv`

Stichproben für Daten-Schema (Header/erste Zeilen):
- `dashboard/resources/lrzip/measurements.csv`, `sample.csv`
- `dashboard/resources/jump3r/measurements.csv`, `sample.csv`
- `dashboard/resources/h2/measurements.csv`, `sample.csv`

Stichproben für option/workload-specific Code-Struktur:
- `dashboard/resources/lrzip/code/...` (Verzeichnislisting)
- `dashboard/resources/jump3r/code/...` (Verzeichnislisting)

Experiment-Setup (gezielt, für Kontext):
- `experiment_setup/lrzip/build_binaries.sh`
- `experiment_setup/lrzip/generate_experiment.py`
- `experiment_setup/lrzip/options.json`
- `experiment_setup/jump3r/generate_tasks.py`

## Skimmed (Observed)
Nur Struktur-/Dateiliste (kein vollständiges Lesen):
- `experiment_setup/` pro System (u.a. `batik/`, `dconvert/`, `h2/`, `jump3r/`, `kanzi/`, `lrzip/`, `x264/`, `xz/`, `z3/`)

## Hinweise zu „Observed vs Inferred“
- **Observed**: Aussagen, die direkt aus Dateien/Verzeichnisstruktur stammen (z.B. CSV-Header, Dockerfile, Imports, Funktionsaufrufe).
- **Inferred**: Interpretation über Zweck/Flow (z.B. „Slurm-Cluster-Kontext“) wurde nur verwendet, wenn stark durch README/Dateinamen/Parameter gestützt und als Kontext formuliert.


