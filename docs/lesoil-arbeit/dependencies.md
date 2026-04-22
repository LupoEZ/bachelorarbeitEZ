# Dependencies & Environments (Lesoil et al. – kombiniertes Artefakt)

Dieses Dokument listet sichtbare Dependencies/Umgebungen aus dem Artefakt (ohne Anspruch auf Vollständigkeit).

## Docker (Observed)
Die Replikation ist im Artefakt klar Docker-basiert.

- `input_sensitivity/replication/README.md` beschreibt Docker-Images pro System (Measurement) sowie ein Jupyter-Image für die Auswertung.
- `input_sensitivity/replication/containers/` enthält Dockerfiles/Skripte (teilweise als “Container-Stubs” beschrieben; Inputs/Outputs/Logs ggf. entfernt).
- `Lesoil Arbeit/Docker-Code/<system>/Dockerfile` enthält system-spezifische Build-Schritte (z.B. `poppler` via `git clone` + `cmake`, `nodeJS` via `wget` + `./configure` + `make`, `lingeling` via `COPY . /` plus Build-Tools).

User-Note (Provenance): `Coding/Lesoil Arbeit/` ist ein lokal angelegter Ordner, in den u.a. Dateien aus ausgeführten Docker-Containern kopiert wurden (damit Inputs/Skripte/Outputs sichtbar sind). Der Unterbaum `Lesoil Arbeit/Docker-Code/` ist daher als **lokaler Container-Dateisystem-Extract** zu verstehen, nicht als “cleaner Build-Kontext” im Sinne eines minimalen Dockerfiles.

## Python / Notebook-Umgebung (Observed)
- `input_sensitivity/replication/requirements.txt` listet ein umfangreiches Python/Jupyter-Setup (u.a. numpy/pandas/scikit-learn/matplotlib/seaborn/tensorflow/xgboost).

Hinweis: Das `requirements.txt` enthält auch Einträge mit `@ file:///tmp/build/...` (typisch für Build-Umgebungen/Container) und ist daher nicht zwingend direkt auf Host-Systemen installierbar.

## Hardware/OS-Setups (Observed)
`input_sensitivity/replication/Environments.md` beschreibt mehrere Ausführungsumgebungen:
- unterschiedliche Hardware (Server/Laptop) und CPU-Modelle
- Ubuntu-Versionen (u.a. 18.04/20.04)
- Zuordnung “welches System wurde wo gemessen”

## Open Questions
- Welche Python-Version/Kernel-Version wird im Jupyter-Image exakt verwendet? (nicht zentral in den gelesenen Dateien spezifiziert)
- Welche Dependencies sind strikt notwendig, wenn man nur Teil-Auswertungen (z.B. nur bestimmte RQs) ausführt?

