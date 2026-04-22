# Ausführen & Reproduzieren

Diese Anleitung beschreibt, was aus dem Repository **ersichtlich** ist. Sie ergänzt das Artefakt-README, erfindet aber keine fehlenden Schritte.

## Voraussetzungen
- Python-Umgebung mit den Dependencies aus `requirements.txt`.
- Ein Experiment-Ordner, der mindestens enthält:
  - `FeatureModel.xml`
  - `measurements.csv`
  - `config.json`

Aus dem Code erkennbar:
- `measurements.csv` wird mit `sep=';'` gelesen.
- `splc2py` wird genutzt (Dependency via Git URL). Das Sampling nutzt `Sampler(vm, "docker")`, d.h. es gibt implizit eine Docker-Abhängigkeit/Runtime-Annahme.

## Setup (pip)
Im Artefakt liegt `requirements.txt`. Üblicherweise:
- `pip install -r requirements.txt`

Siehe auch `dependencies.md`.

## Ausführen
### Experiment starten
`experiment.py` erwartet den Pfad zum Experiment-Ordner als erstes CLI-Argument.

Hinweis: Wenn kein Argument übergeben wird, setzt das Skript einen Default-Pfad im Code (Linux/WSL-artig). Für reproduzierbare Runs sollte immer explizit ein Pfad übergeben werden.

### Fehlende Runs reparieren
`fix_experiment.py` kann verwendet werden, wenn einzelne Runs/Methode-Kombinationen keine Ergebnisdateien erzeugt haben.

## Reproduzierbarkeit / Determinismus
Aus dem Code sichtbar:
- Seeds werden häufig über `random.randint(...)` erzeugt.
- Pro Run wird ein `random_state = random.getstate()` gespeichert (in `output.txt`).

Konsequenz:
- Ohne zusätzliche Fixierung von Seeds sind Runs **nicht deterministisch**.
- Reproduktion ist eher als „Re-Run mit gleicher Konfiguration“ zu verstehen; exakte Bit-for-Bit Wiederholung ist nicht garantiert.

## Konfiguration (config.json)
Wesentliche Felder:
- `strategies_names`: Liste der Sampling-Strategien, für die Ordner angelegt werden.
- `strategies`: Details pro Strategie:
  - `train`: Sampling-Spezifikation (z.B. `random`, `twise`, `distance-based`)
  - `calib`, `test`: Größen der Splits
- `nfp`: Name der Zielspalte (NFP) in den CSVs.
- `alpha`: Miscoverage-Level für Conformal Prediction.
- `METHODS`: Liste von Tripeln `(CP-Strategie, Modell, conformity score)`.

## Common failure modes (aus Code/Struktur ableitbar)
- Falscher Separator oder Spaltennamen in `measurements.csv` → CSV-Parsing/KeyErrors.
- Fehlende `FeatureModel.xml` oder inkompatibles Modellformat.
- Fehlende Docker-Umgebung bzw. inkompatibles `splc2py` Sampling-Backend.
- Bestimmte Methoden benötigen zwingend ein Calib-Set (z.B. `cqr` wird übersprungen, wenn kein Calib-Set existiert).
