---
title: "Workload-Auswahl & Messverfahren (PostgreSQL)"
scope: "Eigene Messkampagne (BachelorarbeitEZ)"
status: "draft"
created: 2026-03-02
---

# Workload-Auswahl & Messverfahren (PostgreSQL)

## Ziel
Dieses Dokument sammelt die für meine Bachelorarbeit relevanten Informationen zu:
- **Workload-Auswahl** (insb. für PostgreSQL) im Sinne von RQ1 und RQ2 aus dem Plan
- **Was genau bei Messungen erfasst wird** (KPI/Metriken, Output-Artefakte)

Wichtig:
- Das konkrete **„Wie genau wird gemessen“** (Mess-Harness, Warmup, Pinning, Slurm-Setup, Wiederholungen, etc.) wird später ergänzt, weil ich dafür bereits Vorgaben vom Betreuer habe.
- In Kapitel **A** wird zunächst nachweisbar aus Referenzarbeiten/Artefakten extrahiert, *was diese unter Workloads verstehen* und *welche KPIs* sie messen.

---

## Begriffe
- **Workload (Datenbank-Kontext)**: Eine (standardisierte) **Spezifikation von Datenbank-Operationen** (Queries/Transaktionen inkl. Mix) **plus** typischerweise eine **Datenbasis/Skalierung** (Datenbankgröße, Cardinalities) und Laufzeit-/Lastparameter (Dauer, Rate, Concurrency).
- **Input**: Je nach System entweder eine Datei (z.B. Kompressor) oder im DB-Fall eher eine **Benchmark-Definition** (Schema + Daten + Transaktionsmix + Parameter).
- **KPI / Performance-Metrik**: Messgröße pro `config_id × workload_id` (z.B. `time` oder `throughput`).

---

## A) Ableitungen aus Referenzartefakten (nachweisbar)

### A.1 Mühlbauer-Arbeit (ICSE 2023): Datenbanksystem H2
Kontext:
- Referenzartefakt in `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/`
- Subjekt-System `h2` (Java DB) wurde über ein Benchmark-Framework gemessen.

#### A.1.1 Was ist dort ein „Workload/Input“ für ein Datenbanksystem?
**Observed (aus Artefakt-README + experiment_setup):**
- Für `h2` wird **OLTPBench** als Harness verwendet.
- Ein „Workload“ ist hierbei ein **OLTPBench-Benchmark-Szenario**, das über ein **XML** beschrieben wird.
- Workload-Varianten sind im Datensatz als Workload-IDs sichtbar wie:
  - `smallbank-1`, `smallbank-10`
  - `ycsb-600`, `ycsb-2400`
  - `tpcc-2`, `tpcc-8`
  - `voter-2`, `voter-16`

**Observed (aus den XML-Templates):**
Die Workload-Spezifikation enthält (mindestens):
- Benchmark-Typ (implizit über `-b <benchmark>` in OLTPBench, z.B. `smallbank`, `ycsb`, `tpcc`, `voter`)
- `scalefactor` (z.B. DB-Größe/Skalierung: 1 vs. 10, 600 vs. 2400, 2 vs. 8/16)
- Laufzeit-/Load-Parameter:
  - `time=60` (Sekunden)
  - `rate=...` (Zielrate)
  - `terminals=1` (Concurrency im Harness)
- Transaktionsmix über `weights` (bei SmallBank/YCSB/TPC-C) bzw. Single-Transaction bei Voter
- Isolation-Level (z.B. `TRANSACTION_SERIALIZABLE` in YCSB/TPC-C/Voter)

**Interpretation (direkt aus den beobachtbaren Artefakten ableitbar):**
- Für H2 ist ein „Workload“ somit *nicht* primär „eine Datei“, sondern eine **kombinierte Spezifikation** aus:
  1) Datenbank-Skalierung / Datenmenge (über `scalefactor`), und
  2) Aufgabentyp / Transaktionsmix (über Benchmark + `weights`), und
  3) Lastparameter (Dauer, Rate, Concurrency).

#### A.1.2 Wie wird Konfiguration × Workload ausgeführt?
**Observed (aus `experiment_setup/h2/h2_gen.py`):**
- Pro Konfiguration wird ein JDBC-URL-Suffix aus den H2-Optionen gebaut (z.B. `OPTION=TRUE;...` + `DB_CLOSE_ON_EXIT=FALSE`).
- Dieses Konfigurationssuffix wird in ein Workload-XML-Template eingesetzt (Placeholder `@config` in `DBUrl`).
- OLTPBench wird pro Workload mit Flags `--create=true --load=true --execute=true` ausgeführt.

**Hinweis (für Begriffsbildung):**
- In diesem Setup gehört zum Workload-Run also explizit auch **DB anlegen + initial befüllen + dann Workload ausführen**.
  - Für eigene Messungen ist das ein wichtiger Designpunkt, weil „Workload“ in DB-Studien je nach Setup entweder
    - (a) nur „execute“ auf bereits geladenen Daten bedeutet oder
    - (b) wie hier create+load+execute umfasst.

#### A.1.3 Was wird gemessen? (Metriken/Outputs)
**Observed (aus Dashboard-Daten):**
- Für `h2` ist die KPI-Spalte in `dashboard/resources/h2/measurements.csv`:
  - `throughput` (zusammen mit `workload` und `config_id`).

**Observed (aus Dashboard-Logik):**
- Das Dashboard lädt pro System `measurements.csv` und nutzt je System eine KPI:
  - für `h2`: `throughput`
  - für viele andere Systeme: `time`

**Minimal ableitbare Arbeitsdefinition für Mühlbauer/H2:**
- Ergebnis pro `config_id × workload_id` ist ein **Throughput-Wert**.
- Die genaue Einheit steht in den Artefakt-CSV nicht explizit dabei (typischerweise Transaktionen/Sekunde oder Ops/Sekunde im OLTPBench-Kontext); für die eigene Arbeit sollte die Einheit in Metadaten mitgespeichert werden.

#### A.1.4 Implikationen/Hinweise für meine PostgreSQL-Messungen (RQ1/RQ2)
Für die eigene Workload-Auswahl ist die H2-Operationalisierung ein gut übertragbares Muster:

- **Workload = Benchmark-Spezifikation**, nicht nur „Datenbankinhalt“.
  - Praktisch: Ein Workload sollte bei DBs als (Benchmarktyp, Daten-Skalierung, Mix, Dauer, Rate, Concurrency, Isolation, …) dokumentiert werden.

- **RQ1 (viele unabhängige Workloads):**
  - In DB-Logik bedeutet das sehr natürlich: **verschiedene Benchmark-Typen bzw. stark unterschiedliche Transaktionsmixe**.
  - Beispiel analog zu H2: OLTP-Workload vs. read-heavy vs. write-heavy vs. single-transaction workload.

- **RQ2 (Workload-„Leiter“ / graduelle Variation):**
  - Die Mühlbauer-Arbeit nutzt eine klare Leiter-Idee: *gleicher Benchmark*, aber *skalen-/größenbezogene Parameter variieren*.
  - Analog für PostgreSQL ist das Muster: **ein Parameter** (z.B. Datenmenge, Anzahl Clients, Read/Write-Anteil, bestimmte Query-Größen) wird schrittweise geändert, während alles andere konstant bleibt.

- **Messmetrik für DBs: throughput ist üblich/naheliegend** (im Gegensatz zu reinen Batch-Programmen, wo `time` dominiert).
  - Konsequenz für die eigene Dokumentation: Pro Workload sollte klar sein, ob KPI `throughput`, `latency`, `time` oder mehrere KPIs gemessen werden.

- **Artefakt-/Datenkontrakt (wichtig für spätere Pipeline):**
  - Die Arbeit arbeitet (für Analysen) mit einem klaren Schema `measurements.csv`: pro Zeile `config_id × workload × KPI`.
  - Das ist für deine geplante Struktur (`configs.csv` × `workload_id`) ein direkt kompatibles Layout.

#### A.1.5 Offene Punkte (für die Übertragung auf PostgreSQL)
- Wie werden innerhalb eines **create+load+execute**-Runs die Teilphasen sauber ausgewertet und dokumentiert?
- Welche KPI(s) willst du für PostgreSQL primär betrachten (throughput vs. latency vs. runtime), und in welcher Einheit?
- Welche Workload-Parameter eignen sich am besten als „Leiter“ (RQ2), ohne die Messung unnötig zu destabilisieren?

---

### A.2 Lesoil et al. (ICSE 2022/2021 Artifact): SQLite
Kontext:
- Referenzartefakt in `Coding/input_sensitivity/` (Replikationspaket inkl. gemessener Daten + Docker-Container je System)
- Subjekt-System `sqlite` wird als DBMS-Beispiel mit vielen Inputs und mehreren Query-Workloads gemessen.

#### A.2.1 Was ist dort ein „Workload/Input“ für ein Datenbanksystem?
**Observed (aus Datenstruktur + SQLite-Container):**
- Die Messdaten liegen (wie im Artefakt beschrieben) als **„one CSV per input“** unter `input_sensitivity/data/sqlite/`.
- Für `sqlite` sind diese Input-Dateien **numerisch benannt** (z.B. `0.01.csv`, `1.csv`, …). In der Replikations-Containerlogik wird ein Input explizit als „database file“ behandelt.
- In `replication/containers/sqlite/listInputs.csv` ist die Liste dieser Inputs ebenfalls numerisch: `0.01, 0.02, …, 1, 1.1, …`.

**Observed (aus `replication/containers/sqlite/README.md` + `init_db.sh` + `Makefile`):**
- Der Container verwendet `TPCH-sqlite` (TPC-H Datenbankgenerator für SQLite). Dort ist der zentrale Variationsparameter der **TPC-H Scale Factor (SF)**.
- Pro Input `SF` wird die Datenbank neu erzeugt (`init_db.sh`: `dbgen -s $SF` und dann `SCALE_FACTOR=$SF make`).

**Observed (aus Spalten in `input_sensitivity/data/sqlite/*.csv`):**
- Innerhalb eines Inputs/Scale-Factors gibt es zusätzlich eine **Workload-Dimension als Query-Set**:
  - Spalten `q1, q2, …, q15`.

**Interpretation (direkt aus Artefakt ableitbar):**
- In diesem Artefakt ist ein DB-„Input“ bei SQLite primär die **Skalierung/Datenbasis** (TPC-H SF).
- Der eigentliche „Workload“ ist ein **Set von (Standard‑)Queries**, deren Laufzeiten pro Konfiguration gemessen werden.

#### A.2.2 Wie wird Konfiguration × Workload ausgeführt?
**Observed (aus `replication/containers/sqlite/sqlite_options.ipynb`):**
- Es wird eine Menge von **Runtime-Konfigurationen** für `sqlite3` erzeugt (50 Konfigurationen; Zufallssampling, Duplikate entfernt) über Optionen:
  - `-deserialize` (an/aus)
  - `-memtrace` (an/aus)
  - `-maxsize` (z.B. `268435456` vs `0`)
  - `-append` (an/aus)
  - `-output` (verschiedene Ausgabeformate)
- Aus diesen Optionen werden Shell-Skripte `./scripts/<id>.sh` generiert, die:
  - pro Query `k` einen Aufruf der Form `{ time sqlite3 <opts> TPC-H.db '.read ./queries/<k>.sql' ; }` ausführen,
  - das `real`‑Timing aus dem `time`‑Output extrahieren,
  - am Ende eine CSV-Zeile `configurationID,<flags>,<time0..>` ausgeben.

**Observed (aus `replication/containers/sqlite/launchMeasures.sh`):**
- Die Messkampagne iteriert über alle Inputs in `listInputs.csv`.
- Für jeden Input wird `init_db.sh <inputname>` aufgerufen (DB-Generierung pro SF).
- Für jede Runtime-Konfiguration wird das entsprechende Script ausgeführt und dessen letzte Zeile in eine CSV pro Input geschrieben.

**Wichtig (Implikation für Begriffsbildung):**
- Anders als in Mühlbauer/H2 ist „Input“ hier nicht eine Query-Datei o.ä., sondern die **Datenbank-Skalierung**.
- Die Query-Ausführung ist (implizit) der Workload; pro Input wird das Query-Set wiederholt über viele Konfigurationen ausgeführt.

#### A.2.3 Was wird gemessen? (Metriken/Outputs)
**Observed (aus `input_sensitivity/data/sqlite/0.01.csv` und `1.csv`):**
- Pro Input-CSV gibt es eine Spalte `configurationID` und dann Konfig-Features (`-deserialize`, `-memtrace`, `-maxsize`, `-append`, `-output`).
- Danach folgen Performance-Spalten `q1..q15`.

**Observed (aus Messskript-Generator):**
- Die Messwerte stammen aus dem **Wall-Clock „real“ Timing** der Shell `time`-Messung um den `sqlite3`-Aufruf.

**Was daraus minimal folgt:**
- KPI ist (pro Query) eine **Laufzeitmessung** pro `configurationID × input(SF)`.
- Die exakte Einheit ist im finalen CSV nicht explizit als „seconds“ annotiert.
  - Die Werte in `input_sensitivity/data/sqlite/*.csv` sind numerisch und sehen wie Sekunden aus.
  - Ob und wie genau aus dem `time`-String (`0m…s`) in Sekunden normalisiert wurde, ist im sichtbaren Container-Notebook nicht vollständig dokumentiert.

#### A.2.4 Implikationen/Hinweise für meine PostgreSQL-Messungen (RQ1/RQ2)
Dieses SQLite-Beispiel zeigt ein sehr DB-typisches Workload-Design, das gut auf PostgreSQL übertragbar ist:

- **Workload als Query-Set statt „eine einzelne Kennzahl“:**
  - Eine DB-Workload kann aus mehreren Queries/Transaktionen bestehen, und Messung liefert dann **pro Query** eine eigene KPI.
  - Für PostgreSQL heißt das praktisch: Für RQ1/RQ2 kann man Workloads als „Query-Suite“ (z.B. TPC-H/TPC-DS/OLTP‑Suiten) modellieren.

- **RQ2 („Workload-Leiter“) sehr natürlich über Daten-Skalierung:**
  - Lesoil/SQLite nutzt eine Leiter über **TPC-H Scale Factor** (0.01, 0.02, …, 6, …).
  - Analog für PostgreSQL: Scale Factor / Datenmenge ist ein sauberer Ladder-Parameter, weil er stark und kontrolliert die Systemlast verändert.

- **RQ1 (heterogene Workloads) kann über Query-Typen/Query-IDs operationalisiert werden:**
  - Innerhalb eines festen Daten-SF liefern verschiedene Queries (`q1..q15`) bereits stark unterschiedliche Zugriffsmuster.
  - Für PostgreSQL kann man so RQ1 auch als „verschiedene Query-Klassen“ (Scan-heavy, Join-heavy, Aggregation, …) denken.

- **Messmetrik bei DBs ist nicht nur throughput, sondern oft latency/runtime:**
  - Hier ist KPI eindeutig „Zeit pro Query“ (statt TPS).
  - Für PostgreSQL muss daher früh entschieden werden, ob du:
    - pro Query (latency/runtime) misst,
    - oder Workload-level throughput/latency (z.B. in OLTPBench),
    - oder beides.

#### A.2.5 Offene Punkte / Dinge, die Bestätigung durch genauen Benchmark-Code bräuchten
Hier ist klar getrennt, was *sehr wahrscheinlich* ist vs. was im sichtbaren Repo-Ausschnitt nicht 100% belegbar ist:

- **Welche Queries genau hinter `q1..q15` stehen:**
  - Aus TPC-H Kontext ist naheliegend, dass es TPC-H Standardqueries sind.
  - Im Notebook werden aber `./queries/<k>.sql` referenziert, und der `queries/` Ordner ist im sichtbaren Repo nicht enthalten.
  - → Bestätigung nötig durch die tatsächlichen Query-Dateien im Docker-Image / Container-Filesystem.

- **15 vs. 16 Query-Spalten (Inkonsistenz):**
  - Generator-Code iteriert `k in range(16)` (`time0..time15`).
  - Die finalen Daten in `input_sensitivity/data/sqlite/*.csv` enthalten `q1..q15` (15 Queries).
  - → Es gab offenbar eine Anpassung (Query-Drop, Renaming, Subset) oder eine Abweichung zwischen Messskript und veröffentlichter Datensammlung.

- **Einheit / Normalisierung der Zeitwerte:**
  - Die Messung nutzt `time` und greift `real` heraus.
  - Im Repo ist nicht eindeutig ersichtlich, wie das `real`-Format (`0m…s`) in die numerischen Werte in `data/sqlite/*.csv` überführt wurde.
  - → Bestätigung/Beleg nötig durch weitere Container-Skripte oder den exakten Messoutput im Docker-Image.

- **Semantik von `-output` (binary vs. categorical):**
  - In `sqlite_options.ipynb` ist `output` eine 4-wertige Kategorie (`-line`, `-column`, `-ascii`, `-html`).
  - In `input_sensitivity/data/sqlite/*.csv` erscheint `-output` als binäres Feature (0/1).
  - → Vermutlich wurde im finalen Datensatz anders encodiert oder `-output` anders behandelt; braucht Abgleich mit dem tatsächlichen Messskript.

---

### A.3 TwinsOrFalseFriends (ICSE 2023): PostgreSQL Case Study (Performance & Energy)
Kontext:
- Referenzartefakt in `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/`
- PostgreSQL-Daten unter `.../data/PostgreSQL/`

Wichtig: In diesem Artefakt steht PostgreSQL nicht im Kontext „viele Workloads/Inputs“, sondern als Case Study mit (i) festem Benchmark/Workload und (ii) vielen Konfigurationen (und mehreren Revisionen).

#### A.3.1 Was ist dort ein „Workload/Input“ für ein Datenbanksystem?
**Observed (aus `data/PostgreSQL/README.md`):**
- Benchmark/Workload: **PolePosition 0.6.0 (with custom configuration)**.
- Es wird im Artefakt kein Katalog mehrerer Workloads für PostgreSQL angegeben.

**Observed (aus `data/PostgreSQL/measurements.csv` Header):**
- Der Datensatz enthält eine Meta-Spalte `revision` und Zielgrößen `performance` und `energy`.
- Damit ist die Messstruktur mindestens: **Konfiguration × Revision → (performance, energy)**.

**Wie die Arbeit es nutzt (Observed aus `scripts/analysis/analysis_RQ1.py`):**
- Wenn eine `revision`-Spalte vorhanden ist, wählen die bereitgestellten RQ1-Auswertungen **eine Revision** aus:
  - `rev = df.iloc[-1, :]['revision']` (letzte im CSV vorkommende Revision)
  - danach Filter auf diese Revision und Drop der Spalte.

**Interpretation (aus dem Artefakt direkt ableitbar, ohne neue Zwecke zu erfinden):**
- Für PostgreSQL ist „Workload“ hier ein **fixer Benchmark-Run** (PolePosition).
- Variation findet primär über den **Konfigurationsraum** statt, und der Datensatz enthält zusätzlich eine **Revision-Dimension**, die in den Auswertungen typischerweise auf eine Revision reduziert wird.

#### A.3.2 Wie wird Konfiguration × Workload ausgeführt?
**Observed (aus `data/PostgreSQL/README.md`):**
- Messplattform: Cluster `zmiy (i5 only)`.
- Pro Konfiguration wurden **5 Wiederholungen** durchgeführt.
- Es wird angegeben, dass die relative Standardabweichung (RSD) für `performance` und `energy` unter 10% lag.

**Observed (aus Artefakt-Inhalten):**
- Der Workload-Runner/Benchmark-Code (PolePosition-Aufruf, DB-Setup, Warmup, Datenbasis, Client-Last, etc.) ist im vorliegenden Ordner `data/PostgreSQL/` nicht enthalten.

**Konsequenz:**
- Das Artefakt erlaubt, das *Daten-/Schema-Interface* und die *Messwiederholungen/Noise-Aussagen* zu übernehmen.
- Es erlaubt nicht, den exakten PostgreSQL-Messablauf (Harness) zu reproduzieren, ohne weitere Quellen außerhalb dieses Ordners.

#### A.3.3 Was wird gemessen? (Metriken/Outputs)
**Observed (aus `data/PostgreSQL/measurements.csv` Header):**
- KPI-Spalten im bereitgestellten CSV: `performance` und `energy`.
- Zusätzlich: `revision`.

**Observed (aus `scripts/analysis/case_study.py`):**
- Beim Einlesen werden Skalierungen angewandt:
  - Für Case Studies in `Case_Studies_In_Milliseconds` (inkl. `PostgreSQL`): `performance = performance / 1000`.
  - Für Energie wird für die meisten Systeme (inkl. `PostgreSQL`) `energy = energy / 1000` angewandt (Ausnahme: Systeme in `Case_Studies_In_KiloJoule`).

**Was daraus minimal folgt:**
- Die Rohwerte in `measurements.csv` sind in Einheiten/Skalen, die die Auswertung bewusst normalisiert.
- Welche physikalische Einheit `energy` ursprünglich hat (J, mJ, Wh, …) ist im Artefaktordner `data/PostgreSQL/` nicht explizit dokumentiert.

**Wichtige Inkonsistenz (Observed):**
- In `data/PostgreSQL/README.md` werden zusätzlich `cpu load`, `benchmark-energy`, `fixed-energy` erwähnt.
- Diese Spalten sind im bereitgestellten `measurements.csv`-Header nicht enthalten.
- Die README erwähnt zudem „relative standard deviations available in separate files“, diese Dateien sind im Ordner ebenfalls nicht vorhanden.

#### A.3.4 Was ist hier am Konfigurationsraum bemerkenswert? (für eigene Messplanung)
**Observed (aus `data/PostgreSQL/FeatureModel.xml` + CSV-Header):**
- Binäre Optionen: `fsync`, `synchronousCommit`, `fullPageWrites`, `trackActivities`, `trackCounts` (+ `root`).
- Numerische Optionen sind diskretisiert über step functions:
  - `sharedBuffers`: 64 → 128 → 256
  - `tempBuffers`: 2 → 8 → 32
  - `workMem`: 256 → 1024 → 4096

**Direkte Konsequenz (ohne Interpretation über die Arbeit hinaus):**
- Dadurch ergibt sich ein vollständig diskreter Raum, der (im README) als **864 Konfigurationen** berichtet wird.

#### A.3.5 Implikationen/Hinweise für meine PostgreSQL-Messungen (RQ1/RQ2)
- **Direkt mit PostgreSQL messen ist realistisch, aber Workload muss klar spezifiziert werden:**
  - ToFF zeigt: Ein *konkreter* Workload-Name wird genannt (PolePosition) und Messungen erfolgen mit Wiederholungen.
  - Für deine Arbeit solltest du analog Workload-Metadaten (Tool/Version/Parameter/Dataset) explizit als Artefakt speichern.

- **Wenn du mehrere Messgrößen willst, lege sie als separate KPI-Spalten an:**
  - Hier: `performance` und `energy` in derselben Tabelle.
  - Für dich: das ist ein gutes Argument, KPI-Schema so zu wählen, dass mehrere Größen pro Run nebeneinander möglich sind.

- **Revision ist eine zusätzliche Dimension, die man bewusst behandeln muss:**
  - Die mitgelieferten RQ1-Skripte reduzieren auf eine Revision (die letzte im CSV). Das ist wichtig, weil es implizit Annahmen über Stabilität/Drift macht.
  - Wenn deine RQs keine Revisionen betrachten, ist es sinnvoll, `revision` nur als Metadatum zu loggen oder beim Auswerten bewusst zu filtern.

- **Diskretisierte Numeric-Optionen sind praktisch für Sampling und Reproduzierbarkeit:**
  - Das PostgreSQL Feature Model zeigt ein Pattern: Numeric-Tuning wird auf wenige Stufen begrenzt.
  - Für RQ2 kann das als „Leiter“ dienen (z.B. WorkMem-Stufen), ohne kontinuierliche Werte zu messen.

#### A.3.6 Offene Punkte (würden zusätzliche Artefakte/Thesis/Paper brauchen)
- Exakter PolePosition-Messablauf: Datenbasis/DB-Init, Clients/Last, Warmup, Dauer, Retry/Timeouts.
- Physikalische Einheit und Messmethode für `energy` (und was genau in `performance` enthalten ist: reine Benchmark-Laufzeit vs. inkl. Setup).
- Wo `cpu load`, `benchmark-energy`, `fixed-energy` und RSD-Dateien liegen (im vorliegenden Workspace-Ausschnitt fehlen sie).

---

## B) Generische Zusammenfassung aus anderen Arbeiten
Ziel dieses Abschnitts ist eine übertragbare, paper-unabhängige Arbeitsdefinition dafür, was bei Datenbanksystemen als „Workload/Input“ gilt und welche Messgrößen/Artefakte typischerweise sinnvoll sind. Die Aussagen sind als Synthese aus A.1–A.3 zu verstehen.

### B.1 Was ist ein „Workload“ im Datenbank-Kontext (operational)
Über alle betrachteten Artefakte hinweg lässt sich ein Workload für DBs sinnvoll als Bündel aus **(i) Operations-Spezifikation**, **(ii) Datenbasis/Skalierung** und **(iii) Last-/Ausführungsparametern** operationalisieren (A.1/A.2; A.3 als fixer Benchmark-Fall):

- **Operations-Spezifikation**: Welche Queries/Transaktionen werden ausgeführt und in welchem Mix?
  - Kann als Benchmark-Szenario (A.1), als Query-Suite mit mehreren Query-IDs (A.2) oder als benannter Anwendungs-Benchmark (A.3) auftreten.
- **Datenbasis/Skalierung**: DB-Größe/Cardinalities als kontrollierbarer „Input“ (A.1/A.2).
- **Last-/Ausführungsparameter**: Laufzeitdauer, Zielrate, Concurrency, Isolation-Level etc. (A.1) – bzw. allgemein: alles, was die „Arbeitslast“ bei identischer Query-Spezifikation verändert.

Praktische Konsequenz: Für Reproduzierbarkeit muss ein Workload daher **als Metadatensatz** gespeichert werden (Workload-ID + Parameter), nicht nur „implizit“ im Code.

### B.2 Woher bekommt man Workloads/Inputs für PostgreSQL (als Muster)
Die Referenzartefakte zeigen drei wiederverwendbare Muster, *wo* Workloads herkommen können:

- **Standardisierte Benchmark-/Harness-Workloads**: Workload als deklaratives Szenario inkl. Parameter (A.1).
- **Standardisierte Query-Suites**: Workload als Satz von Query-IDs; „Input“ häufig als Daten-Skalierung (A.2).
- **Anwendungs-/Tool-spezifische Benchmarks**: Workload als konkret benannter Benchmark-Run (A.3).

Für die eigene Arbeit heißt das: „Workload-Quelle“ sollte explizit festgehalten werden (Name/Version/Quelle), weil sie die Interpretierbarkeit (und Vergleichbarkeit) der KPI stark beeinflusst.

### B.3 In welchen Dimensionen unterscheiden sich Inputs/Workloads?
Für RQ1/RQ2 sind vor allem diese Variation-Dimensionen in den Artefakten sichtbar (A.1–A.3):

- **Workload-Typ / Zugriffsmuster**: unterschiedliche Transaktionsmixe oder Query-Klassen (A.1/A.2).
- **Skalierung der Datenbasis**: Scale Factor / DB-Größe (A.1/A.2).
- **Lastparameter**: Rate, Dauer, Concurrency, ggf. Isolation-Level (A.1; allgemein übertragbar).
- **Granularität der KPI**: eine KPI pro Workload-Run vs. pro Query innerhalb einer Suite (A.1 vs. A.2).

Mapping auf die Forschungsfragen:
- **RQ1 (heterogene Workloads)**: Variation primär über **Workload-Typ/Query-Klassen** (A.1/A.2).
- **RQ2 (Workload-Leiter)**: Variation primär über **einen kontrollierten Parameter**, z.B. Daten-Skalierung oder Lastparameter, bei konstantem Workload-Typ (A.1/A.2). Zusätzlich kann eine diskretisierte Numeric-Option als “Stufenleiter” dienen (A.3).

### B.4 Welche Performance-Metriken tauchen sinnvoll auf?
Die Artefakte zeigen drei KPI-Familien, die für DBs praktisch sind:

- **Throughput** (Workload-level, A.1): gut, wenn Workload als Transaktionsstrom modelliert ist.
- **Runtime/Latency** (Workload- oder Query-level, A.2/A.3): gut, wenn Queries/Jobs als abgegrenzte Tasks gemessen werden oder wenn man pro Query differenzieren will.
- **Energy** als zusätzliche Zielgröße (A.3): möglich, erfordert aber besonders saubere Einheiten-/Messmethoden-Dokumentation.

Wichtig für die eigene Messkampagne (direkt aus den Artefaktproblemen ableitbar):
- KPI-Werte brauchen **Einheit + Normalisierung** als Metadaten (A.2/A.3 zeigen, dass sonst spätere Interpretation/Skalierung unklar wird).
- Wenn mehrere KPIs erhoben werden, ist ein Schema mit **mehreren KPI-Spalten** pro Run praktikabel (A.3).

### B.5 Was zählt „zur Messung“ (Scope), und warum ist das wichtig?
Die Artefakte unterscheiden sich darin, ob ein Run nur „Workload ausführen“ bedeutet oder ob Setup-Schritte Teil der Messung sind (A.1 vs. A.3 offen):

- **create+load+execute** (explizit beobachtbar in A.1): umfasst Initialisierung, Datenladen und Ausführung in einem konsistenten End-to-End-Scope.

Konsequenz für Vergleichbarkeit:
- Der Mess-Scope muss pro Workload-Run explizit dokumentiert werden, sonst sind KPIs zwischen Workloads/Studien schwer vergleichbar.

### B.6 Minimaler Artefakt-/Datenkontrakt (für spätere Pipeline kompatibel)
Als übertragbarer kleinster gemeinsamer Nenner aus A.1–A.3 bietet sich an:

- Eine Ergebnistabelle mit Schlüssel mindestens `config_id` plus Workload-Metadaten (z.B. `workload_id`, optional `input_id/scale`) und KPI-Spalten (z.B. `throughput` oder `time` oder `performance`, optional `energy`).
- Pro Messkampagne Run-Metadaten als JSON (Datum/Uhrzeit, Python-/Tool-Versionen, Seeds, Input/Output-Pfade, KPI-Einheiten/Normalisierungen).


---

## C) Eigener Plan (Workloads für PostgreSQL)

Ausgangslage / Leitlinie:
- Orientierung an A.1 (Mühlbauer/H2 mit OLTPBench), weil dieser Arbeitsansatz vom Umfeld (Uni/Arbeitsgruppe, Prof/Betreuer) voraussichtlich akzeptiert ist und technisch im Slurm-Cluster umsetzbar sein sollte.
- Alle Punkte in C sind zunächst Platzhalter; wir arbeiten sie danach nacheinander ab.

### C.1 Was ist ein Workload bei PostgreSQL?
Entscheidung:
- Für die Messkampagne wird **OLTPBench** genutzt (kein `pgbench`).

Workload-Definition (OLTPBench)
- Workload-„Kern“ ist ein Benchmark-Typ (z.B. `tpcc`, `ycsb`, `smallbank`, …) plus ein XML-Szenario.
- Workload-Parameter sind deklarativ und dokumentierbar (z.B. `scalefactor`, `terminals`, `rate`, `time`, `weights`, Isolation).
- Arbeitsdefinition für `workload_id`: mindestens `(benchmark_name, scenario_parameters)`; optional `input_id/scale` separat, wenn Scale bewusst als eigene Achse modelliert wird.

Hinweis: Konkrete Leiter-Achsen und Pros/Cons siehe C.2.

### C.2 Woher werden die Workloads/Inputs genommen?

Status: Zwischenergebnis (Details/Parameter noch nicht final).

Ziel für RQ2:
- Eine „Workload-Leiter“, bei der **genau ein Workload-Parameter** in kleinen Stufen variiert wird, während alles andere (Benchmark-Typ, Dauer, restliche Parameter, Mess-Setup) konstant bleibt.

OLTPBench (wie in A.1, aber Zielsystem PostgreSQL via JDBC)
- Möglichkeiten für RQ2-Leiter:
  - Leiter über **Daten-Skalierung** (`scalefactor` in XML)
  - Leiter über **Concurrency/Clients** (`terminals` in XML)
  - Leiter über **Target-Rate** (`rate` in XML)
  - (optional) Leiter über **Mix-Gewichte** (`weights`), wobei das schon in Richtung „Workload-Typ“ kippen kann und daher sauber begründet werden muss
- Pros:
  - Sehr nah an A.1: Workload ist ein **deklaratives XML-Szenario**; Variation ist explizit dokumentierbar.
  - Ein Harness für mehrere Benchmarks/Workload-Typen (hilft auch für RQ1).
  - Unterstützt in A.1 klar den Scope `create+load+execute`.
- Cons / Risiken:
  - Höhere Setup-Komplexität (Java-Tooling, XMLs, DB-Treiber/JDBC-Config).
  - Muss im eigenen Setup verifiziert werden, welche Benchmarks/Parameter für PostgreSQL stabil laufen (und wie stark das Rauschen ist).

Achsen zum Skalieren (Workload-Leiter) für PostgreSQL (RQ2)
- **Daten-Skalierung**: DB-Größe / Scale Factor
  - sehr gut kontrollierbar; aber bei Scope `create+load+execute` steigt Setup-Overhead mit.
- **Concurrency**: Anzahl paralleler Clients/Terminals
  - Setup bleibt gleich; stärker abhängig von Scheduling/Contention → mehr Wiederholungen/Warmup wichtig.
- **Target-Rate / Request-Rate** (falls Harness das unterstützt, z.B. OLTPBench)
  - kontrollierte Last ohne Änderung der Client-Zahl; kann in Sättigung laufen.
- Hinweis: Energie-Messung ist grundsätzlich orthogonal zum Harness; wichtig sind Einheit/Normalisierung + saubere Run-Metadaten.


### C.3 Wie viele Workloads und wie sehen sie für RQ1 bzw. RQ2 aus?
OLTPBench-basiert
- Workload-Katalog: Im im Mühlbauer-Artefakt mitgelieferten OLTPBench-Stand werden 15 Benchmark-Typen gelistet (u.a. TPC-C, YCSB, SmallBank, Voter, …).
- RQ1 (heterogene Workloads): Auswahl mehrerer Benchmark-Typen (z.B. analog A.1: SmallBank, YCSB, TPC-C, Voter) bei konstantem Mess-Setup.
- RQ2 (Workload-Leiter): Fixiere einen Benchmark-Typ und variiere genau eine Achse in Stufen (typisch: `scalefactor` oder `terminals` oder `rate`; alles andere konstant).
- TODO: `n_workloads_RQ1` und `n_steps_RQ2` festlegen + Budgetierung.

### C.4 Welche Metriken wollen wir als Performance messen?
Status: Zwischenstand (OLTPBench; finale Auswahl folgt nach C.5).

Gemeinsame Leitlinie (unabhängig vom Harness)
- Notiz (User): Energie kann gemessen werden (Cluster kann das). Zusätzlich sollen – wenn sinnvoll/möglich – Zeit und Throughput gemessen werden.
- Arbeitsdefinition „Performance“ in DB-Kontext:
  - **Durchsatz** (`throughput`, z.B. Transaktionen/s oder Ops/s) und/oder
  - **Latenz** (`latency`, z.B. ms/Transaktion oder ms/Operation; Aggregation muss festgelegt werden),
  - optional **Energie** (`energy`, Einheit/Normalisierung zwingend dokumentieren; z.B. Joule pro Run oder Joule/s).
- Metadaten-Pflicht: Einheit + Scope (C.5), Warmup/Messfenster, Wiederholungen (`rep`).

OLTPBench (standardisiertes Benchmark-Szenario)
- Direkt unterstützt (beobachtbar im im Artefakt mitgelieferten OLTPBench-README):
  - **per-transaction-type latency and throughput logs** (also Latenz- und Throughput-Logs pro Transaktionstyp),
  - variable **Rate** und variable **Mixtures** (Transaktionsmix).
- Praktische KPI-Ableitung für `measurements.csv` (pro `config_id × workload_id × rep`):
  - mindestens ein Workload-Level `throughput` und ein Workload-Level `latency`-Aggregat;
  - optional zusätzlich pro Transaktionstyp eigene KPI-Spalten oder ein separates „long format“ (z.B. `txn_type` als Zusatzschlüssel), falls du RQ1/RQ2 stärker auf Mix-Effekte ausrichtest.

TODO: Entscheiden, welche KPI „primary“ ist (für Auswertungen) und welche „secondary“ sind (und ob Latenz als Mittelwert oder als robuste Aggregation wie Perzentile gespeichert werden soll).

### C.5 Was zählt alles zur Messung? (Scope)
Status: Festgelegt.
- Der Messscope für die Kampagne ist `create + load + execute`.
- Größere DBs verursachen dabei zusätzlichen Overhead in Create/Load; dieser Overhead ist Teil des dokumentierten End-to-End-Scopes.
- Falls möglich, werden zusätzlich phasengetrennte KPIs (`create`, `load`, `execute`) erhoben, ohne den End-to-End-Scope zu verlassen.

### C.6 Artefakt/Datenkontrakt
Status: Platzhalter (abhängig von C.4/C.5).
- Notiz (User): Frage, ob das schon durch den Konfigurations-Messplan festgelegt ist (siehe `BachelorarbeitEZ/data/postgresql/messplan-konfigurationen.md`).
- Platzhalter (minimal kompatibel zu A.1 und zu `messplan-konfigurationen.md`):
  - `configs.csv` + `configs.meta.json` (Sampling/Seeds) aus dem Konfigurationsplan.
  - `workloads.csv` (Workload-IDs + Parameter) + optional `workloads.meta.json` (Provenance: Tool/Version/Quelle).
  - `measurements.csv` als Kern-Resultat: Schlüssel mindestens `config_id`, `workload_id`, ggf. `input_id/scale`, `rep` + KPI-Spalten (z.B. `throughput`, `latency`, optional phasengetrennte KPIs für `create/load/execute`, optional `energy`).
  - pro Run/Batch: `run_metadata.json` (UTC timestamp, Host/Cluster-Infos, Tool-Versionen, KPI-Einheiten/Normalisierungen, Pfade).
- TODO: Finales Schema festziehen, sobald wir Workload-Quelle + KPIs + Scope entschieden haben.

---

## D) TODOs / Next Steps
- Kandidatenliste PostgreSQL-Workloads für RQ1 erstellen (Workload-Typen/Mixe).
- Für RQ2 pro Benchmark 1–2 Leiter-Parameter festlegen (skalierend vs. strukturell).
- Workload-Metadaten-Schema definieren (z.B. `workloads.csv` + `workloads.meta.json`).
