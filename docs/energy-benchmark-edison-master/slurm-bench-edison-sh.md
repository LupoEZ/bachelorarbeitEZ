---
title: "slurm_bench_edison.sh"
scope: "Deskriptive Detaildokumentation eines Skripts aus energy-benchmark-edison-master"
status: "draft"
created: 2026-03-13
---

# slurm_bench_edison.sh

## Rolle des Skripts
`slurm_bench_edison.sh` ist das zentrale Batch-Skript des sichtbaren Repos. Es definiert, was ein einzelnes Slurm-Array-Element tatsächlich ausführt.

## Direkt sichtbarer Ablauf
Das Skript macht in dieser Reihenfolge Folgendes:

1. Es setzt Slurm-Logdateien über `#SBATCH --output` und `#SBATCH --error`.
2. Es gibt den Hostnamen mit `hostname` aus.
3. Es löscht `/tmp/$USER/*` vollständig.
4. Es erzeugt unter `/tmp/$USER/` die Verzeichnisse `energy`, `environments`, `performance` und `experiment`.
5. Es erstellt ein temporäres Python-Virtualenv unter `/tmp/$USER/environments/enery_env` und aktiviert es.
6. Es installiert per `pip` ein Python-Paket aus `/home/mweber/code/git/energy-metering/`.
7. Es kopiert zusätzliche Experimentdateien nach `/tmp/$USER/experiment/`.
8. Es führt vier Gruppen von Stress-Läufen aus, jeweils zehn Wiederholungen pro Gruppe.
9. Es ruft anschließend `./run_benchmark.sh` auf.
10. Es listet die Inhalte von `/tmp/$USER/energy` und `/tmp/$USER/performance` auf.
11. Es kopiert diese beiden Ergebnisordner nach `/home/$USER/measurements/$HOSTNAME`.
12. Es deaktiviert das Virtualenv und löscht `/tmp/$USER/*` erneut.

## Sichtbare Verzeichnislogik
Das Skript setzt ein klares lokales Staging-Muster um:

- Arbeitsdaten liegen temporär unter `/tmp/$USER/`.
- Energie-Daten sollen unter `/tmp/$USER/energy` landen.
- Performance-Daten sollen unter `/tmp/$USER/performance` landen.
- Experiment-Assets werden nach `/tmp/$USER/experiment` kopiert.
- Persistente Ergebnisse landen am Ende unter `/home/$USER/measurements/$HOSTNAME`.

## Sichtbare Abhängigkeiten
Mehrere Pfade zeigen, dass das Skript zusätzliche Artefakte außerhalb des sichtbaren Repos voraussetzt:

- `/home/mweber/code/git/energy-metering/`
- `/home/mweber/code/scripts`
- `/home/mweber/code/git/cluster-bench/cpu_bench_tests/exec_bash.py`

Direkt daraus ableitbar ist, dass das Repo im sichtbaren Stand nicht self-contained ist.

## Stress-Läufe im Skript
Vor dem Aufruf von `run_benchmark.sh` führt das Skript vier Belastungsblöcke aus. Alle Blöcke nutzen denselben Wrapper:

- `python3 /tmp/$USER/experiment/exec_bash.py`

Der gewrappte Befehl ist jeweils eine Kombination aus:

- `/tmp/$USER/experiment/scripts/time`
- `/tmp/$USER/experiment/scripts/stress`

Sichtbar variiert werden diese Parameter:

- CPU-Last über `-c 20`
- Speicherlast über `-m 20`
- kombinierte CPU-/Speicherlast über `-c 10 -m 10` oder `-c 20 -m 20`
- Laufdauer über `-t $step_run_time` mit `step_run_time=100`
- Backoff über `--backoff 5000`

Zwischen den Wiederholungen wird jeweils eine zufällige Pause zwischen 20 und 40 Sekunden eingefügt.

## Slurm-bezogene Eigenschaften
Im Skript selbst sind nur zwei `#SBATCH`-Direktiven sichtbar:

- `--output=/home/mweber/logs/slurm_log_%x-%j.out`
- `--error=/home/mweber/logs/slurm_log_%x-%j.err`

Partition, Array-Größe und Job-Name werden nicht hier, sondern in den separaten Submit-Skripten festgelegt.

## Direkte Ableitungen
Aus dem Skript lassen sich folgende Aussagen sicher ableiten:

- Lokaler Scratch-Speicher unter `/tmp/$USER/` ist ein zentraler Teil des Workflows.
- Energie- und Performance-Daten werden getrennt abgelegt.
- Das Skript ist für nicht-interaktive Batch-Ausführung geschrieben.
- Ergebnisse sollen explizit aus dem temporären Bereich in einen persistenten Bereich kopiert werden.
- Das Skript setzt exogene Infrastruktur voraus, die im sichtbaren Repo nicht enthalten ist.

## Nicht belegbar allein aus diesem Skript
Nicht sicher aus dem Skript selbst ableitbar ist:

- wie das Paket `energy-metering` intern misst,
- welche Dateien konkret unter `/tmp/$USER/energy` erzeugt werden,
- warum genau die gewählten Stress-Kombinationen verwendet werden,
- ob das Löschen von `/tmp/$USER/*` auf dem Zielsystem immer unkritisch ist.

## Kurzfazit
`slurm_bench_edison.sh` ist das Orchestrierungszentrum des sichtbaren Setups. Es verbindet Slurm-Ausführung, lokales Staging, temporäre Python-Umgebung, energieumhüllte Lastgeneratoren, Rückkopie von Ergebnissen und Cleanup in einem einzigen Batch-Skript.