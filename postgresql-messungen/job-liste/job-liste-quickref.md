---
title: "Job-Liste Quickref: Workloads, Limits, Skalierung, Performance-KPIs"
scope: "PostgreSQL Messungen (BachelorarbeitEZ)"
status: "living"
created: 2026-05-27
---

# Job-Liste Quickref (OLTPBench × PostgreSQL)

Ziel: 1-seitige Referenz für die Erstellung der Job-Liste (Run-IDs/CSV), damit Workload-Auswahl, praktische Upper Limits, skalierbare Achsen und Performance-KPIs schnell nachschlagbar sind.

Workloads für Job-Liste: **smallbank**, **ycsb**, **tpcc**, **voter**.

## Kontext: Forschungsfragen (Wortlaut)

Zentrale Fragestellung:
> Verändern sich Unsicherheitsmetriken abhängig vom Workload?

#### RQ1 – Workload-Sensitivität von Unsicherheiten
- Variieren Unsicherheitsmetriken (Coverage, Intervallbreite) zwischen Workloads?
- Welche Einflüsse stammen von Konfigurationen, welche von Workloads?
  - Konfigurationsbedingte Unsicherheit 
    - Unterschiedliche **Feature-Kombinationen** (Konfigurationen) 
    - → unterschiedliche Performance 
    - → Modell muss komplexe Feature-Interaktionen lernen 
    - → Unsicherheit entsteht durch **strukturelle Modellkomplexität** 
    ➡️ Diese Art von Unsicherheit ist in der Forschung zu konfigurierbaren Systemen bereits gut untersucht.
  - Workload-Bedingte Unsicherheit 
    - Gleiche Konfiguration 
    - Unterschiedliche **Inputs / Workloads** 
    - → unterschiedliche Ausführungswege, Cache-Nutzung, I/O-Muster, etc. 
    - → gleiche Konfiguration verhält sich **instabil** über Workloads hinweg 
    ➡️ **Hier entsteht Unsicherheit durch den Input**, nicht durch die Konfiguration.
- Lassen sich Workloads anhand von Unsicherheitsmustern gruppieren?
- Wie stabil ist das Verhalten innerhalb und zwischen Gruppen?

#### RQ2 – Änderung von Unsicherheiten basierend auf Workload-Änderungen
- Wie verändern sich Unsicherheiten in ML-basierten Performance-Modellen, wenn sich ein Workload gezielt und graduell ändert?
- Welche Arten von Workload-Änderungen beeinflussen Unsicherheiten?
  - metrische Änderungen (z.B. Skalierungsfaktoren, Größen)
  - strukturelle Änderungen (z.B. Feature-Zusammensetzung, Flags)
- Gibt es Schwellen oder lokale Effekte, ab denen Unsicherheiten stark variieren?
- Ändern sich Unsicherheiten global oder nur für bestimmte Konfigurationen / Features?
  - Kein Transfer-Learning
  - Modell bleibt fix, Fokus liegt ausschließlich auf der Unsicherheit

Bezug zur Job-Liste:
- RQ1: verschiedene Workloads/Inputs sind ausreichend.
- RQ2: Workloads müssen über einzelne Parameter **granular** variierbar sein (Workload-Leiter).

## Gemeinsame Stellschrauben (XML)

- `terminals`: Concurrency (Anzahl Clients/Worker). Sehr fein skalierbar.
- `works/work/time`: Dauer der Execute-Phase (Sekunden). Muss für nicht-serial > 0 sein.
- `works/work/rate`: Arrival-Rate-Limit pro Phase.
  - `unlimited`: nicht rate-limited (DB limitiert Throughput)
  - Zahl: Throughput wird gedeckelt auf `min(DB-Kapazität, rate)`
- `works/work/weights`: Transaktionsmix. Fein skalierbar, aber nur sinnvoll, wenn mehrere Transaction Types aktiv sind.

Konsequenz für KPI-Design:
- Für „max performance“ pro (Workload × PG-Config): **`rate=unlimited`**, KPI = **observed throughput**.
- Für „performance under fixed load“: **fixes `rate`**, KPI = **Latency-Quantile** (p95/p99) bei diesem Lastniveau.

## Kapazitätsmodell (Sizing) für Messkampagnen

Annahme für grobe Planung:
- Execute-Zeit bleibt bei **`time=60`**.
- End-to-End Run (create+load+execute + Overhead) wird konservativ auf **~5 Minuten** gerundet.

Rechnung (pro Node):
- Runs pro Stunde: $60 / 5 = 12$
- Runs pro Tag: $12 \cdot 24 = 288$ ⇒ **gerundet ~300 Runs/Tag/Node**

Beispielrechnung (Cluster/Partition):
- Wenn du z.B. **10 Nodes** für **10 Tage** effektiv durchlaufen lässt:
  - Gesamtbudget: $300 \cdot 10 \cdot 10 = 30{,}000$ Runs

Da die Job-Liste typischerweise eine Matrix $C \times W \times V$ abbildet:
- $C$: Anzahl PostgreSQL-Konfigurationen
- $W$: Workload-Typen (hier 4)
- $V$: Stufen einer Workload-Leiter (granulare Variation für RQ2)

Konsequenz (Budget-Split ohne Run-Wiederholungen):
- Pro PostgreSQL-Konfiguration: $30{,}000 / 100 = 300$ Runs/Config
- Pro Workload-Typ (hier 4): $300 / 4 = 75$ Runs pro Workload-Typ

Damit bleiben pro (Workload-Typ × PG-Config) **~75 Runs**. Wenn du für RQ2 genau *eine* Leiter mit $V$ Stufen definierst und jede Stufe einmal misst, gilt als Daumenregel: **$V \le 75$**.

Wichtig (Budget-Constraint für RQ2): Es werden **keine Kreuzprodukte** aus mehreren Leitern gebildet. Stattdessen werden pro Workload **statische Baselines** genutzt und dann genau **eine** Leiter (metrisch *oder* strukturell) graduell variiert („one-factor-at-a-time“).

Beispiel:
- $V=10$ heißt: pro (Workload-Typ × PG-Config) werden 10 Leiterstufen gemessen (10 Runs) und es bleiben noch ~65 Runs Budget für zusätzliche Leiter(n) oder feinere Stufen.

## Quick-Tabelle (pro Workload)

| Workload | Praktische Upper Limits / Constraints | Granular skalierbare Faktoren | KPI-Empfehlung (Performance) |
|---|---|---|---|
| **tpcc** | **Constraint:** `terminals >= warehouses` (Warehouses = `int(scalefactor)`), sonst Assertion/Fehler. In den bisherigen Leiter-Experimenten zeigte sich kein praktisches Upper Limit; nach Anpassung der Transaction Isolation im Base-Template liefen die getesteten Konfigurationen stabil. | `scalefactor` (Warehouses; effektiv ganzzahlig, grob), `terminals` (fein; muss ≥ Warehouses), `rate` (fein), `weights` (fein), `time` (fein; Stichprobenlänge) | Standard: `rate=unlimited`, KPI = Throughput (req/s). Optional: zusätzlich p95/p99 Latency. |
| **ycsb** | Kein harter Code-Cap für `scalefactor`, aber in den bisherigen Experimenten klares **praktisches Limit**: `sf=9600` funktionierte nicht, und bei mehreren ressourcenintensiven PostgreSQL-Konfigurationen schlugen auch Werte **oberhalb `sf=1200`** fehl. Daher aktuell konservativ: obere Grenze `sf=1200`, robuste Baseline für andere Leitern `sf=400`. | `scalefactor` (Records; fein, aber Daten-Setup kann teuer werden), `terminals` (fein), `weights`/Mix (fein), `time` | Standard: `rate=unlimited`, KPI = Throughput. Bei festen `rate`: p95/p99 Latency als Stabilitäts-/SLO-KPI. |
| **smallbank** | Kein harter Code-Cap, aber #Accounts wächst linear mit `scalefactor` (Basis ist groß). Der aktuelle empirische Stand ist klar: `sf <= 10` funktioniert, `sf > 10` scheitert reproduzierbar. Im gezielten Grenztest schlugen alle Runs oberhalb `sf10` mit `FATAL: sorry, too many clients already` fehl; wahrscheinlich erzeugt der OLTPBench-SmallBank-Loader dann zu viele gleichzeitige DB-Verbindungen. | `scalefactor` (Accounts; fein möglich, aber praktisch aktuell auf `sf=1..10` begrenzt), `terminals` (fein), `weights` (fein), `time` | Standard: `rate=unlimited`, KPI = Throughput; optional p95/p99 Latency. |
| **voter** | **Cap:** `scalefactor` skaliert Contestants, wird aber auf eine Maximalzahl gekappt (durch feste Namensliste). Damit ist `scalefactor` als „Leiter“ nur begrenzt sinnvoll.
Praktisches Limit eher über `terminals`/Contention. In den bisherigen Experimenten war `terminals=128` nicht mehr lauffähig; niedrigere getestete Werte funktionierten. | `terminals` (fein), `weights` (falls relevant), `time`. `scalefactor` eher nur in kleinem Bereich sinnvoll (sonst Cap). | Standard: `rate=unlimited`, KPI = Throughput. Für RQ2-Leiter eher `terminals` statt `scalefactor`. |

## Konkrete Referenzen im Repo (für Details)

### Vorstudie-Templates (PostgreSQL)
Diese XMLs zeigen das aktuelle Pattern (u.a. `time=60`, unterschiedliche `terminals`/`rate`/`scalefactor`):
- smallbank/ycsb/tpcc/voter Templates: BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/

### Code-Stellen für harte Constraints / Caps (OLTPBench-Checkout)
- TPC-C Constraint `terminals >= warehouses`: oltpbench-master/src/com/oltpbenchmark/benchmarks/tpcc/TPCCBenchmark.java
- Voter Contestants-Cap (Clamp):
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterUtil.java
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterConstants.java
- Rate/Time Semantik (Parsing + Pflicht `time>0`): oltpbench-master/src/com/oltpbenchmark/DBWorkload.java

### Mühlbauer et al. (Referenz-Artefakt im Repo)
- Workload-Templates (H2, aber identische Grundstruktur mit `time=60` und sehr hoher `rate`):
  - Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/h2/templates/workloads_for_config/

## Output-KPIs (welche Messwerte es gibt)

OLTPBench liefert (typisch) Zeitreihen + Summary/CSV:
- Throughput (req/s)
- Latenz (avg + Quantile, je nach Output)
- Optional pro Transaction Type

Für die Job-Liste wichtig: Entscheide pro Messkampagne explizit, ob du
- **(A)** max. Performance (rate=unlimited ⇒ Throughput als KPI), oder
- **(B)** Performance bei fixem Load (rate fix ⇒ Latency-Quantile als KPI)

als primäre Zielgröße verwendest.

## Übersicht Workloads und Metrische bzw. Strukturelle Leiter

Hinweis: Eine „Leiter“ ist für RQ2 ein Workload-Parameter, den du gezielt und graduell veränderst; $V$ ist die Anzahl der Leiterstufen (Varianten), die du daraus konstruierst.

RQ2-Budget-Constraint: **Keine Kreuzprodukte** über mehrere Leiterparameter. Pro Workload wird jeweils nur **eine** Leiter variiert, alle anderen Workload-Parameter bleiben fix.

### tpcc

- Benchmark-Charakter: OLTP-Workload (TPC-C-ähnlicher Mix) mit mehreren Transaction Types; stark sensitiv auf Concurrency und DB-Setup.

Metrische Leiter (graduell skalierbar):
- `terminals` (Min-Konzept: 1; Max-Konzept: bis Sättigung/Contention). **Constraint:** `terminals >= warehouses` (Warehouses = `int(scalefactor)`). Realistische Startwerte im Repo: `terminals=2` bei `sf=2` und `terminals=8` bei `sf=8`.
- `scalefactor` (= Warehouses; Min-Konzept: 1; Max-Konzept: durch Load/IO/Walltime begrenzt). Realistische Startwerte im Repo: `sf=2`, `sf=8`.

Strukturelle Leiter (graduell definierbar):
- `weights` (Transaktionsmix): Konzept: stufenweise Read/Write/„Heavy“-Anteile verschieben. Extreme als Definition: „Default-Mix“ vs. „eine Transaktion dominiert“ (z.B. 90% auf einen Typ, Rest verteilt).

### ycsb

- Benchmark-Charakter: Key-Value / CRUD-orientierter OLTP-/Microbenchmark (YCSB-ähnlich), sehr geeignet für kontrollierte Mix- und Lastvariationen.

Metrische Leiter:
- `terminals` (Min-Konzept: 1; Max-Konzept: bis Sättigung). Realistische Startwerte im Repo: `terminals=50`.
- `scalefactor` (Datenmenge; Min-Konzept: klein; Max-Konzept: praktisch aktuell durch Stabilität begrenzt). Aus den bisherigen Experimenten: `sf=9600` funktionierte nie; oberhalb `sf=1200` gab es bei mehreren ressourcenintensiven PostgreSQL-Konfigurationen Ausfälle.
- Für die anderen Leitern ist aktuell `sf=400` die robuste Baseline; als obere konservative Grenze gilt derzeit `sf=1200`.

Strukturelle Leiter:
- `weights` (Operation-Mix): Konzept: graduell zwischen read-heavy und write-heavy verschieben. Extreme: „fast nur Reads“ vs. „hoher Write/Update-Anteil“.

### smallbank

- Benchmark-Charakter: OLTP-/Microbenchmark mit Banking-Transaktionen (mehrere Prozeduren), typischerweise gut für Concurrency-/Mix-Experimente.

Metrische Leiter:
- `terminals` (Min-Konzept: 1; Max-Konzept: bis Sättigung). Realistische Startwerte im Repo: `terminals=1`.
- `scalefactor` (Datenmenge/Accounts; Min-Konzept: 1; Max-Konzept: durch Load/IO begrenzt). Realistische robuste Startwerte im Repo und in den aktuellen Experimenten: `sf=1` bis `sf=10`.
- Praktisch zeigten `sf=20` und `sf=50` in den bisherigen Experimenten keine erfolgreichen Runs.
- Ein zusätzlicher Grenztest bestätigte die Grenze noch klarer: alle Runs mit `sf11` bis `sf20` scheiterten reproduzierbar mit `too many clients already`.

Strukturelle Leiter:
- `weights` (Transaktionsmix): Konzept: graduell Anteile verschieben. Extreme: „Default-Mix“ vs. „eine Prozedur dominiert“.

### voter

- Benchmark-Charakter: OLTP-/Microbenchmark mit sehr kurzer, konfliktreicher Transaktion (Voting); gut für Contention/Concurrency-Effekte.

Metrische Leiter:
- `terminals` (Min-Konzept: 1; Max-Konzept: bis Sättigung/Contention). Realistische Startwerte im Repo: `terminals=10` und `terminals=32`; `terminals=128` erwies sich in den bisherigen Experimenten als nicht lauffähig.
- `scalefactor`: im Repo zwar vorhanden (`sf=10`), aber praktisch als Leiter eingeschränkt (Contestants werden gecappt) → für RQ2 eher vermeiden.

Strukturelle Leiter:
- In den aktuellen Templates effektiv keine (Mix ist `weights=100`). Wenn strukturelle Variation gewünscht ist, müsste sie explizit als alternative Konfiguration des Workloads definiert werden.
