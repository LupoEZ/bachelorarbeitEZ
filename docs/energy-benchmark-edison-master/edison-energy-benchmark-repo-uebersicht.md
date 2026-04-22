---
title: "Übersicht zum Repository energy-benchmark-edison-master"
scope: "Deskriptive Dokumentation des bereitgestellten Edison-Benchmark-Repos"
status: "draft"
created: 2026-03-13
---

# Übersicht zum Repository energy-benchmark-edison-master

## Ziel dieser Notiz
Diese Notiz beschreibt ausschließlich, was im bereitgestellten Repository `energy-benchmark-edison-master` sichtbar ist und was sich daraus direkt ableiten lässt. Sie ist bewusst unabhängig von der eigenen PostgreSQL-Messkampagne formuliert.

## Struktur des Repositories
Im sichtbaren Zustand enthält das Repository genau einen Unterordner:

- `cpu_bench_tests/`

In diesem Ordner liegen neun Skripte:

- `exec_bash.py`
- `handleSysbench.py`
- `run_benchmark.sh`
- `run_benchmark_minimal.sh`
- `slurm_bench_edison.sh`
- `submit_edison45_48.sh`
- `submit_edison5a.sh`
- `submit_edison5b.sh`
- `submit_edison7.sh`

Es ist keine README-Datei oder sonstige erklärende Metadatei im sichtbaren Repo-Ausschnitt vorhanden.

## Gesamtbild des Setups
Die Skripte bilden zusammen ein kleines Slurm-basiertes Benchmark-Setup für CPU-Lasttests auf Edison-Partitionen.

Direkt sichtbar ist folgendes Muster:

- Slurm-Jobs werden über kleine Submit-Skripte als Array-Jobs eingereicht.
- Das eigentliche Batch-Skript arbeitet mit lokalem Staging unter `/tmp/$USER/`.
- Während eines Jobs werden sowohl ein Energie-Mess-Wrapper als auch Performance-Messungen verwendet.
- Ergebnisse werden am Ende aus `/tmp/$USER/` in das Home-Verzeichnis des Users kopiert.

Das Repo ist damit eher ein ausführbares Skriptpaket als eine allgemeine Cluster-Dokumentation.

## Skripte im Überblick

Die Detailbeschreibungen sind in separate Dateien ausgelagert. Diese Übersicht dient nur noch als Einstiegspunkt und Kurzkontext.

### `slurm_bench_edison.sh`
Zentrales Batch-Skript für das eigentliche Slurm-Jobverhalten: lokales Staging unter `/tmp/$USER`, temporäres Virtualenv, Energie-Wrapper, Start der Benchmark-Teilschritte, Rückkopie der Ergebnisse ins Home-Verzeichnis.

Detailseite: `slurm-bench-edison-sh.md`

### `run_benchmark.sh`
Führt eine größere Matrix von Sysbench-CPU-Läufen aus und schreibt pro Lauf eine Datei unter `/tmp/$USER/performance/current_run_data/...`.

Detailseite: `run-benchmark-sh.md`

### `run_benchmark_minimal.sh`
Kleine Minimalvariante von `run_benchmark.sh` mit nur einem Benchmark-Unterordner und zwei Läufen, plausibel für kurze Tests oder Smoke-Runs.

Detailseite: `run-benchmark-minimal-sh.md`

### `exec_bash.py`
Generischer Python-Wrapper für Subprozess-Aufrufe, der den eigentlichen Kommandoaufruf mit einer Energie-Mess-Dekoration und festen Vor-/Nachwartezeiten umgibt.

Detailseite: `exec-bash-py.md`

### `handleSysbench.py`
Auswertungs- und Plot-Skript für Sysbench-Outputs mit Parsern für Throughput- und Latenzwerte sowie einer auf konkrete Dateinamen vorkonfigurierten Plot-Logik.

Detailseite: `handle-sysbench-py.md`

### `submit_edison5a.sh`
Submit-Skript für ein exklusives Slurm-Array auf Partition `edison5a` mit 19 Array-Elementen.

Detailseite: `submit-edison5a-sh.md`

### `submit_edison5b.sh`
Submit-Skript für ein exklusives Slurm-Array auf Partition `edison5b` mit 20 Array-Elementen.

Detailseite: `submit-edison5b-sh.md`

### `submit_edison7.sh`
Submit-Skript für ein exklusives Slurm-Array auf Partition `edison7` mit 16 Array-Elementen.

Detailseite: `submit-edison7-sh.md`

### `submit_edison45_48.sh`
Sondervariante für `edison5b` mit vier Array-Elementen und zusätzlicher `--exclude`-Liste für bestimmte Hosts.

Detailseite: `submit-edison45-48-sh.md`

## Explizit sichtbare Arbeitsweise
Aus den Skripten ergibt sich folgender Ablauf:

1. Ein Submit-Skript startet ein Slurm-Array auf einer bestimmten Edison-Partition.
2. Jedes Array-Element führt `slurm_bench_edison.sh` exklusiv aus.
3. Das Batch-Skript räumt `/tmp/$USER/` auf und richtet dort lokale Arbeitsverzeichnisse ein.
4. Ein temporäres Python-Virtualenv wird erzeugt und um ein lokales Energie-Messpaket ergänzt.
5. Hilfsskripte und Benchmark-Binaries werden aus einem Home-Verzeichnis nach `/tmp/$USER/experiment/` kopiert.
6. Zuerst werden mehrere `stress`-Läufe über `exec_bash.py` ausgeführt.
7. Danach werden Sysbench-CPU-Läufe in verschiedenen Konfigurationen ausgeführt.
8. Energie- und Performance-Ergebnisse werden von `/tmp/$USER/` in das Home-Verzeichnis kopiert.
9. Das temporäre Arbeitsverzeichnis unter `/tmp/$USER/` wird wieder gelöscht.

## Dokumentationsstruktur in diesem Ordner
Die Datei dient als Einstieg und Kurzzusammenfassung. Die Detailerläuterungen liegen in separaten Dateien pro Skript:

- `slurm-bench-edison-sh.md`
- `run-benchmark-sh.md`
- `run-benchmark-minimal-sh.md`
- `exec-bash-py.md`
- `handle-sysbench-py.md`
- `submit-edison5a-sh.md`
- `submit-edison5b-sh.md`
- `submit-edison7-sh.md`
- `submit-edison45-48-sh.md`

## Was das Repo zu Energie-Messungen explizit zeigt
Sichtbar und belastbar ist:

- Energie-Messung ist Teil des Setups.
- Die Messung ist an ein Python-Paket `swsEnergyMetering.mqttEnergy` gekoppelt.
- Ergebnisse werden offenbar in `/tmp/$USER/energy` gesammelt.
- Die Daten werden am Job-Ende nach `/home/$USER/measurements/$HOSTNAME` kopiert.

Nicht sichtbar und daher aus diesem Repo allein nicht belegbar ist:

- welche Sensorik oder Infrastruktur die Energie-Daten liefert,
- welche Einheiten oder Messfrequenzen verwendet werden,
- ob die Energie-Messung vom Slurm-Cluster selbst, von externer Hardware oder von einem separaten Dienst kommt,
- welches Dateiformat innerhalb von `/tmp/$USER/energy` geschrieben wird.

## Was das Repo zu temporären Daten explizit zeigt
Zum Umgang mit temporären Daten ist direkt sichtbar:

- Das Setup arbeitet bewusst mit lokalem Speicher unter `/tmp/$USER/`.
- Vor und nach dem Job wird `/tmp/$USER/*` gelöscht.
- Ergebnisse sollen nicht dauerhaft in `/tmp` verbleiben, sondern ins Home-Verzeichnis kopiert werden.

Direkt ableitbar:

- Lokales Staging auf Node-Scratch ist ein zentraler Teil des vorgesehenen Workflows.
- Das Skript nimmt in Kauf, den kompletten Inhalt von `/tmp/$USER/` zu löschen.

## Grenzen der Aussagekraft des Repositories
Aus dem sichtbaren Repo lassen sich einige Dinge gerade nicht belastbar ableiten:

- Es gibt keine allgemeine Beschreibung der Edison-Hardware.
- Es gibt keine README zu den Partitionen `edison5a`, `edison5b` und `edison7`.
- Es gibt keine PostgreSQL-spezifischen Skripte oder Beispiele.
- Es gibt keine Erklärung, wie das Energie-Messpaket intern funktioniert.
- Es gibt keine formale Dokumentation von Output-Schemata, Dateiformaten oder Metadaten.

## Kurzfazit
`energy-benchmark-edison-master` ist im sichtbaren Zustand ein skriptbasiertes Slurm-Benchmark-Setup für CPU-Lasttests mit lokalem Staging, Array-Jobs, exklusiver Node-Nutzung und angebundener Energie-Messung über ein extern installiertes Python-Paket. Für allgemeine Aussagen über die Edison-Infrastruktur oder für PostgreSQL-spezifische Messlogik reicht dieses Repo allein nicht aus, liefert aber ein klar erkennbares Pattern für Job-Einreichung, Nutzung von `/tmp`, Ergebnis-Rückkopie und Benchmark-Wrapping.