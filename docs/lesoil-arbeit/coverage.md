# Coverage / Traceability (Lesoil et al. – kombiniertes Artefakt)

Das kombinierte Artefakt ist **sehr groß** (insbesondere `Lesoil Arbeit/Docker-Code/` und `input_sensitivity/data/`/`results/`). Daher wurde eine Triage durchgeführt.

## Budgets (verwendete Defaults)
- `BUDGET_FULL_READ_FILES = 25`
- `BUDGET_SKIM_FILES = 80`

## Excluded (Globs + Begründung)
Die folgenden Bereiche wurden **nicht** vollständig gelesen, weil sie überwiegend:
- sehr groß sind (zigtausende Dateien),
- generierte Ergebnisse oder Datenmassen enthalten,
- oder Container-Dateisystem-Snapshots darstellen.

Excluded (konzeptionell, für die Analyse-Pässe):
- `Coding/input_sensitivity/data/**` (tausende CSVs; nur Struktur/README + Stichprobe)
- `Coding/input_sensitivity/results/**` (tausende CSV/PNG/SH; README + Struktur)
- `Coding/Lesoil Arbeit/Docker-Code/**/usr/**` (Container-Filesystem, sehr groß)
- `Coding/Lesoil Arbeit/Docker-Code/**/var/**` (Container-Filesystem, sehr groß)
- `Coding/Lesoil Arbeit/Docker-Code/**/etc/**` (Container-Filesystem, sehr groß)
- `Coding/Lesoil Arbeit/Docker-Code/nodeJS/node-15.14.0/**` (Upstream Source Tree, sehr groß)
- `Coding/Lesoil Arbeit/Docker-Code/poppler/poppler/**` (Upstream Source Tree, sehr groß)
- `Coding/Lesoil Arbeit/Docker-Code/lingeling/inputs/**` und `.../poppler/inputs/**` (sehr viele Input-Dateien; nur als “Inputs existieren” erfasst)

## Inspected in full (Observed)
### `input_sensitivity/`
- `README.md`
- `replication/README.md`
- `replication/containers/README.md`
- `replication/Environments.md`
- `replication/requirements.txt`
- `src/README.md`
- `src/main/Main results.md`
- `data/README.md`
- `results/README.md`

### `Lesoil Arbeit/` (gezielte Entry-Points/Metadaten)
- `Benchmarks/nodeJS/benchmark/README.md` (Upstream Node.js Benchmarks-Doku)
- `Docker-Code/poppler/launchMeasures.sh`
- `Docker-Code/poppler/Dockerfile`
- `Docker-Code/poppler/cmd_lines.txt` (Konfigurations-/Build-Kommandos)
- `Docker-Code/poppler/runtime_configs.csv` (Header/erste Zeilen)
- `Docker-Code/nodeJS/launchMeasures.sh` (für Standalone-Workflow unklar, aber vollständig gelesen)
- `Docker-Code/nodeJS/Dockerfile`
- `Docker-Code/nodeJS/cmd_lines.txt`
- `Docker-Code/nodeJS/runtime_configs.csv` (Header/erste Zeilen)
- `Docker-Code/lingeling/launchMeasures.sh`
- `Docker-Code/lingeling/Dockerfile`
- `Docker-Code/lingeling/runtime_options.csv` (Header/erste Zeilen)
- `Docker-Code/lingeling/listInputs.csv` (Stichprobe)

### `input_sensitivity/replication/containers/` (gezielte Entry-Points)
- `replication/containers/nodejs/Dockerfile`
- `replication/containers/nodejs/launchMeasures.sh`
- `replication/containers/nodejs/ini.sh`
- `replication/containers/nodejs/runtime_configs.csv` (Header/erste Zeilen)
- `replication/containers/nodejs/runtime_options.csv` (Header/erste Zeilen)
- `replication/containers/nodejs/listInputs.txt` (Stichprobe)
- `replication/containers/poppler/launchMeasures.sh`
- `replication/containers/poppler/Dockerfile` (Header/komplett)
- `replication/containers/xz/launchMeasures.sh`
- `replication/containers/xz/README.md`

## Skimmed (Observed)
Nur Struktur-/Dateilisten oder Head/Stichproben:
- `Coding/Lesoil Arbeit/` (Top-Level Struktur: `Benchmarks/`, `Docker-Code/`, `Measurement Daten/`, Notebooks)
- `Coding/Lesoil Arbeit/Measurement Daten/` (Ordnerstruktur + Dateimengen)
- `Coding/Lesoil Arbeit/Docker-Code/` (Unterordner und große Teilbäume pro System)
- `Coding/Lesoil Arbeit/Docker-Code/*/scripts/` (Vorhandensein vieler `*.sh`)
- `Coding/Lesoil Arbeit/Docker-Code/*/listInputs.csv` (Stichprobe: erste Zeilen)
- `Coding/input_sensitivity/src/main/Main results.ipynb` (Notebook-Header/erste Zellen; nicht ausgeführt)
- `Coding/input_sensitivity/replication/containers/*_options.ipynb` (Stichproben, um Skript-/CSV-Generierung zu erkennen)
- `Coding/Lesoil Arbeit/Measurement Daten/*` (Stichproben einzelner CSVs für Header/Schemata)

## Notizen: Observed vs Inferred
- **Observed**: Aussagen direkt aus gelesenen Dateien/Verzeichnisstruktur (z.B. “ein CSV pro Input”, vorhandene Dockerfiles, README-Inhalte).
- **Inferred**: Interpretation (z.B. “Container-Dateisystem-Snapshot”), nur wenn stark durch Ordnernamen/Struktur (`usr/`, `etc/`, `var/`) gestützt; im Zweifel als Open Question formuliert.

