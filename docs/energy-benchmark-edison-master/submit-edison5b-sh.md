---
title: "submit_edison5b.sh"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# submit_edison5b.sh

## Rolle des Skripts
`submit_edison5b.sh` ist die `edison5b`-Variante des Submit-Skripts und reicht das zentrale Batch-Skript als Slurm-Array ein.

## Sichtbarer Inhalt
Im Skript stehen:

- `NTASKS=20`
- `PARTITION='edison5b'`
- `JOB_NAME='bm-edison5b'`

Danach folgt der Aufruf:

- `sbatch --exclusive --array=1-$NTASKS --partition=$PARTITION --job-name="${JOB_NAME}" slurm_bench_edison.sh`

## Direkte Bedeutung der Parameter
Direkt sichtbar ist:

- Das Array umfasst 20 Elemente.
- Die Partition ist `edison5b`.
- Die Ausführung ist exklusiv.
- Das eigentliche Batch-Skript ist wieder `slurm_bench_edison.sh`.

## Verhältnis zu den anderen Submit-Skripten
Im sichtbaren Repo folgt dieses Skript demselben Muster wie die Varianten für `edison5a` und `edison7`. Es unterscheidet sich nur in Partition, Jobname und Anzahl der Array-Elemente.

## Nicht sicher belegbar allein aus dem Skript
Nicht sicher ableitbar ist:

- warum hier 20 statt 19 oder 16 Tasks gewählt wurden,
- ob `edison5b` mehr Ressourcen oder andere Scheduling-Eigenschaften hat,
- wie die Array-IDs später fachlich interpretiert werden.

## Kurzfazit
`submit_edison5b.sh` ist ein einfacher Slurm-Submitter für ein 20-teiliges exklusives Array auf Partition `edison5b`.