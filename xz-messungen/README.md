# xz-Messungen

Skripte und Artefakte für die `xz`-Messungen auf dem Slurm-Cluster.

## Inhalt

- `corpora/` — genutzte Corpora und daraus abgeleitete Workload-Varianten
- `Sampling/` — Feature-Modell, Sampling-Code und Konfigurations-CSVs
- `experimente/` — Orchestrator, Runner und Aggregation für die Slurm-Cluster-Messungen
- `merging/` — Ersetzen und Vergleichen von Retry-/Remeasurement-Zeilen in den konsolidierten Aggregations-CSVs

## Genutzte xz-Version

Messungen liefen mit **xz 5.8.3**

## Corpora (Quellen)

- Silesia: https://sun.aei.polsl.pl/~sdeor/index.php?page=silesia
- Canterbury: https://corpus.canterbury.ac.nz/descriptions/
- enwik8: https://mattmahoney.net/dc/textdata.html
