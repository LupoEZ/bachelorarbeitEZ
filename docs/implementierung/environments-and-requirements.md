---
title: "Python Environments & requirements.txt"
---

# Python Environments & requirements.txt

## Ziel
Diese Seite beschreibt, wie die Python-Umgebung für `BachelorarbeitEZ/` lokal (Windows) und remote (Linux/VM/Slurm) funktioniert, welche Versionen erwartet werden und wie `requirements.txt` erstellt und genutzt wird.

## Lokale Entwicklung (Windows)

### Python-Version & venv
- Die lokale Entwicklungsumgebung liegt als virtuelle Umgebung unter `Coding/.venv/`.
- Ziel-Kompatibilität: **Python 3.10.1** (entspricht dem Cluster).
- Prüfen:

```bash
.\.venv\Scripts\python.exe --version
```

### Pakete installieren
- Drittanbieter-Pakete müssen in der aktiven venv installiert sein, sonst schlagen Imports fehl.

```bash
.\.venv\Scripts\python.exe -m pip install -U pip
.\.venv\Scripts\python.exe -m pip install numpy pandas scikit-learn mapie scipy matplotlib seaborn
```

### Installierte Versionen (aktueller Stand in `Coding/.venv/`)
Stand: **2026-02-02** (lokale Windows-venv).

- `MAPIE==0.8.3`
- `scikit-learn==1.4.0`
- `numpy==1.26.3`
- `pandas==1.5.3`
- `scipy==1.12.0`
- `matplotlib==3.8.2`
- `seaborn==0.13.2`

### Code ausführen (Import-Pfad / `sys.path`)
Der ausführbare Code liegt unter `Coding/BachelorarbeitEZ/code/`. Das Orchestrierungs-Notebook `BachelorarbeitEZ/code/RQ1.ipynb` bootstrapped den Import-Pfad bereits selbst (setzt `BachelorarbeitEZ/code/` in `sys.path`).

Für eigene Skripte/CLI gibt es zwei robuste Optionen:

- **Option A (empfohlen):** `PYTHONPATH` auf `BachelorarbeitEZ/code` setzen (damit `import pipeline`, `import utils...` etc. funktioniert):

```bash
$env:PYTHONPATH="$PWD\BachelorarbeitEZ\code"
.\.venv\Scripts\python.exe -c "import pipeline; print(pipeline.__file__)"
```

- **Option B:** Working Directory direkt auf `Coding/BachelorarbeitEZ/code/` setzen (dann liegen `pipeline.py`, `ml.py`, `utils/` usw. automatisch im Import-Pfad).

## Uni-VM / Cluster (Linux, Slurm)

### Grundidee
- Auf dem Cluster läuft (laut Betreuer) **Python 3.10.1**.
- Du nutzt dort ebenfalls eine **eigene virtuelle Umgebung** (venv) in deinem User-/Home-Bereich oder im Projektverzeichnis auf einem Shared Filesystem.

### venv erstellen & aktivieren (Linux)

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python --version
python -m pip install -U pip
```

### `requirements.txt` installieren

```bash
python -m pip install -r BachelorarbeitEZ/requirements.txt
```

### Slurm-Run (Prinzip)
- Slurm-Jobs sind **non-interactive**: du startest Python per CLI im Batch-Job.
- Typisch ist: venv aktivieren → `PYTHONPATH` setzen → einen Driver ausführen, der `pipeline.run_pipeline(...)` aufruft.

```bash
export PYTHONPATH="$(pwd)/BachelorarbeitEZ/code"
python -c "import pipeline; print(pipeline.__file__)"
```

> Hinweis: Wenn Compute Nodes kein Internet haben, installiere Dependencies vorab (z.B. auf der VM/Login-Node) oder arbeite mit einem lokalen Wheel-Cache (`pip download ...` + `pip install --no-index ...`).

## requirements.txt: Herkunft, Erstellung, Nutzung

### Wo liegt die Datei?
Empfohlen: `Coding/BachelorarbeitEZ/requirements.txt` (Teil des Abgabe-Artefakts).

> Stand **2026-02-02**: `BachelorarbeitEZ/requirements.txt` liegt noch nicht im Repo; diese Seite beschreibt das Ziel-Setup und das empfohlene Vorgehen für einen reproduzierbaren Freeze (idealerweise auf Linux/VM als „kanonische“ Umgebung).

### Wie erstellen?
Automatisch ist sinnvoll, aber nur dann stabil, wenn die Umgebung “sauber” ist.

Empfohlenes Vorgehen:
1. **Frische venv** (Python 3.10.x) erstellen
2. Nur die benötigten Pakete installieren (z.B. die Liste oben)
3. Dann einfrieren:

```bash
python -m pip freeze > BachelorarbeitEZ/requirements.txt
```

Wichtig:
- Ein Freeze auf Windows kann OS-spezifische Pakete enthalten. Für die VM/Cluster ist es meist am besten, den finalen Freeze **auf der Linux-VM** zu erzeugen und als “kanonisch” zu behandeln.

### Wie nutzen?
- Lokal/VM/Cluster:

```bash
python -m pip install -r BachelorarbeitEZ/requirements.txt
```

## Minimal-Dependency-Liste (aktueller Code-Stand)
Basierend auf Imports unter `BachelorarbeitEZ/code/` werden aktuell benötigt:
- `numpy`
- `pandas`
- `scikit-learn`
- `mapie`
- `scipy`
- `matplotlib`
- `seaborn`

Optional (nur für Notebooks):
- `jupyter` / `jupyterlab`, `ipykernel`

## Troubleshooting (häufig)
- **`ModuleNotFoundError: pipeline` / `utils` / `uq`**: `PYTHONPATH` zeigt nicht auf `BachelorarbeitEZ/code` → `PYTHONPATH` setzen (siehe oben) oder Working Directory nach `BachelorarbeitEZ/code/` wechseln.
- **Falsche Python-Version**: sicherstellen, dass wirklich `.venv/.../python` genutzt wird (`python --version`).
- **Fehlende Pakete**: `python -m pip install <paket>` bzw. `python -m pip install -r requirements.txt`.

