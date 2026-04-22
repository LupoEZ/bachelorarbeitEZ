---
title: "Evaluation & Plots"
---

# Evaluation & Plots

## Was
Auswertung der Pipeline-Ergebnisse für RQ1:

- Metriken:
  - Coverage
  - Mean Interval Width (und ggf. Median/Quantile)
  - Fehlermaße (MAPE/MAE)
- Workload-Vergleiche:
  - Aggregation pro Workload
  - Spearman / Wilcoxon (sofern verfügbar)
- Visualisierungen:
  - Pred-vs-True mit Intervallen
  - Verteilung der Intervallbreiten pro Workload
  - Cross-Workload-Übersichten (Boxplots/Heatmaps)

## Warum
RQ1 verlangt, Unsicherheiten **zwischen Workloads** zu vergleichen. Dafür brauchen wir (a) konsistente UQ-Metriken und (b) belastbare Workload-Level-Aggregationen.

## Wie
### Code-Referenzen (eigene Implementierung)
- Metriken & Boxplot (per Run): `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/rq1_pipeline.py`
- Pairwise Workload-Analyse (Spearman/Wilcoxon + Heatmaps): `Coding/BachelorarbeitEZ/src/bachelorarbeit_ez/analysis_rq1.py`

### Artefakte
- `results/rq1/<system>/<model>/<cp_method>/<target_col>/metrics_per_workload.csv`
- `results/rq1/<system>/<model>/<cp_method>/<target_col>/predictions_test.csv`
- `results/rq1/<system>/<model>/<cp_method>/<target_col>/run_metadata.json`
- `results/rq1/<system>/<model>/<cp_method>/<target_col>/figures/interval_width_boxplot.png`
- `results/rq1/<system>/<model>/<cp_method>/<target_col>/analysis/…` (nur wenn mehr als 1 Workload vorhanden)
  - `workload_aggregate_interval_width.csv`
  - `pairwise_spearman_interval_width.csv` + Heatmap
  - `pairwise_wilcoxon_pvalues_interval_width.csv` + Heatmap

### Statistik
- Spearman-Rangkorrelation für monotone Zusammenhänge zwischen Workload-Level-Metriken.
- Wilcoxon Signed-Rank für gepaarte Vergleiche (hier: gepaart über `config_id`-Intersection zwischen Workload-Paaren).

## Reproduzierbarkeit
- Alle Resultfiles enthalten oder referenzieren `run_metadata.json` (Seeds, Versionen, Parameter).

## Open Questions / Limitations
- Bei sehr vielen Workloads werden Heatmaps ggf. nicht erzeugt (Größen-/Lesbarkeitsgründe); CSV-Matrizen bleiben verfügbar.

