# Sampling in der Masterthesis-Pipeline (SPLConqueror / splc2py)

## Ziel & Scope
Diese Notiz dokumentiert, **wie** in `Coding/Masterthesis-Pipeline/` die Sampling-Sets (Train/Calib/Test) erzeugt werden.

Wichtig:
- **Artefakt-Fakten**: Aussagen, die direkt aus Code/README/Config im Repo ableitbar sind.
- **Interpretation/Transfer**: Hinweise, wie man das Prinzip für eigene Messungen (z.B. PostgreSQL) nutzen könnte. Diese Teile sind ausdrücklich als Interpretation markiert.

---

## A) Artefakt-Fakten (im Repo nachweisbar)

### A.1 Inputs, Outputs, grundlegender Ablauf
**Inputs (laut Artefakt-README und Code):**
- `FeatureModel.xml` (Variability Model)
- `measurements.csv` (Messdaten; Separator `;`)
- `config.json` (Sampling-Strategien, Ziel-NFP, CP-Methoden, Alpha)

**Outputs (pro Strategie und Run):**
- `train.csv`, `calib.csv`, `test.csv`
- pro Methode: `*_pred.csv`, `*_result.txt`, `*_plot.png`

**Ablauf (Entry Point `experiment.py`):**
1. `create_folders_and_run(...)` erstellt pro Sampling-Strategie einen Unterordner und startet mehrere Runs parallel.
2. `run_experiment(...)` ruft `sampling(...)` auf, schreibt `train/calib/test` und startet danach `learning(...)`.

### A.2 Wo steckt SPLConqueror / splc2py?
Im Artefakt werden diese zentralen Imports genutzt:
- `from splc2py.fmodel import FeatureModel`
- `from splc2py.sampling import Sampler`

Dependency-Hinweis:
- In `requirements.txt` wird `splc2py` als Git-Dependency eingebunden.

**Sampler-Initialisierung (in `sampling(...)`):**
- Feature Model wird via `xml.etree.ElementTree` aus `FeatureModel.xml` geparst.
- Der Sampler wird mit `Sampler(vm, "docker")` erstellt.

Externe Referenzen (nicht Teil dieses Repos):
- SPLConqueror wird im Artefakt-README als benötigtes Tool referenziert.
- `splc2py` wird über eine GitHub-URL installiert.

### A.3 Was bedeutet „Sampling“ in diesem Artefakt konkret?
Das Artefakt erzeugt *Konfigurationen für Splits* (Train/Calib/Test) **und** stellt sicher, dass jede gesampelte Konfiguration auch einen gemessenen Zielwert (`nfp`) bekommt.

Dazu gibt es zwei Modi:

#### (1) Random: Sampling direkt aus `measurements.csv`
Wenn die Strategie `train.binary == "random"` ist:
- Es werden **direkt Zeilen aus `measurements` gesampelt** (`pandas.DataFrame.sample`).
- Konsequenz: Jede gesampelte Konfiguration ist per Definition bereits „gemessen“ (weil sie aus `measurements.csv` stammt).

In `config.json` entspricht das z.B. `Random_1` mit `numConfigs`/`sampleSize`.

#### (2) Generatives Sampling (distance-based / t-wise / sonstige): Sampling → „Join“ auf Messdaten
Wenn *nicht* random gesampelt wird, ruft das Artefakt `sampler.sample(...)` auf und erzeugt zunächst eine Tabelle von Konfigurationen. Danach passiert ein entscheidender Schritt:
- `read_measurements(samples, path_to_measurements, fm.binary, fm.numeric, nfp)`

Diese Funktion „reichert“ jede gesampelte Konfiguration mit einem gemessenen `nfp` an, indem sie sie mit vorhandenen Messdaten abgleicht.

**Matching-Logik (`read_measurements(...)`):**
- `measurements.csv` wird geladen.
- Falls Numeric-Features existieren:
  - Es wird ein `StandardScaler` auf den Numeric-Spalten gefittet.
  - Samples und Measurements werden im Numeric-Raum standardisiert.
- Pro Sample:
  1. Es wird nach Zeilen gesucht, die in allen Binary-Features exakt matchen.
  2. Innerhalb dieser Teilmenge wird die „nächste“ Zeile im Numeric-Raum per euklidischer Distanz gesucht (`find_closest_row` mit `scipy.spatial.distance.cdist`).
  3. Der `nfp`-Wert dieser nächsten Zeile wird dem Sample zugewiesen.
  4. Zusätzlich werden die Numeric-Features im Sample auf exakt diese gemessenen Numeric-Werte „gesnappt“.
- Danach: Rücktransformieren aus dem standardisierten Numeric-Raum.

Konsequenz:
- Auch wenn der Sampler Konfigurationen erzeugt, werden die finalen Samples *in Richtung* vorhandener Messpunkte projiziert.

### A.4 Unterstützte Strategien (aus `config.json` ersichtlich)
Das Artefakt liest aus `config.json`:
- `strategies_names`: Liste, welche Strategien tatsächlich ausgeführt werden.
- `strategies`: Parameter pro Strategie.

Beispiel-Strategien aus der beigefügten `config.json`:
- `Random_1`: `binary: random`, `numConfigs: 15`, `calib: 25`, `test: 400`
- `Distance_1`: `binary: distance-based` → ruft `sampler.sample(hybrid="distribution-aware", ...)` auf
- `OW`: `binary: twise`, `t: 1`
- `T-wise_2`: `binary: twise`, `t: 2`

Zusätzlich sind (nicht zwingend aktiv in `strategies_names`) weitere Strategien konfiguriert, z.B. mit `numeric: "plackettburman"`.

### A.5 Wie werden Calib- und Test-Sets gebildet?
Die Logik in `sampling(...)` bildet Calib/Test nicht per SPLConqueror-Sampler, sondern **erneut per Zufalls-Sampling aus `measurements`** und anschließender Duplikat-Entfernung:
- Es wird aus `measurements` eine größere Menge gesampelt (`train + desired_size`).
- Dann werden `train_samples` (und ggf. `calib_samples`) angehängt, Duplikate gedroppt und am Ende die gewünschte Anzahl abgeschnitten.

Effekt:
- Calib/Test sind aus bereits gemessenen Konfigurationen.
- Duplikate zwischen Splits werden aktiv reduziert (über `drop_duplicates`).

### A.6 Seeds / Reproduzierbarkeit (was im Code steht)
- Seeds werden mehrfach pro Phase mit `random.randint(...)` neu gezogen.
- `random_state = random.getstate()` wird pro Run gespeichert (in `output.txt`).

Konsequenz:
- Ohne zusätzliche Fixierung sind Runs nicht deterministisch reproduzierbar.

---

## B) Interpretation/Transfer (nicht Artefakt-gesichert)

Dieser Abschnitt ist eine **Interpretation**, wie du die im Artefakt vorhandenen Sampling-Ideen für deine eigene Bachelorarbeit (PostgreSQL, mehrere Workloads, Slurm) nutzen könntest.

### B.1 Zentrale Einordnung
Die Masterthesis-Pipeline ist (so wie sie hier vorliegt) primär eine **Offline-Experiment-Pipeline**:
- Sie erzeugt Konfigurations-Sets und koppelt sie an bereits vorhandene Messwerte in `measurements.csv`.
- Sie führt **keine** echten System-Messungen (z.B. `pgbench`/SQL-Workloads) aus.

Für deine Messkampagne wäre Sampling eher:
1) „Welche Konfigurationen soll ich messen?“
2) „Wie messe ich diese Konfigurationen unter Workload W?“
3) „Wie speichere ich die Ergebnisse so, dass Modellierung/UQ darauf laufen kann?“

### B.2 Praktischer Transfer auf „Konfigurationen × Workloads“
**Mögliche Vorgehensweise (Prinzip, nicht Artefakt-Code):**
- Nutze SPLConqueror (oder alternativ ein eigenes Sampling) um pro System eine Menge gültiger Konfigurationen zu erzeugen (z.B. random, t-wise, distance-aware).
- Für jede Workload erzeugst du Messdaten:
  - Option A: pro Workload ein eigenes `measurements_<workload>.csv`
  - Option B: eine gemeinsame `measurements.csv` mit zusätzlicher Spalte `workload`

Warum Option A oft einfacher ist:
- Die Masterthesis-Pipeline erwartet genau eine Zielspalte `nfp` und arbeitet in der Praxis wie „ein Dataset = eine Zielvariable“.
- Bei Option B müsstest du entweder pro Workload filtern oder die Pipeline anpassen (das wäre dann neue Implementierungsarbeit).

### B.3 Worauf du bei Numeric-Optionen achten solltest
In der Pipeline werden Numeric-Optionen im generativen Sampling-Fall auf gemessene Werte „gesnappt“ (nearest-neighbor). Für reale Messungen ist das Signal:
- Wenn du Numeric-Optionen wirklich frei samplest, musst du sicherstellen, dass du diese Werte auch tatsächlich messen kannst.
- Alternativ: du definierst Numeric-Optionen von vornherein als diskrete Stufen (wie im TwinsOrFalseFriends PostgreSQL Feature Model) und misst exakt diese Stufen.

### B.4 Was du (wahrscheinlich) zusätzlich brauchst
Für „echte“ PostgreSQL-Messungen auf Slurm brauchst du (zusätzlich zum Sampling):
- ein Skript/Runner, der aus einer gesampelten Konfiguration die PostgreSQL-Parameter setzt,
- ein definierter Workload-Runner,
- Wiederholungen, Warmup/Cache-Handling, sowie ein robustes Logging,
- ein konsistentes CSV-Schema inkl. Metadaten (Workload-ID, Run-ID, Seed/Random-State, Timestamp, Host-Info).

---

## C) Referenzen & Provenance

### C.1 Im Repo (Artefakt-Inhalte)
- `Coding/Masterthesis-Pipeline/experiment.py`
- `Coding/Masterthesis-Pipeline/config.json`
- `Coding/Masterthesis-Pipeline/README.md`
- `Coding/Masterthesis-Pipeline/requirements.txt`

### C.2 Externe Referenzen (nicht im Repo enthalten)
- SPLConqueror (im Artefakt-README verlinkt)
- `splc2py` GitHub-Dependency (in `requirements.txt` verlinkt)
- „Masterthesis-Explore“ Repository (im Artefakt-README verlinkt)

### C.3 Dokument-Metadaten
- Dokument erstellt: 2026-02-27
- Modus: Read-only Codeanalyse + Interpretationsteil (klar getrennt)
