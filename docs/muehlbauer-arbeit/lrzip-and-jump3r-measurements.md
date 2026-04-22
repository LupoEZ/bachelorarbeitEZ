# lrzip & jump3r Messungen: Entstehung, Datenformate und „richtig lesen“

Ziel: Du möchtest die bereits vorhandenen Messdaten aus dem ICSE-Artefakt für eigene Auswertungen im Sinne deines Plans („Überarbeiteter Plan.md“) nutzen. Diese Datei erklärt deshalb:
- **wo** die relevanten lrzip/jump3r Daten liegen,
- **wie** sie entstanden sind (soweit aus dem Artefakt ableitbar),
- **wie** man sie korrekt interpretiert und zusammenführt (Join/Keys),
- **welche Fallstricke** es gibt (z.B. Aggregation, Partition-Spalten, fehlende Raw-Outputs).

## TL;DR (für schnelles Arbeiten)
- Nutze für Analysen primär:
  - `dashboard/resources/lrzip/measurements.csv` + `dashboard/resources/lrzip/sample.csv`
  - `dashboard/resources/jump3r/measurements.csv` + `dashboard/resources/jump3r/sample.csv`
- **Join-Key** ist jeweils `config_id`.
- `workload` ist die Workload-ID (Dateiname/Bezeichner).
- `experiment_setup/` beschreibt, **wie** die Messungen ursprünglich auf dem Cluster erzeugt wurden (Tasklisten, Binaries, Timing/Coverage), ist aber **nicht** vollständig ausführbar im aktuellen Artefaktstand (u.a. fehlen Wrapper wie `submit.sh`).

---

## 1) Wo liegen die Messungen?

### 1.1 „Finale“ Messdaten (für Analysen gedacht)
Diese Daten nutzt auch das Dashboard:
- **lrzip**
  - `Coding/Mühlbauer Arbeit/.../dashboard/resources/lrzip/measurements.csv`
  - `Coding/Mühlbauer Arbeit/.../dashboard/resources/lrzip/sample.csv`
- **jump3r**
  - `Coding/Mühlbauer Arbeit/.../dashboard/resources/jump3r/measurements.csv`
  - `Coding/Mühlbauer Arbeit/.../dashboard/resources/jump3r/sample.csv`

Zusätzlich (für RQ3/Code-Coverage-getriebene Analysen):
- `dashboard/resources/<system>/code/option_code/<option>.csv`
- `dashboard/resources/<system>/code/workload_specific/<option>/<workload>.csv`

### 1.2 „Mess-Setup“ (wie die Daten entstanden sind)
Die ursprüngliche Messkampagne ist im Artefakt unter `experiment_setup/` dokumentiert:
- `experiment_setup/lrzip/` (Binaries, Optionen, Sample, Tasklisten-Generator)
- `experiment_setup/jump3r/` (Feature Model, Jar, JaCoCo-Agent, sehr viele `run_scripts/*.sh`)

Wichtig (Observed aus Artefakt-README):
- Workloads liegen normalerweise unter `experiment_setup/<system>/workloads/`, sind hier aber aus Lizenz-/Quota-Gründen **nicht** enthalten.

---

## 2) lrzip: Wie sehen die Daten aus und wie liest man sie?

### 2.1 `dashboard/resources/lrzip/measurements.csv` (Schema)
Observed Header:
- `time`, `kernel-time`, `user-time`, `max-resident-set-size`, `avg-resident-set-size`, `avg-mem-use`, `config_id`, `partition`, `workload`

Interpretation:
- **`config_id`**: Referenziert eine Zeile in `dashboard/resources/lrzip/sample.csv`.
- **`workload`**: Workload-ID (z.B. `enwik8.tar`, `ambivert.wav.tar`, …).
- **`time`**: Laufzeitmaß; bei jump3r ist klar, dass `/usr/bin/time` genutzt wurde (siehe unten). Für lrzip ist das **nicht direkt** im Artefakt als Outputskript sichtbar, aber die Spaltennamen passen stark zu einem ähnlichen Messschema (Inferred, aber plausibel).
- **Ressourcen-Spalten** (`kernel-time`, `user-time`, `max-resident-set-size`, …): zusätzliche Metriken aus dem Messprozess; nutzbar für Nebenanalysen/Filter.
- **`partition`**: In den vorhandenen Daten als numerische Kennung vorhanden (z.B. `5`). Die genaue Semantik (Cluster-Partition, Messgruppe, Fold/Partitionierung) ist im Artefakt nicht eindeutig dokumentiert → siehe Open Questions.

### 2.2 `dashboard/resources/lrzip/sample.csv` (Schema)
Observed Header:
- binäre/parametrische Optionen (z.B. `encryption`, `gzip`, `lzo`, `nice`, `multithreading`, …) plus `config_id`.

Interpretation:
- Jede Zeile ist eine Konfiguration.
- Werte können binär (`0/1`) oder parametrisch (z.B. `nice`, `multithreading`) sein.

### 2.3 Wie kamen die lrzip Messungen zustande? (Observed aus `experiment_setup/lrzip`)
Aus `experiment_setup/lrzip/generate_experiment.py` + `options.json` ist erkennbar:
- Es existieren zwei Binaries:
  - `lrzip-exec` (Performance-Messung)
  - `lrzip-cov` (Coverage-Messung)
- Es wird eine **Taskliste pro Workload** erzeugt (`tasks/tasks_lrzip-0.651_<binary>_<workload>.txt`).
- Jede Zeile der Taskliste ist ein Kommando der Form:
  - `./lrzip-<exec|cov> ... /tmp/user/workloads/<workload>`
- Es gibt einen Wrapper-Aufruf-Template über `./submit.sh ...` (ähnlich wie bei xz/z3), der Repetitions und Partition steuert.

Was im Artefaktstand **fehlt**:
- Der Wrapper `submit.sh` und die referenzierten `experiments/lrzip-0.651/scripts/*` (Setup/Teardown) sind nicht enthalten → damit ist das exakte Output-Layout der Rohmessungen nicht vollständig rekonstruierbar.

### 2.4 „Richtig lesen“: Join & typische Abfragen
Für die meisten Analysen willst du eine „lange Tabelle“ pro System:
- **Join**: `df = measurements.merge(sample, on="config_id")`
- **Workload-Slicing**: `df[df["workload"] == "<id>"]`

Typische Abfragen:
- Pro Workload die Verteilung der Laufzeiten:
  - `df.groupby("workload")["time"].describe()`
- Pro Konfiguration eine Workload-Vektor-Sicht:
  - Pivot: Index `config_id`, Spalten `workload`, Werte `time`

---

## 3) jump3r: Wie sehen die Daten aus und wie liest man sie?

### 3.1 `dashboard/resources/jump3r/measurements.csv` (Schema)
Observed Header:
- `time`, `workload`, `config_id`

Interpretation:
- Das ist bereits eine „auf das Wesentliche reduzierte“ Tabelle:
  - Eine Zeile pro `config_id × workload` mit der Zeitmetrik `time`.
- Die detaillierteren Ressourcenmetriken, die im Cluster-Setup sichtbar sind (CPU/User, Memory, Ratio etc.), sind in dieser Dashboard-Tabelle **nicht** enthalten.

### 3.2 `dashboard/resources/jump3r/sample.csv` (Schema)
Observed Header enthält u.a.:
- Binäre Features (z.B. `NoRes`, `NoReplayGain`, Stereo/Mode-Flags, …)
- Parametrische Felder (z.B. `Resampling`, `CBR`, `VBRRange`) und `config_id`

Interpretation:
- Für Modellierung/Analysen ist das die „Feature Matrix“ zu `config_id`.
- Achte darauf, dass einige Felder numerisch codiert sind (z.B. `CBR` als 8/160/320).

### 3.3 Wie kamen die jump3r Messungen zustande? (Observed aus `experiment_setup/jump3r`)
Für jump3r sind im Artefakt sehr viele konkrete Messskripte enthalten (unter `experiment_setup/jump3r/run_scripts/`), plus Generator/Feature-Modell:
- `experiment_setup/jump3r/feature_model/jump3r.xml` und `jump3r.dimacs` (Feature Model)
- `experiment_setup/jump3r/jump3r_sample.csv` (Konfigurations-Sample im Feature-Namensraum des Feature Models)
- `experiment_setup/jump3r/jump3r.jar` (Build-Artefakt)
- `experiment_setup/jump3r/jacocoagent.jar` (JaCoCo Agent für Java-Coverage)

Aus `experiment_setup/jump3r/generate_tasks.py` und exemplarischen `run_scripts/*.sh` ist erkennbar:
- Workloads werden pro Job nach `/tmp/$USER/workloads/` kopiert (via `rsync`).
- Die Performance-Messung nutzt `/usr/bin/time` mit einem CSV-artigen Format (Walltime + CPU + Memory-Metriken).
- Zusätzlich wird (mindestens im Messsetup) eine **Kompressionsratio** über Dateigrößen berechnet:
  - `encoded.mp3` wird erzeugt, danach `ratio = compressed_size / original_size`.
- Coverage-Messung wird via `java -javaagent:jacocoagent.jar=destfile=<...> -jar ...` vorbereitet.

Wichtig:
- Dieses Messsetup erzeugt rohe Ergebnisfiles unter `results/` und `coverages/` (im Setup-Sinn). Die Dashboard-Daten unter `dashboard/resources/jump3r/` sind davon **abgeleitet/aggregiert** (Inferred), enthalten aber nur noch `time,workload,config_id`.

### 3.4 „Richtig lesen“: Join & typische Abfragen
Analog zu lrzip:
- **Join**: `df = measurements.merge(sample, on="config_id")`
- **Workload-Slicing**: `df[df["workload"] == "<id>"]`

Typische Abfragen:
- RQ1-artig (Workload-Paare vergleichen):
  - Pivot auf `config_id` und Korrelationen/Spearman/Kendall zwischen Workloads.
- RQ2-artig (Optionseinfluss je Workload):
  - Pro workload ein Modell `features → time` trainieren (z.B. linear / RF).

---

## 4) Wie nutze ich lrzip/jump3r Daten für deine Bachelorarbeit (dein Plan: Unsicherheiten)
Du willst Unsicherheitsmetriken (Coverage/Intervallbreite etc.) workload-sensitiv untersuchen. Dafür ist es praktisch, die Daten in zwei Sichten aufzubauen:

- **Workload-separat**:
  - Für jede Workload \(w\): Datensatz \(D_w = \{(x_i, y_i)\}\) mit \(x_i\)=Konfigurationsfeatures, \(y_i\)=`time`.
  - Trainiere pro Workload ein Performance-Modell + Conformal Prediction (CP) und vergleiche Unsicherheitsmetriken über Workloads.

- **Workload-als-Feature (optional)**:
  - Kombiniere Workloads in einem Datensatz und kodiere `workload` (z.B. One-Hot).
  - Das beantwortet eher „global“ als „pro Workload“-Fragen; für deine Fragestellung ist workload-separat oft klarer.

Praktische Hinweise (typische Stolpersteine):
- **Datentypen**: Konvertiere `True/False` bzw. `0/1` konsistent (insb. jump3r hat gemischte Typen).
- **Fehlende Messungen**: Es kann Konfigurationen geben, die in `sample.csv` vorhanden sind, aber keine Messung für alle Workloads haben (oder umgekehrt). Prüfe Join-Cardinality:
  - Anzahl unique `config_id` in sample vs. in measurements.
- **lrzip `partition`**: Wenn `partition` eine Messgruppe/Fold ist, solltest du das bei Splits berücksichtigen (sonst Data Leakage). Semantik ist aktuell unklar → erst klären, bevor du darauf train/test splittest.

---

## 5) Open Questions (für robuste eigene Analysen)
- **lrzip `partition`**: Was genau bedeutet die Spalte? (Cluster-Partition? Messbatch? Fold/Partitionierung?)
- **Aggregation**: Wie genau wurden aus den Rohresultaten (mehrere Repetitions, zusätzliche Metriken) die Dashboard-CSVs abgeleitet (Mittelwert? Median? Filter?) – im Artefaktstand nicht als eigener „ETL“-Schritt sichtbar.
- **Einheiten**: `time` ist sehr wahrscheinlich Sekunden (stark durch jump3r `/usr/bin/time %e` gestützt), aber für lrzip nicht explizit in einem Outputskript im Artefakt nachgewiesen.

## Provenance
- Artifact path (Daten): `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/dashboard/resources/`
- Artifact path (Setup): `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/`
- Documentation generated: 2026-01-19
- Notes: Read-only; keine Ausführung; klare Trennung von Observed vs Inferred.

