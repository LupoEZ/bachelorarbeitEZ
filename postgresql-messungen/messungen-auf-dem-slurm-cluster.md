---
title: "Messungen mit OLTPBench auf dem Slurm-Cluster (PostgreSQL)"
scope: "Eigene Messkampagne (BachelorarbeitEZ)"
status: "draft"
created: 2026-03-04
---

# Messungen mit OLTPBench auf dem Slurm-Cluster (PostgreSQL)

## Ziel dieser Notiz
Diese Notiz erklärt **konkret und einsteigerfreundlich**, wie du die geplanten PostgreSQL‑Messungen (Konfiguration × Workload × Wiederholung) als **Slurm Jobs** auf dem Uni‑Cluster durchführen kannst.

Sie kombiniert:
- den **Kontrakt** aus dem Sampling‑Plan (Sampling findet *offline* statt; Ergebnis ist `configs.csv` + `configs.meta.json`),
- eure **OLTPBench‑Erkenntnisse** (Flags, Outputs) und die Workload‑Definition (RQ1/RQ2),
- die Cluster‑Aussagen deines Betreuers (Slurm, Python 3.10.1, Partitionen `edison5a`, `edison5b`, `edison7`),
- und das **Orchestrations‑Pattern** aus Mühlbauer et al. (Tasklisten, Staging nach `/tmp`, pro Workload ein Job).

Wichtig:
- Diese Notiz beschreibt die Messausführung „von außen“ (Slurm + Runner). **Wie genau PostgreSQL pro Konfiguration konfiguriert und gestartet wird**, hängt von eurem konkreten Setup ab (System‑PostgreSQL? eigener Build? eigener Datadir pro Job?). Das wird daher als klarer, kapselbarer Baustein beschrieben.

Aktueller Entscheidungsstand:
- Standard-Messscope ist `create + load + execute`.
- Der PostgreSQL-Pfad wird als explizite Entscheidung modelliert:
  - Pfad A: Reconfigure/Reload/Restart auf bestehender Instanz,
  - Pfad B: frische Instanz pro Task.

---

## Prämissen (aus euren Projekt-Dokus)

### P1) Sampling ist offline
- Sampling läuft **nicht** auf dem Cluster, sondern offline (lokal oder auf der VM).
- Output‑Artefakte:
  - `BachelorarbeitEZ/data/postgresql/configs.csv`
  - `BachelorarbeitEZ/data/postgresql/configs.meta.json`
Siehe: `BachelorarbeitEZ/data/postgresql/messplan-konfigurationen.md` und `.../splconqueror-nutzung.md`.

### P2) Workloads sind OLTPBench-XMLs
- Ein Workload ist ein **OLTPBench‑Szenario**, beschrieben durch ein XML (DB‑Connect, Phasen, Rate/Mix, Skalierung, Concurrency, Isolation, …).
- Für RQ1 nutzt du **mehrere Benchmarks** (als Start: analog Mühlbauer/H2: `smallbank`, `ycsb`, `tpcc`, `voter`).
- Für RQ2 nutzt du **„Numerische Leitern“**: ein Workload‑Parameter wird graduell variiert (z.B. `scalefactor`, `terminals`, `rate`, ggf. Benchmark-spezifische Skalenparameter).

Siehe: `BachelorarbeitEZ/data/postgresql/workload-auswahl-und-messverfahren.md`.

### P3) Ausführung pro Run: `create + load + execute`
Für die Kampagne wird analog zum Mühlbauer‑Pattern gefahren:
- `--create=true --load=true --execute=true`

Das ist teurer, aber methodisch sauber und entspricht dem aktuell festgelegten Scope.

---

## Minimaler „Mental Model“ für Slurm
Slurm ist ein Workload Manager. Du schreibst ein Batch‑Skript (eine Datei), sagst Slurm „bitte starte das mit X CPUs, Y RAM, Z Zeit“ und reichst es ein.

Wichtige Kommandos:
- `sbatch job.sbatch` → Job einreichen
- `squeue -u $USER` → laufende/wartende Jobs ansehen
- `scancel <jobid>` → Job abbrechen

Wichtige Batch‑Direktiven im Skript:
- `#SBATCH --partition=edison5a` (oder `edison5b`, `edison7`)
- `#SBATCH --time=HH:MM:SS`
- `#SBATCH --cpus-per-task=<n>`
- `#SBATCH --mem=<n>G`
- `#SBATCH --output=...` / `--error=...` (Logfiles)

Wie du `#SBATCH --time=HH:MM:SS` verstehen kannst:
- Das ist ein **Zeitlimit (Wall-Clock)**: dein Job darf maximal so lange laufen.
- Wenn der Job **früher fertig ist**, endet er sofort und **gibt CPU/RAM/Node wieder frei**.
- Wenn der Job **länger läuft**, wird er (je nach Cluster-Policy) typischerweise **beendet** (Timeout). Deshalb: Outputs/Logs so schreiben, dass du auch bei Abbruch noch Diagnose/Teilergebnisse hast.

Warum Partitionen wichtig sind:
- Dein Betreuer schreibt, dass es **3 Slurm-Cluster** gibt (`edison5a`, `edison5b`, `edison7`).
- Innerhalb jeder Partition ist die Hardware identisch, aber zwischen Partitionen kann sie sich unterscheiden.
- Für faire Vergleiche ist es sinnvoll, möglichst konsistent in einer Partition zu messen (oder Partition in Metadaten zu loggen).

---

## Empfohlene Orchestrierung (inspiriert von Mühlbauer)

### Idee: Zwei Stufen
1) **Offline**: Taskliste erzeugen (welche Runs sollen gemacht werden?)
2) **Cluster**: Slurm‑Jobs starten, die diese Taskliste abarbeiten

Warum diese Trennung sinnvoll ist:
- Du kannst die gesamte Messkampagne (Matrix aus `config_id × workload_id × rep`) **vorher deterministisch festschreiben**.
- Der Cluster macht dann nur „abarbeiten + loggen + Artefakte schreiben“.

Ergänzung aus dem Edison-Skriptpattern:
- pro Task nach Möglichkeit in lokalem Scratch (`$SLURM_TMPDIR` oder `/tmp/$USER/<run-id>`) arbeiten,
- Ergebnisartefakte am Ende in persistenten Speicher zurückkopieren,
- Cleanup nur im run-spezifischen Arbeitsordner durchführen.

### Was ist ein „Task“?
Ein Task ist eine konkrete Messung, z.B.
- `config_id=42`, `workload_id=tpcc-8`, `rep=3`.

In Mühlbauer‑Artefakten sieht man genau diese Idee: generator erzeugt `tasks_*.txt` und Slurm‑Wrapper arbeitet diese ab.

---

## Artefakt-Ordnerstruktur (praktisch für Slurm)
Für Slurm ist wichtig: keine interaktiven Schritte, keine hardcodierten User‑Pfade, und klare Output‑Ordner.

Konkrete, einfache Convention (Vorschlag):
- `BachelorarbeitEZ/results/postgresql/`
  - `runs/<workload_id>/<config_id>/rep_<k>/` (OLTPBench Outputs + Logs)
  - `metadata/<workload_id>/<config_id>/rep_<k>/run_metadata.json`
  - optional: später `measurements.csv` (aggregierter Contract)

Warum pro Run ein eigenes Verzeichnis:
- OLTPBench schreibt mehrere Dateien pro Run (`.res`, `.csv`, …). Das lässt sich so ohne Kollisionen ablegen.

---

## OLTPBench: Build, Run, Flags, Outputs

### Warum „selbst bauen“?
- Du gehst davon aus, dass du auf der VM (oder lokal) alles selbst bauen/packen musst.
- Auf HPC/Slurm ist Docker häufig nicht erlaubt oder unpraktisch; ein fat‑jar ist robuster.

### Build (Maven) → „jar-with-dependencies“
Aus dem Upstream‑`pom.xml` ist erkennbar, dass OLTPBench als JAR gebaut wird und der Assembly‑Plugin ein **executable JAR mit Dependencies** erzeugt (Main Class: `com.oltpbenchmark.DBWorkload`).

Beispielablauf (auf VM oder lokal; danach auf Cluster kopieren):
1) Repo holen:
   - `git clone https://github.com/oltpbenchmark/oltpbench.git`
2) Bauen:
   - `mvn -DskipTests package`
3) Ergebnis (typisch):
   - `target/oltpbench-1.0-jar-with-dependencies.jar`

Hinweis: Das Repo ist deprecated (BenchBase ist der Nachfolger). Für die Bachelorarbeit ist OLTPBench trotzdem ok, solange du Version/Commit mitschreibst.

### Basis-Run (ohne Docker)
Ein OLTPBench‑Run hat im Kern:
- `-b <benchmark>`: welches Benchmark‑Modul (z.B. `tpcc`, `ycsb`, `smallbank`, `voter`)
- `-c <workload.xml>`: Workload‑Konfiguration als XML
- `--create/--load/--execute`: welche Phasen laufen

Beispiel:
```bash
java -jar oltpbench-1.0-jar-with-dependencies.jar \
  -b tpcc \
  -c ./workloads/tpcc-8.xml \
  --create=true --load=true --execute=true \
  -s 5 \
  -d ./results \
  -o oltp_tpcc8_cfg42_rep1
```

### Wichtige Klarstellung: OLTPBench startet PostgreSQL nicht
OLTPBench ist ein **Load Generator** und verbindet sich per JDBC zu einer Datenbank.

Das bedeutet:
- Du brauchst **immer eine laufende PostgreSQL-Instanz**, zu der die JDBC‑URL aus dem Workload‑XML verbindet.
- `--create=true` und `--load=true` heißen: OLTPBench erstellt Schema und lädt Daten **in diese bereits laufende Instanz**.
- OLTPBench übernimmt **nicht** Aufgaben wie `initdb`, `postgres` starten, Ports managen oder Datadirs löschen.

Praktische Konsequenz für deine Messkampagne:
- Für „clean state pro Run“ musst du die PostgreSQL‑Instanz (oder zumindest deren Datadir/DB) pro Task sauber kapseln (siehe nächste Sektion).

### Was bedeuten die wichtigsten Flags?
- `-b tpcc` / `-b ycsb` / ...
  - Auswahl des Benchmark-Typs; der Benchmark bestimmt, welche Tabellen/Transaktionen existieren.
- `-c <file.xml>`
  - Workload‑Definition (DB‑URL, User/Pass, Terminals, Phasen, Rate, Weights, …).
- `--create=true`
  - Schema anlegen (Tabellen etc.).
- `--load=true`
  - Daten befüllen (Initialpopulation für Skalierung).
- `--execute=true`
  - Workload ausführen (das ist typischerweise der „interessante“ Messanteil).
- `-s 5`
  - Aggregationsfenster in Sekunden für die `.res`‑Zeitreihe.
- `-d <dir>`
  - Output‑Directory (Default wäre `results`).
- `-o <prefix>`
  - Prefix/Basename für Output‑Dateien.
- `--output-raw <true|false>`
  - Raw‑Latency‑Log aktivieren/deaktivieren.
- `--output-samples <true|false>`
  - Sample‑File aktivieren/deaktivieren.
- `--histograms` / `--json-histograms <file>`
  - Histogramme ausgeben (stdout bzw. JSON‑File).

### Welche Output-Dateien entstehen typischerweise?
(Details sind in eurer Notiz `arbeit-mit-oltp-benchmark.md` zusammengetragen.)

- `<prefix>.res`
  - aggregierte Zeitreihe: throughput/latency/percentiles pro `-s`‑Bucket.
- `<prefix>.csv`
  - „raw“: pro Transaktion ein Eintrag (Startzeit, Latenz, Transaction Name, Phase).
  - Fallstrick: teils wird in Tools von `.raw` gesprochen; robust ist, anhand des Prefixes zu suchen.
- `<prefix>.samples` (optional)
- `<prefix>.summary`, `<prefix>.params`, `<prefix>.metrics`, `<prefix>.expconfig`
  - können entstehen, wenn im XML ein `uploadUrl`‑Key vorhanden ist (auch leer). Für PostgreSQL sind `.params/.metrics` interessant.

---

## PostgreSQL „pro Konfiguration“ anwenden: empfohlene Kapsel
Damit die Slurm-Jobs sauber bleiben, ist die wichtigste Designregel:

> Jeder Run muss (a) eine definierte Postgres‑Instanz haben, (b) die Konfiguration reproduzierbar anwenden, und (c) sauber starten/stoppen.

### Entscheidungsbaum: Reconfigure-Pfad vs. frische Instanz
Vor Implementierung wird pro Konfigurationsparameter geprüft, wie er wirksam wird:

1. Ist die Änderung per Reload/Restart auf einer bestehenden Instanz reproduzierbar und korrekt anwendbar?
2. Falls nein oder unsicher: frische Instanz pro Task (`initdb` + Start + Run + Stop).

Konsequenz:
- Der gewählte Pfad (`reuse_instance` vs `fresh_instance`) wird pro Run in `run_metadata.json` protokolliert.
- Bei gemischten Parametern gilt der strengere Pfad (frische Instanz), um Inkonsistenzen zu vermeiden.

### Wo passiert das im Slurm-Template?
Im Template unter „Beispiel: Slurm‑Skript (Job pro Workload)“ ist der richtige Ort genau hier:

1) **Direkt nach dem Einlesen** von `config_id`/`workload_id`/`rep` aus der Taskliste
2) **Vor** dem `java -jar ...` OLTPBench‑Aufruf
3) Direkt danach: **Stop/Cleanup**, bevor der nächste Task kommt

In deinem Template sind das die beiden TODO‑Blöcke:
- `# TODO (entscheidend): Postgres pro Konfiguration starten`
- `# TODO: Postgres stoppen`

Damit ist die Verantwortlichkeit sauber getrennt:
- Task‑Loop orchestriert nur: „Task holen → Instanz starten → OLTPBench → stoppen → Metadaten“.
- Die Details (initdb, Ports, config mapping) kapselst du in ein eigenes (Shell‑ oder Python‑)Hilfsskript.

### Was ist pro Task minimal notwendig? (Variante A: isolierte Instanz)
Die folgenden Schritte sind die „kleinste vollständige“ Kette, um einen Task sauber laufen zu lassen:

1) **Konfiguration laden (aus `configs.csv`)**
   - `config_id` → Zeile in `configs.csv` auswählen.
   - Aus Spalten ein Mapping `option_name -> value` machen.

2) **PostgreSQL-Instanz provisionieren**
   - frischen Datadir anlegen (ideal in `$SLURM_TMPDIR` oder `/tmp/...`):
     - `initdb -D <datadir> ...`
   - Konfiguration anwenden:
     - entweder `postgresql.conf` im Datadir schreiben/patchen, oder
     - beim Start `postgres -c key=value -c key2=value2 ...` nutzen.
   - Instanz starten auf eindeutigem Port:
     - Port deterministisch aus Job/Task ableiten, um Kollisionen zu vermeiden.
   - (falls nötig) DB/User anlegen:
     - `createdb`, `createuser` oder SQL via `psql`.

3) **Workload-XML an die Instanz binden**
   - JDBC URL muss auf deine Instanz zeigen:
     - `jdbc:postgresql://127.0.0.1:<port>/<dbname>`
   - Credentials (User/Pass) müssen passen.
   - In der Praxis gibt es zwei gängige Wege:
     - (a) Workload‑XML pro Task aus einem Template generieren (Platzhalter für Port/DB/Config), oder
     - (b) du benutzt pro Task einen eigenen DB‑Port/DB‑Name, aber ein statisches XML.

4) **OLTPBench ausführen**
   - `--create=true --load=true --execute=true`
   - Output in ein run‑spezifisches Verzeichnis schreiben (`-d`, `-o`).

5) **Stop/Cleanup**
   - `pg_ctl stop` (oder Prozess beenden)
  - nur run-spezifischen Datadir/Arbeitsordner löschen (kein pauschales Löschen von `/tmp/$USER/*`)

Warum das trotz Overhead sinnvoll ist:
- Du minimierst versteckte Zustände (Caches, Reste von vorherigen Runs, „wer hat die DB gerade umkonfiguriert?“).
- Du kannst Jobs leichter parallelisieren (keine Shared‑Instanz zwischen Tasks).

### Wie war das bei Mühlbauer/H2 (warum wirkt das dort „einfacher“)?
Aus euren Artefakt‑Notizen ist für H2 sichtbar:
- pro Konfiguration wird ein JDBC‑URL‑Suffix aus Optionen gebaut,
- dieses Suffix wird in ein XML‑Template injiziert (Placeholder `@config` in der `DBUrl`),
- OLTPBench läuft dann `--create=true --load=true --execute=true`.

Der entscheidende Unterschied:
- H2 kann (je nach Setup) sehr gut als **embedded / file‑basierte DB** über JDBC betrieben werden.
  Dadurch muss man oft keinen separaten „DB‑Serverprozess“ wie bei PostgreSQL managen.
- PostgreSQL ist ein **Serverprozess** mit Datadir + Port. Genau dieses Start/Stop/Datadir‑Handling musst du zusätzlich übernehmen.

### Variante A (robust, isoliert): eigene DB-Instanz pro Job in `$SLURM_TMPDIR`
Konzept:
- pro Slurm-Job: `initdb` in einem temporären Datadir, `postgres` auf einem job‑spezifischen Port starten,
- config anwenden (über `postgresql.conf` oder `-c key=value`),
- OLTPBench `create+load+execute`,
- `pg_ctl stop`.

Pro:
- Jobs kollidieren nicht (kein Shared DB‑State zwischen Jobs).
- Sehr gut reproduzierbar.

Contra:
- Setup ist teurer (Start/Stop + Daten).

### Variante B (schneller, aber empfindlicher): shared PostgreSQL, pro Run reconfigure+restart
Konzept:
- Es gibt eine zentrale Postgres‑Instanz pro Node/Job.
- Vor jedem Run: Konfiguration schreiben, DB (re)starten/`reload`, dann OLTPBench.

Pro:
- potenziell schneller.

Contra:
- Mehr Fehlerquellen (Race Conditions, Restzustände, Caches, „wer hat die DB gerade umkonfiguriert?“).

Für den Einstieg empfehle ich Variante A, bis das Setup stabil ist.

Aktualisierte Empfehlung:
- Solange die Reconfigure-Fähigkeit nicht belastbar nachgewiesen ist, bleibt Variante A der sichere Default.
- Sobald Parameterklassen klar nach Reload/Restart/Fresh-Instance eingeordnet sind, kann Pfad B gezielt für geeignete Fälle genutzt werden.

---

## Slurm-Ausführung: zwei praxistaugliche Muster

### Muster 1: Ein Job pro Workload, Job arbeitet eine Taskliste ab
Das ist am nächsten an Mühlbauer:
- Du erzeugst pro Workload eine Datei `tasks_<workload_id>.tsv`.
- Ein Slurm‑Job bekommt die Taskliste und arbeitet sie sequentiell ab.

Vorteil:
- Einfach zu debuggen (ein Log pro Workload).

Nachteil:
- Wenn ein Workload sehr groß ist, läuft ein Job lange.

### Muster 2: Job-Array, jedes Array-Element ist ein Run (oder ein Run-Batch)
- Du hast eine globale Taskliste (z.B. `tasks_all.tsv`).
- `--array=0-(N-1)` und jedes Array‑Element pickt genau eine Zeile.

Vorteil:
- Gute Parallelisierung, sauberer Retry einzelner Runs.

Nachteil:
- Sehr viele Jobs → du brauchst sinnvolle Limits (`--array=...%<maxParallel>`).

Für den Einstieg: Muster 1 (weniger „Slurm‑Magie“). Für große Kampagnen: Muster 2.

Ergänzung aus Edison-Pattern:
- Partition-spezifische Submit-Skripte und Array-Jobs sind praxistauglich.
- Für reproduzierbare Vergleiche möglichst partition-konsistent messen und die Partition in Metadaten loggen.

### Wie landet das „in der Queue“?
Du reichst ein Slurm‑Skript mit `sbatch` ein. Beispiele:
- Muster 1: pro Workload ein Script → mehrere `sbatch ...` Aufrufe (z.B. `sbatch tpcc8.sbatch`, `sbatch ycsb600.sbatch`, ...)
- Muster 2: ein Array‑Script → ein einzelner `sbatch array.sbatch` Aufruf; Slurm erzeugt intern die Array‑Tasks.

Du musst **nicht** jeden einzelnen Task manuell starten. Das erledigt Slurm.

---

## Beispiel: Tasklisten-Format (TSV)
Ein robustes, simples Format:

Header:
- `task_id`
- `workload_id`
- `benchmark`
- `config_id`
- `rep`
- `workload_xml_relpath`

Beispielzeile:
- `17\ttpcc-8\ttpcc\t42\t1\tworkloads/tpcc-8.xml`

Wichtig:
- `config_id` referenziert eine Zeile aus `configs.csv`.
- `workload_xml_relpath` ist relativ zu `BachelorarbeitEZ/` (keine absoluten Pfade).

---

## Beispiel: Slurm-Skript (Job pro Workload)

Das folgende Skript ist ein Template. Du passt es an, sobald klar ist, wie Postgres auf dem Cluster gestartet wird.

```bash
#!/usr/bin/env bash
#SBATCH --job-name=pg-oltpbench-tpcc8
#SBATCH --partition=edison5a
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=logs/slurm-%j.out
#SBATCH --error=logs/slurm-%j.err

set -euo pipefail

# --- Inputs (relativ zum Submit-Dir) ---
TASKLIST="tasks/tasks_tpcc-8.tsv"
CONFIGS_CSV="data/postgresql/configs.csv"
OLTP_JAR="tools/oltpbench/oltpbench-1.0-jar-with-dependencies.jar"

# --- Run identity ---
SUBMIT_DIR="$SLURM_SUBMIT_DIR"
WORKDIR="${SLURM_TMPDIR:-/tmp}/${USER}/pg_oltp_${SLURM_JOB_ID}"
mkdir -p "$WORKDIR"

# Optional: schnelleres IO, wie bei Mühlbauer: staging nach /tmp
mkdir -p "$WORKDIR/tools"
cp "$SUBMIT_DIR/$OLTP_JAR" "$WORKDIR/tools/oltpbench.jar"

# Hinweis: Je nach Setup willst du auch die Workload-XMLs in $WORKDIR kopieren.

mkdir -p "$SUBMIT_DIR/logs"
mkdir -p "$SUBMIT_DIR/results/postgresql"

# --- Tasklist abarbeiten ---
# Erwartet TSV mit Header; überspringe erste Zeile
TAIL_CMD="tail -n +2"

$TAIL_CMD "$SUBMIT_DIR/$TASKLIST" | while IFS=$'\t' read -r task_id workload_id benchmark config_id rep workload_xml_relpath; do
  echo "[task=$task_id] workload=$workload_id benchmark=$benchmark config_id=$config_id rep=$rep"

  RUN_DIR="$SUBMIT_DIR/results/postgresql/runs/$workload_id/$config_id/rep_${rep}"
  META_DIR="$SUBMIT_DIR/results/postgresql/metadata/$workload_id/$config_id/rep_${rep}"
  mkdir -p "$RUN_DIR" "$META_DIR"

  # TODO (entscheidend): Postgres pro Konfiguration starten
  # 1) config row aus configs.csv lesen (Mapping option->value)
  # 2) Postgres instanzieren (z.B. initdb + start auf job-spezifischem Port)
  # 3) JDBC URL so setzen, dass OLTPBench diese Instanz trifft

  # Workload-XML Pfad auflösen
  WORKLOAD_XML="$SUBMIT_DIR/$workload_xml_relpath"

  # Output prefix deterministisch
  OUT_PREFIX="oltp_${workload_id}_cfg${config_id}_rep${rep}"

  # OLTPBench Run
  java -jar "$WORKDIR/tools/oltpbench.jar" \
    -b "$benchmark" \
    -c "$WORKLOAD_XML" \
    --create=true --load=true --execute=true \
    -s 5 \
    -d "$RUN_DIR" \
    -o "$OUT_PREFIX"

  # TODO: Postgres stoppen

  # Minimal-Metadaten (ohne zusätzliche Dependencies)
  cat > "$META_DIR/run_metadata.json" <<EOF
{
  "task_id": "$task_id",
  "workload_id": "$workload_id",
  "benchmark": "$benchmark",
  "config_id": "$config_id",
  "rep": "$rep",
  "slurm_job_id": "$SLURM_JOB_ID",
  "slurm_partition": "${SLURM_JOB_PARTITION:-unknown}",
  "created_utc": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF

done
```

### Was musst du hier konkret noch entscheiden/ergänzen?
- Wie wird aus `configs.csv` eine Postgres‑Konfiguration?
  - Welche Spalten entsprechen welchen `postgresql.conf`‑Parametern?
  - Welche benötigen Restart vs Reload?
- Wie erzeugst du pro Run eine eindeutige DB‑Instanz (Port, Datadir)?
- Wie sind DB‑Credentials in den Workload‑XMLs gesetzt (User/Pass/DBName)?
  - Praktische Policy: Verwende dafür **Benchmark-only** Credentials, die nicht mit realen Accounts/Passwörtern wiederverwendet werden.
  - Auch wenn die DB nach dem Run gelöscht wird: ein ins Repo committetes Passwort bleibt in der Git-Historie sichtbar.

---

## Beispiel: Job-Array (ein Array-Index = ein Task)
Wenn du später stärker parallelisieren willst:

```bash
#!/usr/bin/env bash
#SBATCH --job-name=pg-oltpbench-array
#SBATCH --partition=edison5a
#SBATCH --time=00:45:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --array=0-999%50
#SBATCH --output=logs/slurm-%A_%a.out
#SBATCH --error=logs/slurm-%A_%a.err

set -euo pipefail

TASKLIST="tasks/tasks_all.tsv"
idx="$SLURM_ARRAY_TASK_ID"

# Pick line idx+2 (weil Header = 1. Zeile)
line="$(sed -n "$((idx+2))p" "$TASKLIST")"
IFS=$'\t' read -r task_id workload_id benchmark config_id rep workload_xml_relpath <<< "$line"

# Dann analog zum obigen Template runnen.
```

Hinweis:
- `--array=0-999%50` bedeutet: 1000 Tasks, aber max. 50 parallel.

---

## Debugging-Checkliste (wenn etwas schiefgeht)
- `squeue -u $USER`: läuft der Job? wartet er?
- Logs ansehen: `logs/slurm-<jobid>.out` / `.err`
- Klassische Fehlerquellen:
  - falsche Partition (`--partition=...`)
  - zu wenig Zeit/RAM → Job wird gekillt
  - JDBC‑URL/Ports stimmen nicht
  - OLTPBench findet Workload‑XML nicht (Pfad relativ/absolut)
  - Postgres Instanz bleibt hängen (Port belegt) → Port pro Job deterministisch machen

---

## Notiz: Energie-Messungen (Status / was im Repo auffindbar ist)
Du möchtest später Energie messen. Aus dem TwinsOrFalseFriends‑Artefakt ist Folgendes **nachweisbar**:

- Es gibt dort ein Setup namens **FFEM (Fast Fine‑Grained Energy Measurements)**.
- FFEM ist **kein reines Software-Tool**, sondern ein Hardware‑Messaufbau (INA226‑Sensoren, Teensy‑Microcontroller, Raspberry Pi als Linux‑Client, I²C‑Bus).
- Es ist damit nicht automatisch „Slurm‑kompatibel“, weil es physische Instrumentierung der Messmaschine voraussetzt.

Was daraus plus aus dem Edison-Repo für dich folgt:
- Das Edison-Repo zeigt ein praktisches Pattern für energieumhüllte Batch-Läufe (Wrapper + lokale Ablage + Rückkopie), aber keine allgemein dokumentierte Energiequelle/Einheit.
- Falls das Uni‑Cluster eigene Energie‑Messinfrastruktur hat (z.B. Node‑Power via IPMI, RAPL, Slurm energy accounting), ist das wahrscheinlich der robusteste Weg.
- Welche Counter/Einheiten auf `edision5a/5b/7` tatsächlich verfügbar sind, bleibt eine zu klärende Infrastrukturfrage.

Empfohlener nächster Schritt:
- Betreuer/Cluster‑Admin fragen: „Gibt es pro Job messbare Energy-/Power‑Counters (Slurm plugins, node sensors), und wie exportiert man sie?“

---

## Provenance
- Cluster/Slurm Kontext: Betreuer‑Mail + `BachelorarbeitEZ/docs/muehlbauer-arbeit/cluster-and-slurm.md`
- OLTPBench Flags/Outputs: `BachelorarbeitEZ/data/postgresql/arbeit-mit-oltp-benchmark.md`
- Workload‑Definition (RQ1/RQ2): `BachelorarbeitEZ/data/postgresql/workload-auswahl-und-messverfahren.md`
- Sampling‑Kontrakt: `BachelorarbeitEZ/data/postgresql/messplan-konfigurationen.md`, `.../splconqueror-nutzung.md`
- Energie‑Hinweis: `TwinsOrFalseFriends Arbeit/.../fast-energy-measurements/README.md`
