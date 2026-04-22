---
title: "submit_edison7.sh"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# submit_edison7.sh

## Rolle des Skripts
`submit_edison7.sh` ist die Variante des Submit-Skripts für die Partition `edison7`.

## Sichtbarer Inhalt
Im Skript sind gesetzt:

- `NTASKS=16`
- `PARTITION='edison7'`
- `JOB_NAME='bm-edison7'`

Der eigentliche Aufruf lautet:

- `sbatch --exclusive --array=1-$NTASKS --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh`

## Direkte Bedeutung der Parameter
Sichtbar ist:

- Das Array hat 16 Elemente.
- Die Jobs laufen exklusiv.
- Zielpartition ist `edison7`.
- Das gleiche Batch-Skript wie in den anderen Varianten wird verwendet.

## Direkte Ableitungen
Sicher ableitbar sind:

- Auch `edison7` ist als eigene Slurm-Partition in Gebrauch.
- Das Repo setzt dieselbe Batch-Logik auf mehreren Partitionen ein.
- Die Partitionen werden im Submit-Layer unterschieden, nicht im Batch-Skript selbst.

## Nicht sicher belegbar allein aus dem Skript
Nicht sicher ableitbar ist:

- warum die Array-Größe hier 16 beträgt,
- ob `edison7` hardwareseitig, organisatorisch oder nur durch verfügbare Nodes abweicht.

## Kurzfazit
`submit_edison7.sh` ist der schlanke Slurm-Einstiegspunkt für exklusive Array-Jobs auf `edison7`.