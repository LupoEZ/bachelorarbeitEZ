# Data & Results (Lesoil et al. – kombiniertes Artefakt)

Dieses Dokument beschreibt die im Artefakt sichtbaren **Inputs (Daten)** und **Outputs (Resultate)** sowie ihre typische Organisation (Pfade/Formate). Aussagen sind auf Repo-Sichtbarkeit beschränkt.

## Inputs / Daten

### `input_sensitivity/data/` (Observed)
- Organisation pro System: Unterordner mit Systemnamen.
- Innerhalb eines Systemordners: **eine CSV-Datei pro Input** (z.B. bei `x264` eine Datei pro Video).
- Inhalt pro CSV: Konfigurationen + gemessene Performance-Properties (Details variieren je System/Property).
- Zusatz: weitere Experimente/Artefakte zu einem System liegen unter `…/others/` (z.B. “commits” Analyse für `x264`), wie in `data/README.md` beschrieben.

#### Sichtbare “Schema-Skizzen” (aus Artefakt-Headern ableitbar)
Ohne den kompletten Datensatz zu lesen, lassen sich aus Messskripten und Stichproben typische Spalten ableiten, z.B.:
- **`lingeling`**: Konfigurationsoptionen (`--boost`, `--carduse`, …) + Performance (`conflicts`, `cps`, `reductions`)
- **`poppler`**: `format` + Flags (`j`, `jp2`, `jbig2`, `ccitt`) + Performance (u.a. `size`, `time`)
- **`nodejs`**: Runtime-Flags (`--jitless`, …) + Performance (`ops`)

### `Lesoil Arbeit/Measurement Daten/` (Observed)
Enthält Messdaten als CSVs, u.a.:
- `Measurement Daten/nodejs/` (viele CSVs)
- `Measurement Daten/lingeling/` (CSV pro Input)
- `Measurement Daten/poppler/` (numerisch benannte CSVs + `others/`)

#### Stichproben: CSV-Header (Observed)
Beispiele (jeweils erste Zeile aus einer Datei):
- `lingeling`: `configurationID, …, conflicts,cps,reductions`
- `poppler`: `configurationID,format,j,jp2,jbig2,ccitt,size,time`
- `nodejs`: `--jitless,--experimental-wasm-modules,--experimental-vm-modules,--preserve-symlinks-main,--no-warnings,--node-memory-debug,ops`

**Open Question**: Ob diese Messdaten 1:1 mit `input_sensitivity/data/` identisch sind, oder einen anderen Stand/Subset darstellen (z.B. alternative Benennungen wie `time` vs. `realtime`).

## Outputs / Resultate

### `input_sensitivity/results/` (Observed)
Die Struktur wird in `results/README.md` erklärt. Wesentliche Unterordner:
- **`results/figures/`**: Abbildungen, die im Paper verwendet werden (geordnet nach Auftreten).
- **`results/RQs/`**: Ergebnisse pro Research Question.
- **`results/systems/`**: system-spezifische Outputs (und Vergleich zwischen Systemen).
- **`results/others/`**: ergänzende Experimente (nicht “main results”).
- **`results/splconqueror/`**: Experimente mit SPLConqueror (Threats to validity / Robustheit).

#### Beziehung “Notebook → Output-Pfade” (Observed)
Aus `src/main/Main results.md` ist ersichtlich, dass das Haupt-Notebook Ergebnisse als Dateien unterhalb von `../../results/…` ablegt (relativ zum Notebook-Ordner). Das passt zur vorhandenen `results/`-Ordnerstruktur (`systems/`, `RQs/`, etc.).

Typische Dateiformate (Observed aus Verzeichniszählung):
- **CSV** (Tabellen/Statistiken/Intermediate Results)
- **PNG** (Plots/Heatmaps/Clustermaps etc.)
- **SH** (Skripte, z.B. für Replikations-/Batch-Runs)

### Notebook-Generierte Assets (Observed)
In `input_sensitivity/src/main/` existiert ein Ordner `Main results_files/` mit gerenderten PNGs (typischer Export von Notebook-Outputs).

## Tabelle: Artefakt-Typen (kompakt)
| Artefakt | Typische Location | Format | Rolle |
|---|---|---|---|
| Messdaten pro Input | `input_sensitivity/data/<system>/` | `.csv` | Basis für Auswertung/Modelle |
| Paper-Figuren | `input_sensitivity/results/figures/` | `.png` | Endresultate für Paper |
| RQ-spezifische Ergebnisse | `input_sensitivity/results/RQs/` | `.csv`, `.png` | Auswertung pro RQ |
| System-spezifische Outputs | `input_sensitivity/results/systems/` | `.csv`, `.png` | Drill-down pro System |
| Ergänzende Experimente | `input_sensitivity/results/others/` | gemischt | Zusatz/Threats to validity |
| Zusätzliche Messdaten | `Lesoil Arbeit/Measurement Daten/` | `.csv` | Alternativer/zusätzlicher Messstand |

## Provenance / Ableitung
Die Zuordnung “Input → CSV” sowie “Results-Struktur” ist explizit in den Artefakt-READMEs dokumentiert (`data/README.md`, `results/README.md`) und wird hier nur zusammengefasst.

