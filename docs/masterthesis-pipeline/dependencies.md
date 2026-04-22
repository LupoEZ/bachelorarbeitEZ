# Dependencies

Diese Datei fasst die im Artefakt sichtbaren Abhängigkeiten zusammen (Quelle: `requirements.txt`).

## Python-Pakete (Auszug)
- `scikit-learn`, `numpy`, `pandas`, `scipy`: ML/Statistik/Datentransformation
- `MAPIE`: Conformal Prediction für Regression
- `lightgbm`: Gradient Boosting (Quantile-Regressor im `cqr`-Kontext)
- `matplotlib`: Plot-Erzeugung (`*_plot.png`)
- `mlflow`: Logging von Parametern/Metriken/Modellen
- `splc2py` (Git-Dependency): Feature Model + Sampling (mit Docker-Backend im Code)
- `rich`, `joblib`, `click`: Logging/Parallelisierung/CLI-Nutzung

## System-/Runtime-Annahmen (aus Code ableitbar)
- Sampling nutzt `Sampler(..., "docker")` → Docker wird implizit als Backend vorausgesetzt.
- Default-Pfade im Code sind Linux/WSL-artig; auf Windows sollte der Experiment-Pfad immer per CLI-Argument übergeben werden.
