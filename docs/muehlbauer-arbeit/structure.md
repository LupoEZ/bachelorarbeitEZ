# Struktur & Entry Points

## Grobstruktur (im Artefakt sichtbar)
Artefakt-Root: `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/`

- `README.md`: Paketbeschreibung (Subjekt-Systeme, Daten, Dashboard, experiment_setup)
- `INSTALL.md`: sehr kurz; verweist auf README
- `REQUIREMENTS.md`: Storage- & Software-Requirements (u.a. Raw Coverage ~60GB unkomprimiert; Dashboard via Docker)
- `STATUS.md`: Badge-Begründung (Reusable/Available)
- `LICENCSE.md`: Lizenzhinweis (CC BY-SA 4.0 für Artefakt-Inhalte)
- `data/workload_sources.csv`: Workload-Provenance (Quellen/Links je Workload)

### Dashboard
- `dashboard/app.py`: Streamlit-UI (Tabs „Getting Started“, RQ1–RQ3) + Sidebar-Parameter
- `dashboard/Dockerfile`: Container-Setup (Python 3.9, Port 8501)
- `dashboard/requirements.txt`: Python-Dependencies (streamlit, pandas, numpy, scipy, scikit-learn, …)
- `dashboard/lib/load.py`: CSV-Lader für workloads/performance/sample/options/coverage
- `dashboard/lib/analyses.py`: Analyse- & Plotting-Funktionen (Korrelationen, lineare Modelle, Dendrogramm/Jaccard)
- `dashboard/resources/<system>/…`: Daten pro Subjekt-System (siehe unten)

### Experiment Setup
`experiment_setup/` enthält Build- und Messskripte pro System. Für einige Systeme gibt es sehr viele generierte Scripts (z.B. `run_scripts/*.sh`), was stark auf Cluster-/Slurm-basierte Runs hinweist.

## Entry Points

### 1) Interaktives Dashboard (primärer Entry Point)
- **Datei**: `dashboard/app.py`
- **Start**: via Docker (siehe `run-and-reproduce.md`) oder direkt per `streamlit run app.py` (nur sofern lokale Python-Umgebung vorhanden ist).

Aus dem Code erkennbar:
- Sidebar wählt `SYSTEM` (z.B. `lrzip`, `jump3r`, …) und `WORKLOADS` (multiselect).
- KPI-Map: für die meisten Systeme `time`, für `h2` `throughput`.
- Tabs:
  - **RQ1**: `correlation_analysis(system, workloads, kpi, pearson_limit, kendall_limit)`
  - **RQ2**: `plot_performance_model(system, workloads, kpi, rq1_limit)` (Influences via linearem Modell)
  - **RQ3**: `draw_dendrogram(system, option, workloads, kpi)` (Jaccard-basierte Code-Ähnlichkeit + Influence)

### 2) Data-only Nutzung (ohne Dashboard)
Die CSVs unter `dashboard/resources/` können direkt für eigene Analysen genutzt werden (z.B. in Python/R/Excel). Das Artefakt selbst zeigt keine separate „Batch“-Pipeline für die Analyse; die Visualisierungen sind im Dashboard-Code implementiert.

## Struktur der System-Daten (`dashboard/resources/<system>/`)
Pro Subjekt-System ist folgende Struktur sichtbar:
- `measurements.csv`:
  - Typischerweise Spalten: `workload`, `config_id` und eine/mehrere Performance-Spalten (z.B. `time`; bei lrzip zusätzlich CPU/memory-Metriken; bei h2 `throughput`)
  - Bei lrzip ist zusätzlich u.a. `partition` sichtbar (Cluster-Partition/Run-Gruppe).
- `sample.csv`:
  - Konfigurationsoptionen/Features pro `config_id` (binär oder gemischt; je nach System).
- `code/`:
  - `option_code/<option>.csv`: option-spezifische Codeabschnitte (als CSV-Listen repräsentiert)
  - `workload_specific/<option>/<workload>.csv`: workload-spezifische option-bezogene Codeabschnitte

## Fokus: lrzip & jump3r (Mühlbauer-System im Plan)
- `dashboard/resources/lrzip/`:
  - `measurements.csv`: `time` + weitere Ressourcenmetriken, `config_id`, `workload`, `partition`
  - `sample.csv`: Optionen wie `encryption`, `gzip`, `lzo`, `multithreading`, …
  - `code/…`: option_code & workload_specific (Workloads z.B. `ambivert.wav.tar`, `enwik8.tar`, `uiq2-8.bin`, …)
- `dashboard/resources/jump3r/`:
  - `measurements.csv`: `time`, `workload`, `config_id` (Workloads z.B. `beethoven.wav`, `helix.wav`, `speech.wav`, …)
  - `sample.csv`: Optionen inkl. Audio-Encoder-Parameter (u.a. `CBR_*`, `ABR_*`, `Resampling_*`, Stereo-Modi, …)
  - `code/…`: option_code & workload_specific pro Option×Workload


