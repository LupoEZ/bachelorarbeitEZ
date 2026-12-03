# PostgreSQL-Messungen

Skripte und Artefakte für die PostgreSQL-Messungen mit OLTPBench auf dem Slurm-Cluster.

## Inhalt

- `Sampling/` — Feature-Modell und Konfigurations-CSVs (gemessen wurde der volle Konfigurationsraum)
- `job-liste/experimente/` — Orchestrator, Runner, Workload-Konfiguration, XML-Templates und Config-CSVs für die Cluster-Messungen
- `job-liste/messdaten-aggregation/` — Aggregation der Rohmessungen zu Aggregations-CSVs
- `merging/` — Ersetzen und Vergleichen von Retry-/Remeasurement-Zeilen in den konsolidierten Aggregations-CSVs

## OLTPBench
https://github.com/oltpbenchmark/oltpbench