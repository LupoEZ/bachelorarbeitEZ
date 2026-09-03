# Hyperparameter-Tuning

## Ziel

Diese Notiz dokumentiert den aktuellen Stand des Hyperparameter-Tunings in `BachelorarbeitEZ/pipeline/`, die Referenz aus der Betreuer-Pipeline `Masterthesis-Pipeline/` sowie moegliche weitere Ausbaustufen.

Der Fokus liegt aktuell auf zwei Regressoren:

- `lasso_regression` (`Lasso` in einer sklearn-`Pipeline`)
- `random_forest` (`RandomForestRegressor` in einer sklearn-`Pipeline`)


## Wo das Tuning in der Pipeline passiert

Das Tuning passiert in `BachelorarbeitEZ/pipeline/ml.py` und wird in `BachelorarbeitEZ/pipeline/pipeline.py` pro Workload auf den jeweiligen Trainingsdaten aufgerufen.

High-Level-Ablauf:

1. Daten pro Workload filtern
2. Train/Test-Split erzeugen
3. Basis-Modell mit `make_model(...)` erstellen
4. Optionales Tuning mit `tune_model(...)` auf `X_train`, `y_train`
5. Getuntes Modell an die CP-Funktionen übergeben (`predict_intervals_cv_plus`,
   `predict_intervals_split_localized`)
6. CP trainiert intern erneut auf dem äußeren Trainingsset:
   - CV+: K Fold-Modelle
   - Split-localized: Proper-Training/Calibration-Split + Residual-RF

Wichtig:

- Die Testdaten werden nicht fuer die Hyperparameterwahl verwendet.
- Das Tuning wird pro Workload separat durchgefuehrt.
- Dadurch koennen unterschiedliche Workloads unterschiedliche beste Hyperparameter erhalten.


## Betreuer-Referenz

Die Referenzimplementierung liegt in:

- `Masterthesis-Pipeline/conf_pred.py`

Die wichtigsten Bestandteile dort sind:

1. `tuning_params`
2. `create_param_grid(method, n_features)`
3. `RandomizedSearchCV(...)`
4. Rebuild des Modells mit `best_params_`
5. Uebergabe des getunten Modells an `MapieRegressor`

### Betreuer: Lasso

In `conf_pred.py` wird fuer `lin_lasso` folgendes Modell verwendet:

- `PolynomialFeatures`
- `Lasso`

Der Suchraum ist:

- `poly__degree`: `randint(1, 5)` -> moegliche Werte `1, 2, 3, 4`
- `lasso__alpha`: `uniform(0.0001, 10)`

Das bedeutet:

- der Polynomgrad wird als diskreter Integer gesucht
- `alpha` wird kontinuierlich aus einem Intervall gezogen

### Betreuer: Random Forest

In `conf_pred.py` wird fuer `rf` ein `RandomForestRegressor` verwendet.

Der allgemeine Suchraum ist:

- `max_features`: `randint(2, 20)`
- `n_estimators`: `randint(2, 30)`

Danach wird fuer `rf` in `create_param_grid(method, n_features)` `max_features` noch datenabhaengig ueberschrieben:

- `max_features = randint(2, n_features)`

Hinweis:

- Bei `randint(low, high)` ist `high` exklusiv.
- Fuer `n_features = 8` sind also moegliche Werte fuer `max_features`: `2, 3, 4, 5, 6, 7`

### Betreuer: Suchstrategie

Die Referenz nutzt:

- `RandomizedSearchCV`
- `n_iter=100`
- `scoring=MAPE`
- `cv=k`, dabei meist `k=10`, bei sehr kleinen Trainingsmengen `k=9`

Es werden also nicht alle Kombinationen exhaustiv getestet, sondern 100 zufaellige Stichproben aus dem Suchraum gezogen.


## Aktueller Stand in `BachelorarbeitEZ/pipeline/`

### Implementierte Modelle

#### `lasso_regression`

Aktuelles Modell:

- äußeres Feature-Scaling: `MaxAbsScaler` (fit nur auf Train; analog Jahns)
- `TransformedTargetRegressor` mit `StandardScaler` für das Target
- innen: `PolynomialFeatures(degree=1)` als Baseline + `Lasso(alpha=0.001, max_iter=100_000)`

Tuning-Suchraum:

- `regressor__poly__degree`: `[1, 2, 3]`
- `regressor__model__alpha`: `uniform(0.0001, 10)`

Begruendung:

- `degree=1` entspricht dem linearen Basismodell
- `degree=2` fuegt Quadrate und paarweise Interaktionen hinzu
- `degree=3` erweitert den Raum weiter, ohne ihn sofort extrem gross zu machen
- `alpha` folgt eng der Betreuer-Logik
- Parameternamen sind mit `regressor__` präfixiert, weil das Basismodell in
  `TransformedTargetRegressor` liegt

#### `random_forest`

Aktuelles Modell:

- äußeres Feature-Scaling: `MaxAbsScaler` (fit nur auf Train; analog Jahns)
- `TransformedTargetRegressor` mit `StandardScaler` für das Target
- innen: `RandomForestRegressor(n_estimators=200, random_state=..., n_jobs=1)`

Tuning-Suchraum:

- `regressor__n_estimators`: `randint(2, 30)`
- `regressor__max_features`: 
  - fuer `n_features <= 2`: kleine feste Fallback-Liste
  - sonst: `randint(2, n_features)`

Begruendung:

- `n_estimators` und `max_features` sind jetzt bewusst nah an der Betreuer-Pipeline
- der aktive RF-Suchraum bleibt absichtlich kompakt, obwohl weitere Strukturparameter moeglich waeren
- dadurch bleibt die Zahl der gezogenen Kombinationen pro Workload besser kontrollierbar
- Parameternamen sind mit `regressor__` präfixiert wegen `TransformedTargetRegressor`

### Tuning-Konfiguration

Aktuelle Tuning-Konfiguration im Orchestrierungs-Notebook:

- `enabled=True`
- `n_iter=100`
- `cv_folds=10`
- `scoring="mape"`

Interpretation:

- Pro Workload werden 100 zufaellige Hyperparameter-Kombinationen ausprobiert.
- Jede gezogene Kombination wird mit einer inneren 10-Fold-CV bewertet.
- Das beste Modell geht anschliessend in alle konfigurierten CP-Methoden
  (`cv_plus`, `split_localized`) — jeweils auf einem Clone des getunten Estimators.
- Wenn ein Workload weniger als 10 Trainings-Samples hat, bricht die Pipeline mit einem Fehler ab (kein automatisches Reduzieren der Fold-Anzahl).


## Was `RandomizedSearchCV` hier genau macht

`RandomizedSearchCV` zieht fuer jedes Modell zufaellige Hyperparameter-Kombinationen aus dem definierten Suchraum.

Pro Workload:

1. Zufalls-Kombination ziehen
2. Modell mit diesen Parametern auf den Trainingsdaten per innerer CV bewerten
3. Naechste Kombination ziehen
4. Nach `n_iter` Wiederholungen die beste Kombination waehlen
5. `best_estimator_` fuer die anschliessenden CP-Schritte nutzen

Wichtig:

- Es wird nicht der Testsplit fuer die Hyperparameterwahl verwendet.
- `RandomizedSearchCV` testet nicht automatisch alle moeglichen Kombinationen.
- Bei kontinuierlichen Verteilungen wie `uniform(...)` gibt es ohnehin unendlich viele moegliche Werte; getestet wird nur eine Stichprobe.


## Warum `PolynomialFeatures` fuer Lasso relevant ist

`PolynomialFeatures` erzeugt aus den Original-Features zusaetzliche nichtlineare Terme.

Beispiele:

- Quadrate wie `x1^2`
- Interaktionen wie `x1 * x2`

Dadurch kann ein lineares Modell im erweiterten Feature-Raum nichtlineare Zusammenhaenge im urspruenglichen Eingaberaum modellieren.

Die Kombination mit `Lasso` ist attraktiv, weil:

- `PolynomialFeatures` den Merkmalsraum vergroessert
- `Lasso` durch L1-Regularisierung viele unwichtige Terme wieder auf 0 druecken kann

Risiken:

- mehr Features
- mehr Rechenaufwand
- hoeheres Overfitting-Risiko bei zu kleinem `alpha`


## Dokumentierte Ergebnisartefakte

Die Pipeline schreibt pro Workload folgende Tuning-Infos in `experiment_per_workload.csv`:

- `tuning_applied`
- `tuning_cv_folds`
- `tuning_n_iter`
- `tuning_best_score`
- `tuning_best_params_json`

Die globale Run-Konfiguration landet in `run_metadata.json`, inklusive:

- aktiviertes Tuning
- `n_iter`
- `cv_folds`
- `scoring`


## Noch nicht umgesetzte Moeglichkeiten

### Lasso

Moegliche weitere Ausbaustufen:

- Anpassung des `alpha`-Bereichs pro Modell-/Datensatzfamilie
- groessere Grade als `3`
- explizites Tuning von `tol`
- `selection="random"` plus `random_state`
- Vergleich gegen `LinearRegression` ohne Regularisierung

### Random Forest

Moegliche weitere Ausbaustufen:

- `max_depth`
- `min_samples_leaf`
- `min_samples_split`
- `bootstrap`
- `max_samples`
- `criterion`
- `ccp_alpha`
- groessere oder alternativ enger gefasste Bereiche fuer `max_depth`
- datenabhaengige Begrenzungen fuer `min_samples_leaf` und `min_samples_split`

Bewusste Entscheidung zum aktuellen Stand:

- `max_depth`, `min_samples_leaf` und `min_samples_split` wurden diskutiert, aber nicht in den aktiven Suchraum aufgenommen
- Grund ist die stark anwachsende Anzahl moeglicher RF-Kombinationen bei gleichzeitiger Erweiterung mehrerer diskreter Integer-Parameter
- diese drei Parameter bleiben deshalb vorerst als dokumentierte Erweiterungsoption erhalten

### Suchstrategie

Moegliche weitere Alternativen:

- `GridSearchCV` fuer kleine, voll kontrollierte Suchraeume
- groessere `n_iter`
- system- oder workload-spezifische Suchraeume
- getrennte Tuning-Spezifikationen pro Modell


## Offene methodische Fragen

Folgende Punkte koennen spaeter noch bewusst entschieden werden:

1. Soll `n_iter` je nach Modell unterschiedlich sein?
2. Soll fuer Lasso der Polynomgrad fuer alle Systeme gleich bleiben oder spaeter systemspezifisch angepasst werden?
3. Soll fuer Random Forest `max_features` auch `1` oder `n_features` explizit zulaessig sein, oder soll die Betreuer-Logik strikt beibehalten werden?


## Kurzfazit

Der aktuelle Stand orientiert sich nun deutlich staerker an der Betreuer-Pipeline:

- `RandomizedSearchCV`
- `MAPE` als Scoring
- `n_iter=100`
- kontinuierliche `alpha`-Suche fuer Lasso
- datenabhaengiges `max_features` und integer-basierte RF-Suche

Gleichzeitig bleibt die Pipeline bewusst auf die beiden Zielmodelle fokussiert und dokumentiert die Tuning-Entscheidungen direkt in den erzeugten Artefakten.
