---
title: "run_benchmark_minimal.sh"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# run_benchmark_minimal.sh

## Rolle des Skripts
`run_benchmark_minimal.sh` ist eine stark verkürzte Variante des normalen Benchmark-Skripts. Im sichtbaren Zustand führt es nur einen kleinen Teil der sonstigen Benchmark-Matrix aus.

## Direkt sichtbarer Ablauf
Das Skript:

1. erzeugt `/tmp/$USER/performance/current_run_data`,
2. wechselt in dieses Verzeichnis,
3. legt nur den Unterordner `slurm_data_low_10` an,
4. führt darin zwei Läufe aus,
5. speichert die Standardausgabe in Dateien `$(hostname)-$run.yaml`.

## Sichtbarer Benchmark-Aufruf
Beide Läufe verwenden:

- `python3 /tmp/$USER/experiment/exec_bash.py`
- `/tmp/$USER/experiment/scripts/sysbench_64 --test=cpu --num-threads=10 --cpu-max-prime=20000 run`

Zwischen den beiden Läufen wird wieder eine zufällige Pause zwischen 10 und 20 Sekunden eingefügt.

## Verhältnis zu `run_benchmark.sh`
Im Vergleich zur größeren Variante:

- gibt es nur einen Unterordner statt neun,
- nur zwei Wiederholungen statt 40 pro Kombination,
- nur eine konkrete Sysbench-Konfiguration,
- und sichtbare Thread-Zahl `10` statt `1`, `2` oder `4`.

## Auffälligkeit in der Benennung
Hier passt der Ordnername `slurm_data_low_10` direkt zu `--num-threads=10`. Das hebt die Inkonsistenz in `run_benchmark.sh` noch deutlicher hervor, löst sie aber nicht auf.

## Direkte Ableitungen
Sicher ableitbar sind:

- Das Skript ist für einen sehr kurzen Testlauf geeignet.
- Es verwendet dieselbe grundlegende Verzeichnis- und Output-Logik wie die größere Benchmark-Variante.
- Es ist wahrscheinlich für Smoke-Tests oder schnelle Funktionsprüfungen gedacht.

## Nicht sicher belegbar allein aus dem Skript
Nicht sicher ableitbar ist:

- ob das Skript tatsächlich produktiv genutzt wurde,
- ob `10` Threads hier die beabsichtigte Referenzkonfiguration sind,
- ob es als Debug-, Demo- oder Validierungsskript gedacht war.

## Kurzfazit
`run_benchmark_minimal.sh` ist eine minimale Testvariante des Sysbench-Benchmarkings, die mit derselben Grundstruktur arbeitet, aber Aufwand und Laufzeit stark reduziert.