---
title: "OLTP-Bench Workloads (PostgreSQL)"
scope: "PostgreSQL Messungen (BachelorarbeitEZ)"
status: "draft"
created: 2026-04-24
---

# OLTP-Bench Workloads (PostgreSQL)

## Ziel dieses Dokuments
Dieses Dokument beantwortet:

1) Was genau in OLTPBench ein **Workload** ist (und wodurch sich Workloads unterscheiden).
2) Was das im Kontext **PostgreSQL** bedeutet (insb. JDBC, DDL/Dialects, Phasen `create/load/execute`).
3) Welche OLTPBench-Benchmarks in diesem Repo-Checkout „tatsächlich vorhanden“ sind und welche wir **realistisch nutzen** können.
4) Für die nutzbaren Benchmarks: ein **Einzeiler**, was hinter dem Workload steckt.


## 1) Was ist ein „Workload“ in OLTPBench?

In OLTPBench ist ein „Workload“ praktisch die Kombination aus:

- **Benchmark-Modul (Code)**
  - Implementiert das Benchmark-spezifische Verhalten: Schema/DDL, Daten-Loader/Generator, Transaktions-/Prozedur-Implementierungen und Worker.
  - Im Repo sichtbar an der Benchmark-Ordnerstruktur (`ddls/`, `dialects/`, `procedures/`, plus `*Benchmark.java`, `*Loader.java`, `*Worker.java`).
  - Siehe: [oltpbench-master/src/com/oltpbenchmark/benchmarks/README.md](../oltpbench-master/src/com/oltpbenchmark/benchmarks/README.md)

- **Workload-Descriptor (XML-Konfigurationsdatei)**
  - Parametrisiert *wie* das Benchmark-Modul ausgeführt wird (DB-Verbindung + Last/Phasenparameter).
  - Typische Parameter:
    - DB-Connect: `dbtype`, `driver`, `DBUrl`, `username`, `password`, `isolation`
    - Skalierung: z.B. `scalefactor`
    - Last/Run: `terminals`, `works/work` (z.B. `time`, `rate`, `weights`)

- **Run-Scope (Phasen) über CLI-Flags**
  - Mit `--create=true`, `--load=true`, `--execute=true` steuerst du, welche Phasen laufen.
  - In unserer Messkampagne ist (aktuell) der Scope `create + load + execute` vorgesehen (End-to-End).

**Wichtig:** „Workload-Varianten“ entstehen nicht nur durch unterschiedliche Benchmarks (z.B. `tpcc` vs. `ycsb`), sondern auch durch unterschiedliche XML-Parameter innerhalb *eines* Benchmarks (z.B. `scalefactor`, `terminals`, `weights`, `rate`, `time`).

### 1.1 Workload-Variationen: Eigenschaften & Granularität (RQ1 vs. RQ2)

Die meisten numerischen Stellschrauben setzt du im OLTPBench-XML unter `<parameters>` bzw. innerhalb von `<works><work>...</work></works>`.

#### Universelle Parameter (in praktisch jedem Benchmark nutzbar)

- `terminals`: Concurrency (Anzahl Worker/Clients). Wird beim Parsen aus dem XML gelesen (siehe [oltpbench-master/src/com/oltpbenchmark/DBWorkload.java](../oltpbench-master/src/com/oltpbenchmark/DBWorkload.java)).
  - **Granularität:** sehr fein (z.B. +1 Schritte). Sehr gut für RQ2.
- `works/work/time`: Messdauer einer Work-Phase (Sekunden). Wird pro Phase geparst (siehe [oltpbench-master/src/com/oltpbenchmark/DBWorkload.java](../oltpbench-master/src/com/oltpbenchmark/DBWorkload.java)).
  - **Granularität:** fein, aber verändert primär die *Stichprobenlänge* (nicht die inhaltliche Last). Für RQ2 eher als „Stabilisierung“ (mehr Messzeit) als als inhaltliche Variation.
- `works/work/warmup`: Warmup-Zeit (Sekunden) vor dem Messen (gleiche Parsing-Stelle wie `time`).
  - **Granularität:** fein, beeinflusst Messqualität und Gesamtdauer; methodisch eher Setup-Parameter.
- `works/work/rate`: Rate-Limit pro Phase. Kann numerisch sein oder `unlimited`/`disabled` (Parsing/Validierung in [oltpbench-master/src/com/oltpbenchmark/DBWorkload.java](../oltpbench-master/src/com/oltpbenchmark/DBWorkload.java)).
  - **Granularität:** sehr fein (z.B. +50/+100). Sehr gut für RQ2.
- `works/work/active_terminals`: wie viele Terminals in *dieser Phase* aktiv sind (Parsing in [oltpbench-master/src/com/oltpbenchmark/DBWorkload.java](../oltpbench-master/src/com/oltpbenchmark/DBWorkload.java)).
  - **Granularität:** sehr fein; nützlich, wenn du `terminals` global fix lassen willst, aber pro Phase „sanft“ variieren möchtest.
- `works/work/weights`: Transaktionsmix (Liste von Gewichten); Länge muss zu `transactiontypes` passen (Validierung/Handhabung in [oltpbench-master/src/com/oltpbenchmark/DBWorkload.java](../oltpbench-master/src/com/oltpbenchmark/DBWorkload.java)).
  - **Granularität:** sehr fein (z.B. einzelne Gewichte um ±1 ändern), aber nur sinnvoll, wenn mehrere Transaction Types existieren.
  - **Hinweis für „kleine Abstände“:** Wenn du Gewichte variierst, halte die Summe konstant und ändere nur 1–2 Einträge pro Schritt, sonst ist der „Abstand“ schwer zu argumentieren.

#### `scalefactor`: Daten-/Skalierung, aber benchmark-spezifische Semantik

`scalefactor` wird als `double` aus dem XML gelesen (siehe [oltpbench-master/src/com/oltpbenchmark/DBWorkload.java](../oltpbench-master/src/com/oltpbenchmark/DBWorkload.java)), aber **wie** er die Datenmenge beeinflusst, ist benchmark-spezifisch (und häufig wird später gerundet/zu `int` gecastet).

Für unsere `W_pilot` ist die Semantik im Checkout wie folgt:

- `tpcc`: `scalefactor` wird als Anzahl Warehouses interpretiert (siehe [oltpbench-master/src/com/oltpbenchmark/benchmarks/tpcc/TPCCBenchmark.java](../oltpbench-master/src/com/oltpbenchmark/benchmarks/tpcc/TPCCBenchmark.java)). Zusätzlich muss `terminals >= warehouses` gelten.
  - **Granularität:** eher grob (Warehouses sind effektiv ganzzahlig).
- `ycsb`: #Records wird als `RECORD_COUNT * scalefactor` bestimmt (siehe [oltpbench-master/src/com/oltpbenchmark/benchmarks/ycsb/YCSBLoader.java](../oltpbench-master/src/com/oltpbenchmark/benchmarks/ycsb/YCSBLoader.java) und [oltpbench-master/src/com/oltpbenchmark/benchmarks/ycsb/YCSBConstants.java](../oltpbench-master/src/com/oltpbenchmark/benchmarks/ycsb/YCSBConstants.java)).
  - **Granularität:** potenziell fein, weil `scalefactor` nicht zwingend ganzzahlig sein muss und gerundet wird.
- `smallbank`: #Accounts wird als `NUM_ACCOUNTS * scalefactor` bestimmt (siehe [oltpbench-master/src/com/oltpbenchmark/benchmarks/smallbank/SmallBankBenchmark.java](../oltpbench-master/src/com/oltpbenchmark/benchmarks/smallbank/SmallBankBenchmark.java) und [oltpbench-master/src/com/oltpbenchmark/benchmarks/smallbank/SmallBankConstants.java](../oltpbench-master/src/com/oltpbenchmark/benchmarks/smallbank/SmallBankConstants.java)).
  - **Granularität:** potenziell fein (fraktionaler `scalefactor` möglich; wird gerundet).
- `voter`: `scalefactor` skaliert die Anzahl Contestants (gerundet und zusätzlich begrenzt), siehe [oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterUtil.java](../oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterUtil.java) und [oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterConstants.java](../oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterConstants.java).
  - **Granularität:** eingeschränkt (kleiner Wertebereich + Cap). Für RQ2 eher ungeeignet.
- `noop`: hat keine Daten; `scalefactor` ist als Einflussfaktor nicht relevant (siehe Kommentar in [oltpbench-master/config/sample_noop_config.xml](../oltpbench-master/config/sample_noop_config.xml)).

#### Praktische Empfehlung für RQ1 vs. RQ2 (für unsere W_pilot)

- Für RQ1 (Workload-Typen, grobe Unterschiede): nutze pro Benchmark eher **grobe Stufen** (z.B. `terminals` oder `rate` in größeren Sprüngen) und variiere vorrangig **zwischen Benchmarks**.
- Für RQ2 (kleine Abstände innerhalb eines Benchmarks): nutze **fein-granulare** Achsen:
  - `smallbank`, `ycsb`: `scalefactor` (feine Leiter) oder `rate`/`terminals` (sehr fein).
  - `tpcc`: primär `terminals`/`rate`/`active_terminals` (weil `scalefactor` Warehouses grob macht und an `terminals` gekoppelt ist).
  - `voter`: `terminals`/`rate`/`active_terminals`.
  - `noop`: `rate`/`terminals`/`time` (als Harness-/Pipeline-Test; inhaltliche „Workload“-Variation ist hier naturgemäß begrenzt).


## 2) Was bedeutet das für PostgreSQL?

### 2.1 OLTPBench verbindet sich per JDBC
- OLTPBench startet PostgreSQL nicht selbst. Es verbindet sich zu einer laufenden Instanz über JDBC.
- Konsequenz für unsere Runner:
  - PostgreSQL-Instanz/Datadir/Port/Socket muss pro Run reproduzierbar bereitgestellt werden.
  - Das OLTPBench-XML muss auf diese Instanz zeigen (passende `DBUrl`, User/Pass).

### 2.2 Schema/DDL und Dialects
- Beim `--create` verwendet OLTPBench DDL-Dateien aus dem jeweiligen Benchmark-Modul (`ddls/`).
- Für einige Benchmarks gibt es explizit PostgreSQL-DDLs (z.B. `tpcc-postgres-ddl.sql`). Das erhöht die Chance, dass `--create/--load/--execute` auf PostgreSQL „einfach läuft“.
- Zusätzlich existieren (je Benchmark) optional Dialect-Dateien (`dialects/postgres-dialects.xml`), die SQL an PostgreSQL anpassen.

### 2.3 Was macht einen Workload „verschieden“?
Für die spätere Workload-Auswahl (RQ1/RQ2) ist nützlich, zwei Ebenen zu unterscheiden:

- **Workload-Typ (RQ1-geeignet):** anderer Benchmark ⇒ anderes Schema + andere Transaktionen/Query-Arten.
- **Workload-Leiter/Variation (RQ2-geeignet):** gleicher Benchmark, aber ein Parameter wird diskret variiert (z.B. `scalefactor` oder `terminals`).


## 3) Benchmark-Katalog: Welche Benchmarks gibt es (Quellenabgleich)?

### 3.1 Quelle: Upstream README
Siehe: [oltpbench-master/README.md](../oltpbench-master/README.md)

Genannte Benchmarks:
- `tpcc`, `wikipedia`, `resourcestresser`, `twitter`, `epinions`, `tatp`, `auctionmark`, `seats`, `ycsb`, `jpab`, `chbenchmark`, `voter`, `sibench`, `smallbank`, `linkbench`

### 3.2 Quelle: OLTPBench Wiki (Liste aus `./oltpbenchmark --help`, wie im Wiki gezeigt)
Siehe: https://github.com/oltpbenchmark/oltpbench/wiki (Abschnitt „Target Benchmarks“)

Im Wiki-Beispiel gelistete Benchmarks:
- `tpcc`, `tatp`, `wikipedia`, `resourcestresser`, `twitter`, `epinions`, `ycsb`, `jpab`, `seats`, `auctionmark`

### 3.3 Quelle: Mühlbauer et al. (H2 + OLTPBench; tatsächlich verwendete Templates)
Siehe: [Mühlbauer Arbeit/.../workloads_for_config/](../M%C3%BChlbauer%20Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/templates/workloads_for_config)

Verwendete Benchmark-Familien:
- `tpcc`, `ycsb`, `smallbank`, `voter`

Sichtbare Workload-Varianten (Templates; i.d.R. Variation über `scalefactor`):
- `tpcc2`, `tpcc8`, `ycsb600`, `ycsb2400`, `smallbank1`, `smallbank10`, `voter2`, `voter16`

### 3.4 „Ground truth“ in diesem Repo-Checkout: registrierte Plugins (`-b <benchmark>`)
Siehe: [oltpbench-master/config/plugin.xml](../oltpbench-master/config/plugin.xml)

Registriert sind:
- `tpcc`, `tpch`, `tatp`, `wikipedia`, `resourcestresser`, `twitter`, `epinions`, `ycsb`, `jpab`, `seats`, `auctionmark`, `chbenchmark`, `voter`, `linkbench`, `sibench`, `noop`, `smallbank`, `hyadapt`


## 4) Resultierende Auswahl: Benchmarks, die wir realistisch nutzen können (PostgreSQL)

Pragmatisches Kriterium (für einen stabilen Start):
- Benchmarks mit expliziten PostgreSQL-DDLs/Dialects sind für `create/load/execute` typischerweise robuster.
- Benchmarks mit generischer DDL können funktionieren, sind aber weniger „explizit abgesichert“.

### 4.1 Sehr wahrscheinlich robust auf PostgreSQL (explizite `*-postgres-ddl.sql` im Checkout vorhanden)
- `tpcc`, `tpch`, `tatp`, `wikipedia`, `twitter`, `epinions`, `ycsb`, `seats`, `auctionmark`, `chbenchmark`, `hyadapt`

### 4.2 Wahrscheinlich nutzbar (generische DDLs; in der Praxis oft PostgreSQL-kompatibel)
- `smallbank`, `voter`, `linkbench`, `sibench`, `noop`, `resourcestresser`

### 4.3 Eher ungeeignet/unsicher als Startpunkt
- `jpab` (DDL-File ist im Checkout leer; unklar, ob `--create/--load` sinnvoll funktioniert)


## 5) Einzeiler: Was steckt hinter den nutzbaren Benchmarks?

Hinweis: Die Einzeiler sind als **praktische Kurzbeschreibung** für die Pilot-/Runner-Planung gedacht (nicht als vollständige Spezifikation). Die genaue Ausführung ergibt sich aus dem jeweiligen Benchmark-Modul + dem Workload-XML.

### 5.1 Sehr wahrscheinlich robust auf PostgreSQL
- `tpcc`: Klassischer OLTP-Order-Entry-Benchmark mit eigenem Schema und mehreren Transaktionstypen; guter „schwerer“ Standard.
- `tpch`: Query-orientierter Benchmark (Decision-Support/Analytik-Charakter); tendenziell OLAP-lastiger als klassische OLTP-Workloads.
- `tatp`: Telephony-Transaktionsbenchmark; kurze, stark strukturierte Transaktionen.
- `wikipedia`: Web-/Wiki-artiger Workload mit eigenem Schema und gemischten Operationen.
- `twitter`: Social-/Microblogging-artiger Workload; eigenes Schema und typische Social-Operationen.
- `epinions`: Review/Rating-artiger Workload; eigenes Schema und Operationen rund um Users/Items/Reviews.
- `ycsb`: CRUD/Key-Value-artiger Record-Workload mit variierbarem Read/Write-Mix; sehr gut als kontrollierbare Leiter.
- `seats`: Airline-Reservation-artiger Workload; komplexeres Schema, tendenziell höherer Setup-/Laufzeitaufwand.
- `auctionmark`: Auktions-/Bidding-artiger Workload; komplexeres Schema und Transaktionslogik.
- `chbenchmark`: Hybrid-Workload (kombiniert OLTP- und analytische Aspekte); methodisch interessant, oft aufwendiger.
- `hyadapt`: HyAdapt-Benchmark-Modul; eigenes Schema/Prozeduren (als Pilot erst nach Smoke-Test empfehlen).

### 5.2 Wahrscheinlich nutzbar
- `smallbank`: Sehr kleines Banking-Schema (Accounts/Savings/Checking) mit einfachen Transaktionen; ideal für schnelle Pilots.
- `voter`: Kleiner, fokussierter Voting-Workload mit wenigen Tabellen/Views; gut für Debugging und schnelle Messungen.
- `linkbench`: Link-/Graph-artiges Schema (Nodes/Links/Counts); stärker struktur-/indexlastig.
- `sibench`: Minimaler Snapshot-Isolation-Test (sehr kleines Schema); gut als stabiler Sanity-Workload.
- `noop`: Minimalbenchmark, primär als Harness-/Pipeline-Smoke-Test (DB-Connect, Outputs, Runner-Logik).
- `resourcestresser`: Vereinfachtes Schema zum Erzeugen von Ressourcendruck/Contention; nützlich für Sizing, weniger „realistische App“.


## 6) Empfehlung für die Vorstudie (W_pilot)
Klein starten und kompatibel zu Mühlbauer:
- `smallbank`, `ycsb`, `tpcc`, `voter`
- optional zusätzlich: `noop` (ultraschneller Smoke-Test, bevor teure Runs gestartet werden)
