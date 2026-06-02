---
title: "YCSB (OLTPBench) – Workload-Leitern für RQ2"
scope: "PostgreSQL Messungen (BachelorarbeitEZ)"
status: "living"
created: 2026-05-27
---

# YCSB (OLTPBench) – Workload-Leitern (RQ2)

Ziel dieser Datei: Konsolidierte Design-Notizen für **Workload-Leitern** (graduelle Workload-Variationen) für den OLTPBench-Workload **`ycsb`**.

**Wichtiger RQ2-Budget-Constraint:** Keine Kreuzprodukte (kein Grid) über mehrere Leiterparameter. Stattdessen **one-factor-at-a-time**: pro Messkampagne wird **eine** Leiter variiert, alle anderen Workload-Parameter bleiben fix.

## Kontext: Was ist `ycsb`?

- `ycsb` ist ein (synthetischer) Key-Value-artiger Workload mit mehreren Operationstypen (Read/Insert/Scan/Update/Delete/Read-Modify-Write).
- In euren Templates ist `scalefactor` für `ycsb` direkt als Datenmengen-Parameter dokumentiert:
  - **`scalefactor * 1000` = Anzahl Rows in `USERTABLE`**.
- Die Workload ist sensitiv auf (i) **Concurrency** (`terminals`), (ii) DB-Größe (`scalefactor`), (iii) den **Mix** der Operationen (`weights`).

## Fixierte Baseline-Parameter (für Throughput-Messung)

Wenn **Throughput** die primäre Performance-Metrik ist:

- `time`: zunächst fix auf **60s** (damit die Leiter wirklich Workload-Änderungen misst und nicht Messdauer)
- `rate`: **nicht** als Leiter verwenden
  - Entweder `rate=unlimited` (bevorzugt, wenn unterstützt/kompatibel mit eurem Runner) oder
  - `rate` so hoch wählen, dass die Runs praktisch nicht rate-limited sind
- `weights`: Default-Mix als Baseline (siehe unten)

## Relevante Constraints (praktisch/hart)

- `terminals` ist Integer.
- `weights` muss in Anzahl und Reihenfolge zu `transactiontypes` passen (6 Werte bei 6 Transaction Types).
- In den bisherigen Leiter-Experimenten zeigte sich ein klares **praktisches Stabilitätslimit** für `scalefactor`:
  - `sf=9600` funktionierte von Anfang an nicht.
  - Bei mehreren ressourcenintensiven PostgreSQL-Konfigurationen schlugen auch Werte **oberhalb `sf=1200`** fehl.
- Für die aktuelle Planung wird daher `sf=1200` als konservative Obergrenze behandelt.

## Leiter-Kandidaten (RQ2)

Nach unserem aktuellen Stand bleiben (bei Throughput-Setup und fixem `time=60`) als sinnvolle Leiter für RQ2:

- Metrisch: `terminals`
- Metrisch: `scalefactor`
- Strukturell: `weights` (Operationsmix)

### 1) Metrische Leiter: `terminals` (bei konstantem `scalefactor`)

**Einschätzung:** Macht Sinn und ist verhältnismäßig günstig, weil create/load nicht verändert wird.

**Baseline-Fix (empirisch angepasst):**
- `scalefactor = 400` konstant (entspricht 400k Rows in `USERTABLE`)
- `terminals` ist die Leiter

**Wichtige Beobachtung aus den bisherigen Experimenten:**
- Als die Baseline für andere Runs noch bei `scalefactor = 1200` lag, schlugen viele Runs der `terminals`- und `weights`-Leitern ebenfalls fehl.
- Mit `scalefactor = 400` zeigte sich eine deutlich robustere Baseline für unterschiedliche ressourcenintensive PostgreSQL-Konfigurationen.

**Leiter-Design (Stufen-Konzept):**
- Stufen können geometrisch oder „hybrid“ sein (kleine Schritte am Anfang, später gröber).

**Beispiel-Stufen (nur als Startpunkt):**
- 14 Stufen: `terminals ∈ {1, 2, 4, 6, 8, 10, 12, 16, 20, 24, 32, 40, 50, 64}`

**Offene Frage / experimentell klären:**
- „Bis wann existieren Unterschiede?“ → per kurzem Pilot messen: ab welchem `terminals` ist Throughput praktisch gesättigt oder wird nur noch noisiger.

### 2) Metrische Leiter: `scalefactor` (bei konstantem `terminals`)

**Klarstellung:** Für `ycsb` ist `scalefactor` als Leiter direkt eine Leiter über **Datenmenge**:

- `rows_in_usertable = 1000 * scalefactor`

**Einschätzung:** Klingt gut als zweite mögliche Leiter – aber sie ist **experimentell teurer** (create/load-Overhead wächst mit `scalefactor`).

**Baseline-Fix (empirisch angepasst):**
- `terminals = 40` konstant
- `scalefactor` ist die Leiter

**Leiter-Design (Stufen-Konzept):**
- Für RQ2: eher **wenige** Stufen, um Overhead klein zu halten.
- Stufen sollten nicht zu eng sein (sonst viel Aufwand für wenig inhaltliche Änderung).

**Aktuell robuste Beispiel-Stufen:**
- 5 Stufen: `scalefactor ∈ {50, 100, 200, 400, 1200}`
  - entspricht `{50k, 100k, 200k, 400k, 1.2M}` Rows in `USERTABLE`
- Werte oberhalb `1200` werden aktuell nicht mehr als robuste Leiterstufen betrachtet.

**Ergebnis der bisherigen Vorab-Klärung:**
- Höhere `scalefactor`-Werte sind nicht nur teurer, sondern wurden auch instabil:
  - `sf=9600` funktionierte nie.
  - Oberhalb `sf=1200` traten je nach PostgreSQL-Konfiguration wiederholt Fehlschläge auf.
- Daher wird die aktuelle Leiter konservativ bei `sf=1200` abgeschnitten.

### 3) Strukturelle Leiter: `weights` (Operationsmix)

**Einschätzung:** Klingt gut, weil man die Workload strukturell verändert, ohne Datenmenge oder Concurrency zu ändern.

**Was bedeuten die `weights` konkret?**
In den aktuellen `ycsb`-Templates stehen 6 Transaction Types in genau dieser Reihenfolge:

1) `ReadRecord`
2) `InsertRecord`
3) `ScanRecord`
4) `UpdateRecord`
5) `DeleteRecord`
6) `ReadModifyWriteRecord`

Das `weights`-Feld hat entsprechend 6 Werte und wird in dieser Reihenfolge interpretiert.

**Baseline (aus Vorstudie-Templates):**
- `weights = 50,5,15,10,10,10`
**Leiter-Design (graduelle strukturelle Änderung):**
- Wähle genau *einen* Weight als Leiter (z.B. `ReadRecord`-Anteil) und erhöhe ihn stufenweise.
- Die anderen Weights werden proportional reduziert, sodass die Summe konstant bleibt.
- Grundsätzlich sind damit für `ycsb` **6 getrennte Mix-Leitern** möglich, also je eine Leiter für:
  - `ReadRecord`
  - `InsertRecord`
  - `ScanRecord`
  - `UpdateRecord`
  - `DeleteRecord`
  - `ReadModifyWriteRecord`

**Beispiel-Idee (Konzept):**
- Start vom Baseline-Mix und verschiebe in Stufen z.B. +10%, +20%, +30%… auf `ReadRecord`,
  während die restlichen 5 Anteile proportional sinken.

**XML-Beispiel (Mapping `transactiontypes` ↔ `weights`):**

```xml
<transactiontypes>
  <transactiontype>
    <name>ReadRecord</name>
  </transactiontype>
  <transactiontype>
    <name>InsertRecord</name>
  </transactiontype>
  <transactiontype>
    <name>ScanRecord</name>
  </transactiontype>
  <transactiontype>
    <name>UpdateRecord</name>
  </transactiontype>
  <transactiontype>
    <name>DeleteRecord</name>
  </transactiontype>
  <transactiontype>
    <name>ReadModifyWriteRecord</name>
  </transactiontype>
</transactiontypes>

<works>
  <work>
    <time>60</time>
    <rate>10000</rate>
    <weights>50,5,15,10,10,10</weights>
  </work>
</works>
```

## Referenzen im Repo

- Aktive PostgreSQL-Templates (zeigen `scalefactor`, `terminals`, `time`, `rate`, `weights`, `transactiontypes`-Reihenfolge):
  - BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/ycsb_sf1200_t50_time60_rate10000.xml
  - BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/ycsb_sf2400_t50_time60_rate10000.xml
- Upstream-Samples (zeigen alternative Default-Werte für `terminals`/`weights`):
  - oltpbench-master/config/sample_ycsb_config.xml
  - oltpbench-master/config/sample_pgycsb_config.xml
- Concurrency-Interpretation (`terminals` Worker/Concurrency):
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/ycsb/YCSBBenchmark.java
