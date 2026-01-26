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

### Code ausführen (PYTHONPATH)
Der Code liegt unter `Coding/BachelorarbeitEZ/src/`. Damit `import bachelorarbeit_ez...` funktioniert, gibt es zwei einfache Optionen:

- **Option A (empfohlen für Skripte/Slurm-ähnlich):** `PYTHONPATH` setzen:

```bash
$env:PYTHONPATH="$PWD\BachelorarbeitEZ\src"
.\.venv\Scripts\python.exe -m bachelorarbeit_ez.data_import.import_jump3r --help
```

- **Option B:** Working Directory so wählen, dass `src/` bereits im Import-Pfad ist (abhängig davon, wie du startest; Option A ist robuster).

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
- Typisch ist: venv aktivieren → `PYTHONPATH` setzen → `python -m ...` ausführen.

```bash
export PYTHONPATH="$(pwd)/BachelorarbeitEZ/src"
python -m bachelorarbeit_ez.rq1_pipeline  # nur falls es einen CLI-Entry-Point gibt
```

> Hinweis: Wenn Compute Nodes kein Internet haben, installiere Dependencies vorab (z.B. auf der VM/Login-Node) oder arbeite mit einem lokalen Wheel-Cache (`pip download ...` + `pip install --no-index ...`).

## requirements.txt: Herkunft, Erstellung, Nutzung

### Wo liegt die Datei?
Empfohlen: `Coding/BachelorarbeitEZ/requirements.txt` (Teil des Abgabe-Artefakts).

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
Basierend auf Imports unter `BachelorarbeitEZ/src/` werden aktuell benötigt:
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
- **`ModuleNotFoundError: bachelorarbeit_ez`**: `PYTHONPATH` zeigt nicht auf `BachelorarbeitEZ/src` → `PYTHONPATH` setzen (siehe oben).
- **Falsche Python-Version**: sicherstellen, dass wirklich `.venv/.../python` genutzt wird (`python --version`).
- **Fehlende Pakete**: `python -m pip install <paket>` bzw. `python -m pip install -r requirements.txt`.

