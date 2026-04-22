---
title: "Offene Punkte (PostgreSQL Messkampagne)"
scope: "Eigene Messkampagne (BachelorarbeitEZ)"
status: "draft"
created: 2026-03-04
updated: 2026-03-13
---

# Offene Punkte (PostgreSQL Messkampagne)

Diese Liste enthält nur Fragen, die nach aktuellem Stand weiterhin ungeklärt sind.

Bereits geklärt und daher entfernt:
- Standard-Messscope ist `create+load+execute`.

## 1) Konfigurationsanwendung: Reload/Restart vs frische Instanz
1. Welche PostgreSQL-Parameter aus `configs.csv` sind auf dem Zielsetup belastbar per Reload/Restart anwendbar, und welche erzwingen praktisch eine frische Instanz?
2. Welcher verbindliche Entscheidungsbaum wird im Runner implementiert (`reuse_instance` vs `fresh_instance`), und wie wird der gewählte Pfad pro Run in Metadaten geloggt?
3. Wie wird das Mapping von Sampling-Spalten (`fsync`, `sharedBuffers`, `workMem`, ...) auf konkrete `postgresql.conf`-Keys inklusive Einheiten dokumentiert und validiert?

## 2) Phase-Metriken innerhalb von create/load/execute
4. Wie werden Metriken pro Phase (`create`, `load`, `execute`) technisch sauber erhoben: über OLTPBench-Artefakte, Runner-Timestamps oder separate Instrumentierung?
5. Wie wird die Beziehung zwischen `kpi_total` (End-to-End) und den phasenweisen KPIs formal definiert und in der ETL geprüft?
6. Welche KPI ist die Primary KPI für die Hauptauswertung, und welche bleiben Secondary KPIs?

## 3) KPI-Schema, Einheiten und ETL
7. Welche OLTPBench-Dateien gelten als Source-of-Truth (`*.res`, `*.csv`, optional `*.params/*.metrics`) für die endgültige KPI-Bildung?
8. Wie wird das finale `measurements.csv`-Schema festgelegt (inkl. phasenbezogener KPI-Spalten, `rep`, optional `txn_type`), damit es für RQ1/RQ2 auswertbar bleibt?
9. Wie werden Einheit und Normalisierung pro KPI verpflichtend in `run_metadata.json` dokumentiert?

## 4) Slurm-Orchestrierung, Ressourcen und Robustheit
10. Welches Ausführungsmodell wird final genutzt (Job pro Workload mit Taskliste vs globales Array), inklusive Parallelitätsgrenzen?
11. Welche Ressourcenprofile (`--cpus-per-task`, `--mem`, `--time`) werden pro Benchmark/Leiterstufe verwendet?
12. Wie sieht die verbindliche Fehlerbehandlung aus (Timeout-Policy, Retry-Policy, Task-Status, Wiederaufnahme nach Abbruch)?
13. Wie wird lokales Staging (`$SLURM_TMPDIR`/`/tmp/$USER/<run-id>`) samt sicherem Cleanup implementiert, ohne pauschales Löschen von `/tmp/$USER/*`?

## 5) Energie-Messung auf dem Uni-Cluster
14. Welche Energie-/Power-Counter sind auf `edision5a`, `edision5b`, `edision7` pro Job tatsächlich verfügbar?
15. Wie werden Energie-Rohdaten (Quelle, Einheit, Frequenz, Zeitbezug) in reproduzierbare Run-Metadaten überführt?
16. Falls belastbare Energie-Counter nicht verfügbar sind: Wie wird der Scope offiziell angepasst (deaktiviert oder Pilot-Modus mit klaren Limits)?
