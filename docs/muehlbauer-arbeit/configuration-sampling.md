# Configuration Sampling (Paper-Text vs. Artefakt): Was ist ersichtlich?

Diese Notiz beantwortet: **Ist im Artefakt nachvollziehbar, wie das Konfigurations-Sampling durchgeführt wurde?**  
Kontext: Paper-Ausschnitt (Section „Configuration Sampling“) beschreibt ein Ensemble aus:
- option-wise / negative option-wise,
- pairwise (2-wise),
- plus random sample (mindestens so groß wie coverage-basiertes Sample), möglichst „nearly uniform“ via distance-based sampling,
- sowie bei numeric options: Variation über mindestens zwei Levels.

Wichtig: Das Artefakt ist primär auf **Daten + Reproduktions-Dashboard** ausgelegt. Für die Sampling-Strategie ist oft nur das **Ergebnis** (die `sample.csv`) sichtbar, nicht zwingend das **Tooling**, das sie erzeugt hat.

## 1) Observed: Was ist im Artefakt direkt sichtbar?

### 1.1 Die fertigen Samples (das Ergebnis des Samplings)
Für die Systeme, die für deine Bachelorarbeit besonders relevant sind (Mühlbauer-System: **lrzip**, **jump3r**), liegen fertige Samples als CSV vor:

- **lrzip**
  - `experiment_setup/lrzip/sample.csv` (Sample im Mess-Setup)
  - `dashboard/resources/lrzip/sample.csv` (Sample im Dashboard-Kontext, mit `config_id`)
  - `experiment_setup/lrzip/model.dimacs` (Constraints/Feature Model in DIMACS)

- **jump3r**
  - `experiment_setup/jump3r/jump3r_sample.csv` (Sample im Mess-Setup; viele Feature-Namen wie `CBR_160`, `Resampling_44`, …)
  - `dashboard/resources/jump3r/sample.csv` (Dashboard-Sample, mit `config_id` und aggregierteren Spalten)
  - `experiment_setup/jump3r/feature_model/jump3r.xml` und `jump3r.dimacs` (Feature Model)

**Kernpunkt**: Du kannst in jedem Fall analysieren, **was** gesampelt wurde (Coverage/Verteilung/Pairwise-Abdeckung etc.), weil die Sample-Tabellen vorhanden sind.

### 1.2 Hinweise auf Sampling-Libraries / Methoden (indirekt)
Ein expliziter Hinweis auf *distance-based sampling* ist im Artefakt für ein anderes System sichtbar:
- `experiment_setup/xz/check.py` importiert `pycosa.sampling` und instanziiert u.a. `DistanceBasedSampler` (Observed).

Das ist ein starker Indikator, dass in der Umgebung des Projekts Sampling via `pycosa` genutzt wurde (zumindest für manche Systeme).  
**Für lrzip/jump3r** ist im Artefakt allerdings kein entsprechendes „Sampling-Generator“-Skript sichtbar, das option-wise/negative/pairwise/distance-based direkt ausführt.

## 2) Was ist NICHT ersichtlich (im aktuellen Artefaktstand)?
- Kein Script/Tooling im Artefakt, das für **lrzip/jump3r** explizit:
  - option-wise oder negative option-wise Sampling erzeugt,
  - pairwise/t-wise Coverage erzeugt,
  - random/distance-based augmentiert,
  - und daraus das finale `sample.csv` schreibt.

Das heißt:
- **Observed**: Wir haben die *Samples selbst* und die *Constraints/Feature Models*.
- **Not observed**: Der genaue *Sampling-Algorithmus-Run* (welche Seeds/Parameter/Tools; wie die Ensemble-Bestandteile zusammengeführt wurden).

## 3) Wie kannst du trotzdem prüfen, ob die Samples zur Paper-Beschreibung passen?
Auch wenn das „Wie erzeugt“ nicht im Artefakt steht, kannst du die Paper-Claims über **Checks auf dem Sample** operationalisieren und berichten.

### 3.1 Option-wise Sampling Check (binäre Optionen)
Paper-Claim: „each option is enabled once (at least in one configuration)“.

Operationalisierung (auf einem Sample-DataFrame `S` mit binären Spalten):
- Für jede binäre Option \(f\): prüfe, ob \(\sum_i S_i[f] \ge 1\).
- Reporte:
  - Anzahl Optionen, die mindestens einmal „on“ sind.
  - Optionen, die **nie** aktiv sind (sollten bei option-wise eigentlich nicht vorkommen, außer die Option ist durch Constraints nie aktivierbar oder wird im Sample bewusst weggelassen).

Hinweis:
- Bei **jump3r** sind viele Optionen als „one-hot“ Varianten modelliert (z.B. `CBR_8`, `CBR_160`, `CBR_320`). Für solche Gruppen ist „option-wise“ sinnvollerweise als „jede Variante mindestens einmal“ interpretierbar.

### 3.2 Negative option-wise Check (binäre Optionen)
Paper-Claim: „all except one“ (pro Option gibt es mindestens eine Konfiguration, in der genau diese Option „off“ ist, während viele andere „on“ sind).

Praktische, robuste Operationalisierung:
- Für jede Option \(f\): existiert mindestens eine Konfiguration mit \(S_i[f]=0\) **und** einer hohen Anzahl aktivierter Optionen insgesamt (z.B. `row_sum` nahe am Maximum)?

Warum „robust“:
- Der exakte „all except one“ Zustand kann durch Constraints oder XOR-Gruppen unmöglich sein.
- Daher ist es sinnvoll, negative option-wise als „Option gezielt deaktiviert bei ansonsten sehr aktiver Konfiguration“ zu prüfen.

### 3.3 Pairwise (2-wise) Coverage Check
Paper-Claim: „pairwise sampling“ deckt alle 2er-Kombinationen systematisch ab.

Operationalisierung (für binäre Features, ggf. nach Preprocessing):
- Für jedes Feature-Paar \((f,g)\) prüfe, ob die vier Belegungen \((0,0),(0,1),(1,0),(1,1)\) im Sample vorkommen.
- Reporte:
  - Coverage-Rate über alle Paare (Anteil der Paare, die alle vier Belegungen besitzen).
  - Paare/Belegungen, die fehlen.

Wichtig:
- Bei Constraints ist vollständige 2-wise Coverage oft **prinzipiell nicht möglich**.  
  Dann ist eine sinnvolle Metrik: Coverage relativ zur Menge der **satisfiable** Pair-Assignments (würde aber SAT-Checks erfordern; im Artefakt nicht enthalten).

### 3.4 Random + „nearly uniform“ via Distance-based Sampling
Paper-Claim: Random sample, mindestens so groß wie coverage-basiertes Sample; „nearly uniform“ via distance-based sampling.

Was du aus dem Artefakt ableiten kannst:
- Ein direkter Code-Hinweis auf „DistanceBasedSampler“ existiert (für xz via `pycosa`), was das Verfahren im Projektkontext plausibel macht.
- Für lrzip/jump3r ist der konkrete distance-based Sampling-Run nicht sichtbar → daher ist „distance-based“ für diese Systeme **nicht observed**, sondern höchstens „consistent with paper“.

Was du trotzdem messen/reporten kannst (nur auf `sample.csv`):
- **Diversity**: mittlere paarweise Hamming-Distanz bei binären Features (je höher, desto diverser).
- **Abdeckung**: Histogramm der aktivierten Optionen pro Konfiguration (zeigt, ob Sample nur extreme Ecken enthält oder breit streut).

### 3.5 Numeric Options: „mindestens zwei Levels“
Paper-Claim: Numeric Optionen wurden über mindestens zwei Levels variiert.

Observed im Artefakt:
- `jump3r` hat numerisch kodierte Parameter (z.B. `CBR` als 8/160/320 in `dashboard/resources/jump3r/sample.csv`).
- `lrzip` hat Parameter wie `nice`, `multithreading` in `dashboard/resources/lrzip/sample.csv` (als numerische Spalten).

Operationalisierung:
- Für jede numerische Spalte: zähle `n_unique` im Sample; prüfe `n_unique >= 2`.

## 4) Spezifische Hinweise für lrzip
### 4.1 Unterschied `experiment_setup/.../sample.csv` vs. `dashboard/resources/.../sample.csv`
Observed:
- `experiment_setup/lrzip/sample.csv` enthält Konfigurationsspalten ohne `config_id`.
- `dashboard/resources/lrzip/sample.csv` enthält `config_id`.

Praktischer Umgang:
- Für Dashboard-Analysen nutze die Variante mit `config_id`.
- Für „Sampling-Checks“ sind beide geeignet, solange du die Spalten konsistent interpretierst.

### 4.2 Constraints/Validität
Observed:
- `experiment_setup/lrzip/model.dimacs` existiert (Constraints).

Konsequenz:
- Manche „vollständigen“ Coverage-Checks (z.B. 2-wise auf allen Paaren) sind ohne SAT-Validierung schwer zu interpretieren.
- Trotzdem kannst du „empirische Coverage im Sample“ berichten und klar sagen, dass du keine satisfiable-baseline ohne SAT-Checks gebaut hast.

## 5) Spezifische Hinweise für jump3r
### 5.1 One-hot/Alternative Gruppen
Observed:
- `jump3r.xml` enthält alternative Gruppen (z.B. Resampling-Varianten).

Konsequenz:
- Pairwise-Checks über alle Features sind ohne Gruppierung ggf. irreführend, weil manche Kombinationen durch das Feature Model ausgeschlossen sind.
- Besser: Gruppen (z.B. „Resampling_*“) als Kategorie behandeln und pairwise auf Kategorien/ausgewählte binäre Flags fokussieren.

## 6) Open Questions (für „Wie wurde es genau erzeugt?“)
- Mit welchen Tools/Parametern wurden option-wise/negative/pairwise Samples erzeugt (z.B. `pycosa` Sampler, CASA, Eigenimplementierung)?
- Welche Seeds wurden verwendet?
- Wie wurden die Ensemble-Bestandteile zusammengeführt (Union? dedup? post-filter invalid configs?)?
- Wurde distance-based sampling für lrzip/jump3r tatsächlich genutzt, oder nur für Subsets/andere Systeme?

## Provenance
- Artifact path (Samples): `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/dashboard/resources/` und `.../experiment_setup/`
- Documentation generated: 2026-01-19
- Notes: Read-only; Aussagen zu Sampling-Tools für lrzip/jump3r sind streng auf beobachtbare Dateien beschränkt; Prüfungen sind als operationalisierte Checks formuliert.

