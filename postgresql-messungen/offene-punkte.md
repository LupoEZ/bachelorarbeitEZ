---
title: "Offene Punkte (PostgreSQL Messkampagne)"
scope: "Eigene Messkampagne (BachelorarbeitEZ)"
status: "draft"
created: 2026-03-04
---

# Offene Punkte (PostgreSQL Messkampagne)

Diese Liste sammelt die **noch offenen** Punkte aus den Projekt-Dokus

## 1) PostgreSQL-Instanz pro Task: konkrete Umsetzung
1. Wie genau wird pro Task eine isolierte PostgreSQL-Instanz erzeugt (Datadir in `$SLURM_TMPDIR`/`/tmp`, `initdb`, Start/Stop via `pg_ctl`, Cleanup)?
2. Wie wird pro Task ein kollisionsfreier Port vergeben (insb. bei parallel laufenden Jobs/Array-Jobs)?
3. Wie wird aus einer Zeile in `configs.csv` ein konkretes Set an PostgreSQL-Settings (Mapping Option → `postgresql.conf` Key/Value oder `postgres -c key=value`)?
4. Welche Settings benötigen einen Restart vs. Reload, und wie wird das im Runner/Metadaten nachweisbar geloggt?

## 2) DB-Reset und Mess-Scope (Validität)
5. Final festlegen, ob ein Run `create+load+execute` umfasst oder `execute-only` auf pre-loaded Daten (oder beides, aber dann als **separate** Messarten).
6. Falls `create+load+execute`: ist das „Load“-Budget Teil der KPI (End-to-End) oder wird nur der Execute-Teil ausgewertet (und Load nur als Setup geloggt)?
7. Welche Stabilitätsmaßnahmen sind notwendig (Warmup-Phase, Cache-Flush ja/nein, steady-state window)?

## 3) Workload-Design für RQ1/RQ2
8. Welche konkreten OLTPBench-Benchmarks nutzt du für RQ1 (z.B. `tpcc`, `ycsb`, `smallbank`, `voter`), und welche Parameter müssen dafür im PostgreSQL-Setup erfüllt sein (Schema, Users, Isolation, etc.)?
9. Für RQ2: Welche Leiter-Achse(n) wird/werden genutzt (z.B. `scalefactor` vs. `terminals` vs. `rate`), und welche Stufenwerte sind geplant?
10. Budget festziehen: `n_workloads_RQ1`, `n_steps_RQ2`, `n_configs`, `n_reps` (und daraus resultierende Gesamtzahl Runs).

## 4) KPI-Entscheidungen (Schema, Einheit, Aggregation)
11. Was ist die **primary KPI** (Throughput vs. Latency vs. Runtime), und welche sind secondary?
12. Wenn Latency: welche Aggregation wird gespeichert (Mean, Median, P95/P99, Time-Series-Window)?
13. Einheit/Normalisierung pro KPI explizit festlegen und in Metadaten speichern.

## 5) ETL/Parsing: OLTPBench-Outputs → `measurements.csv`
14. Welche OLTPBench-Dateien gelten als Source-of-Truth (`*.res` Buckets vs. Raw `*.csv`), und wie wird daraus eine einzelne Zeile pro Run abgeleitet?
15. Wie wird mit dem bekannten Tooling-Fallstrick umgegangen (`*.csv` vs. in manchen Tools erwartetes `*.raw`): Version pinnen + robuste Dateisuche nach Prefix.
16. Finales `measurements.csv`-Schema festziehen (Keys/Spalten: mindestens `config_id`, `workload_id`, `rep`, plus Workload-Parameter oder Referenz auf `workloads.csv`).

## 6) Slurm-Orchestrierung und Ressourcen
17. Welches Slurm-Muster wird genutzt (Job pro Workload mit Taskliste vs. Array-Job), und welche Parallelitätsgrenzen gelten (z.B. `%maxParallel`)?
18. Welche Ressourcen pro Job sind realistisch (`--cpus-per-task`, `--mem`, `--time`) für die geplanten Benchmarks/Skalen?
19. Wie wird mit Timeouts/Fehlschlägen umgegangen (Retry-Policy, Partial Outputs, sauberes Logging, Task-Status)?
20. Welche Artefakt-Ordnerstruktur ist final (Run-Ordner, Metadaten, Logs), damit man nach Abbrüchen sauber weitermachen kann?

## 7) (Optional) Energie-Messung
21. Welche Energie-/Power-Counter stehen auf dem Uni-Cluster tatsächlich pro Job zur Verfügung, und wie exportiert man sie reproduzierbar in die Run-Metadaten?
22. Falls Energie nicht verfügbar/praktikabel: Entscheidung, ob Energie aus dem Scope fällt oder nur als „nice-to-have“ Pilot gemessen wird.
