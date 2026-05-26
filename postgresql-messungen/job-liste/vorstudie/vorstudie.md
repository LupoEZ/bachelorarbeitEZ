---
title: "Vorstudie (Schritt 0): Laufzeit-Sizing & Pilotkampagne"
scope: "Job-Liste / Slurm-Messungen (BachelorarbeitEZ)"
status: "draft"
created: 2026-04-24
---

# Vorstudie (Schritt 0): Laufzeit-Sizing & Pilotkampagne

## Ziel
Bevor die vollständige Messkampagne (mit finalem Messplan/CSV und großer Run-Anzahl) gestartet wird, soll eine **Vorstudie** durchgeführt werden, um empirisch abzuschätzen:

- wie lange OLTPBench-Runs unterschiedlicher Größenordnung dauern,
- wie stark verschiedene Workloads und **Workload-Variationen** die Laufzeit beeinflussen,
- welche Größenordnungen für die spätere Kampagne realistisch sind (Walltime, Concurrency-Limit, Gesamtumfang).

Damit kannst du den späteren Umfang besser dimensionieren:

- Anzahl Runs: $N = C \times W \times V$
  - `C`: Anzahl PostgreSQL-Konfigurationen
  - `W`: Anzahl verschiedener Workloads/Benchmarks
  - `V`: Anzahl Workload-Variationen (z.B. „Leiter“ für RQ2)

Wichtig: In der Vorstudie geht es **nicht** um Vergleichbarkeit von Konfigurationen zwischen Workloads, sondern primär um eine **Stichprobe der Laufzeiten**.

## Ausgangslage (was bereits existiert)
- Automations-Plan (Job-Liste → Orchestrator → Array-Jobs): [job-liste-erstellen.md](job-liste-erstellen.md)
- Funktionierender Smoke-Test Runner (Full copy + Energiemessung): [VM-Data/testrun-files/testrun_job.sh](../../../VM-Data/testrun-files/testrun_job.sh)
- Timing-Vergleich (Full copy vs selective copy) als Vorlage für Laufzeitmessung:
  - Full copy: [BachelorarbeitEZ/postgresql-messungen/testrun/testrun_job_with_full_copy.sh](../testrun/testrun_job_with_full_copy.sh)
  - Selective copy: [BachelorarbeitEZ/postgresql-messungen/testrun/testrun_job_without_energy.sh](../testrun/testrun_job_without_energy.sh)
- Sampling-Generator (Distance-based + Random Sampling) für PostgreSQL-Konfigurationen:
  - Entry point: [BachelorarbeitEZ/postgresql-messungen/Sampling/generator-code/generate_postgresql_configs.py](../Sampling/generator-code/generate_postgresql_configs.py)
  - Config: [BachelorarbeitEZ/postgresql-messungen/Sampling/sampling-config.json](../Sampling/sampling-config.json)
  - Output (Beispiel): [BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/configs.csv](../Sampling/samplings/configs.csv)
- OLTPBench-Kontext/Notizen: [BachelorarbeitEZ/postgresql-messungen/arbeit-mit-oltp-benchmark.md](../arbeit-mit-oltp-benchmark.md)

## Vorüberlegung (explizit)
### Warum die Vorstudie nötig ist
Schon moderate Werte können sehr große Kampagnen erzeugen (Beispiele):

- $C=100$, $W=6$, $V=1 \Rightarrow N=600$
- $C=100$, $W=6$, $V=10 \Rightarrow N=6000$
- $C=100$, $W=6$, $V=100 \Rightarrow N=60000$

Für RQ2 ist besonders `V` kritisch (Workload-Variationen mit „marginalen“ Unterschieden). Ohne Laufzeit-Stichprobe ist unklar, ob $V=10$ oder $V=100$ praktisch bezahlbar ist.

### Was die Vorstudie **nicht** leisten soll
- Keine Aussage über „beste“ Konfigurationen.
- Keine direkte Vergleichsstudie zwischen Workloads.
- Keine finale Auswahl von $W$ oder $V$.

### Was die Vorstudie **leisten** soll
- Verteilung der Laufzeiten (z.B. Median + hohe Quantile) für realistische Workload-Größen.
- Praktische Parameter für spätere Slurm-Arrays (Walltime, Concurrency-Limit `%K`).
- Grobe Abschätzung der Kalenderzeit für $N$ Runs (ohne Queue-Effekte): ungefähr $\frac{\sum t_i}{K}$.

## Schritt-für-Schritt Plan

### 0.1 Workloads für OLTPBench identifizieren (Workload-Katalog)
Ziel: Eine **überschaubare Menge** an Benchmarks/Workloads finden, die (a) in OLTPBench vorhanden sind und (b) sich gut als Pilot eignen.

Details zur Bedeutung von „Workload“ in OLTPBench (Modul + XML + Phasen `create/load/execute`), ein Quellenabgleich der verfügbaren Benchmarks (README/Wiki/Plugin-Registry/Mühlbauer) sowie eine pragmatische „für PostgreSQL nutzbar“-Auswahl inklusive Einzeiler stehen in:

- [BachelorarbeitEZ/postgresql-messungen/OLTP-Bench Workloads.md](../OLTP-Bench%20Workloads.md)

Ergebnis dieser Teilaufgabe:
- Eine kleine Liste `W_pilot` (z.B. 2–4 Benchmarks), die du im Pilot wirklich laufen lässt.
- Pro Benchmark mindestens ein Template-XML (Startpunkt) + definierte Parameter, die du variieren willst.
- Zwischenergebnis für die Vorstudie: Wir starten mit `smallbank`, `ycsb`, `tpcc`, `voter` und `noop`.

### 0.2 Pilot-Konfigurationen sampeln (C_pilot erzeugen)
Ziel: Eine Menge an PostgreSQL-Konfigurationen erzeugen (z.B. „~100 Konfigurationen“), aus der du für Pilotläufe zufällig ziehst.

Vorgehen:
- Sampling läuft offline (VM/lokal), nicht auf Compute-Nodes.
- Nutze:
  - Generator: [BachelorarbeitEZ/postgresql-messungen/Sampling/generator-code/generate_postgresql_configs.py](../Sampling/generator-code/generate_postgresql_configs.py)
  - Config: [BachelorarbeitEZ/postgresql-messungen/Sampling/sampling-config.json](../Sampling/sampling-config.json)

Hinweis (praktisch für „genau ~100“):
- In `sampling-config.json` existiert `limit_final_configs`. Für die Vorstudie kann man das nutzen, um die final exportierte CSV auf eine handhabbare Größe zu begrenzen.

Ergebnis dieser Teilaufgabe:
- `configs.csv` + `configs.meta.json` für Reproduzierbarkeit.
- Festgelegte Strategie, wie du für einzelne Pilot-Runs zufällig `config_id`s auswählst.

### 0.3 Workload-Variationen definieren (V-Achsen festlegen)
Ziel: Für RQ2-relevante Variation eine **Workload-Leiter** definieren, aber zunächst nur wenige Stufen laufen lassen.

Vorgehen:
- Pro Benchmark wählst du zunächst genau **eine** Variation-Achse, z.B.:
  - Daten-/Skalierungsachse (`scalefactor`)
  - Concurrency (`terminals`)
  - Messdauer (`time`)
  - Rate (`rate`)
- Definiere diskrete Stufen (klein anfangen, dann ggf. erweitern), z.B. `V_pilot = 3..8` Stufen.

Schritt-für-Schritt (praktisch):
- (1) Lege pro Benchmark ein **Baseline-Template-XML** fest und friere alle nicht-variierten Parameter ein.
- (2) Definiere pro Benchmark genau **eine** `var_axis` (für RQ2 bevorzugt fein-granular: `terminals`, `rate`, `active_terminals`, ggf. `weights`).
- (3) Lege `levels` fest:
  - RQ1 (grobe Unterschiede): größere Sprünge (z.B. `terminals`: 1→8→32, `rate`: 1000→5000→unlimited).
  - RQ2 (kleine Abstände): kleine Schritte (z.B. `terminals`: +1, `rate`: +50/+100, `weights`: ±1 bei konstantem Gesamtsummen-Niveau).
- (4) Stelle sicher, dass die Variation „lokal“ bleibt: pro Run wird **nur diese eine Zahl** (oder ein eng gekoppeltes Set wie ein Weight-Paar) verändert.
- (5) Weise jedem Run eine eindeutige Workload-ID zu, z.B. `workload_id = (benchmark, var_axis, var_level)`.
- (6) Logge reproduzierbar in `run_metadata.json`: mindestens `benchmark`, `var_axis`, `var_level` (und falls relevant `weights`/`weights_id`).

Pragmatische Empfehlung (für `W_pilot`):
- `smallbank`, `ycsb`: für RQ2 gut geeignet sind `rate` oder `terminals` (sehr fein). `scalefactor` kann ebenfalls genutzt werden, ist aber benchmark-spezifisch und wird typischerweise gerundet.
- `tpcc`: für RQ2 eher `terminals`/`rate` (da `scalefactor` Warehouses effektiv grobgranular macht und an `terminals` gekoppelt ist).
- `voter`: für RQ2 eher `terminals`/`rate`.
- `noop`: als Harness-Smoke-Test v.a. `rate`/`terminals`/`time`.

Ergebnis dieser Teilaufgabe:
- Eine kleine Tabelle/Notiz, die für jede Pilotreihe festlegt: `(benchmark, var_axis, levels)`.

### 0.4 Minimale Infrastruktur aus job-liste-erstellen für den Pilot bauen
Ziel: Schon für die Vorstudie die spätere Automations-Architektur nutzen, damit Pilot-Code wiederverwendbar ist.

Dafür brauchst du bereits (aus dem Plan in [job-liste-erstellen.md](job-liste-erstellen.md)):
- Fixes VM-Root-Layout pro Run:
  - `/home/ez12kyso/postgresql-measurements/results/<run_id>/util-generated/`
  - `/home/ez12kyso/postgresql-measurements/results/<run_id>/results/`
  - `/home/ez12kyso/postgresql-measurements/results/<run_id>/logs/`
- Orchestrator (mindestens):
  - liest einen Pilot-Messplan,
  - erzeugt pro Run `util-generated/postgresql.conf`,
  - erzeugt `run_ids.txt` in stabiler Reihenfolge,
  - submittet ein Slurm Job-Array (ein Submit für alle Runs).
- Neuer Runner (für Kampagne gedacht, aber schon im Pilot genutzt):
  - basiert auf dem Smoke-Test Runner [VM-Data/testrun-files/testrun_job.sh](../../../VM-Data/testrun-files/testrun_job.sh)
  - akzeptiert nur `run_id`
  - enthält Full copy + Energiemessung
  - schreibt pro Run Timing- und Metadaten-Artefakte.

#### Orchestrator: Aufruf & Flags (Vorstudie)
Der Orchestrator für die Vorstudie ist:
- [BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/orchestrate_vorstudie.py](orchestrate_vorstudie.py)

Erwartungen (VM):
- Python ist verfügbar als `python3`.
- `sbatch` ist im `PATH` (für echtes Submitting).

Wichtig (Vorstudie):
- Die OLTPBench-XML wird **nicht** pro Run generiert.
- Der Runner soll aus `run_id = <config_id>__<workload_id>` den `workload_id` extrahieren und darüber das passende Template `${workload_id}.xml` aus einem Templates-Ordner auswählen.

**Beispiele**

Dry-Run (Dateien erzeugen, aber kein `sbatch`):
```bash
python3 orchestrate_vorstudie.py \
  --messplan messplan_vorstudie.csv \
  --runner-script /home/ez12kyso/testing/postgresql-measurements/bin/run_one.sh \
  --dry-run
```

Echter Submit als Job-Array (Concurrency-Limit `%3` via Default):
```bash
python3 orchestrate_vorstudie.py \
  --messplan messplan_vorstudie.csv \
  --runner-script /home/ez12kyso/testing/postgresql-measurements/bin/run_one.sh
```

Hinweis (wichtig): Auf dem Cluster gibt es keine Default-Partition. Daher muss beim Submit eine Partition angegeben werden, z.B.:
```bash
python3 orchestrate_vorstudie.py \
  --messplan messplan_vorstudie.csv \
  --root /home/ez12kyso/testing/postgresql-measurements \
  --runner-script /home/ez12kyso/testing/postgresql-measurements/run_one.sh \
  --concurrency 5 \
  --sbatch-option=--partition=edison5a
```

**Flags / Argumente**
- `--runner-script PATH` (Pflicht): Runner-Skript, das pro Task als `bash <runner> <run_id>` aufgerufen wird.
- `--messplan PATH` (optional): Pfad zur Messplan-CSV (Default: `messplan_vorstudie.csv` im selben Ordner).
- `--root PATH` (optional): Root, unter dem `<run_id>/...` erzeugt wird (Default: `$HOME/postgresql-measurements`).
- `--concurrency N` (optional): `%N` Concurrency-Limit für das Job-Array (Default: `3`).
- `--sbatch-option OPT` (optional, wiederholbar): Zusätzliche `sbatch`-Optionen, z.B. `--sbatch-option=--partition=edison5a`.
- `--dry-run` (optional): Erzeugt Dateien, ruft aber kein `sbatch` auf.

**Erzeugte Dateien/Ordner**
- Unter `--root`:
  - `run_ids.txt` (eine `run_id` pro Zeile, stabile Reihenfolge)
  - `array_wrapper.sh` (Wrapper für `SLURM_ARRAY_TASK_ID → run_id`)
  - `submit_meta.json` (Submit-Metadaten und das verwendete `sbatch`-Kommando)
- Unter `--root/results/`:
  - `array-logs/` (Slurm stdout/stderr für das Job-Array)
- Pro Run (unter `--root/results/<run_id>/`):
  - `util-generated/postgresql.conf`
  - `results/` (Platzhalter für Runner-Outputs)
  - `logs/` (Platzhalter für Runner-Logs)

### 0.5 Pilot als Slurm Job-Array ausführen
Ziel: Viele Pilot-Runs automatisch queue’n, aber mit begrenzter Parallelität.

Vorgehen:
- Verwende Job-Array-Mechanik (siehe Schritt 5 in [job-liste-erstellen.md](job-liste-erstellen.md)).
- Nutze ein Concurrency-Limit `%K` und konservative Walltime basierend auf frühen Pilot-Erfahrungen.

Ergebnis:
- Pro `run_id` liegen Outputs getrennt im Ziel-Layout.

### 0.6 Ergebnisse der Vorstudie auswerten (Sizing-Entscheidung)
Ziel: Mit den Pilotdaten entscheiden, welche Größenordnungen später realistisch sind.

Minimaler Output-Kontrakt für die Vorstudie:
- `timing_summary.json` pro Run
- `run_metadata.json` pro Run

Empfohlene (minimale) Felder für `timing_summary.json` (anlehnbar an die funktionierenden Testrun-Varianten):
- `script_variant` (z.B. `full_copy_energy`)
- `copy_duration_sec`
- `benchmark_duration_sec`
- `total_duration_sec`
- `java_rc`, `pgstop_rc`

Empfohlene (minimale) Felder für `run_metadata.json`:
- `run_id`, `config_id`, `benchmark`, `workload_id`
- Variation: `var_axis`, `var_level`
- `rep`
- `node`, `partition`, `job_id` (soweit über Slurm verfügbar)
- Pfade: `run_root`, `results_dir`, `logs_dir`

Ergebnis dieser Teilaufgabe:
- Eine kleine Tabelle/CSV (oder Markdown-Summary), die pro (benchmark, var_level) die Laufzeit-Statistiken (Median/Quantile) enthält.
- Entscheidungsvorlage für die spätere Kampagne: sinnvolle Bereiche für `C`, `W`, `V` + Slurm-Parameter (Walltime, `%K`).

## Wiederverwendung (Pilot → Kampagne)
Der zentrale Zweck des Vorgehens ist Wiederverwendung:

- Orchestrator + Runner + Layout bleiben gleich.
- Nur der Messplan (die CSV bzw. die Run-Liste) ändert sich:
  - Vorstudie: wenige Konfigurationen, breite Workload-Abdeckung, Variation zur Laufzeitabschätzung.
  - Kampagne: strukturierter Messplan gemäß Forschungsfragen (RQ1/RQ2), mit kontrollierter Leiter und reproduzierbarer Zuordnung.
