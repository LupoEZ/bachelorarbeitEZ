---
title: "Voter (OLTPBench) – Workload-Leitern für RQ2"
scope: "PostgreSQL Messungen (BachelorarbeitEZ)"
status: "living"
created: 2026-05-27
---

# Voter (OLTPBench) – Workload-Leitern (RQ2)

Ziel dieser Datei: Konsolidierte Design-Notizen für **Workload-Leitern** (graduelle Workload-Variationen) für den OLTPBench-Workload **`voter`**.

**Wichtiger RQ2-Budget-Constraint:** Keine Kreuzprodukte (kein Grid) über mehrere Leiterparameter. Stattdessen **one-factor-at-a-time**: pro Messkampagne wird **eine** Leiter variiert, alle anderen Workload-Parameter bleiben fix.

## Kontext: Was ist `voter`?

- `voter` ist ein OLTP-/Microbenchmark mit einer kurzen, konfliktreichen Transaktion (Voting).
- Upstream ist in den Standard-Configs effektiv nur **eine** Transaction Type aktiv: `Vote`.
- Die Workload ist sensitiv auf (i) **Concurrency** (`terminals`) und (ii) **Contention** (v.a. bei hoher Parallelität).

### Semantik der zentralen Parameter (code-basiert)

- **`terminals` = Concurrency (Anzahl Worker/Threads)**
  - Upstream wird genau `workConf.getTerminals()` mal ein Worker erzeugt.
- **`scalefactor` skaliert *nicht* beliebig die Datenmenge**, sondern die Anzahl **Contestants** – und wird dabei **gekappt**:
  - `numContestants = VoterUtil.getScaledNumContestants(workConf.getScaleFactor())`
  - In `getScaledNumContestants` gilt:
    - `num_contestants = round(NUM_CONTESTANTS * scaleFactor)`
    - danach Clamp auf `[1, max_contestants]`, wobei `max_contestants` die Länge einer **fixen Namensliste** ist.

Konkretes Beispiel (für die aktuelle Upstream-Version im Repo):
- `NUM_CONTESTANTS = 6`
- `max_contestants = len(CONTESTANT_NAMES_CSV.split(","))` (aktuell 11)
- Damit gilt: ab `scalefactor \gtrsim 11/6 \approx 1.83` ist `num_contestants` bereits am Cap und weitere Erhöhung von `scalefactor` ändert die effektive Workload nicht mehr.

Konsequenz:
- `scalefactor` ist als „graduelle Leiter“ nur in einem kleinen Bereich sinnvoll (bis zum Cap).
- Werte wie `sf=10` (wie in den Vorstudie-Templates) sind bereits im gekappten Bereich und verändern die effektive Contestant-Anzahl nicht weiter.

## Fixierte Baseline-Parameter (für Throughput-Messung)

Wenn **Throughput** die primäre Performance-Metrik ist:

- `time`: zunächst fix auf **60s**
- `rate`: **nicht** als Leiter verwenden
  - Entweder `rate=unlimited` (bevorzugt, wenn unterstützt/kompatibel mit eurem Runner) oder
  - `rate` so hoch wählen, dass die Runs praktisch nicht rate-limited sind

Hinweis: In den vorhandenen Vorstudie-Templates ist `rate=10000` gesetzt.

## Relevante Constraints (praktisch/hart)

- `terminals` ist Integer.
- **`scalefactor` hat eine harte Obergrenze in seiner Wirkung**, weil die Contestants-Anzahl an eine feste Namensliste gebunden ist (Cap/Clamp im Code).
- **`weights`/Mix-Variation ist praktisch nicht vorhanden**, weil Upstream in den Standard-Configs nur eine Transaction Type (`Vote`) deklariert.
- In den bisherigen Leiter-Experimenten zeigte sich zusätzlich ein **praktisches Concurrency-Limit**: `terminals=128` funktionierte nicht, während die darunter getesteten Werte lauffähig waren.

## Leiter-Kandidaten (RQ2)

Nach unserem aktuellen Stand bleiben (bei Throughput-Setup und fixem `time=60`) als sinnvolle Leiter für RQ2:

- Metrisch: `terminals`

Und *nicht* sinnvoll als Leiter:
- Metrisch: `scalefactor` (wegen Cap; s.u.)
- Strukturell: `weights` (nur ein Transaction Type)

### 1) Metrische Leiter: `terminals` (bei konstantem `scalefactor`)

**Einschätzung:** Sehr sinnvoll und günstig, weil create/load nicht verändert wird.

**Baseline-Fix (naheliegend, weil in Vorstudie vorhanden):**
- `scalefactor = 10` konstant (existiert als Template; effektiv im gekappten Bereich)
- `time=60`, `rate=unlimited` (oder sehr hoch)
- `terminals` ist die Leiter

**Leiter-Design (Stufen-Konzept):**
- Stufen geometrisch/hybrid: kleine Schritte am Anfang, später gröber.
- **Stop-Kriterium (Pilot-geleitet):** Leiter abbrechen, wenn Throughput über 2–3 Stufen praktisch nicht mehr steigt (Plateau) oder die Varianz stark dominiert („nur noch Noise“).
- Zusätzlich gilt aus den bisherigen Experimenten: Werte in der Größenordnung `terminals=128` sind aktuell nicht mehr robust lauffähig.

**Beispiel-Stufen (Startpunkt):**
- 14 Stufen: `terminals ∈ {1, 2, 4, 6, 8, 10, 12, 16, 20, 24, 32, 40, 50, 64}`

**Repo-Beispiele:**
- `terminals=10`
- `terminals=32`

**Aktueller empirischer Stand:**
- Alle bisher getesteten kleineren `terminals`-Werte funktionierten.
- `terminals=128` schlug fehl und markiert damit aktuell eine praktische Obergrenze oberhalb der dokumentierten Beispielstufen.

## Referenzen im Repo

- Aktive PostgreSQL-Templates (zeigen `scalefactor`, `terminals`, `time`, `rate`, `weights=100`, und `transactiontypes`):
  - BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/voter_sf10_t10_time60_rate10000.xml
  - BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/voter_sf10_t32_time60_rate10000.xml
- Upstream-Sample (gleiche Struktur, aber andere Default-Zeit):
  - oltpbench-master/config/sample_voter_config.xml
- `terminals`-Interpretation (Worker/Concurrency):
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterBenchmark.java
- `scalefactor`→Contestants + Cap/Clamp:
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterUtil.java
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/VoterConstants.java
- Procedure/Transaction Types (nur `Vote`):
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/voter/procedures/Vote.java
