# Struktur & Entry Points (Lesoil et al. – kombiniertes Artefakt)

Dieses Dokument beschreibt die **grobe** Struktur des kombinierten Artefakts aus `Coding/input_sensitivity/` und `Coding/Lesoil Arbeit/`, sowie die wichtigsten Entry-Points (Replikation/Notebooks/Skripte).

## High-Level-Komponenten

### 1) `input_sensitivity/` (Haupt-Repository für Replikation + Auswertung)
- **`replication/`**: Replikationsanleitung (Docker), Container-Übersicht und Umgebungsbeschreibung.
- **`src/`**: Notebook-basierte Auswertung und Hilfscode.
  - **`src/main/`**: “Main results”-Notebook(s) und zugehörige gerenderte Assets.
  - **`src/other/`**: weitere Analysen/Experimente (teilweise “old …” Notebooks).
- **`data/`**: Messdaten als CSVs (pro System / pro Input).
- **`results/`**: Resultate/Plots/Tabellen (geordnet nach Figuren, RQs, Systemen, “others”, etc.).
- **`JSS_Input_Sensitivity.pdf`**: Paper/PDF im Repository-Root.

### 2) `Lesoil Arbeit/` (**lokal angelegter Snapshot**, sehr groß)
Wichtiger Kontext (User-Note): Dieser Ordner wurde **lokal** angelegt, um Inputs/Skripte/Outputs sichtbar zu machen. Dafür wurden u.a. die verlinkten Docker-Container (z.B. `nodejs`, `poppler`, `lingeling`) heruntergeladen/ausgeführt und relevante Dateien **aus den Containern extrahiert** und hier abgelegt; außerdem wurden Inhalte teilweise aus `input_sensitivity/` in diesen Ordner kopiert.

- **`Measurement Daten/`**: Messdaten als CSVs (u.a. `nodejs/`, `lingeling/`, `poppler/`).
- **`Docker-Code/`**: sehr große Unterbäume, die wie **aus Containern extrahierte Dateisystem-Snapshots** wirken (inkl. `usr/`, `etc/`, `var/`), plus:
  - **`Dockerfile`** pro System (z.B. `poppler`, `nodeJS`, `lingeling`)
  - **`launchMeasures.sh`** pro System (Messworkflow)
  - **`runtime_configs.csv` / `runtime_options.csv`** (Konfigurations-/Optionen-Tabellen)
  - **`scripts/*.sh`** (aus vielen Konfigurationen generierte Run-Skripte)
  - **`inputs/`** (z.B. PDFs bei `poppler`, CNFs bei `lingeling`)
- **`Benchmarks/`**: Benchmark-Code (z.B. Node.js Core Benchmarks unter `Benchmarks/nodeJS/benchmark/`).
- **`groups.ipynb`**: Notebook (Zweck im Artefakt-Kontext: unklar; siehe `coverage.md`/Open Questions).

## Zentrale Entry Points

### Replikation (empfohlen/“official” aus `input_sensitivity/replication/`)
- **Messprozess**: über Docker-Images pro System (siehe `replication/README.md`).
- **Auswertung**: Start eines Jupyter-Containers und Ausführen des Notebooks:
  - `input_sensitivity/src/main/Main results.ipynb`

### Auswertung/Analyse (Notebooks)
- **Haupt-Notebook**:
  - `input_sensitivity/src/main/Main results.ipynb`
  - (Begleittext: `input_sensitivity/src/main/Main results.md`)
- **Weitere Notebooks**:
  - `input_sensitivity/src/main/*.ipynb` (z.B. `Clean_data.ipynb`, `bitrate.ipynb`)
  - `input_sensitivity/src/other/*.ipynb`

### Messworkflows in `Lesoil Arbeit/Docker-Code/` (sichtbar, aber nicht notwendigerweise “offizieller” Replikationspfad)
- **Poppler**: `Lesoil Arbeit/Docker-Code/poppler/launchMeasures.sh` verarbeitet Inputs aus `inputs/` und schreibt CSVs unter `data/`.
- **Lingeling**: `Lesoil Arbeit/Docker-Code/lingeling/launchMeasures.sh` analog (CNF-Inputs).
- **NodeJS**: `Lesoil Arbeit/Docker-Code/nodeJS/launchMeasures.sh` existiert, ist aber als Standalone-Workflow unklar (siehe Open Questions).

## Subsysteme / Module (kurz)
- **Messdaten-Organisation**: “ein CSV pro Input” ist ein wiederkehrendes Pattern (siehe `input_sensitivity/data/README.md`).
- **Result-Struktur**: `input_sensitivity/results/README.md` erklärt die Unterordner (RQs, figures, systems, etc.).
- **Container/Environments**: `input_sensitivity/replication/Environments.md` beschreibt mehrere Hardware/OS-Setups.

