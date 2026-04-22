---
title: "Testrun-Plan (Single Run auf Slurm)"
scope: "Einfacher End-to-End-Smoke-Test für PostgreSQL mit OLTPBench"
status: "draft"
created: 2026-03-13
---

# Testrun-Plan (Single Run auf Slurm)

## Ziel
Ein einzelner End-to-End-Testlauf auf dem Slurm-Cluster, bei dem genau eine Konfiguration aus `configs.csv` mit genau einem Workload einmal ausgeführt wird (`create + load + execute`).

Der Test ist absichtlich minimal:
- keine Multi-Run-Automatisierung,
- keine Tasklisten-Generierung,
- keine automatische DB-Neuinstanz-Logik,
- Fokus auf technische Durchführbarkeit und Nachvollziehbarkeit.

## Inputs für den Test
1. Eine gewählte Konfiguration aus `Sampling/samplings/configs.csv` (z. B. `config_id=1`).
2. Eine einzelne OLTPBench-Workload-XML (klein/kurz für schnellen Durchlauf).
3. OLTPBench-Jar (`*-jar-with-dependencies.jar`).
4. Eine lauffähige PostgreSQL-Instanz auf dem Zielsystem.

## Ablauf (Schritt für Schritt)

### 1) Testpunkt festlegen
- Genau eine Zeile aus `configs.csv` auswählen.
- Test-Identität notieren:
  - `config_id`
  - `workload_id`
  - `benchmark`
  - `rep=1`

### 2) Mini-Workload definieren
- Eine einzelne XML-Datei für den Test erstellen.
- Für den Smoke-Test konservative Werte wählen (kurze Dauer, niedrige Last), damit der Run schnell und stabil durchläuft.

### 3) OLTPBench bereitstellen
- OLTPBench-Jar auf VM/Cluster in einen bekannten Pfad legen.
- Pfad in der Jobdatei referenzieren.

### 4) PostgreSQL für den Test vorbereiten
- Laufende Instanz sicherstellen.
- Gewählte Konfiguration manuell anwenden (für diesen Test ohne Automatisierung).
- Falls nötig, Reload/Restart durchführen.
- Erreichbarkeit der DB prüfen (Host/Port/DB/User wie in XML).

### 5) Single-Run-Slurm-Job schreiben
- Eine einfache `sbatch`-Datei mit:
  - `--partition`, `--time`, `--cpus-per-task`, `--mem`
  - Pfad zum Jar
  - Pfad zur XML
  - einem OLTPBench-Aufruf mit:
    - `--create=true`
    - `--load=true`
    - `--execute=true`
  - dediziertem Output-Ordner und Prefix

### 6) Job einreichen und überwachen
- Job mit `sbatch` einreichen.
- Status mit `squeue -u $USER` prüfen.
- Logs (`stdout`/`stderr`) kontrollieren.

### 7) Output-Artefakte prüfen
- Im Run-Ordner prüfen, ob erwartete Dateien vorliegen, z. B.:
  - `<prefix>.res`
  - `<prefix>.csv`
  - optional weitere OLTPBench-Dateien
- Verifizieren, dass der Run vollständig durchgelaufen ist.

### 8) Minimal-Metadaten protokollieren
- Für den Testlauf dokumentieren:
  - `config_id`, `workload_id`, `benchmark`, `rep`
  - `slurm_job_id`, `partition`
  - Zeitstempel (UTC)
  - OLTPBench-Jar-Version/Commit (falls bekannt)
  - verwendeter DB-Endpunkt (Host/Port/DB)

## Erfolgskriterien (Definition of Done)
1. Slurm-Job läuft ohne Fehler bis zum Ende.
2. OLTPBench erzeugt mindestens die Kernartefakte (`.res` und `.csv` oder äquivalente Output-Dateien der verwendeten Version).
3. Der Lauf ist eindeutig auf `config_id × workload_id × rep=1` zurückführbar.
4. Es ist klar, welche manuellen Schritte anschließend automatisiert werden müssen.

## Was bewusst noch nicht Teil dieses Tests ist
- automatische Erzeugung von Tasklisten/Arrays,
- vollautomatische DB-Rekonfiguration/Neuinstanz pro Task,
- vollständige ETL-Pipeline nach `measurements.csv`,
- groß angelegte Replikationen mit mehreren Workloads/Konfigurationen.
