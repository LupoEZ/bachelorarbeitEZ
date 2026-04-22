# Lesoil et al. – Referenz-Artefakt (kombiniert: `Lesoil Arbeit/` + `input_sensitivity/`)

Dieses Verzeichnis dokumentiert **ein gemeinsames Referenz-Artefakt** aus der wissenschaftlichen Arbeit von **Lesoil et al.** im Ordner `Coding/`. Es kombiniert die beiden Ordner:

- `Coding/input_sensitivity/`
- `Coding/Lesoil Arbeit/`

Wichtig: Dieses Artefakt ist **Referenz-/Replikationsmaterial**. Es dient dem Verständnis und der Nachvollziehbarkeit, ist **kein** Produktivcode und soll **nicht** als Template/Blueprint für neue Implementationen kopiert werden.

## Kurzbeschreibung
Aus Sicht der Repository-Struktur besteht das Artefakt aus zwei komplementären Teilen:

- **`input_sensitivity/`**: Begleit-Repository mit Replikationsanleitung (Docker-basiert), Notebook-Code zur Auswertung und großen Mengen an (gemessenen) CSV-Daten sowie erzeugten Resultaten/Figuren.
- **`Lesoil Arbeit/`**: **lokal angelegter Snapshot** (von dir erstellt), der Inhalte aus den verlinkten Docker-Containern (z.B. `nodeJS`, `poppler`, `lingeling`) und teilweise aus `input_sensitivity/` zusammenführt, um Inputs/Skripte/Outputs lokal sichtbar zu machen.

Das Artefakt dreht sich um **Workload/Input Sensitivity** in konfigurierbaren Systemen (Performance hängt von **Konfiguration** *und* **Input** ab) und liefert sowohl Messdaten als auch die Auswertungs-Notebooks.

## Was ist drin? (high level)
- **Replikation (Docker)**: Anleitung und Container-Hinweise unter `input_sensitivity/replication/`.
- **Auswertung (Notebooks)**: Hauptauswertung über `input_sensitivity/src/main/Main results.ipynb` (sowie weitere Notebooks).
- **Messdaten**:
  - `input_sensitivity/data/`: CSVs pro System und Input (je Input eine Datei).
  - `Lesoil Arbeit/Measurement Daten/`: CSVs (insb. `nodejs`, `poppler`, `lingeling`).
- **Resultate**: `input_sensitivity/results/` (Figuren, RQ-spezifische Ausgaben, ergänzende Experimente).
- **Container-Artefakte**: `input_sensitivity/replication/containers/` (Dockerfiles/Skripte) sowie große Container-Dateisysteme unter `Lesoil Arbeit/Docker-Code/`.

## Was kommt raus?
Ohne Ausführung lassen sich die Outputs nur aus der Struktur ableiten:

- **Generierte Plots/Figuren**: unter `input_sensitivity/results/` (u.a. `results/figures/`, `results/RQs/`, `results/systems/`).
- **Zwischen-/Endresultate**: überwiegend CSV/PNG unter `input_sensitivity/results/` (und teils weitere strukturierte Unterordner).

Details siehe `data-and-results.md`.

## Nicht-Ziele
- Keine Ausführung der Workloads/Container im Rahmen dieser Dokumentation.
- Keine Rekonstruktion/Neuberechnung aller Messungen (die Dokumentation beschreibt nur, was im Artefakt sichtbar ist).
- Kein Copy/Paste von Code aus dem Artefakt (nur Verweise/Pseudocode).

## Open Questions
- **Zuordnung zur Paper-Version**: Welche konkreten Teile (Ordner/Notebooks) sind für welche Paper-Version/Submission gedacht? (Im Artefakt werden mehrere Paper-/Submission-Hinweise genannt.)
- **Rolle von `Lesoil Arbeit/Docker-Code/`**: Der Ordner ist (User-Note) ein lokaler Extract aus heruntergeladenen/ausgeführten Docker-Containern. Unklar bleibt, welche Teile davon im Paper-Kontext “kanonisch” sind vs. nur Hilfs-/Snapshot-Material.
- **NodeJS-Measurement-Skript**: Das Skript `Lesoil Arbeit/Docker-Code/nodeJS/launchMeasures.sh` referenziert eine Variable `conf`, ohne dass sie im Skript gesetzt wird (möglicherweise wird sie außerhalb gesetzt oder das Skript ist nur ein Fragment).
- **NodeJS-Container-Skripte (lokal)**: In `input_sensitivity/replication/containers/nodejs/` existieren generierte Skripte/Notebooks; mindestens `ini.sh` wirkt jedoch inhaltlich abgeschnitten (unvollständige Commandline).
- **Poppler: `time` vs. `realtime`**: In `Lesoil Arbeit/Measurement Daten/poppler/*.csv` ist die Spalte `time` sichtbar, während `Lesoil Arbeit/Docker-Code/poppler/launchMeasures.sh` eine Spalte `realtime` setzt. Ist das nur eine Benennung/Versionierungsdifferenz?

## Dokumente in diesem Ordner
- `structure.md`: Struktur/Entry-Points (grob, ohne riesige Listings)
- `run-and-reproduce.md`: Replikations-Workflow, Setup, typische Schritte
- `data-and-results.md`: Inputs/Outputs, Dateiformate, Pfade
- `dependencies.md`: Dependencies/Container/Environments (nur soweit sichtbar)
- `coverage.md`: Traceability (was wurde gelesen/geskimmt/excluded)
- `poppler-lingeling-nodejs-measurements.md`: Wo die existierenden Messungen für `poppler`, `lingeling`, `nodejs` liegen und wie man sie korrekt nutzt
- `configuration-sampling.md`: Was zum Konfigurations-Sampling (Random Sampling/KS-Uniformität/Config-Tabellen) im Artefakt sichtbar ist
- `poppler-vs-lingeling-vs-nodejs-selection.md`: Entscheidungshilfe, welches System du für RQ1/RQ2 nutzen solltest

## Provenance
- Artifact paths:
  - `Coding/input_sensitivity/`
  - `Coding/Lesoil Arbeit/`
- Documentation generated: 2026-01-19
- Notes:
  - Read-only Analyse; keine Ausführung der Workloads/Container durch den Agenten.
  - `Coding/Lesoil Arbeit/` ist (User-Note) ein lokal angelegter Ordner, der aus Docker-Containern extrahierte Dateien sowie teilweise aus `Coding/input_sensitivity/` kopierte Inhalte enthält.

