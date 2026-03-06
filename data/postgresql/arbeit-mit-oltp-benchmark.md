# Arbeit mit OLTPBench (PostgreSQL)

## Ziel & Einordnung
Diese Notiz bündelt (a) die bereits im Projekt dokumentierten OLTPBench-Informationen, (b) evidenzbasierte Details aus dem offiziellen OLTPBench-Repository, und (c) eine Slurm-taugliche Anleitungsskizze, wie PostgreSQL-Messläufe mit **gesampelten Konfigurationen** organisiert werden können.

**Wichtig:** Das offizielle OLTPBench-Repository ist *deprecated* und die Weiterentwicklung ist zu BenchBase umgezogen. Für die Bachelorarbeit kann OLTPBench trotzdem sinnvoll sein, wenn du (i) Kompatibilität zu bestehenden Artefakten/Workflows möchtest und (ii) die Messlogik/Outputs stabil genug sind.

Referenzen:
- Offizielles README (Deprecation + Einordnung + Docker): https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md
- Projektinterner Kontext (Warum OLTPBench, welche KPIs/Logs): `BachelorarbeitEZ/data/postgresql/workload-auswahl-und-messverfahren.md` (Abschnitt C.4)

## Status des Upstream-Projekts (Deprecation / BenchBase)
Das offizielle README weist explizit darauf hin, dass dieses Repository **deprecated** ist und Entwicklung/Wartung nach **BenchBase** verschoben wurde.

Referenz:
- https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md (Abschnitt „UPDATE 2021-08-22“)

## Was OLTPBench liefert (aus Repo + eigener Planung)
OLTPBench wird im offiziellen README als **multi-threaded load generator** beschrieben, der **variable rate** und **variable mixture load** erzeugen kann und **per-transaction-type latency and throughput logs** bereitstellt.

Referenzen:
- https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md („OLTPBenchmark is a multi-threaded load generator… variable rate… variable mixture… per-transaction-type latency and throughput logs.“)
- `BachelorarbeitEZ/data/postgresql/workload-auswahl-und-messverfahren.md` (Abschnitt C.4; Zusammenfassung der messbaren KPI-/Log-Optionen)

## Quick Start: Docker-Variante (wie im offiziellen README)
Das offizielle README beschreibt explizit:
- `docker build -t oltpbench .`
- Der Container liest die XML-Konfiguration von **STDIN**.
- Alle übrigen CLI-Parameter werden als Container-Argumente übergeben.

Beispiel (aus dem README):
```bash
docker build -t oltpbench .

cat ./config/sample_tpcc_config.xml | docker run -i oltpbench -b tpcc --create=true --load=true --execute=true -s 5 -o outputfile
```

Referenz:
- https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md (Abschnitt „Docker“)

Zusätzliche Repo-Evidenz, wie STDIN verarbeitet wird:
- `.deploy/main.sh` schreibt STDIN nach `config/docker_workload.xml` und ruft dann `./oltpbenchmark -c config/docker_workload.xml "$@"` auf.

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/.deploy/main.sh

## Workload-Definition: XML-Struktur (Phasen, Rate, Mixture, Txn-Typen)
### Minimale Struktur
Eine typische OLTPBench-Workload-Konfiguration (XML) enthält u.a.:
- Verbindungsparameter (`dbtype`, `driver`, `DBUrl`, `username`, `password`, `isolation`)
- Skalen-/Workload-Parameter (`scalefactor`, `terminals`)
- Mindestens eine Workload-Phase in `<works><work>…</work></works>`
  - pro Phase z.B. `<time>`, `<rate>`, `<weights>`
- Liste der Transaktionstypen `<transactiontypes>`

Referenz (Beispielkonfig, Schema/Elemente):
- https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/config/sample_tpcc_config.xml

### PostgreSQL-Beispiel (Template aus dem offiziellen Repo)
Im offiziellen Repo existiert ein Python-Tool, das ein PostgreSQL-Config-Template als String enthält:
- `<dbtype>postgresql</dbtype>`
- `<driver>org.postgresql.Driver</driver>`
- `<DBUrl>jdbc:postgresql://localhost:5432/tpcc</DBUrl>`

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/tools/run_mix_vs_single.py (Variable `TEMPLATE`)

Ergänzende Referenz zur JDBC-Driver-String-Konvention:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/types/DatabaseType.java (Enum-Wert `POSTGRES("org.postgresql.Driver", ...)`)

### Hinweis: „@config“-Injection-Pattern (aus Mühlbauer-Artefakt)
Im Referenz-Artefakt von Mühlbauer et al. wird die Konfiguration in die XML eingebracht, indem in der `DBUrl` ein Platzhalter `@config` ersetzt wird.

Referenzen:
- `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/h2_gen.py` (String-Replacement von `@config`)
- `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/templates/workloads_for_config/*` (XML-Templates mit `DBUrl`/Workload-Phasen/Weights)

## CLI-Flags, Output-Dateien und was du daraus ausliest
### Relevante CLI-Optionen (aus dem offiziellen Code)
Die zentrale Main-Klasse (`com.oltpbenchmark.DBWorkload`) definiert u.a.:
- `-s` / `--sample`: Bucket-/Sampling-Fenster (Sekunden) für aggregierte Output-Zeitreihen
- `-o` / `--output`: Output-File-Basename (Prefix)
- `-d` / `--directory`: Output-Basisverzeichnis (Default: `results`)
- `-t` / `--timestamp`: Timestamp-Präfix vor Output-Dateien
- `--histograms` (stdout) sowie `--json-histograms <file>`
- `--output-raw <true|false>` und `--output-samples <true|false>`

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Option-Definitionen)

### Output-Verzeichnis & Dateinamen
Im Code wird als Default-Output-Verzeichnis `results` verwendet und über `-d` überschrieben.

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Default `outputDirectory = "results"`)

#### Aggregierte Zeitreihen (`*.res`)
Wenn `-s <window_secs>` und `-o <prefix>` gesetzt sind, schreibt OLTPBench aggregierte Zeitreihen in `results/<prefix>.res`.

Der Header der CSV-Zeitreihe ist im Code definiert als:
- `time(sec), throughput(req/sec), avg_lat(ms), ... percentiles ..., max_lat(ms), tp (req/s) scaled`

Referenzen:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Erzeugung von `*.res`)
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/Results.java (Header in `writeCSV`)

Optional schreibt OLTPBench auch pro Transaktionstyp separate `*.res`-Dateien, wenn ein Output-File statt `-` genutzt wird.

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Schleife über `activeTXTypes` mit Suffix `_<txnName>.res`)

#### Raw-Latency-Log (`*.csv`)
Wenn `--output-raw` aktiv ist (Default im Code: `true`), wird eine `results/<prefix>.csv` geschrieben, die pro ausgeführter Transaktion Einträge mit absoluter Zeit enthält.

**Fallstrick (Version/Tooling):** Im selben Repository existieren Tools/Kommentare, die die „raw“-Datei als `*.raw` bezeichnen (z.B. wird in einem Tool nach einem Run `output.raw` erwartet). Der maßgebliche Output-Pfad/Extension hängt damit praktisch von der verwendeten OLTPBench-Version bzw. vom verwendeten Runner-Skript ab. Für die Pipeline daher am besten: nach dem Run das Output-Verzeichnis listen und die Datei anhand des Prefixes finden (statt fest `.raw` anzunehmen).

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Schreiben von `*.csv` via `writeAllCSVAbsoluteTiming`)
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/Results.java (`writeAllCSVAbsoluteTiming`, Header u.a. „Transaction Name“, „Start Time (microseconds)“, „Latency (microseconds)“, „Phase Id“)
- Tool, das `output.raw` erwartet: https://github.com/oltpbenchmark/oltpbench/blob/master/tools/run_mix_vs_single.py
- Kommentar, der „.raw output“ erwähnt: https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/TraceReader.java

#### Sample-Output (`*.samples`)
Wenn `--output-samples` aktiv ist, schreibt OLTPBench eine `results/<prefix>.samples`.

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Schreiben von `*.samples`)

#### (PostgreSQL) Parameter- und Metrik-Dumps (`*.params`, `*.metrics`) – wenn `uploadUrl` im XML vorhanden
OLTPBench besitzt einen `PostgresCollector`, der:
- Parameter über `SHOW ALL` sammelt
- Metriken aus einer festen Liste von `pg_stat_*` und `pg_statio_*` Views sammelt

Referenzen:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/api/collectors/PostgresCollector.java (SQL + View-Liste)
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Schreiben von `*.params`/`*.metrics` im Output-Block)

**Hinweis:** Im offiziellen Code werden `*.summary`, `*.params`, `*.metrics`, `*.expconfig` im „ResultUploader“-Block erzeugt, der aktiviert wird, sobald das XML den Key `uploadUrl` enthält (auch wenn er leer ist).

Referenz:
- https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java (Initialisierung `ResultUploader` via `xmlConfig.containsKey("uploadUrl")` + Ausgabe der Files)

## Mess-Workflow für PostgreSQL (konkret, aber ohne Cluster-Details zu „erfinden“)
Diese Abfolge ist konsistent mit:
- dem OLTPBench-„create/load/execute“-Pattern aus dem offiziellen README,
- dem Mühlbauer-Artefakt (automatisierte Runs mit `--create=true --load=true --execute=true`),
- und dem internen Messplan (Konfigurations-Sampling + spätere Slurm-Ausführung).

Referenzen:
- Offizielles Docker-Beispiel: https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md
- Mühlbauer Run-Pattern: `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/h2_gen.py`
- Sampling-/Messplan: `BachelorarbeitEZ/data/postgresql/messplan-konfigurationen.md`

### Schritt 1: Datenbank vorbereiten
- Stelle sicher, dass PostgreSQL läuft und der DB-User/DB-Name in der XML-Konfiguration korrekt sind.
- Entscheide, ob du pro Run eine frische DB nutzen willst (teurer, aber sauber) oder DB-Setup einmalig machst.

**Entscheidungspunkt (noch zu spezifizieren):** Wie genau „DB reset“ und „Konfiguration anwenden“ erfolgt, sollte in einem separaten, reproduzierbaren Skript gekapselt werden (z.B. `apply_config.sh`, `restart_db.sh`, `reset_db.sh`).

### Schritt 2: Workload-XML pro Run erzeugen
Minimal brauchst du pro Run:
- `config_id` (aus `configs.csv`)
- `workload_id` (z.B. „tpcc“, „ycsb“, …)
- `rep` (Wiederholung)
- plus ggf. Workload-Parameter (terminals, rate, time, weights, scalefactor)

Ausgabevorschlag (konsequent mit OLTPBench-CLI):
- schreibe pro Run eine Datei `workload.xml`
- setze Output-Prefix deterministisch, z.B. `-o oltp_{config_id}_{workload_id}_r{rep}`

**Vorschlag/Convention (nicht aus Quellen):** Lege pro Run ein Arbeitsverzeichnis an, z.B. `results/runs/<config_id>/<workload_id>/<rep>/` und verwende `-d` darauf.

### Schritt 3: OLTPBench ausführen
**Variante A: Einmalig Create+Load+Execute** (wie im offiziellen README und im Mühlbauer-Artefakt):
```bash
# Fatjar (Cluster-Route): Workload per -c übergeben
java -jar oltpbench-1.0-jar-with-dependencies.jar \
  -b tpcc \
  -c workload.xml \
  --create=true --load=true --execute=true \
  -s 5 \
  -d ./results \
  -o oltp_run
```

Referenzen:
- README-Docker-Beispiel: https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md
- Mühlbauer Invocation (create/load/execute): `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/h2_gen.py`

**Variante B: Execute-only** (nützlich für Wiederholungen mit gleichbleibender DB-Population):
```bash
java -jar oltpbench-1.0-jar-with-dependencies.jar \
  -b tpcc \
  -c workload.xml \
  --create=false --load=false --execute=true \
  -s 5 \
  -d ./results \
  -o oltp_run \
  --histograms
```

Referenz (execute-only Pattern):
- https://github.com/oltpbenchmark/oltpbench/blob/master/tools/run_mix_vs_single.py (Invocation in `run_test`)

### Schritt 4: Outputs einsammeln und in dein Messformat überführen
Aus deiner bisherigen Planung ist ein „Minimal Data Contract“ sinnvoll (Workload-KPI + Metadaten). Die OLTPBench-Outputs liefern dafür (mindestens):
- `*.res`: Throughput-/Latency-Zeitreihe (Buckets von `-s`)
- `*.csv`: Raw-Latency mit Transaktionstyp, Zeitstempeln, Phase
- optional `*.params`/`*.metrics` (PostgreSQL-Parameter + Stats Views)

Referenzen:
- Projektinternes KPI-/Metadaten-Schema: `BachelorarbeitEZ/data/postgresql/workload-auswahl-und-messverfahren.md` (Abschnitt C.4)
- Output-Dateien: https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java

## Slurm-Job-Skelett (Cluster-Mechanik wird später konkretisiert)
Das Ziel aus dem Messplan ist eine Matrix aus:
- `config_id × workload_id × repetition` (plus ggf. `scale`)

Referenz:
- `BachelorarbeitEZ/data/postgresql/messplan-konfigurationen.md`

### Skelett: Array-Job (ein Task = ein Run)
```bash
#!/usr/bin/env bash
#SBATCH --job-name=pg-oltpbench
#SBATCH --output=slurm-%j.out
#SBATCH --error=slurm-%j.err
#SBATCH --time=01:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --array=1-<N>

set -euo pipefail

# Inputs (VORSCHLAG: an euer Repo/Paths anpassen)
CONFIGS_CSV="configs.csv"
WORKLOAD_ID="tpcc"   # oder über sbatch --export/Job-Parameter
REP=1                 # oder ebenfalls parametrisieren

# 1) config_id + Parameterzeile auswählen
#    (Placeholder; konkrete CSV-Parsing-Logik kommt später)
CONFIG_ID="<from CONFIGS_CSV and SLURM_ARRAY_TASK_ID>"

# 2) Arbeitsverzeichnis
RUN_DIR="results/runs/${CONFIG_ID}/${WORKLOAD_ID}/${REP}"
mkdir -p "$RUN_DIR"

# 3) DB-Konfiguration anwenden / DB neu starten
#    (Placeholder: bewusst ausgelassen, bis die genaue Postgres-Mechanik festgezurrt ist)
# ./apply_postgres_config.sh "$CONFIG_ID"
# ./restart_postgres.sh

# 4) Workload-XML generieren
# ./make_workload_xml.sh --config-id "$CONFIG_ID" --workload "$WORKLOAD_ID" --out "$RUN_DIR/workload.xml"

# 5) OLTPBench run (fatjar)
java -jar "oltpbench-1.0-jar-with-dependencies.jar" \
  -b "$WORKLOAD_ID" \
  -c "$RUN_DIR/workload.xml" \
  --create=false --load=false --execute=true \
  -s 5 \
  -d "$RUN_DIR" \
  -o "oltp_${CONFIG_ID}_${WORKLOAD_ID}_r${REP}" \
  --histograms

# 6) Optional: Postprocessing in measurements.csv
# ./parse_results.sh "$RUN_DIR" >> measurements.csv
```

Referenzen (warum diese Flags/Files):
- Docker STDIN-Konzept (Upstream; optional für lokale Tests): https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md
- Output directory default + `-d` Option: https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java

## Offene Punkte / Entscheidungspunkte (bewusst als TODO markiert)
- **PostgreSQL-Konfiguration anwenden:** konkreter Mechanismus + Logging (im Repo/Obsidian aktuell nicht spezifiziert).
- **DB Reset/Initialzustand:** pro Run vs einmalig; muss zur Validität der RQs passen.
- **Parser/ETL:** Konkrete Extraktion aus `*.res`/`*.csv` in das geplante `measurements.csv`-Schema.

Referenz für den „später via Slurm“ Ansatz:
- `BachelorarbeitEZ/data/postgresql/messplan-konfigurationen.md`

---

## Referenzen (kompakt)
### Projektintern
- `BachelorarbeitEZ/data/postgresql/workload-auswahl-und-messverfahren.md`
- `BachelorarbeitEZ/data/postgresql/messplan-konfigurationen.md`
- `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/h2_gen.py`
- `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/templates/workloads_for_config/`

### Offizielles OLTPBench-Repository (Upstream)
- README (Deprecation, Docker, Einordnung): https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/README.md
- Docker STDIN Entry: https://github.com/oltpbenchmark/oltpbench/blob/master/.deploy/main.sh
- Sample config XML: https://raw.githubusercontent.com/oltpbenchmark/oltpbench/master/config/sample_tpcc_config.xml
- PostgreSQL XML-Template (tool): https://github.com/oltpbenchmark/oltpbench/blob/master/tools/run_mix_vs_single.py
- CLI + Output-Logik: https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/DBWorkload.java
- Output-Formate (CSV Header etc.): https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/Results.java
- Postgres Driver String: https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/types/DatabaseType.java
- Postgres Collector (Parameter/Metriken): https://github.com/oltpbenchmark/oltpbench/blob/master/src/com/oltpbenchmark/api/collectors/PostgresCollector.java
