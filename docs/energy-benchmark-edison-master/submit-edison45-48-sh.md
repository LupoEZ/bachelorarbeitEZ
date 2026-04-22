---
title: "submit_edison45_48.sh"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# submit_edison45_48.sh

## Rolle des Skripts
`submit_edison45_48.sh` ist eine Sondervariante des Submit-Skripts für Partition `edison5b`, die zusätzlich eine Host-Exclude-Liste setzt.

## Sichtbarer Inhalt
Im Skript sind gesetzt:

- `NTASKS=4`
- `PARTITION='edison5b'`
- `JOB_NAME='bm-edison5b'`

Der `sbatch`-Aufruf lautet:

- `sbatch --exclusive --array=1-$NTASKS --exclude=edison[37-44,49-56] --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh`

## Sichtbare Besonderheit
Im Unterschied zu den anderen Submit-Skripten verwendet dieses Skript zusätzlich:

- `--exclude=edison[37-44,49-56]`

Damit werden bestimmte Hosts explizit von der Zuteilung ausgeschlossen.

## Direkte Ableitungen
Sicher ableitbar sind:

- Das Skript soll nur auf einem kleineren verbleibenden Teil der `edison5b`-Hosts laufen.
- Es nutzt nur vier Array-Elemente.
- Auch hier bleibt die eigentliche Joblogik vollständig im Batch-Skript `slurm_bench_edison.sh`.

## Was unklar bleibt
Nicht sicher aus dem Skript allein erklärbar ist:

- warum gerade diese Hostbereiche ausgeschlossen werden,
- warum der Dateiname `45_48` gewählt wurde,
- ob sich das Skript auf eine konkrete Teilmenge funktionsfähiger oder vergleichbarer Nodes bezieht.

## Kurzfazit
`submit_edison45_48.sh` ist ein spezieller Slurm-Launcher für `edison5b`, der mit Host-Ausschlüssen arbeitet und nur vier exklusive Array-Tasks einreicht.