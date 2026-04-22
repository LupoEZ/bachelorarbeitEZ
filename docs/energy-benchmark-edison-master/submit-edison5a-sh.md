---
title: "submit_edison5a.sh"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# submit_edison5a.sh

## Rolle des Skripts
`submit_edison5a.sh` ist ein kleines Submit-Skript für Slurm. Es reicht das zentrale Batch-Skript `slurm_bench_edison.sh` als Array-Job auf Partition `edison5a` ein.

## Sichtbarer Inhalt
Im Skript sind drei Variablen gesetzt:

- `NTASKS=19`
- `PARTITION='edison5a'`
- `JOB_NAME='bm-edison5a'`

Danach folgt genau ein `sbatch`-Aufruf:

- `sbatch --exclusive --array=1-$NTASKS --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh`

## Direkte Bedeutung der Parameter
Direkt sichtbar ist:

- Das Job-Skript soll exklusiv laufen, weil `--exclusive` gesetzt ist.
- Es wird ein Array-Job mit Indizes von `1` bis `19` eingereicht.
- Alle Array-Elemente verwenden dasselbe Skript `slurm_bench_edison.sh`.
- Die Zielpartition ist `edison5a`.

## Direkte Ableitungen
Sicher ableitbar sind:

- Das Skript ist nur ein dünner Einreichungs-Wrapper.
- Die eigentliche Benchmark-Logik steckt nicht hier, sondern im Batch-Skript.
- `edison5a` wird als eine eigenständige Slurm-Partition behandelt.

## Nicht sicher belegbar allein aus dem Skript
Nicht sicher ableitbar ist:

- warum genau 19 Array-Elemente verwendet werden,
- ob dies der Anzahl verfügbarer Nodes, einem Messbudget oder etwas anderem entspricht,
- wie die einzelnen Array-Indizes im Batch-Skript genutzt werden.

## Kurzfazit
`submit_edison5a.sh` ist ein minimalistischer Slurm-Launcher für `edison5a`, der 19 exklusive Array-Tasks des zentralen Batch-Skripts startet.