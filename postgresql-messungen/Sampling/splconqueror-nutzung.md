---
title: "SPLConqueror nutzen (Sampling) – PostgreSQL"
scope: "Konfigurations-Sampling für eigene Messkampagne (BachelorarbeitEZ)"
status: "draft"
created: 2026-02-27
---

# SPLConqueror nutzen (Sampling) – PostgreSQL

## Ziel & Kontext
Ziel ist **nicht** das klassische SPLConqueror-Setup „Sampling → Messen → Learn/Predict“ innerhalb SPLConqueror, sondern:

1) Aus einem Variability Model (Feature Model) **gültige Konfigurationen sampeln**.
2) Diese Konfigurationen als **kanonische Liste** (`configs.csv` + Metadaten) in `BachelorarbeitEZ/` ablegen.
3) Später: diese Konfigurationen für die **eigene Messkampagne** (Konfiguration × Workload) verwenden.

Wichtig: In der `Masterthesis-Pipeline` deines Betreuers werden Sampling-Strategien teilweise **offline** auf bereits vorhandene Messdaten abgebildet (Mapping/Snapping). Für deine Messkampagne brauchst du dagegen Konfigurationen **ohne** vorhandene Messdaten.

Wichtige Abgrenzung:
- Das Sampling läuft als **eigenständiger Offline-Generator**.
- Der Generator wird idealerweise **einmal** ausgeführt.
- Die spätere Analyse-Pipeline nutzt den Generator nicht direkt.
- Die spätere Slurm-Messausführung nutzt den Generator nicht direkt.
- Für die Folgeprozesse zählen nur die erzeugten Artefakte `configs.csv` und `configs.meta.json`.


## Input/Output für BachelorarbeitEZ (Kontrakt)

### Input
- Variability Model:
	- `BachelorarbeitEZ/postgresql-messungen/Sampling/FeatureModel.xml`

### Output (kanonisch, tool-agnostisch)
- `BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/configs.csv`
	- 1 Zeile pro Konfiguration
	- Spalten = alle Optionen (Binary + Numeric)
	- zusätzlich: `config_id` als laufende Nummer im finalen Set
- `BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/configs.meta.json`
	- Sampling-Strategie(n) + Parameter
	- Seed(s)
	- Timestamp (idealerweise UTC)
	- Tooling-Provenance (mindestens: Git-Commit deines Generators / SPLConqueror Stand)

Hinweis: Auch wenn SPLConqueror intern andere Formate/Printer hat, ist `configs.csv` hier der **stable contract** für die spätere Messausführung.


## A) Wie dein Betreuer SPLConqueror nutzt (indirekt über `splc2py`)

Entscheidung (für BachelorarbeitEZ):
- Wir nutzen **`splc2py`** (Tooling aus dem Betreuer-Kontext) für das Sampling.
- Sampling läuft **offline auf der lokalen Maschine** via Docker-Backend; auf dem Uni-Cluster wird dafür **kein Docker** benötigt.

### A.1 Wo das im Code sichtbar ist
In `Coding/Masterthesis-Pipeline/experiment.py` wird SPLConqueror nicht direkt aufgerufen, sondern über das Python-Paket `splc2py`:

- `from splc2py.fmodel import FeatureModel`
- `from splc2py.sampling import Sampler`

Und dann:

- `vm = ET.parse(vm_path)`
- `fm = FeatureModel(vm)`
- `sampler = Sampler(vm, "docker")`
- Sampling über `sampler.sample(...)` (u.a. mit `formatting="dict"`)

Die `Masterthesis-Pipeline/README.md` beschreibt den generellen Setup (Ordner mit `FeatureModel.xml`, `measurements.csv`, `config.json`).

### A.2 Welche Sampling-Calls dort vorkommen
Artefaktbasiert (in `experiment.py`) sieht man:

- **Random (Baseline):** Die Pipeline sampelt im `random`-Fall direkt aus `measurements.csv` (Pandas), d.h. keine „echte“ Konfigurationsgenerierung.
- **Distance-based:** Wird als `hybrid="distribution-aware"` via `sampler.sample(...)` erzeugt, danach in der Pipeline auf existierende Messungen gemappt.
- **t-wise:** `sampler.sample(binary="twise", ...)` wird iterativ für mehrere `t` aufgerufen und (in der Pipeline) ebenfalls gemappt.

Für dich relevant: Die „Mapping“-Schritte sind pipeline-spezifisch und für eine neue Messkampagne nicht nötig.

### A.3 Was das für deine Messkampagne bedeutet (ohne Mapping)
Der minimal-invasive Transfer des Betreuer-Ansatzes ist:

- SPLConqueror-Logik (via `splc2py`) nutzen, um **gültige** Konfigurationen aus `FeatureModel.xml` zu erzeugen.
- Kein `read_measurements(...)` / kein Snapping.
- Direkt Export in `configs.csv` + `configs.meta.json`.

Operativer Hinweis:
- In `experiment.py` wird `Sampler(vm, "docker")` verwendet. Für BachelorarbeitEZ wird das Sampling daher offline (lokal) ausgeführt; auf den Cluster werden nur `configs.csv` + `configs.meta.json` übertragen.

### A.4 Was aus dem Betreuer-Setup bewusst **nicht** übernommen wird
- Keine Einbindung des Sampling-Codes in eine allgemeine Experiment-Pipeline.
- Kein Mapping oder Snapping auf vorhandene Messpunkte.
- Keine Ausführung des Sampling-Codes als Teil der späteren Cluster-Messungen.


## B) SPLConqueror „direkt“ nutzen (CommandLine + .a Script)

### B.1 Was das ist
Im SPLConqueror-Repo gibt es ein `CommandLine`-Projekt, das Skripte mit Endung `.a` ausführt.
In `SPLConqueror/SPLConqueror/CommandLine/Program.cs` ist sichtbar:

- Wenn das Programm mit genau einem Argument endet auf `.a`, wird das Script geladen und ausgeführt.

Die eigentlichen Commands sind in `SPLConqueror/SPLConqueror/CommandLine/Commands.cs` implementiert.

### B.2 Minimalbeispiel (aus dem Repo)
In `SPLConqueror/SPLConqueror/ExampleFiles/printConfigScript.a` steht z.B.:

- `log ./out.txt`
- `vm ./VariabilityModelSampling.xml`
- `binary random numConfigs:asTW2 seed:15`
- `numeric centralcomposite`
- `printconfigs ./out.csv`

Interpretation nach `Commands.cs`:
- `vm <path>` lädt das Variability Model.
- `binary <strategy> ...` definiert eine Binary-Sampling-Strategie.
- `numeric <design> ...` definiert ein Numeric-Experimental-Design.
- `printconfigs <csvPath> ...` schreibt Konfigurationen.

### B.3 Sampling-Strategien (sichtbar in `Commands.cs`)

#### Binary Sampling (`binary <strategy> ...`)
Im Code sind folgende Strategien explizit sichtbar:

- `allbinary`
- `optionwise` (Alias: `featurewise`)
- `pairwise`
- `negfw` (negative option-wise)
- `random`
- `twise`
- `satoutput`
- `distance-based`

#### Numeric Sampling (`numeric <design> ...`)
Experiment-Designs (Auswahl):

- `centralcomposite`, `boxbehnken`, `fullfactorial`, `factorial`
- `hypersampling`, `onefactoratatime`, `kexchange`, `plackettburman`
- `random`

Für `numeric random` (und `kexchange`) ist im Code sichtbar, dass u.a. Parameter wie `sampleSize` geprüft/unterstützt werden.

#### Hybrid Sampling (`hybrid <strategy> ...`)
In `Commands.cs` gibt es einen separaten Command `hybrid` mit Strategien:

- `distribution-aware`
- `distribution-preserving`

Diese Hybrid-Strategien können (laut Parsing) sowohl Binary- als auch Numeric-Optionen im Sampling-Domain berücksichtigen.

### B.4 Sampling Domain einschränken (Subset von Optionen)
In `Commands.cs` ist ein Pattern implementiert:

- Ein Parameter in eckigen Klammern `[...]` wird als „Sampling Domain“ interpretiert.

Beispiele (Schema):

- `binary random [optA,optB,optC] seed:123 numConfigs:50`
- `numeric random [numOpt1,numOpt2] sampleSize:40`
- `hybrid distribution-aware [optA,numOpt1] seed:123 ...`

Wichtig: Die Option-Namen müssen exakt so heißen, wie sie im Variability Model (`FeatureModel.xml`) definiert sind.


## C) Welche Möglichkeiten du realistisch für deine Zwecke hast

### Option 1 (am nächsten am Betreuer-Setup): Sampling via `splc2py`
Wann sinnvoll:

- Du willst den Betreuer-Ansatz möglichst direkt übernehmen.
- Du willst in Python bleiben (einfacher in BachelorarbeitEZ integrierbar).

Wie (High-Level):

- `FeatureModel.xml` laden
- `sampler.sample(...)` aufrufen für:
	- t-wise (`binary="twise"`) oder
	- distance-based / distribution-aware (`hybrid="distribution-aware"`) oder
	- (falls verfügbar/gewünscht) random
- Export in `configs.csv` + `configs.meta.json`

Hybrid-Ansatz (distance-based ∪ random):

- Robust ist: zwei Listen separat generieren, dann in Python `dedup`-Union bilden und `config_id` deterministisch erzeugen.

### Option 2 (SPLConqueror direkt): `.a` Script + `printconfigs`
Wann sinnvoll:

- Du willst SPLConqueror ohne Python-Layer nutzen.
- Du willst sehr explizit reproduzierbare Scripts für Sampling-Schritte.

Wie (High-Level):

- `.a` Script schreiben (vm + binary/numeric/hybrid + printconfigs)
- SPLConqueror `CommandLine` bauen (Windows: Visual Studio; Linux: Mono)
- Script ausführen → `out.csv`
- Danach: Adapter in dein `configs.csv`-Format (Spaltenreihenfolge, `config_id`, Meta)

BachelorarbeitEZ-Praxis:

- Diese Route ist toolchain-lastiger. Häufig ist es einfacher, die Konfigurationsliste einmal lokal zu erzeugen und im Artefakt nur noch `configs.csv` zu verwenden.

### Option 3 (Fallback ohne SPLConqueror): Eigenes Random-Sampling + Constraint-Check
Wann sinnvoll:

- SPLConqueror/splc2py ist operational nicht nutzbar (z.B. kein Docker, Build-Hürden).

Tradeoff:

- Du musst Constraints selbst behandeln (SAT/Constraint-Solver o.ä.). Das ist meist mehr Aufwand als Option 1.


## D) Empfehlung für den nächsten konkreten Schritt
Für dein aktuelles Ziel („messbare Konfigurationsliste erzeugen“) ist der pragmatische nächste Schritt:

1) `splc2py` als **einmaligen Offline-Generator** lokal nutzen.
2) `configs.csv` + `configs.meta.json` im Ordner `postgresql-messungen/Sampling/samplings/` als stable contract erzeugen.
3) Danach: Messausführung ausschließlich auf Basis dieser Artefakte planen.


## Provenance (Artefaktstellen)
- Betreuer-Pipeline:
	- `Coding/Masterthesis-Pipeline/experiment.py`
	- `Coding/Masterthesis-Pipeline/README.md`
- SPLConqueror (lokal):
	- `Coding/SPLConqueror/SPLConqueror/CommandLine/Commands.cs`
	- `Coding/SPLConqueror/SPLConqueror/CommandLine/Program.cs`
	- `Coding/SPLConqueror/SPLConqueror/ExampleFiles/printConfigScript.a`


## E) Konkreter Umsetzungsplan (Python + `splc2py` + Docker)
Dieser Abschnitt ist ein **konkreter, umsetzbarer Plan** (Schrittfolge + Parameter + Datenformat), wie wir das Sampling tatsächlich erzeugen und als `configs.csv` ablegen.

### E.1 Grundannahmen
- Sampling läuft **einmalig offline** (lokal/VM). Danach werden nur die erzeugten Daten (`configs.csv` + Meta) für die Messungen genutzt.
- Input ist ein SPLConqueror-kompatibles Variability Model:
	- `BachelorarbeitEZ/postgresql-messungen/Sampling/FeatureModel.xml`
- Wir nutzen SPLConqueror über Python via `splc2py` und die dortige `Sampler`-API.
	- Die Ausführung erfolgt über ein eigenständiges Python-Skript mit Konfiguration in `sampling-config.json`.
	- In der Betreuer-Pipeline ist `Sampler(vm, "docker")` sichtbar.
	- SPLConqueror selbst liefert einen Dockerfile und beschreibt Build/Run im README (`docker build -t splconqueror ./` und `docker run -ti splconqueror`).
	- Zusätzlich (und für unsere Umsetzung entscheidend) ist im Workspace durch `Coding/SPLC2py-main/` exakt nachvollziehbar, wie `splc2py` den Backend-Mode `"docker"` umsetzt:
		- `splc2py` nutzt das Python Docker-SDK (`import docker`) und startet einen Container.
		- Verwendetes Image (hard-coded): `sjahns/splc`.
		- Ausgeführter Command im Container:
			- `mono /application/SPLConqueror/SPLConqueror/CommandLine/bin/Release/CommandLine.exe <mount_path>/script.a`
		- `splc2py` erzeugt pro Sampling-Call einen Temp-Ordner und bind-mountet ihn 1:1 in den Container (`<mount_path>:<mount_path>`). In diesem Ordner liegen:
			- `vm.xml` (serialisierte Kopie des Feature Models)
			- `script.a` (von `splc2py` generiertes Script)
			- Outputs: `sampled.txt` und `logs.txt`
		- Der Container wird nach dem Run entfernt (`remove=True`).
		- Konsequenz: Für die Offline-Generierung reicht lokal funktionierendes Docker + Zugriff auf das Image `sjahns/splc`.
		- Fallback (falls Docker nicht nutzbar): `backend="local"` (setzt Mono + eine SPLConqueror-Installation unter `/application/SPLConqueror/` voraus; der Pfad ist im `splc2py`-Executor hard-coded) oder SPLConqueror-CommandLine direkt verwenden (Option B) und Output in `configs.csv` adaptieren.

### E.1.1 Docker-Setup für das `splc2py`-Backend
Damit `Sampler(vm, "docker")` funktioniert, muss das lokale Docker-Backend vorbereitet werden.

Praktischer Ablauf:
1) Docker lokal installieren und sicherstellen, dass Container gestartet werden können.
2) Prüfen, dass das Docker-CLI grundsätzlich funktioniert.
3) Das von `splc2py` erwartete Image `sjahns/splc` lokal verfügbar machen.
4) Danach den Python-Code erst mit kleinem Budget gegen das echte Feature Model testen.

Wichtig:
- Dieser Setup-Schritt ist nur für die einmalige lokale Generierung relevant.
- Für spätere Slurm-Messungen wird Docker dafür nicht benötigt.

### E.2 Ziel: zwei Teilmengen + Hybrid-Union
Wir erzeugen zwei Teilmengen und kombinieren sie:

1) `S_random`: Random Sampling (Baseline)
2) `S_da_bin`: distribution-aware Sampling (in SPLConqueror: publiziert als `distance-based sampling`)

Dann:
- `S = dedup(S_random ∪ S_da_bin)`

Budget-Beispiel (nur Funktionalität):
- `|S_random| <= 50`, `|S_da_bin| <= 50`, damit `|S| <= 100`.

Wichtige SPLConqueror-Einschränkung (artefaktbasiert):
- `distribution-aware` (und `distribution-preserving`) unterstützen laut SPLConqueror-README aktuell **nur binäre Features**.
- Numeric behandeln wir daher bewusst **TwinsOrFalseFriends-like** über diskrete Stufen (siehe `FeatureModel.xml`/StepFunctions) und ergänzen sie nachgelagert.

### E.3 Parameter, die wir dafür nutzen
Wir nutzen zwei Ebenen von Parametern:

1) SPLConqueror-Parameter (konzeptionell; siehe SPLConqueror-README)
2) Die konkret von `splc2py` unterstützten/weitergeleiteten Parameter (faktisch; siehe `Coding/SPLC2py-main/splc2py/sampling.py`)

#### E.3.1 Faktische Parameter-Weitergabe durch `splc2py`
`splc2py` baut aus dem `params`-Dict einen Strategy-String. Damit ist relevant, **welche Keys tatsächlich verwendet werden**:

- `binary="random"`:
	- benötigt: `seed`, `numConfigs`
	- erzeugt: `random seed:<seed> numConfigs:<numConfigs>`

- `binary="distance-based"` (nicht das ICSE-2019 Paper; SPLConqueror-README weist darauf hin):
	- benötigt: `optionWeight`, `numConfigs`
	- erzeugt: `distance-based optionWeight:<optionWeight> numConfigs:<numConfigs>`

- `hybrid="distribution-aware"` (Paper-„distance-based sampling“ im SPLConqueror-README):
	- benötigt: `seed`, `numConfigs`
	- erzeugt: `distribution-aware numConfigs:<numConfigs> seed:<seed>`
	- Hinweis: Parameter wie `onlyBinary`, `selection`, `optimization` werden durch `splc2py` aktuell **nicht** in den String übernommen.

- `numeric="random"`:
	- benötigt: `sampleSize`, `seed`
	- erzeugt: `random sampleSize:<sampleSize> seed:<seed>`

Konsequenz für unseren Plan:
- Budgetierung für `S_random` und `S_da_bin` passiert über `numConfigs`.
- Reproduzierbarkeit passiert über `seed`.
- Numeric wird bei PostgreSQL nicht über `distribution-aware` gesteuert (binary-only Hinweis aus SPLConqueror-README), sondern über diskrete Stufen aus dem Feature Model (siehe Schritt 4).

### E.4 Schrittfolge (end-to-end)

#### Schritt 1: Variability Model laden
Python lädt `FeatureModel.xml` mit `xml.etree.ElementTree` und initialisiert `FeatureModel`:

```python
import xml.etree.ElementTree as ET

from splc2py.fmodel import FeatureModel
from splc2py.sampling import Sampler

vm_path = "BachelorarbeitEZ/postgresql-messungen/Sampling/FeatureModel.xml"
vm = ET.parse(vm_path)
fm = FeatureModel(vm)
sampler = Sampler(vm, "docker")
```

Erwartung:
- `fm.binary` enthält die Binary-Optionsnamen
- `fm.numeric` enthält die Numeric-Optionsnamen

#### Schritt 2: Random Sample erzeugen (`S_random`)
Wir begrenzen über `numConfigs` (und setzen `seed`):

```python
seed_random = 123
n_random = 50

samples_random = sampler.sample(
		binary="random",
		params={"seed": seed_random, "numConfigs": n_random},
		formatting="dict",
)
```

#### Schritt 3: Distribution-aware Sample erzeugen (`S_da_bin`)
In der Betreuer-Pipeline wird das über `hybrid="distribution-aware"` verwendet.
Wir begrenzen ebenfalls über `numConfigs` und setzen `seed`:

```python
seed_da = 456
n_da = 50

samples_da_bin = sampler.sample(
		hybrid="distribution-aware",
		params={
				"seed": seed_da,
				"numConfigs": n_da,
		},
		formatting="dict",
)
```

Hinweis:
- Laut SPLConqueror-README unterstützt `distribution-aware` aktuell nur Binary-Features.
- Zusätzlich: In `splc2py` wird `onlyBinary` aktuell nicht als Parameter weitergereicht (der Strategy-String enthält nur `numConfigs` und `seed`).

#### Schritt 4: Numeric-Optionen ergänzen (TwinsOrFalseFriends-like, ohne Snapping)
Ziel: Jede Konfiguration hat am Ende sowohl Binary- als auch Numeric-Werte. Für PostgreSQL sind Numeric-Optionen im `FeatureModel.xml` bereits diskretisiert (StepFunctions), d.h. wir wollen **nur Werte aus diesen diskreten Stufen** verwenden.

Wichtig:
- Das „Snapping“ (nearest-neighbor auf bereits gemessene Werte) aus der Betreuer-Pipeline ist für unsere neue Messkampagne nicht nötig.
- Stattdessen wählen wir Numeric direkt aus dem erlaubten diskreten Grid.

Praktisches Vorgehen (einfach, budgetierbar, reproduzierbar):

1) Definiere die erlaubten Numeric-Werte je Option (aus `FeatureModel.xml`). Für PostgreSQL sind das im TwinsOrFalseFriends-Kontext z.B.:
   - `sharedBuffers ∈ {64, 128, 256}`
   - `tempBuffers ∈ {2, 8, 32}`
   - `workMem ∈ {256, 1024, 4096}`
2) Erzeuge daraus die Menge aller Numeric-Tuples (hier: $3^3 = 27$ Kombinationen).
3) Weise jeder Binary-Konfiguration einen Numeric-Tuple zu.

Entscheidung für Version 1:
- Wir verwenden nur `seeded-random`.
- Jede binäre Konfiguration erhält also reproduzierbar per Seed einen Numeric-Tuple aus dem diskreten Grid.

Diese Wahlregel gehört in `configs.meta.json` (damit die Generierung exakt reproduzierbar ist).

#### Schritt 4b: Warum wir hier *kein* Snapping verwenden
Das „Snapping“ (nearest-neighbor) aus der Betreuer-Pipeline dient dort dazu, Samples auf bereits vorhandene Messpunkte (mit diskreten Numeric-Werten) zu mappen.
Für unsere neue Messkampagne erzeugen wir die Messpunkte selbst. Bei PostgreSQL sind Numeric-Optionen im Feature Model bereits als diskrete Werte (StepFunctions) vorgesehen; daher wählen wir Numeric direkt aus diesem diskreten Grid.

#### Schritt 5: In Tabellenform bringen + normalisieren
Alle Samples (`samples_random`, `samples_da_bin`) werden in DataFrames gebracht und auf einen **stabilen Spaltensatz** normalisiert:

- Ziel-Spaltenreihenfolge:
	1) alle `fm.binary` (in genau dieser Reihenfolge)
	2) alle `fm.numeric`
	3) `config_id`

Normalisierungskonvention:
- Binary wird als `0/1` gespeichert.
- Numeric als Zahl (idealerweise integer/float entsprechend VM-Domain).
- Fehlende Werte dürfen in `configs.csv` nicht auftreten; wenn SPLConqueror im Output manche Spalten weglässt, müssen sie ergänzt werden.

#### Schritt 5b: Was `splc2py` tatsächlich aus SPLConqueror liest
`splc2py` liest `sampled.txt` aus dem Temp-Ordner und extrahiert pro Zeile die Optionen.
Dabei gilt (aus dem Parser in `Coding/SPLC2py-main/splc2py/_logs.py` + `_list_to_dict`):

- `formatting="list"`:
	- Rückgabe ist `List[List[str]]` mit aktivierten Optionen.
	- Numeric erscheinen als Strings der Form `"<option>;<value>"`.

- `formatting="dict"`:
	- Rückgabe ist `List[Dict[str, float|int]]`.
	- Binary: `0/1`.
	- Numeric: wird als `float` geparst aus dem `"<option>;<value>"`-Token.

#### Schritt 6: Hybrid-Union + Dedup
Wir vereinigen die beiden Tabellen und deduplizieren:

- Union: `concat([random, da_bin])`
- Dedup: `drop_duplicates` über alle Optionsspalten (nicht über `config_id`, da die erst danach berechnet wird)

Wichtig:
- `dedup` muss auf dem kompletten Optionsvektor passieren (Binary+Numeric), damit wirklich identische Konfigurationen entfernt werden.

#### Schritt 7: `config_id` einfach durchnummerieren
`config_id` muss hier keine Hash-ID sein.

Entscheidung:
- Nachdem das finale deduplizierte Set feststeht, werden die Konfigurationen einfach in stabiler Reihenfolge von `1` bis `n` durchnummeriert.
- Für die spätere Messkampagne reicht das als Referenz vollständig aus.

#### Schritt 8: Export
Schreibe:

- `BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/configs.csv`
	- CSV (Delimiter und Decimal-Format einmal festlegen und dann beibehalten)
	- Spalten: `[fm.binary..., fm.numeric..., config_id]`

- `BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/configs.meta.json`
	- Enthält mindestens:
		- `created_utc`
		- `input_feature_model_path`
		- `strategies`: Liste der Teilstrategien inkl. Parametern
			- random: `{binary: "random", numConfigs: 50, seed: 123}`
			- distribution-aware (binary-only): `{hybrid: "distribution-aware", numConfigs: 50, seed: 456, onlyBinary: true}`
		- `numeric_assignment`: Beschreibung der Numeric-Zuweisungsregel (Quelle der erlaubten Stufen + Seed + Verfahren)
		- `dedup`: welche Spalten zur Deduplizierung verwendet wurden
		- `counts`: `{n_random_raw, n_da_raw, n_union_raw, n_final_unique}`
		- `config_id`: Beschreibung der einfachen Nummerierung `1..n`
		- `tooling`: z.B. Python-Version, `splc2py` Version, SPLConqueror Stand (falls verfügbar)

### E.5 Was passiert, wenn wir „genau N“ unique brauchen?
Wenn `S_random` und `S_da` stark überlappen, kann `|S|` deutlich kleiner als `n_random + n_da` werden.

Falls du *zwingend* auf eine Zielgröße `N_total` kommen willst:
1) Oversampling: z.B. `n_random = 70`, `n_da = 70`
2) Union + Dedup
3) Deterministische Auswahlregel, um auf genau `N_total` zu kürzen (z.B. sortiere nach `config_id` und nimm die ersten `N_total`).
4) Dokumentiere diese Regel in `configs.meta.json`.

### E.6 Datenformat-Checkliste (von Anfang bis Ende)
- Input: `FeatureModel.xml`
- `splc2py` Output: Liste von dicts (`formatting="dict"`)
- Interne Tabellenform: DataFrame mit Spalten `fm.binary + fm.numeric`
- Hybrid: `concat` + `drop_duplicates`
- Stabile Identität: `config_id`
- Output:
	- `configs.csv` (kanonisch)
	- `configs.meta.json` (Provenance + Seeds + Parameter)