# Mühlbauer Arbeit – Referenz-Artefakt (ICSE 2023 Supplementary Material)

Dieses Verzeichnis dokumentiert das Referenz-Artefakt `Coding/Mühlbauer Arbeit/` (Unterordner `artifact_excluding_raw_coverage/icse22_supplementary-main/`).

Das Artefakt ist Supplementary Material zur wissenschaftlichen Arbeit **„Analyzing the Impact of Workloads on Modeling the Performance of Configurable Software Systems“** und dient hier als **Replikations-/Verständnisgrundlage** (read-only).

Wichtig: Dieses Artefakt ist **Referenz-/Replikationsmaterial**. Es ist **kein** Produktivcode und soll **nicht** als Template/Blueprint kopiert werden.

## Kurzbeschreibung
Das Artefakt enthält:
- **Experimentdaten** (Konfigurations-Samples, Performance-Messungen) als CSV für 9 Subjekt-Systeme
- **Workload-Provenance** (Quellenangaben der verwendeten Inputs)
- (Optional im Original-Paket) **Raw Code Coverage** als großes Archiv (`coverage_raw.tar.gz`, hier im Ordnerstand offenbar ausgeschlossen)
- Ein **interaktives Dashboard** (Streamlit), das Analysen/Visualisierungen zu den drei Forschungsfragen (RQ1–RQ3) aus dem Paper reproduzierbar macht.

## Was ist drin? (high level)
- **`dashboard/`**: Streamlit-App inkl. Dockerfile; liest CSVs aus `dashboard/resources/`.
- **`dashboard/resources/<system>/`**: Pro System:
  - `measurements.csv` (Performance pro `config_id` × `workload`)
  - `sample.csv` (Konfigurationsmatrix/Features pro `config_id`)
  - `code/` (abgeleitete option-spezifische bzw. workload-spezifische Code-Abschnitte; CSVs)
- **`data/workload_sources.csv`**: Quellenangaben/Provenance der Workloads (nicht alle Workloads werden redistribuiert).
- **`experiment_setup/`**: Build-/Messskripte für Linux/Slurm-Cluster, pro Subjekt-System (teilweise sehr viele generierte `*.sh`).

## Bezug zu deiner Bachelorarbeit (Kontext)
In deinem Plan („Überarbeiteter Plan.md“) wird das **Mühlbauer-System** explizit mit **`lrzip`** und **`jump3r`** genannt. Beide Systeme sind im Artefakt enthalten:
- `dashboard/resources/lrzip/…`
- `dashboard/resources/jump3r/…`

Damit kannst du workload-spezifische Effekte (und Code-Coverage-getriebene Erklärungen) auf denselben Datengrundlagen analysieren, die im Paper verwendet wurden.

## Was kommt raus? (sichtbar im Artefakt)
- Interaktive Visualisierungen im Dashboard zu:
  - **RQ1**: Beziehungen/Ähnlichkeiten zwischen workload-spezifischen Performance-Verteilungen (z.B. Pearson/Kendall Heatmaps)
  - **RQ2**: Workload-abhängige Performance-„Influences“ einzelner Konfigurationsoptionen (lineare Modelle, standardisierte Koeffizienten)
  - **RQ3**: Vergleich workload-spezifischer option-relevanter Code-Abschnitte (Jaccard-Similarity + Hierarchie-Clustering/Dendrogramme)

## Weitere Dokumente in diesem Ordner
- **[`structure.md`](./structure.md)**: Grobstruktur des Artefakts, Entry Points und Datenstruktur pro System.
- **[`run-and-reproduce.md`](./run-and-reproduce.md)**: Wie man das Dashboard (Docker) reproduzierbar startet und typische Failure Modes.
- **[`data-and-results.md`](./data-and-results.md)**: Welche Input-/Output-Dateien es gibt (CSV-Schemata, Code-derived Coverage-CSV, Provenance).
- **[`dependencies.md`](./dependencies.md)**: Abhängigkeiten/Umgebung (Docker/Python fürs Dashboard, Kontext zum experiment_setup).
- **[`coverage.md`](./coverage.md)**: Traceability: was wurde gelesen/geskimmt/excluded und welche Budgets wurden genutzt.
- **[`cluster-and-slurm.md`](./cluster-and-slurm.md)**: Ableitung, wie Cluster-/Slurm-Messungen im Setup gedacht sind + Slurm-Grundlagen.
- **[`lrzip-and-jump3r-measurements.md`](./lrzip-and-jump3r-measurements.md)**: Detaillierte Erklärung, wie lrzip/jump3r Messdaten entstanden sind und wie man sie korrekt nutzt.
- **[`configuration-sampling.md`](./configuration-sampling.md)**: Paper-Sampling-Text vs. Artefakt: was ist observed und welche Checks du auf `sample.csv` machen kannst.
- **[`lrzip-vs-jump3r-selection.md`](./lrzip-vs-jump3r-selection.md)**: Begründete Systemauswahl (praktisch/theoretisch) für deine Bachelorarbeit.

## Nicht-Ziele
- Keine Ausführung der Experimente/Workloads (nur Dokumentation, was im Artefakt erkennbar ist).
- Kein Extrahieren/Neuberechnen der Raw Coverage (im Original ~60GB unkomprimiert).
- Kein Code-Copy/Paste aus dem Artefakt (nur Verweise/Pseudocode).

## Open Questions
- Ist im lokalen Stand absichtlich **nur** `artifact_excluding_raw_coverage/` enthalten (ohne `coverage_raw.tar.gz`), und soll die Dokumentation sich darauf beschränken? (Aktuell: ja, dokumentiert.)
- Welche Teile des `experiment_setup/` sind für deine Bachelorarbeit relevant (z.B. Slurm-Skripte vs. nur die bereits gemessenen CSVs)?

## Provenance
- Artifact path: `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/`
- Documentation generated: 2026-01-19
- Notes: Read-only Analyse; keine Ausführung der Workloads; Fokus auf Dashboard + CSV-Artefakte (insb. lrzip/jump3r).


