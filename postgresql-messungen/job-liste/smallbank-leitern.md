---
title: "SmallBank (OLTPBench) – Workload-Leitern für RQ2"
scope: "PostgreSQL Messungen (BachelorarbeitEZ)"
status: "living"
created: 2026-05-27
---

# SmallBank (OLTPBench) – Workload-Leitern (RQ2)

Ziel dieser Datei: Konsolidierte Design-Notizen für **Workload-Leitern** (graduelle Workload-Variationen) für den OLTPBench-Workload **`smallbank`**.

**Wichtiger RQ2-Budget-Constraint:** Keine Kreuzprodukte (kein Grid) über mehrere Leiterparameter. Stattdessen **one-factor-at-a-time**: pro Messkampagne wird **eine** Leiter variiert, alle anderen Workload-Parameter bleiben fix.

## Kontext: Was ist `smallbank`?

- `smallbank` ist ein OLTP-Workload mit 3 Tabellen (`ACCOUNTS`, `SAVINGS`, `CHECKING`) und 6 Transaction Types.
- Die Workload ist sensitiv auf (i) **Concurrency** (`terminals`), (ii) **Datenmenge** über `scalefactor` (Anzahl Accounts), (iii) den **Mix** der Transaktionen (`weights`).

### Semantik der zentralen Parameter (code-basiert)

- **`terminals` = Concurrency (Anzahl Worker/Threads)**
  - Upstream wird genau `workConf.getTerminals()` mal ein Worker erzeugt.
- **`scalefactor` skaliert die Anzahl Accounts**
  - `numAccounts = round(NUM_ACCOUNTS * scalefactor)`
  - Upstream-Konstante: `NUM_ACCOUNTS = 1_000_000`.

Daraus folgt grob:
- `scalefactor = 1` ⇒ ca. 1 Mio. Accounts
- `scalefactor = 10` ⇒ ca. 10 Mio. Accounts

## Fixierte Baseline-Parameter (für Throughput-Messung)

Wenn **Throughput** die primäre Performance-Metrik ist:

- `time`: zunächst fix auf **60s**
- `rate`: **nicht** als Leiter verwenden
  - Entweder `rate=unlimited` (bevorzugt, wenn unterstützt/kompatibel mit eurem Runner) oder
  - `rate` so hoch wählen, dass die Runs praktisch nicht rate-limited sind
- `weights`: Default-Mix als Baseline (siehe unten)

## Relevante Constraints (praktisch/hart)

- `terminals` ist Integer.
- `weights` muss in Anzahl und Reihenfolge zu `transactiontypes` passen (**6 Werte bei 6 Transaction Types**).
- `scalefactor` wirkt über `round(1_000_000 * scalefactor)` (d.h. „effektive“ Datenmenge ist ganzzahlig; nahe Werte können auf dieselbe Account-Anzahl runden).
- In den bisherigen Leiter-Experimenten zeigten sich praktische Upper Limits bei höheren `scalefactor`-Werten:
  - `sf=20` funktionierte nicht.
  - `sf=50` funktionierte ebenfalls nicht.
- Die aktuell kleineren sichtbaren Leiterstufen funktionierten hingegen in den bisherigen Tests.

## Leiter-Kandidaten (RQ2)

Nach unserem aktuellen Stand bleiben (bei Throughput-Setup und fixem `time=60`) als sinnvolle Leiter für RQ2:

- Metrisch: `terminals`
- Metrisch: `scalefactor`
- Strukturell: `weights` (Transaktionsmix)

### 1) Metrische Leiter: `terminals` (bei konstantem `scalefactor`)

**Einschätzung:** Sehr sinnvoll und verhältnismäßig günstig, weil create/load nicht verändert wird.

**Baseline-Fix (naheliegend, weil in Vorstudie vorhanden):**
- `scalefactor = 10` konstant (existiert als Template)
- `terminals` ist die Leiter
- `time=60`, `rate=unlimited`, `weights` Baseline

**Leiter-Design (Stufen-Konzept):**
- Stufen geometrisch/hybrid: kleine Schritte am Anfang, später gröber.
- **Stop-Kriterium (Pilot-geleitet):** Leiter abbrechen, wenn Throughput über 2–3 Stufen praktisch nicht mehr steigt (Plateau) oder die Varianz stark dominiert.

**Beispiel-Stufen (Startpunkt):**
- 14 Stufen: `terminals ∈ {1, 2, 4, 6, 8, 10, 12, 16, 20, 24, 32, 40, 50, 64}`

### 2) Metrische Leiter: `scalefactor` (bei konstantem `terminals`)

**Klarstellung:** Für `smallbank` bedeutet `scalefactor` direkt „mehr Accounts“:

- `num_accounts ≈ 1_000_000 * scalefactor` (gerundet)

**Einschätzung:** Sinnvolle zweite Leiter, aber experimentell teurer, weil create/load-Overhead und DB-Größe wachsen.

**Baseline-Fix (Throughput-Setup):**
- `terminals = 16` konstant (moderate Concurrency; kann bei Bedarf angepasst werden)
- `weights` Baseline
- `time=60`, `rate=unlimited`

**Leiter-Design (Stufen-Konzept):**
- Für RQ2 eher **wenige** Stufen, damit der Load-Overhead (Zeit + Storage) das Budget nicht dominiert.

**Beispiel-Stufen (kern, weil bereits Beispiele existieren):**
- 4 Stufen: `scalefactor ∈ {1, 2, 5, 10}`
  - entspricht ca. `{1M, 2M, 5M, 10M}` Accounts
- Diese Stufen passen auch zu den bisherigen experimentellen Beobachtungen: `sf=20` und `sf=50` erwiesen sich als nicht lauffähig und werden daher aktuell nicht mehr als robuste Leiterstufen betrachtet.

**Pilot-Empfehlung:**
- Vor der vollen Leiter 1–2 hohe `scalefactor`-Werte testweise laden und dokumentieren:
  - create/load Dauer
  - resultierende DB-Größe
  - Stabilität der Throughput-Messung (Noise)

**Aktueller empirischer Stand:**
- Diese Vorabklärung ist für `sf=20` und `sf=50` bereits negativ ausgefallen; beide Werte funktionierten in den bisherigen Experimenten nicht.

### 3) Strukturelle Leiter: `weights` (Transaktionsmix)

**Einschätzung:** Sehr wertvoll für RQ2, weil man den Workload strukturell variiert, ohne Datenmenge oder Concurrency zu ändern.

#### Was bedeuten die `weights` konkret?

In den aktuellen `smallbank`-Templates stehen 6 Transaction Types in genau dieser Reihenfolge:

1) `Amalgamate` (mehrere Reads + Updates; berührt mehrere Accounts/Tabellen)
2) `Balance` (Read-only: liest Checking+Savings und summiert)
3) `DepositChecking` (Update: erhöht Checking-Balance)
4) `SendPayment` (Transfer: Updates auf zwei Accounts, Funds-Check)
5) `TransactSavings` (Update: reduziert Savings-Balance, Funds-Check)
6) `WriteCheck` (Update: reduziert Checking, ggf. andere Logik bei insufficient funds)

Das `weights`-Feld hat entsprechend 6 Werte und wird in dieser Reihenfolge interpretiert.

#### Baseline (aus Vorstudie-Templates)

- `weights = 15,15,15,25,15,15` (Summe = 100)

#### Leiter-Design (graduelle strukturelle Änderung)

- Wähle genau *einen* Weight als Leiter (z.B. `SendPayment`) und erhöhe ihn stufenweise.
- Die anderen 5 Weights werden gleichmäßig oder proportional reduziert, sodass die Summe konstant bleibt.

**Beispiel-Leiter: „transfer-heavier“ (mehr `SendPayment`)**

- Stufe 0 (Baseline): `15,15,15,25,15,15`
- Stufe 1: `13,13,13,35,13,13`
- Stufe 2: `11,11,11,45,11,11`
- Stufe 3: `9,9,9,55,9,9`
- Stufe 4: `7,7,7,65,7,7`

#### XML-Beispiel (Mapping `transactiontypes` ↔ `weights`)

```xml
<transactiontypes>
  <transactiontype><name>Amalgamate</name></transactiontype>
  <transactiontype><name>Balance</name></transactiontype>
  <transactiontype><name>DepositChecking</name></transactiontype>
  <transactiontype><name>SendPayment</name></transactiontype>
  <transactiontype><name>TransactSavings</name></transactiontype>
  <transactiontype><name>WriteCheck</name></transactiontype>
</transactiontypes>

<works>
  <work>
    <time>60</time>
    <rate>unlimited</rate>
    <weights>15,15,15,25,15,15</weights>
  </work>
</works>
```

## Referenzen im Repo

- Aktive PostgreSQL-Templates (zeigen `scalefactor`, `terminals`, `time`, `rate`, `weights`, `transactiontypes`-Reihenfolge):
  - BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/smallbank_sf1_t1_time60_rate100.xml
  - BachelorarbeitEZ/postgresql-messungen/job-liste/vorstudie/workload-xml-templates/smallbank_sf10_t1_time60_rate100.xml
- Upstream-Sample (zeigt Default-`weights` und `transactiontypes`-Reihenfolge):
  - oltpbench-master/config/sample_smallbank_config.xml
- Concurrency-Interpretation (`terminals` Worker/Concurrency) + `scalefactor`→Accounts:
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/smallbank/SmallBankBenchmark.java
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/smallbank/SmallBankConstants.java
- Procedure-Semantik (welche Operationen die Transaction Types ausführen):
  - oltpbench-master/src/com/oltpbenchmark/benchmarks/smallbank/procedures/*.java
