# Uncertainty Quantification

Dieser Ordner enthält den Teil der Pipeline, der aus Punktvorhersagen
Prediction Intervals macht.

## Unterstützte CP-Methoden

Die Pipeline nutzt aktuell zwei Conformal-Prediction-Varianten (MAPIE 0.8.3):

| `cp_method` | Funktion | MAPIE-Setup | Conformity Score |
|---|---|---|---|
| `cv_plus` | `predict_intervals_cv_plus` | `method="plus"`, `KFold` | `AbsoluteConformityScore` (Default) |
| `split_localized` | `predict_intervals_split_localized` | `method="base"`, `cv="split"` | `ResidualNormalisedScore` + Residual-RF |

Es gibt **kein** `split_absolute` (Split CP mit absolutem Score). Split Conformal
ist bei uns ausschließlich als localized Variante implementiert.

Referenzen im Repo:

- CV+: Betreuer-Pipeline `Coding/Masterthesis-Pipeline/conf_pred.py`
- Split-localized: Jahns Arbeit `Coding/Jahns Arbeit/.../conformal_prediction.py`
  (dort `cp="split"`, `cm="local"`, `cal_split=0.9`)

## Rolle im Gesamtsystem

Die UQ-Module sitzen zwischen Modelltraining und Ergebnisartefakten.

Der Ablauf ist:

1. `pipeline.py` erhält Trainings- und Testdaten pro Workload
2. `ml.py` erzeugt und optional tuned das Basismodell
3. `uq/conformal.py` berechnet auf Basis des (geklonten) Modells Prediction Intervals
4. `pipeline.py` schreibt Vorhersagen und Intervallgrenzen nach
   `predictions_test.csv`

Pro Kombination `system × target_col × model` werden Split, Tuning und Modellbau
**einmal** ausgeführt; danach laufen alle Einträge aus `CP_METHODS` sequentiell auf
geklonten Estimators (`pipeline.py`).

## `conformal.py`

### Gemeinsame Schnittstelle

Input aus der Pipeline:

- ein sklearn-kompatibles Regressionsmodell
  (`TransformedTargetRegressor` + Lasso-Pipeline bzw. Random Forest)
- `X_train`, `y_train`
- `X_test`
- eine Methoden-Spec (`CvPlusSpec` oder `SplitLocalizedSpec`)

Output zurück an die Pipeline:

- `y_pred`
- `y_lower`
- `y_upper`

Diese drei Arrays bilden die standardisierte Schnittstelle zwischen
Unsicherheitsquantifizierung und Run-Artefakten.

### `CvPlusSpec`

| Parameter | Default (Orchestrator) | Bedeutung |
|---|---|---|
| `alpha` | `0.1` | Miscoverage (Ziel-Coverage ≈ `1 - alpha`) |
| `n_splits` | `10` | Anzahl CV-Folds für CV+ |
| `random_state` | `45` | Seed für KFold-Shuffling |
| `conformity_score` | `"absolute"` | `"absolute"` oder `"gamma"` |

CV+ trainiert intern K Fold-Modelle auf dem äußeren Trainingsset und aggregiert
Out-of-Fold-Residuen (`agg_function="median"`, `n_jobs=1`).

Pro Workload sind mindestens `n_splits` Trainings-Samples erforderlich. `pipeline.py`
prüft das vor dem Aufruf und bricht bei zu wenig Daten ab (kein automatisches
Reduzieren der Fold-Anzahl).

### `SplitLocalizedSpec`

| Parameter | Default (Orchestrator) | Bedeutung |
|---|---|---|
| `alpha` | `0.1` | Miscoverage |
| `calibration_size` | `0.9` | Anteil des äußeren Trainings für MAPIE-Calibration (= Jahns `cal_split`) |
| `split_random_state` | `46` | Seed für Proper-Training/Calibration-Split in MAPIE |
| `residual_split_random_state` | `47` | Seed für internen Split in `ResidualNormalisedScore` |
| `residual_model_random_state` | `48` | Seed für das Residual-Random-Forest |

MAPIE splittet das äußere Training intern in Proper-Training (≈ `1 - calibration_size`)
und Calibration. `ResidualNormalisedScore` lernt eine lokale Residualskala über ein
separates `RandomForestRegressor`-Modell.

Der interne Anteil für das Residual-RF (`split_size`) wird **nicht** explizit gesetzt;
MAPIE/sklearn nutzen den Default (`split_size=None` → aktuell 25 % der
Calibration-Daten bei sklearn 1.4).

## Abweichungen zur Referenz (Jahns Arbeit)

Bewusst gleich gehalten:

- Split-localized über MAPIE `method="base"`, `cv="split"`, `ResidualNormalisedScore`
- `calibration_size=0.9` (entspricht `split_local_0.9`)
- `agg_function="median"`

Bewusste Pipeline-Abweichungen (nicht in `conformal.py`):

- Feature-Skalierung: `MaxAbsScaler` auf dem äußeren Train (wie Jahns)
- Target-Skalierung: `TransformedTargetRegressor` + `StandardScaler` (wie Jahns)
- reproduzierbare Seeds für alle Random-Prozesse (Split, CV+, Residual-RF, …)
- `n_jobs=1` in MAPIE und Residual-RF (Ressourcen bei parallelen Runs)
- kein Jahns-Fallback `consistency_check=False` bei `fit`-Fehlern (für localized
  ohnehin irrelevant, da `ResidualNormalisedScore` default `consistency_check=False`)

## Wo die Ergebnisse landen

`pipeline.py` schreibt pro `cp_method` in
`results/<system>/<target_col>/<model>/<cp_method>/`:

- `predictions_test.csv`
  - `y_true`, `y_pred`, `pi_lower`, `pi_upper`, `interval_width`
  - Spalten `model`, `cp_method`, `alpha`
- `experiment_per_workload.csv`
- `run_metadata.json`

Schritt 5 (`metrics.py`) ergänzt u. a.:

- `metrics_per_workload.csv` — Coverage, mittlere/mediane Intervallbreite, MAE, MAPE

Damit ist `uq/` die fachliche Quelle für den Unsicherheitsanteil der RQ1-Ergebnisse.
