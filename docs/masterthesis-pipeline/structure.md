# Struktur & Entry Points

## Grobstruktur
- `README.md`: Kurzbeschreibung (im Artefakt selbst)
- `requirements.txt`: Python-Dependencies
- `config.json`: zentrale Experiment-Konfiguration
- `experiment.py`: Orchestrierung (Sampling → Splits → Learning → Output)
- `conf_pred.py`: Conformal Prediction + Modelltraining (MAPIE + scikit-learn)
- `fix_experiment.py`: Rerun/Repair fehlender Ergebnisse
- `create_toy_system.ipynb`: Toy-System/Noise-Erzeugung für `measurements.csv`

## Entry Points
### 1) `experiment.py`
- Erwartet als Argument einen **Experiment-Ordner**, in dem (mindestens) `FeatureModel.xml`, `measurements.csv`, `config.json` liegen.
- Liest `config.json` ein und erstellt Output-Struktur:
  - `<experiment>/<strategy>/run_1 ... run_n`
- Startet pro Run das Sampling und danach die Lern-/CP-Auswertung.

Konzeptioneller Ablauf:
1. `create_folders_and_run(...)`: erstellt Ordner und startet parallel `run_experiment(...)`.
2. `run_experiment(...)`: erzeugt `train/calib/test` und schreibt sie als CSV.
3. `learning(...)`: iteriert über `METHODS` aus `config.json`, ruft `conf_pred.cplearning(...)` auf und schreibt pro Methode Ergebnisartefakte.

### 2) `fix_experiment.py`
- Erwartet einen **Experiment-Ordner** (analog zu `experiment.py`).
- Sucht innerhalb der Strategie-/Run-Ordner nach fehlenden `*_result.txt` Dateien und rerunnt nur die betroffenen Methoden.

Hinweis: Das Skript referenziert eine `old`-Subfolder-Konvention und filtert diese (d.h. es wird angenommen, dass `old/` im Experiment-Ordner existieren kann).

### 3) `create_toy_system.ipynb`
- Nutzt einen hardcodierten Pfad (`/home/...`) und liest/schreibt `measurements.csv`.
- Definiert eine Toy-Funktion über Feature-Werte (Index-basiert) und fügt zwei Spalten hinzu (clean + noisy).

## Zentrale Datenobjekte (Konzept)
- **Feature Model**: wird aus `FeatureModel.xml` gelesen (über `splc2py.fmodel.FeatureModel`).
- **Measurements**: `measurements.csv` mit `;` als Separator.
- **Splits**: `train.csv`, `calib.csv`, `test.csv` pro Run.
- **Predictions/Results**: pro (CP-Strategie, Modell, conformity score) je drei Dateien.
