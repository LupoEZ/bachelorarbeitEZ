# Ausführen & Reproduzieren

Diese Anleitung beschreibt, was aus dem Artefakt **ersichtlich** ist. Sie ergänzt die Artefakt-`README.md`, erfindet aber keine fehlenden Schritte.

## Voraussetzungen
Aus dem Artefakt erkennbar:
- Das Dashboard ist als **Docker-Container** vorgesehen.
- Alternativ ist eine lokale **Python 3**-Umgebung möglich (Dashboard nutzt Streamlit + gängige Data-Science-Libs).

## Option A: Dashboard via Docker (empfohlen im Artefakt)
Die Artefakt-`README.md` beschreibt folgenden Ablauf:
- In den Dashboard-Ordner wechseln: `icse22_supplementary-main/dashboard/`
- Docker Image bauen und Container starten (Port **8501**).

Aus `dashboard/Dockerfile` erkennbar:
- Base Image: `python:3.9`
- `EXPOSE 8501`
- Start-Kommando: `streamlit run app.py --server.port 8501`

Zugriff (laut Artefakt-README):
- lokal unter `https://127.0.0.1:8501` bzw. `https://localhost:8501`

## Option B: Dashboard ohne Docker (nur falls lokale Python-Umgebung vorhanden)
Im Artefakt vorhanden:
- `dashboard/requirements.txt` (Dependencies)
- Entry Point: `dashboard/app.py`

Hinweis: Das Artefakt selbst priorisiert Docker und gibt keine exakten Schritte für ein venv/conda-Setup an; daher bleibt dies bewusst allgemein.

## Bedienung des Dashboards (Observed)
In `dashboard/app.py` sichtbar:
- **Sidebar**:
  - Auswahl `Software System` (z.B. `lrzip`, `jump3r`, …)
  - Auswahl `Workload(s)` (Multi-Select; optional „Select all workloads?“)
  - RQ1: Slider für Thresholds (Pearson/Kendall)
  - RQ3: Auswahl `Software Option / Feature`
- **Tabs**:
  - „Getting Started“: Erklärung der UI
  - **RQ1**: Performance Distributions
  - **RQ2**: Performance Influences
  - **RQ3**: Code Coverage Analysis

## Reproduzierbarkeit / Determinismus
Was aus dem Artefakt ableitbar ist:
- Die Analysen im Dashboard lesen **statische CSV-Dateien** aus `dashboard/resources/`.
- Das Dashboard trainiert (für RQ2/RQ3) lineare Modelle on-the-fly aus `sample.csv` + `measurements.csv`.

Konsequenzen:
- **Reproduzierbarkeit** ist primär datengetrieben: gleiche CSVs → gleiche Visualisierungen (abgesehen von möglichen nicht-deterministischen Details in numerischen Libraries).
- Das Artefakt enthält zusätzlich `experiment_setup/` für die Messdatenerhebung; diese ist deutlich umgebungsabhängiger (Cluster/Slurm, Workload-Dateien, Build-Toolchains).

## Common failure modes (aus Struktur/Code ableitbar)
- Fehlende/verschobene Dateien unter `dashboard/resources/<system>/` → CSV-Ladefehler.
- Fehlende Code-CSV-Struktur für bestimmte Optionen/Workloads → RQ3 kann „No graphic available“ anzeigen (im UI bereits abgefangen).
- Speicherbedarf/Dateigröße: Raw Coverage ist im Original sehr groß (siehe `REQUIREMENTS.md`); im hier vorliegenden Stand ist Raw Coverage offenbar ausgeschlossen.


