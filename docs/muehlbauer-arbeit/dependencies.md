# Dependencies / Umgebung

## Dashboard (Observed)
### Docker
Aus `dashboard/Dockerfile` erkennbar:
- Base Image: `python:3.9`
- Port: `8501`
- Start: `streamlit run app.py --server.port 8501`

### Python Packages
Aus `dashboard/requirements.txt` sichtbar (Auszug, vollständig dort):
- `streamlit>=1.11`
- `pandas`, `numpy`, `scipy`
- `matplotlib`, `seaborn`
- `scikit-learn`
- `networkx`
- `statsmodels`

## Experiment Setup (Observed; für Datenerhebung, nicht fürs Dashboard nötig)
Aus `REQUIREMENTS.md` und `README.md`:
- Raw Coverage kann sehr groß sein (im Original ~60GB unkomprimiert); für das Dashboard nicht erforderlich.
- `experiment_setup/` setzt einen Linux/Cluster-Kontext voraus (Slurm-orchestriert, system-spezifische Build-Toolchains).

Observed Beispiele:
- `experiment_setup/lrzip/build_binaries.sh`:
  - Debian/apt-basierte Build-Umgebung
  - Clang/LLVM Toolchain
  - Autotools/Build Essentials
- `experiment_setup/jump3r/*`:
  - Java-basierte Ausführung; Coverage via `jacocoagent.jar`

## Lizenzhinweise (Observed)
Aus `LICENCSE.md`:
- Artefakt-Inhalte (Daten, Dashboard) stehen unter **CC BY-SA 4.0**.
- Subjekt-Systeme sind Open-Source mit jeweiligen Lizenzen; im Artefakt-README werden Systeme/Versionen/Repos aufgelistet.


