# Uncertainty Quantification

Dieser Ordner enthält den Teil der Pipeline, der aus Punktvorhersagen
Prediction Intervals macht.

## Fokus dieser Dokumentation

Der aktuell unterstützte Workflow nutzt hier `cv_plus`.

## Rolle im Gesamtsystem

Die UQ-Module sitzen zwischen Modelltraining und Ergebnisartefakten.

Der Ablauf ist:

1. `pipeline.py` erhält Trainings- und Testdaten pro Workload
2. `ml.py` erzeugt das Basismodell
3. `uq/conformal.py` berechnet auf Basis des Modells Prediction Intervals
4. `pipeline.py` schreibt Vorhersagen und Intervallgrenzen nach
   `predictions_test.csv`

## `conformal.py`

Dieses Modul implementiert CV+ auf Basis von MAPIE.

Input aus der Pipeline:

- ein sklearn-kompatibles Regressionsmodell
- `X_train`, `y_train`
- `X_test`
- eine `CvPlusSpec` mit Parametern wie `alpha`, `n_splits` und `random_state`

Output zurück an die Pipeline:

- `y_pred`
- `y_lower`
- `y_upper`

Diese drei Arrays bilden die standardisierte Schnittstelle zwischen
Unsicherheitsquantifizierung und Run-Artefakten.

## Warum diese Schnittstelle wichtig ist

Die Pipeline will nicht wissen, wie ein UQ-Verfahren intern arbeitet.
Sie braucht nur:

- Punktvorhersagen
- untere Intervallgrenze
- obere Intervallgrenze

Solange ein Verfahren genau diese Form liefert, kann es in die Pipeline
eingebunden werden.

## Wo die Ergebnisse landen

`pipeline.py` übernimmt die Ausgabe von `conformal.py` und schreibt sie in:

- `predictions_test.csv`
  - `y_true`
  - `y_pred`
  - `pi_lower`
  - `pi_upper`
  - `interval_width`
- `metrics_per_workload.csv`
  - Coverage
  - mittlere Intervallbreite
  - mediane Intervallbreite

Damit ist `uq/` die fachliche Quelle für den Unsicherheitsanteil der späteren
RQ1-Ergebnisse.
