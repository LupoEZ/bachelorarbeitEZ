---
title: "Job-Liste erstellen (Orchestrator → Slurm Jobs)"
scope: "Eigene Messkampagne (BachelorarbeitEZ)"
status: "draft"
created: 2026-04-08
---

# Job-Liste erstellen (Orchestrator → Slurm Jobs)

## Ziel
Diese Notiz beschreibt das geplante Vorgehen, um eine Messkampagne als Menge von **Slurm Jobs** zu automatisieren.

Grundidee:
- Eine **CSV-Datei** beschreibt pro Zeile genau **einen Run** (Workload inkl. Benchmark + PostgreSQL-Konfiguration).
- Ein **Orchestrator-Skript** (Python oder Bash) generiert aus jeder Zeile:
  1) eine PostgreSQL-Konfigurationsdatei (Text),
  2) eine OLTPBench-Workload-XML (aus Template).
- Danach submittet der Orchestrator **ein einziges Slurm Job-Array**, das alle Runs abarbeitet.

Dieses Vorgehen ist kompatibel mit der Workload-Definition in [BachelorarbeitEZ/postgresql-messungen/workload-auswahl-und-messverfahren.md](workload-auswahl-und-messverfahren.md) und dem Slurm-/Runner-Mental-Model in [BachelorarbeitEZ/postgresql-messungen/messungen-auf-dem-slurm-cluster.md](messungen-auf-dem-slurm-cluster.md).

Zusätzlich soll vor der „großen“ Messkampagne eine **Vorstudie (Sizing)** gemacht werden: Mit wenigen ausgewählten Workloads und kontrollierten Workload-Variationen wird gemessen, wie lange Runs in verschiedenen Größenordnungen dauern. Diese Stichprobe dient dazu, die später realistisch machbare Anzahl an Runs (und Slurm-Parameter wie Walltime und Concurrency-Limit) abzuschätzen.

## Ausgangspunkt (existierende Dateien)
- „Testrun“ Slurm-Runner (funktioniert bereits):
  - [VM-Data/testrun-files/testrun_job.sh](../../VM-Data/testrun-files/testrun_job.sh)
- Beispiel-Workload-XML (OLTPBench, TPC-C, PostgreSQL):
  - [VM-Data/testrun-files/tpcc_minimal_postgres.xml](../../VM-Data/testrun-files/tpcc_minimal_postgres.xml)
- Weitere Runner-Varianten (Prototypen):
  - [BachelorarbeitEZ/postgresql-messungen/testrun/testrun_job_without_energy.sh](testrun/testrun_job_without_energy.sh)
  - [BachelorarbeitEZ/postgresql-messungen/testrun/testrun_job_with_full_copy.sh](testrun/testrun_job_with_full_copy.sh)

Wichtige Beobachtung aus dem existierenden Runner:
- [VM-Data/testrun-files/testrun_job.sh](../../VM-Data/testrun-files/testrun_job.sh) hat aktuell den Workload als Variable hardcodiert:
  - `WORKLOAD_XML="tpcc_minimal_postgres.xml"`
- Außerdem wird eine PostgreSQL-Konfiguration aktuell inline in `postgresql.conf` geschrieben (per `cat >> ... << EOF`).

Wichtig für die nächste Iteration:
- Der bestehende Runner bleibt als „Smoke Test“-Artefakt unverändert.
- Für die eigentliche Messkampagne erstellen wir ein **neues Runner-Skript**, das inhaltlich auf dem Testrun-Runner basiert (inkl. **Full copy** und **Energiemessung**), aber klarer strukturiert ist und ausschließlich über `run_id` + das fixe Root-Layout arbeitet.

## Ziel-Layout auf der VM (fixer Root)
Ziel ist, dass auf der VM unter `/home/ez12kyso` ein Root-Verzeichnis existiert:

- `/home/ez12kyso/postgresql-measurements/`

Für **jeden Run** existiert darunter ein Ordner `<run_id>` mit folgender Struktur:

- `/home/ez12kyso/postgresql-measurements/<run_id>/util-generated/postgresql.conf`
- `/home/ez12kyso/postgresql-measurements/<run_id>/util-generated/oltpbench.xml`
- `/home/ez12kyso/postgresql-measurements/<run_id>/results/`
- `/home/ez12kyso/postgresql-measurements/<run_id>/logs/`

Optional (praktisch für Betrieb):
- `/home/ez12kyso/postgresql-measurements/bin/` (Runner/Wrapper-Skripte, z.B. `run_one.sh`, `array_wrapper.sh`)

Wichtig:
- Der Runner wird später nur noch mit `run_id` aufgerufen und findet alles über dieses Layout.
- Ergebnisse und Logs werden pro Run sauber getrennt (keine Kollisionen, einfaches Debugging).

## Schritt-für-Schritt Vorgehen

### Schritt 0) Vorstudie (Sizing): Laufzeit & Ressourcenrahmen abschätzen
Bevor eine konkrete Workload-Liste „final“ festgezurrt wird, wird eine kleine Vorstudie genutzt, um die realistische Kampagnengröße zu dimensionieren.

Ausgangspunkt für den Umfang:
- Anzahl Runs: $N = C \times W \times V$
  - `C`: Anzahl PostgreSQL-Konfigurationen (z.B. Sample-Größe; theoretisches Maximum im angenommenen FeatureModel: 840)
  - `W`: Anzahl verschiedener OLTPBench-Workloads/Benchmarks (z.B. TPC-C, YCSB, …)
  - `V`: Anzahl „marginaler“ Workload-Variationen (z.B. Skalierung/Lastparameter), die für Forschungsfrage 2 relevant sind

Motivation:
- Schon „moderate“ Werte können groß werden (Beispiele):
  - $C=100$, $W=6$, $V=1 \Rightarrow N=600$
  - $C=100$, $W=6$, $V=10 \Rightarrow N=6000$
  - $C=100$, $W=6$, $V=100 \Rightarrow N=60000$

Ansatz der Vorstudie (minimal-invasiv):
- Wähle einen kleinen Pilot-Umfang (z.B. `C_pilot` im niedrigen zweistelligen Bereich, wenige `W_pilot`).
- Variiere pro Pilotreihe **genau eine** numerische Workload-Eigenschaft (eine Achse) in mehreren Stufen, um die Sensitivität der Laufzeit zu beobachten.
  - Beispiele für Achsen (OLTPBench-abhängig): Skalierung/DB-Größe, `terminals` (Parallelität), Messdauer (`time`), `rate`/Think-Time.
- Ziel ist nicht „Signifikanz“, sondern eine belastbare Größenordnung für Laufzeit/Overhead.

Was gemessen/gespeichert werden muss (Output der Vorstudie):
- Pro Run: eine kleine Timing-Zusammenfassung (z.B. `timing_summary.json`) mit mindestens:
  - Start-/Endzeit, Gesamtzeit
  - (optional aber hilfreich) Phasenzeiten: Setup/Copy, PostgreSQL-Init/Start, OLTPBench (create/load/execute)
  - Returncodes
- Pro Run: Metadaten (z.B. `run_metadata.json`) mit `config_id`, `workload_id`, Variationsstufe, Partition/Node, relevante Pfade.

Wie daraus der Rahmen abgeschätzt wird:
- Aus den Pilot-Runs: nutze Median + hohe Quantile der Gesamtlaufzeit, um Walltime konservativ zu wählen.
- Für eine grobe Durchlaufzeitabschätzung bei Job-Arrays kann man näherungsweise rechnen:
  - Gesamt-Rechenzeit (seriell): $\sum t_i$ über alle Runs
  - Erwartete Kalenderzeit bei Concurrency-Limit $K$ (ohne Queue-Effekte): ungefähr $\frac{\sum t_i}{K}$

Diese Vorstudie erzeugt damit die Entscheidungsgrundlage, wie groß `C`, `W` und insbesondere `V` im Ressourcenrahmen realistisch gewählt werden können.

### Schritt 1) Messplan als CSV definieren (Input)
Du legst eine CSV an, die pro Zeile einen Run beschreibt.

Jede Zeile erzeugt eine eindeutige `run_id`. Konvention:

- `run_id = <config_id>__<workload_id>`

Dabei:
- `config_id` ist die ID aus dem Sampling (Konfigurationsplan).
- `workload_id` identifiziert das Workload-Szenario eindeutig und setzt sich aus `benchmark` (z.B. `tpcc`) plus den relevanten Workload-Parametern zusammen.
  - Beispiel: `tpcc_sf1_t8_time60_rate0`

Beispiel-`run_id`:
- `1__tpcc_sf1_t8_time60_rate0`

Minimaler Inhalt pro Zeile (Vorschlag):
- `benchmark` (z.B. `tpcc`, `ycsb`, ...; entspricht OLTPBench `-b`)
- `oltpbench_template_xml` (welches Template als Basis genutzt wird; initial: `tpcc_minimal_postgres.xml`)
- `oltpbench_params` (die in XML eingesetzt werden sollen; z.B. scalefactor/terminals/time/rate/weights)
- `pg_config` (die zu setzenden PostgreSQL-Parameter; z.B. `fsync=off`, `work_mem=256MB`, ...)

Hinweis:
- Die konkrete CSV-Datei (Pfad/Name) ist noch nicht festgelegt; wichtig ist der „1 Zeile = 1 Run“-Kontrakt.
- Die Workload-Parameter orientieren sich an der Workload-Definition in [BachelorarbeitEZ/postgresql-messungen/workload-auswahl-und-messverfahren.md](workload-auswahl-und-messverfahren.md).

### Schritt 2) Orchestrator-Skript liest CSV und generiert pro Run zwei Dateien
Der Orchestrator läuft offline (lokal/VM) und iteriert zeilenweise:

Pro Zeile erzeugt er einen Run-Ordner unter dem fixen Root:

- `/home/ez12kyso/postgresql-measurements/<run_id>/`

und erzeugt darin:

**(2a) PostgreSQL-Konfigurationsdatei (Text)**
- Inhalt: genau die Settings für diesen Run
- Beispielinhalt (wie im Testrun bereits genutzt):
  ```
  fsync=off
  synchronous_commit=off
  full_page_writes=off
  track_activities=off
  track_counts=off
  shared_buffers=64MB
  temp_buffers=2MB
  work_mem=256MB
  ```

- Zielpfad:
  - `/home/ez12kyso/postgresql-measurements/<run_id>/util-generated/postgresql.conf`

**(2b) OLTPBench-XML pro Run**
- Ausgangspunkt/Template: [VM-Data/testrun-files/tpcc_minimal_postgres.xml](../../VM-Data/testrun-files/tpcc_minimal_postgres.xml)
- Der Orchestrator ersetzt/parametrisiert die relevanten Stellen (z.B. `scalefactor`, `terminals`, `time`, `rate`, JDBC-URL, Credentials, ...).

- Zielpfad:
  - `/home/ez12kyso/postgresql-measurements/<run_id>/util-generated/oltpbench.xml`

Wichtig:
- Diese beiden Dateien sind die „Run-Definition“ für den Slurm-Job.
- Die Orchestrierungsidee entspricht dem Muster „Run-Definition externisieren“ (statt im Job-Skript hardcoden).
 
### Schritt 3) Neues Runner-Skript erstellen (basiert auf dem Testrun-Runner)
Statt den existierenden Runner zu verändern, wird ein **neues Runner-Skript** erstellt, das auf [VM-Data/testrun-files/testrun_job.sh](../../VM-Data/testrun-files/testrun_job.sh) basiert, aber klarer strukturiert ist und für die Kampagne gedacht ist.

Kontrakt des neuen Runners:
- Er akzeptiert beim Aufruf genau **ein Argument**:
  - Argument 1: `run_id`

Beispiel-Aufruf (konzeptionell):
```bash
sbatch <new_runner>.sh 1__tpcc_sf1_t8_time60_rate0
```

Inhaltliche Anforderungen (aus dem Testrun übernehmen):
- **Full copy** (Staging von JDK + PostgreSQL + OLTPBench-Assets auf node-lokales Scratch)
- **Energiemessung** (Wrapper um den Java/OLTPBench-Prozess) + Kopieren der Energy-Artefakte in den Run-Ordner

- Argument 1: `run_id`

Was sich im neuen Runner gegenüber dem Testrun konzeptionell ändert:
- `WORKLOAD_XML="tpcc_minimal_postgres.xml"` wird ersetzt durch: „XML aus `/home/ez12kyso/postgresql-measurements/<run_id>/util-generated/oltpbench.xml`“.
- Der Inline-Block, der `postgresql.conf` befüllt, wird ersetzt durch: „Config aus `/home/ez12kyso/postgresql-measurements/<run_id>/util-generated/postgresql.conf` übernehmen“.
- Der Runner schreibt strikt pro Run:
  - Ergebnisse nach `/home/ez12kyso/postgresql-measurements/<run_id>/results/`
  - Logs nach `/home/ez12kyso/postgresql-measurements/<run_id>/logs/`
- Zusätzlich sinnvoll (für Vorstudie + spätere Skalierung): pro Run eine Timing-Zusammenfassung (z.B. `timing_summary.json`) schreiben.

### Schritt 4) Runner nutzt `run_id` und das fixe Root-Layout
Der Runner kennt ein fixes Root-Verzeichnis und findet darüber alle Dateien für den Run:

- Root: `/home/ez12kyso/postgresql-measurements/`
- Run-Dir: `/home/ez12kyso/postgresql-measurements/<run_id>/`

Ziel:
- Der „eigentliche“ Runner bleibt einfach und bekommt als Argument nur `run_id` (gut für Debugging/Einzelruns).
- Der Runner ist robust gegenüber wechselnden Working Directories.
- Der Runner ist robust gegenüber wiederholten Runs, da Ergebnisse/Logs pro `run_id` isoliert sind.

### Schritt 5) Orchestrator submittet ein Job-Array (ein Submit für alle Runs)
Der Orchestrator submittet **ein einziges Job-Array** (statt `sbatch` pro Run).

Dazu erzeugt er zuerst eine Datei mit allen Run-IDs in stabiler Reihenfolge (eine `run_id` pro Zeile), z.B.:

- `/home/ez12kyso/postgresql-measurements/run_ids.txt`

Dann submittet er ein Array mit genau so vielen Tasks wie es Runs gibt:

```bash
N=$(wc -l < /home/ez12kyso/postgresql-measurements/run_ids.txt)

mkdir -p /home/ez12kyso/postgresql-measurements/array-logs

sbatch \
  --array=0-$((N-1))%K \
  --output=/home/ez12kyso/postgresql-measurements/array-logs/%A_%a.out \
  --error=/home/ez12kyso/postgresql-measurements/array-logs/%A_%a.err \
  <array_wrapper_script> \
  /home/ez12kyso/postgresql-measurements/run_ids.txt \
  <runner_script>
```

Dabei:
- `K` ist ein Concurrency-Limit (z.B. `K=20`), damit nicht alle Runs parallel starten.
- `%A` ist die Array-Job-ID, `%a` der Array-Index (`SLURM_ARRAY_TASK_ID`).
- `array-logs/` ist nur eine Sammelstelle für Slurm-Stdout/Stderr der Array-Tasks.

**Mapping `SLURM_ARRAY_TASK_ID → run_id` (im Array-Wrapper):**
Der Array-Wrapper bekommt als Argumente den Pfad zu `run_ids.txt` sowie den Runner und wählt die passende Zeile:

Hinweis:
- `<array_wrapper_script>` ist ein kleines Bash-Skript, das (1) die passende `run_id` anhand von `SLURM_ARRAY_TASK_ID` auswählt und (2) dann den „eigentlichen“ Runner mit genau dieser `run_id` startet.
- Dieses Wrapper-Skript kann entweder als eigene Datei vorliegen oder vom Orchestrator beim Submit automatisch erzeugt werden.

```bash
RUN_IDS_FILE="$1"
RUNNER_SCRIPT="$2"

RUN_ID=$(sed -n "$((SLURM_ARRAY_TASK_ID + 1))p" "$RUN_IDS_FILE")

bash "$RUNNER_SCRIPT" "$RUN_ID"
```

**Logging pro `run_id` (Pflicht):**
Wichtig ist, dass die „eigentlichen“ Run-Logs weiterhin in den jeweiligen Run-Ordner gehen:

- `/home/ez12kyso/postgresql-measurements/<run_id>/logs/`

Praktisch (konzeptionell) ist im Runner, direkt nach dem Ermitteln von `RUN_ID`, stdout/stderr zusätzlich in Run-Logs zu spiegeln (die Slurm-Array-Logs bleiben dann nur als Fallback):

```bash
RUN_LOG_DIR="/home/ez12kyso/postgresql-measurements/${RUN_ID}/logs"
mkdir -p "$RUN_LOG_DIR"

exec > >(tee -a "$RUN_LOG_DIR/stdout.log") \
     2> >(tee -a "$RUN_LOG_DIR/stderr.log" >&2)
```

Optional (aber praktisch):
- Der Orchestrator schreibt eine `submit_log.csv`/`submit_log.json`, die Array-Job-ID, `run_ids.txt` Pfad, `N`, `K` und Timestamp enthält.

### Schritt 6) Nach dem Queueing: Warten und Ergebnisse auswerten
Am Ende hat der Orchestrator genau **ein Job-Array** im Slurm queued.

Die Ergebnisse liegen pro Run unter:

- `/home/ez12kyso/postgresql-measurements/<run_id>/results/`

Die Logs liegen pro Run unter:

- `/home/ez12kyso/postgresql-measurements/<run_id>/logs/`

## Offene Punkte (werden als nächstes verfeinert)
Diese Notiz hält bewusst das geplante Vorgehen fest; die Details verfeinern wir danach.

Konkret als nächste Iteration:
- Namens-/Ordnerkonventionen für Logs/Results so festziehen, dass große Kampagnen übersichtlich bleiben.
- Definition, ob und wie `run_id`/`config_id`/`workload_id` in Pfaden und OLTPBench `-o` Prefix vorkommen.
- Umgang mit Wiederholungen (`rep`): durch CSV explizit oder per Runner-Loop.
- Run-Metadaten (JSON) pro Run schreiben (Zeitpunkt, Partition, Versionsstände, Pfade, Einheiten).
- Vorstudie konkretisieren: welche Workloads/Benchmarks als `W_pilot` genutzt werden und welche Variationsachsen (`V`) wie abgestuft werden.
- Timing-Output festlegen (Dateiname/Schema), damit Vorstudie und Kampagne konsistent ausgewertet werden können.

Siehe dazu auch die bereits gesammelten Fragen in [BachelorarbeitEZ/postgresql-messungen/offene-punkte.md](offene-punkte.md).
