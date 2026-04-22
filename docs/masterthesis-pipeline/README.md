# Masterthesis-Pipeline (Referenz-Artefakt)

Dieses Verzeichnis dokumentiert das Referenz-Artefakt `Coding/Masterthesis-Pipeline/`. Das Artefakt ist ein Tool zur Durchführung von Experimenten aus der Masterarbeit **„Conformal-Prediction zur Verbesserung der Vorhersage nicht-funktionaler Eigenschaften in konfigurierbaren Softwaresystemen“**.

Wichtig: Dieses Artefakt dient dem Verständnis/Replikationskontext. Es ist **kein** Produktivcode und soll **nicht** als Template/Blueprint für neue Implementationen kopiert werden.

## Kurzbeschreibung
Die Pipeline erzeugt für eine konfigurierbare Software (Feature Model + Messdaten) Datensplits (Train/Calib/Test) gemäß Sampling-Strategien und evaluiert verschiedene **Conformal Prediction**-Methoden (via MAPIE) mit unterschiedlichen ML-Modellen. Ergebnisse werden pro Run als CSV/TXT/PNG abgelegt.

## Was ist drin?
- `experiment.py`: Haupt-Entry-Point; orchestriert Sampling, Folder-Layout und Learning über mehrere Runs.
- `conf_pred.py`: Kernlogik für Training + Hyperparameter-Tuning + Conformal Prediction, erzeugt Vorhersage-Artefakte.
- `fix_experiment.py`: „Repair“-Skript; findet fehlende Ergebnisdateien und rerunnt betroffene Methoden.
- `config.json`: Konfiguration für Sampling-Strategien, Ziel-NFP, Alpha sowie Methodenliste.
- `requirements.txt`: Python-Dependencies inkl. MAPIE, scikit-learn, mlflow, splc2py.
- `create_toy_system.ipynb`: Notebook zur Erzeugung/Erweiterung einer Toy-Zielvariable (arbeitet direkt auf `measurements.csv`).

## Was kommt raus?
Die Pipeline erzeugt im Experiment-Ordner pro Sampling-Strategie einen Unterordner und darin pro Run u.a.:
- `train.csv`, `calib.csv`, `test.csv`
- pro Methode/Modell: `*_pred.csv`, `*_result.txt`, `*_plot.png`
- `output.txt` (enthält u.a. den verwendeten Python-`random`-State)

Details siehe `data-and-results.md`.

## Nicht-Ziele
- Kein generisches Framework für beliebige Experimente.
- Keine garantierte Deterministik/Reproduzierbarkeit ohne zusätzliche Anpassungen (Seeds werden teils zufällig gewählt).
- Keine Datenaufbereitung/Feature-Engineering-Pipeline außerhalb dessen, was im Artefakt enthalten ist.

## Open Questions
- Welche exakten Anforderungen gelten für `FeatureModel.xml` (Format/Variantenmodell-Restriktionen) im Zusammenspiel mit `splc2py`/SPLConqueror?
- Wie ist das erwartete Schema von `measurements.csv` (welche Feature-Spalten, welche Numeric-Features)? Im Code wird `;` als Separator angenommen.
- Soll `mlflow` aktiv genutzt werden (Tracking URI/Artifacts), oder ist es „optional“/deaktiviert im typischen Ablauf?
- In `fix_experiment.py` werden Imports/Modulnamen inkonsistent verwendet (`ConfPred` vs `conf_pred`). War das im Original-Setup case-sensitive/OS-abhängig gelöst?

## Provenance
- Artifact path: `Coding/Masterthesis-Pipeline/`
- Documentation generated: 2026-01-16
- Notes: Read-only Analyse; keine Ausführung der Workloads.
