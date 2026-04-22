# Daten & Resultate

## Inputs
### 1) `FeatureModel.xml`
- Wird für das Sampling/Feature-Struktur benötigt.
- Wird im Code über `xml.etree.ElementTree` geparst und dann an `splc2py.fmodel.FeatureModel` übergeben.

### 2) `measurements.csv`
- Enthält Feature-Spalten (binär + ggf. numerisch) sowie mindestens eine Zielspalte für die nicht-funktionale Eigenschaft (NFP).
- Separator ist im Code fest als `;` gesetzt.

Verwendung im Artefakt:
- Für „Random“-Sampling werden Zeilen direkt aus den Measurements gesampelt.
- Für andere Strategien werden Konfigurationen generiert und anschließend auf die nächste passende Messzeile gemappt (u.a. via Distanzberechnung auf Numeric-Features).

### 3) `config.json`
- Steuert Sampling-Strategien und deren Parameter.
- Steuert die auszuwertenden Methoden/Modelle.
- Definiert `nfp` und `alpha`.

## Outputs (erwartete Ordnerstruktur)
Aus dem Artefakt-README und `experiment.py`:

- `<experiment>/<strategy>/run_<i>/`
  - `train.csv`: Trainingsdaten
  - `calib.csv`: Kalibrierungsdaten (kann leer sein, wenn `calib=0`)
  - `test.csv`: Testdaten
  - `output.txt`: enthält u.a. den verwendeten Python-`random`-State

## Output-Dateien pro Methode
In jedem Run-Ordner werden pro Methode/Modell-Konfiguration typischerweise drei Dateien erzeugt:
- `*_pred.csv`: Punktvorhersage + Intervallgrenzen + gemessene Werte (Spalten: `predicted`, `interval_min`, `interval_max`, `measured`)
- `*_result.txt`: JSON-ähnliche Metrik-Ablage (z.B. Coverage, mittlere Intervalllänge, MAPE, Seed)
- `*_plot.png`: Plot mit (1) Pred vs Actual + Intervallen, (2) Intervallbreite vs Actual, (3) Boxplot Intervalllängen nach Features

## Metriken (sichtbar im Code)
- Coverage: via `mapie.metrics.regression_coverage_score`
- Fehlermaß: MAPE via `sklearn.metrics.mean_absolute_percentage_error`
- Zusätzlich: mittlere Intervalllänge (Mean Interval Width)

## Provenance / Nachvollziehbarkeit
- Das Artefakt schreibt pro Run einen Random-State in `output.txt`.
- Zusätzlich wird in `conf_pred.py` mit `mlflow` geloggt (u.a. Parameter, best_score, learning_time). Ohne explizite Tracking-Konfiguration wird dabei typischerweise lokal geloggt.
