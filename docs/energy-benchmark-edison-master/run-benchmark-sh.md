---
title: "run_benchmark.sh"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# run_benchmark.sh

## Rolle des Skripts
`run_benchmark.sh` führt die eigentlichen Sysbench-CPU-Messläufe aus. Es ist damit die sichtbare Performance-Messkomponente des Repos.

## Direkt sichtbarer Ablauf
Das Skript arbeitet vollständig unter `/tmp/$USER/performance/current_run_data`.

Es erzeugt nacheinander neun Unterordner:

- `slurm_data_low_10`
- `slurm_data_med_10`
- `slurm_data_high_10`
- `slurm_data_low_20`
- `slurm_data_med_20`
- `slurm_data_high_20`
- `slurm_data_low_40`
- `slurm_data_med_40`
- `slurm_data_high_40`

In jedem dieser Verzeichnisse werden 40 Läufe ausgeführt. Jeder Lauf schreibt seine Standardausgabe in eine Datei mit dem Muster `$(hostname)-$run.yaml`.

## Sichtbare Benchmark-Aufrufe
Jeder Lauf ruft denselben Python-Wrapper auf:

- `python3 /tmp/$USER/experiment/exec_bash.py`

Der eigentliche Benchmark-Aufruf darin ist:

- `/tmp/$USER/experiment/scripts/sysbench_64 --test=cpu ... run`

Sichtbar variiert werden zwei Parameterachsen:

- `--num-threads` mit den Werten `1`, `2` und `4`
- `--cpu-max-prime` mit den Werten `20000`, `80000` und `200000`

Zwischen zwei Läufen liegt jeweils eine zufällige Pause zwischen 10 und 20 Sekunden.

## Matrix der sichtbaren Varianten
Aus dem Skript ergibt sich eine 3x3-Matrix:

- Thread-Stufen: `1`, `2`, `4`
- Schwierigkeitsstufen: `20000`, `80000`, `200000`

Diese Kombinationen werden jeweils 40-mal wiederholt.

## Auffälligkeit bei der Benennung
Die Verzeichnisnamen nutzen Suffixe `10`, `20` und `40`, während die sichtbaren Kommandos `--num-threads=1`, `2` und `4` verwenden.

Das ist eine klare Inkonsistenz zwischen Dateibenennung und sichtbarem Kommandoinhalt. Ohne weitere Dokumentation lässt sich nicht sicher sagen,

- ob die Verzeichnisnamen historisch gewachsen sind,
- ob die Thread-Zahlen im Skript geändert wurden,
- oder ob die Namen eine andere Semantik besitzen.

## Sichtbare Outputs
Pro Lauf wird eine Datei `<hostname>-<run>.yaml` geschrieben. Aus dem Umleitungsoperator ist direkt sichtbar, dass darin die Standardausgabe des Sysbench-Aufrufs landet.

Das Repo enthält zusätzlich mit `handleSysbench.py` einen Parser für genau solche Dateien.

## Direkte Ableitungen
Sicher ableitbar sind:

- Das Skript erzeugt eine strukturierte Sammlung von Wiederholungsmessungen.
- Der Fokus liegt auf CPU-gebundenen Sysbench-Tests.
- Die Wiederholungszahl ist mit 40 pro Kombination relativ hoch.
- Das Skript ist für die Nutzung innerhalb des zuvor eingerichteten `/tmp/$USER/experiment`-Setups gedacht.

## Nicht sicher belegbar allein aus dem Skript
Nicht sicher ableitbar ist:

- warum gerade diese Parameterstufen gewählt wurden,
- warum die Verzeichnisnamen nicht zu den sichtbaren Thread-Werten passen,
- ob die `.yaml`-Dateien tatsächlich YAML-konform sind oder nur textuell so benannt wurden,
- ob die Sysbench-Ausgaben zusätzlich noch an anderer Stelle persistiert werden.

## Kurzfazit
`run_benchmark.sh` ist ein wiederholungsstarkes Sysbench-CPU-Benchmark-Skript, das eine feste Parameter-Matrix abarbeitet und die Ergebnisse hostweise in Dateien unter dem lokalen Performance-Verzeichnis ablegt.