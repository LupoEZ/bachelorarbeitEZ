# Twins or False Friends (ICSE 2023) – Nutzung von PostgreSQL

Diese Dokumentation beschreibt **ausschließlich auf Basis des im Workspace vorhandenen Artefakts** (Ordner `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/`), wie PostgreSQL in der Arbeit *„Twins or False Friends? A Study on Energy Consumption and Performance of Configurable Software“* verwendet wird.

> Hinweis zur Repo-Struktur: Der Ordner „TwinsOrFalseFriends Arbeit“ ist Referenz-/Replikationsmaterial. Für eigene Pipelines/Artefakte unter `BachelorarbeitEZ/` sollten Daten gemäß den Artefakt-Regeln **lokal nach `BachelorarbeitEZ/data/raw/` kopiert** werden (nicht „in-place“ im Referenzordner arbeiten).

## 1. Wo PostgreSQL im Artefakt vorkommt

**PostgreSQL Case Study (Daten + Feature Model):**
- `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/data/PostgreSQL/README.md`
- `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/data/PostgreSQL/FeatureModel.xml`
- `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/data/PostgreSQL/measurements.csv`

**Auswertung/Reproduktion (PostgreSQL wird automatisch als Case Study verarbeitet):**
- `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/scripts/analysis/run_analysis.py`
- `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/scripts/analysis/analysis_RQ1.py`
- `Coding/TwinsOrFalseFriends Arbeit/TwinsOrFalseFriends-ICSE-2023-AE_v1.0.0/scripts/analysis/case_study.py`

## 2. Messkontext: Workload, Plattform, Wiederholungen

Laut `data/PostgreSQL/README.md`:
- **Software:** PostgreSQL
- **Cluster:** `zmiy (i5 only)`
- **Benchmark/Workload:** *PolePosition 0.6.0* „with custom configuration“
- **Konfigurationen:** 864
- **Revisions:** 22
- **Properties (gemessen/berichtet):**
  - `performance (run time)`
  - `energy consumption`
  - `cpu load`
- **Notizen:**
  - 5 Wiederholungen („repetitions“)
  - < 10% relative standard deviation für `performance` und `energy`
- **Durchschnittliche relative Standardabweichungen (RSD):**
  - performance: 1.84 %
  - benchmark-energy: 4.14 %
  - fixed-energy: 3.51 %

### 2.1 Wichtige Beobachtung: Nicht alle genannten Spalten liegen im Ordner vor

Im bereitgestellten `measurements.csv` sind (neben Optionsspalten) **mindestens** diese Ziel-/Meta-Spalten sichtbar:
- `revision`
- `performance`
- `energy`

Die in `README.md` genannten Größen `cpu load`, `benchmark-energy`, `fixed-energy` sind in der bereitgestellten CSV-Kopfzeile **nicht enthalten** (Stand dieses Artefakt-Auszugs). Das bedeutet:
- Entweder existieren zusätzliche Messdateien/Spalten außerhalb dieses Ordners,
- oder die README referenziert alternative/erweiterte Varianten des Datensatzes.

Wenn du diese zusätzlichen Größen brauchst (z.B. für Unsicherheitsmodellierung über Messrauschen), musst du sie aus einer anderen Quelle beziehen.

## 3. Konfigurationsraum & Sampling (864 Konfigurationen)

Der Konfigurationsraum ist durch `FeatureModel.xml` definiert und besteht aus **binären** und **numerischen** Optionen.

### 3.1 Binäre Optionen
Aus `data/PostgreSQL/FeatureModel.xml`:
- `fsync` (optional)
- `synchronousCommit` (optional)
- `fullPageWrites` (optional)
- `trackActivities` (optional)
- `trackCounts` (optional)

Zusätzlich existiert ein (übliches) `root`-Feature.

Damit ergeben sich effektiv $2^5 = 32$ Kombinationen für die fünf optionalen binären Optionen.

### 3.2 Numerische Optionen (diskretisiert)
Aus `data/PostgreSQL/FeatureModel.xml` (min/max + stepFunction):

- `sharedBuffers`: min 64, max 256, `sharedBuffers * 2`
  - diskrete Werte: 64, 128, 256 (3 Werte)
- `tempBuffers`: min 2, max 32, `tempBuffers * 4`
  - diskrete Werte: 2, 8, 32 (3 Werte)
- `workMem`: min 256, max 4096, `workMem * 4`
  - diskrete Werte: 256, 1024, 4096 (3 Werte)

Damit ergeben sich $3^3 = 27$ Kombinationen der numerischen Optionen.

### 3.3 Warum genau 864?

Die in der README genannte Zahl 864 ergibt sich als kartesisches Produkt:

$$2^5 \cdot 3^3 = 32 \cdot 27 = 864$$

**Interpretation:** Das „Sampling“ ist hier (für die diskretisierten Wertebereiche) eine **vollständige Enumeration** des Konfigurationsraums, nicht z.B. Random- oder t-wise Sampling.

## 4. Revisions: 22 Versionen im Datensatz (und wie die Skripte damit umgehen)

### 4.1 Wie Revisions im Datensatz kodiert sind

`measurements.csv` enthält eine Spalte `revision` (Beispielwerte sind Versionsstrings wie `8.3.0`).
Die README nennt **22 revisions**.

Praktisch heißt das:
- Pro Revision existiert (im Normalfall) ein Messblock über alle 864 Konfigurationen.
- Das CSV enthält folglich Messungen über **Konfigurationen × Revisionen**.

### 4.2 Wie die mitgelieferten Analyse-Skripte Revisions nutzen

In `scripts/analysis/analysis_RQ1.py` wird bei Vorhandensein einer Spalte `revision` folgender Mechanismus verwendet:
- Es wird **nur eine Revision** ausgewählt: `rev = df.iloc[-1, :]['revision']`
- Danach wird auf diese Revision gefiltert: `df = df[df['revision'] == rev]`
- Die Spalte `revision` wird anschließend entfernt.

Konsequenz:
- Die bereitgestellten RQ1-Auswertungen/Plots verwenden (für Datensätze mit `revision`) typischerweise **nur die letzte im CSV vorkommende Revision**.
- Wenn du Unsicherheiten über Revisionen hinweg analysieren willst (z.B. Drift/Non-Exchangeability), brauchst du eine eigene Auswertung, die Revision explizit als Faktor behandelt.

## 5. Messwerte & Einheiten-Normalisierung in den Skripten

### 5.1 CSV-Schema (Spalten)

Die PostgreSQL-CSV ist semikolon-separiert und kombiniert:
- Feature-Spalten für die Konfiguration (z.B. `fsync`, `sharedBuffers`, …)
- Meta-Spalte: `revision`
- Zielgrößen: `performance`, `energy`

### 5.2 Normalisierung/Skalierung in der Reproduktion

In `scripts/analysis/case_study.py` wird beim Einlesen skaliert:
- Für Case Studies, die in `Case_Studies_In_Milliseconds` gelistet sind (u.a. `PostgreSQL`), wird `performance = performance / 1000` gesetzt.
  - Interpretation: Die Rohdaten sind vermutlich in Millisekunden, die Skripte arbeiten dann in Sekunden.
- Für Energie wird (für die meisten Systeme, u.a. PostgreSQL) `energy = energy / 1000` gesetzt (ausgenommen Systeme in `Case_Studies_In_KiloJoule`, dort wird nicht geteilt).
  - Interpretation: Die Skripte normalisieren Energie auf eine andere Skala (typisch kJ), die Roh-Einheit ist im Artefakt nicht explizit dokumentiert.

Wichtig: Diese Skalierung ist **Teil der Auswertungsskripte**, nicht zwingend die Roh-Einheit.

## 6. Wie PostgreSQL in der empirischen Evaluation verwendet wird

### 6.1 Rolle von PostgreSQL

PostgreSQL ist eine von mehreren Case Studies im Ordner `data/` und wird in der Arbeit zusammen mit anderen Systemen genutzt, um die Beziehung von
- Laufzeit-Performance (`performance`) und
- Energieverbrauch (`energy`)
über Konfigurationen zu analysieren.

### 6.2 Reproduktion der Plots (PostgreSQL wird automatisch mit verarbeitet)

Top-Level-Anleitung im Artefakt (`README.md`):
- Ausführung der Analyse: `python3 scripts/analysis/run_analysis.py ./data/ ./output/`
- Dabei wird u.a. der Ordner `data/PostgreSQL/` eingelesen und in die RQ1/RQ2 Auswertung aufgenommen.

## 7. Artefakt-interne Referenzen, die im Workspace fehlen (als „extern“ markieren)

In `data/PostgreSQL/README.md` werden weitere Datensatz-Ordner referenziert:
- `../PostgreSQL_pervolution`
- `../PostgreSQL_pervolution_energy_bin`

Diese Ordner sind im hier vorliegenden `data/`-Verzeichnis **nicht vorhanden**. Falls du diese Varianten brauchst, sind sie als **externe Referenz** zu behandeln (nicht in diesem Artefakt enthalten).

Außerdem steht in der README: „relative standard deviations available in separate files“ – solche Dateien liegen im Ordner `data/PostgreSQL/` ebenfalls **nicht** vor.

## 8. Externe Referenzen (nicht im Artefakt selbst enthalten)

- Das Artefakt ist laut Top-Level-README die „companion Web page“ zur ICSE-2023 Submission *„Twins or False Friends? A Study on Energy Consumption and Performance of Configurable Software“*.
  - Das **Paper selbst** (PDF) ist in diesem Artefaktordner nicht enthalten.
- Der Top-Level-README verweist außerdem auf eine Google-Docs Tabelle zur Literature Study.
  - Diese ist ebenfalls **extern** (nicht Teil des Artefakts), auch wenn sie verlinkt wird.
