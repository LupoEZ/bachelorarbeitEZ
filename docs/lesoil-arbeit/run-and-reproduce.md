# Run & Reproduce (Lesoil et al. – kombiniertes Artefakt)

Dieses Dokument beschreibt, **wie die Replikation laut Artefakt vorgesehen ist**, und welche Schritte/Inputs/Parameter dabei sichtbar sind. Es werden **keine** Schritte “erfunden”; Unklares steht unter „Open Questions“.

## Überblick: Zwei Phasen (laut `input_sensitivity/replication/README.md`)

### Phase A: Measurement process (Messungen erzeugen)
- Es existieren Docker-Images **pro System** (u.a. `gcc`, `ImageMagick`, `lingeling`, `nodeJS`, `poppler`, `SQLite`, `xz`, `x264`).
- Der Messworkflow wird im Artefakt beispielhaft am System `xz` erklärt; er soll sich analog auf andere Systeme übertragen lassen.
- Ergebnis der Messphase: **CSV-Dateien pro Input** (Output-Ordner im Container; später als Messdatenbasis verwendet).

Wichtiger Hinweis aus dem Artefakt: Vollständige Mess-Replikation kann sehr lange dauern; für einen Smoke-Test wird empfohlen, nach wenigen Minuten zu stoppen.

### Phase B: Run the code (Auswertung reproduzieren)
- Start eines Jupyter-Containers (ein “all-in-one” Image) und Ausführen des Main-Notebooks:
  - `input_sensitivity/src/main/Main results.ipynb`
- Erwartung laut Artefakt: Laufzeit kann deutlich sein (Größenordnung “zig Minuten”), da viele Korrelationen und Modelle berechnet werden.

## Setup / Voraussetzungen (Observed)
- Docker wird als zentrale Voraussetzung genannt (`replication/README.md`).
- Python/Notebook-Abhängigkeiten sind als `replication/requirements.txt` sichtbar (wird im Container-Kontext genutzt; siehe `dependencies.md`).

## Konfiguration / Parameter (Observed)

### Notebook-Konfiguration (aus `Main results.md` ersichtlich)
Im Notebook wird u.a. ein Datenverzeichnis referenziert (`data_dir`) und eine Liste der Systeme (`name_systems`) verwendet. Außerdem existieren system-spezifische Listen:
- Performance-Dimensionen pro System (z.B. `x264`: `size`, `kbs`, `fps`, `etime`, `cpu`)
- Konfigurationsoptionen pro System (Feature-Listen)
- Kategoriale Features pro System

Diese Struktur ist relevant, wenn man zusätzliche Systeme (“mySoft”) ergänzen möchte (im Artefakt als optionales Vorgehen beschrieben).

### Container-Konfigurationen (Observed, aus `Lesoil Arbeit/Docker-Code/`)
Im Ordner `Lesoil Arbeit/Docker-Code/` sind pro System sichtbar:
- `Dockerfile` (Basis-Image und Build-Schritte)
- Tabellen wie `runtime_configs.csv`, `runtime_options.csv`
- viele `scripts/*.sh` (Run-Skripte pro Konfiguration)
- `launchMeasures.sh` (Batch-Ausführung über Inputs × Konfigurationen, schreibt CSVs)

**Interpretation**: Diese Materialien wirken wie eine Kombination aus Build-/Mess-Setup plus ggf. Container-Dateisystem-Snapshot. Details/Status: siehe `coverage.md` und „Open Questions“.

### Container-Konfigurationen (Observed, aus `input_sensitivity/replication/containers/`)
Für mehrere Systeme sind Container-Unterordner mit ähnlichem Pattern sichtbar (Dockerfile, `launchMeasures.sh`, `runtime_configs.csv`, `runtime_options.csv`, `listInputs.*`, Notebooks zur Skriptgenerierung).

- Beispiel `xz`: `replication/containers/xz/README.md` verweist knapp auf ein `input_scripts`-Verzeichnis (weitere Details sind dort nicht enthalten).
- Beispiel `nodejs`: Das `launchMeasures.sh` wirkt als Standalone-Entry-Point unvollständig (Referenz auf Variable `conf`), und mindestens `ini.sh` wirkt abgeschnitten.

## Common failure modes (aus Struktur ableitbar)
- Fehlende/inkonsistente Datenpfade: Notebook erwartet `../../data/` relativ zum Notebook-Ort.
- Sehr große Datenmengen: `data/` und `results/` enthalten tausende CSV/PNG; Storage/IO kann limitieren.
- Unterschiedliche Umgebungen: Das Artefakt nennt mehrere Hardware/OS-Setups; Messungen können hardware-sensitiv sein (`replication/Environments.md`).

## Open Questions
- Welche Teile der Mess-Outputs werden im “main” Notebook tatsächlich konsumiert (Minimum-Subset für Reproduktion)?
- Wie genau ist die Beziehung zwischen `input_sensitivity/replication/containers/*` und `Lesoil Arbeit/Docker-Code/*`?
  - User-Note: `Lesoil Arbeit/Docker-Code/*` ist ein lokaler Extract aus heruntergeladenen/ausgeführten Docker-Containern, um Inputs/Skripte/Outputs sichtbar zu machen.
  - Offen bleibt, welche Teile davon “kanonisch” zur Replikation gehören vs. nur Snapshot/Debug/Inspection sind.

