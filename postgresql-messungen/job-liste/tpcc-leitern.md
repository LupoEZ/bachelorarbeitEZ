---
title: "TPC-C (OLTPBench) – Workload-Leitern für RQ2"
scope: "PostgreSQL Messungen (BachelorarbeitEZ)"
status: "living"
created: 2026-05-27
---

# TPC-C (OLTPBench) – Workload-Leitern (RQ2)

Ziel dieser Datei: Konsolidierte Design-Notizen für **Workload-Leitern** (graduelle Workload-Variationen) für den OLTPBench-Workload **`tpcc`**.

**Wichtiger RQ2-Budget-Constraint:** Keine Kreuzprodukte (kein Grid) über mehrere Leiterparameter. Stattdessen **one-factor-at-a-time**: pro Messkampagne wird **eine** Leiter variiert, alle anderen Workload-Parameter bleiben fix.

## Kontext: Was ist `tpcc`?

- `tpcc` ist ein OLTP-Workload (TPC-C-ähnlich) mit mehreren Transaction Types und einem festen Schema.
- In OLTPBench entspricht `scalefactor` in `tpcc` der **Anzahl Warehouses** (DB-Größe / Datenmenge).
- Die Workload ist sensitiv auf (i) **Concurrency** (`terminals`), (ii) DB-Größe (`scalefactor`), (iii) den **Mix** der Transaktionen (`weights`).

## Fixierte Baseline-Parameter (für Throughput-Messung)

Wenn **Throughput** die primäre Performance-Metrik ist:

- `time`: zunächst fix auf **60s** (damit die Leiter wirklich Workload-Änderungen misst und nicht Messdauer)
- `rate`: **nicht** als Leiter verwenden
  - Entweder `rate=unlimited` (bevorzugt, wenn unterstützt/kompatibel mit eurem Runner) oder
  - `rate` so hoch wählen, dass die Runs praktisch nicht rate-limited sind
- `weights`: Default-Mix als Baseline (siehe unten)

## Relevante Constraints (hart)

- **Terminals/Warehouses-Constraint:** `terminals >= warehouses`, wobei `warehouses = int(scalefactor)`.
- **Warehouses aus `scalefactor`:** In den aktuellen Templates ist das explizit so dokumentiert („Scale factor is the number of warehouses in TPCC“).
- Praktisch zeigte sich in den bisherigen Leiter-Experimenten **kein auffälliges Upper Limit** bei den getesteten Leiterstufen.
- Entscheidend war stattdessen eine Anpassung der Transaction Isolation im Base-Template; nachdem diese erfolgt war, funktionierten die getesteten Runs stabil.

## Leiter-Kandidaten (RQ2)

Nach unserem aktuellen Stand bleiben (bei Throughput-Setup und fixem `time=60`) als sinnvolle Leiter für RQ2:

- Metrisch: `terminals`
- Metrisch: `scalefactor` (Warehouses; praktisch **ganzzahlig** relevant)
- Strukturell: `weights` (Transaktionsmix)

### 1) Metrische Leiter: `terminals` (bei konstantem `scalefactor`)

**Einschätzung:** Macht Sinn. Start bei `scalefactor` konstant **4** ist sehr plausibel (besser als 1), weil die Workload dann typischerweise länger interessante Dynamik über Concurrency zeigt.

**Experimenteller Status:**
- Nach Anpassung der Transaction Isolation im Base-Template funktionierten alle bisher getesteten Stufen dieser Leiter.

**Baseline-Fix:**
- `scalefactor = 4` (Warehouses=4)
- `terminals` ist die Leiter
- `terminals >= 4`

**Leiter-Design (Stufen-Konzept):**
- `terminals` ist Integer.
- Stufen können z.B. geometrisch oder „hybrid“ sein (kleine Schritte am Anfang, später gröber).

**Beispiel-Stufen (nur als Startpunkt):**
- 10 Stufen: `terminals ∈ {4, 6, 8, 10, 12, 16, 20, 24, 28, 32}`

**Offene Frage / experimentell klären:**
- „Bis wann existieren Unterschiede?“ → per kurzem Pilot messen: ab welchem `terminals` ist Throughput praktisch gesättigt oder wird nur noch noisiger.

### 2) Metrische Leiter: `scalefactor` (Warehouses) (bei konstantem `terminals`)

**Klarstellung:** Für `tpcc` ist `scalefactor` als Leiter **praktisch ganzzahlig** relevant, weil `warehouses = int(scalefactor)`.

**Einschätzung:** Klingt trotzdem gut als zweite mögliche Leiter – nur ist sie **experimentell teurer** (create/load-Overhead wächst mit Warehouses).

**Experimenteller Status:**
- In den bisherigen Tests zeigte sich hier kein separates praktisches Upper Limit; die Leiter war nach dem Template-Fix grundsätzlich lauffähig.

**Baseline-Fix:**
- `terminals = t` konstant (mit `t` so gewählt, dass `t >= max(warehouses)` der Leiter)
- `scalefactor` ist die Leiter

**Leiter-Design (Stufen-Konzept):**
- Integer-Stufen (z.B. 1,2,3,4,5… oder 1,2,4,8…)
- Für RQ2: eher **wenige** Stufen, um Overhead klein zu halten.

**Experimentelle Vorab-Klärung (wie von dir vorgeschlagen):**
- Mit einigen wenigen Runs bei höheren `scalefactor`-Werten abschätzen:
  - Wie stark steigen create/load Zeiten?
  - Ab welchem Punkt wird das „zu teuer“ für das Gesamtbudget?

### 3) Strukturelle Leiter: `weights` (Transaktionsmix)

**Einschätzung:** Klingt gut.

**Experimenteller Status:**
- Auch für die bisherigen Mix-Experimente war nicht die Leiter selbst problematisch, sondern die zuvor nötige Anpassung im Base-Template.

**Was bedeuten die `weights` konkret?**
- In den aktuellen `tpcc`-Templates stehen 5 Transaction Types in genau dieser Reihenfolge:
  1) `NewOrder`
  2) `Payment`
  3) `OrderStatus`
  4) `Delivery`
  5) `StockLevel`
- Das `weights`-Feld hat entsprechend 5 Werte und wird in dieser Reihenfolge interpretiert.

**Baseline (aus Vorstudie-Templates):**
- `weights = 45,43,4,4,4` (entspricht dem Default-Mix für die oben genannten Transaction Types)

**Leiter-Design (graduelle strukturelle Änderung):**
- Wähle genau *einen* Weight als Leiter (z.B. `NewOrder`-Anteil) und erhöhe ihn stufenweise.
- Die anderen Weights werden proportional reduziert, sodass die Summe konstant bleibt.

**Beispiel-Idee (Konzept):**
- Start vom Baseline-Mix und verschiebe in Stufen z.B. +5%, +10%, +15%… auf `NewOrder`,
  während die restlichen 4 Anteile proportional sinken.

**Extreme (als definierbare Endpunkte):**
- „Default-Mix“ (Baseline) vs.
- „dominanter Typ“ (z.B. 80–90% auf einen Typ, Rest verteilt) – nur falls das noch als sinnvolle `tpcc`-Variante gilt.

## Referenzen im Repo

- Aktives PostgreSQL-Template (zeigt `scalefactor`, `terminals`, `time`, `rate`, `weights`, `transactiontypes`-Reihenfolge):
  - BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/tpcc_sf8_t8_time60_rate10000.xml
- Upstream-Sample (zeigt dieselbe `transactiontypes`-Reihenfolge):
  - oltpbench-master/config/sample_tpcc_config.xml
- Code-Constraint (`terminals >= warehouses`):
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/tpcc/TPCCBenchmark.java
- TransactionType-Reihenfolge im Code:
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/tpcc/TPCCConfig.java
