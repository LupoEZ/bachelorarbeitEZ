---
title: "Messplan – Konfigurationen (Sampling)"
scope: "Eigene Messkampagne (BachelorarbeitEZ)"
status: "draft"
created: 2026-02-27
---

# Messplan – Konfigurationen (Sampling)

## Ziel
Für meine Bachelorarbeit möchte ich Konfigurationen aus dem Konfigurationsraum eines konfigurierbaren Systems (z.B. PostgreSQL) sampeln, um anschließend Messungen (später: Konfiguration × Workload) durchführen zu können.

In diesem Dokument geht es **nur** um die Konfigurationsseite:
- Wie der Konfigurationsraum beschrieben wird
- Wie daraus Konfigurationen gesampelt werden
- Welche Artefakte/Dateiformate dabei entstehen sollen

Workloads und Messausführung werden hier nur als **wenige TODO-Stichpunkte** festgehalten und später ausgearbeitet.

Wichtige Abgrenzung:
- Das Sampling ist ein **vorgeschalteter Einmal-Schritt**.
- Der Sampling-Code wird **nicht** in die spätere Analyse-Pipeline integriert.
- Der Sampling-Code wird **nicht** auf dem Slurm-Cluster für Messungen ausgeführt.
- Für die späteren Neumessungen werden nur die erzeugten Artefakte aus dem Sampling verwendet.

---

## Begriffe
- **Feature Model / Variability Model**: formale Beschreibung des Konfigurationsraums (z.B. `FeatureModel.xml`).
- **Konfiguration**: eine konkrete Belegung aller relevanten Optionen (Binary + Numeric).
- **Sampling**: Auswahl/Generierung einer Menge von Konfigurationen aus dem Konfigurationsraum.

---

## A) Ableitungen aus den Referenzartefakten (nachweisbar)

### A.1 Masterthesis-Pipeline: Sampling ist offline + auf Messdaten gekoppelt
Aus `Coding/Masterthesis-Pipeline/experiment.py` ist ersichtlich:
- Das Artefakt nutzt `FeatureModel.xml` + `measurements.csv`.
- Für `random` wird direkt aus `measurements.csv` gesampelt (keine neue Konfigurationserzeugung).
- Für andere Strategien werden Konfigurationen mit `splc2py`/SPLConqueror generiert und anschließend auf vorhandene Messungen gemappt (`read_measurements(...)`).
  - Bei Numeric-Optionen passiert dabei ein nearest-neighbor „Snapping“ auf tatsächlich gemessene Numeric-Werte.

Interpretation für mein Vorhaben:
- Diese Pipeline zeigt gut, *wie* man Konfigurationen erzeugt/auswählt.
- Für meine eigenen Messungen brauche ich aber Konfigurationen **vor** den Messungen (ohne Mapping auf bereits existierende Messwerte).

### A.2 TwinsOrFalseFriends: Numeric-Optionen sind praktisch diskretisiert
Aus dem PostgreSQL-Datensatz im TwinsOrFalseFriends-Artefakt (FeatureModel + Messdaten) ist ersichtlich:
- Binary-Optionen werden als 0/1 kodiert.
- Numeric-Optionen werden über diskrete Wertebereiche/Stufen modelliert (z.B. per Step Functions).

Interpretation für mein Vorhaben:
- Für reproduzierbare Messkampagnen ist eine Diskretisierung von Numeric-Optionen oft sinnvoll (sonst ist „gleiche Konfiguration“ schwerer zu definieren und zu wiederholen).

### A.3 Lesoil et al.: Random-Sampling + Deduplizierung + optionaler KS-Plausibilitätscheck
Aus dem Lesoil-Replikationsartefakt (insb. `Coding/input_sensitivity/`) ist ersichtlich:
- Konfigurationen werden (je nach System) sehr pragmatisch erzeugt, häufig via **random sampling** über diskrete Optionswerte und anschließendes **Deduplizieren**.
- Als zusätzlicher „Sanity Check“ wird die (annähernde) Gleichverteilung einzelner Optionswerte per **Kolmogorov–Smirnov Test** geprüft.
- Teilweise werden zusätzlich **informed configurations** genutzt (z.B. Presets, wenn ein System diese anbietet).

Einordnung/Entscheidung für meine Bachelorarbeit:
- Das ist für meine eigene Messkampagne eher **overkill**; ich baue diesen Workflow nicht nach.
- Als Minimal-Äquivalent reicht mir (falls nötig) ein einfacher Coverage-Report (Häufigkeiten pro Optionswert) statt eines KS-Tests.

---

## B) Eigener Plan (Konfigurationen)

### B.1 Input-Artefakt: `FeatureModel.xml`
Annahme/Entscheidung:
- Ich nutze pro Zielsystem ein `FeatureModel.xml` als kanonische Quelle für den Konfigurationsraum.
- Für PostgreSQL nutze ich initial das bestehende `FeatureModel.xml`, das aus dem TwinsOrFalseFriends-Artefakt übernommen wurde (weil dort SPLConqueror-basiert gearbeitet wurde und mein Betreuer ebenfalls SPLConqueror nutzt/nutzte).

Konkret (lokal im Artefakt):
- `BachelorarbeitEZ/postgresql-messungen/Sampling/FeatureModel.xml`

Anmerkungen / Checks (ohne zusätzliche Komplexität einzuführen):
- **Provenance festhalten**: In den späteren Run-Metadaten dokumentieren, dass das Feature Model übernommen wurde (Quelle/Artefakt + Datum der Übernahme).
- **Messbarkeit/Konsistenz prüfen**: Sicherstellen, dass alle im Feature Model enthaltenen Optionen (binary + numeric Stufen) im eigenen PostgreSQL-Setup zuverlässig gesetzt werden können.

Konsequenzen:
- Das Feature Model definiert die Menge und Domänen der Optionen (Binary + Numeric).
- Bei Numeric-Optionen lege ich *explizit* fest, ob ich diskrete Stufen (bevorzugt) oder kontinuierliche Werte erlaube.

### B.2 Output-Artefakt: „Konfigurationsliste“ als CSV
Ziel: Ein schlankes Artefakt, das als Input für spätere Messläufe dient.

Wichtige Klarstellung:
- Das Output-Artefakt (`configs.csv`) ist **nicht** von einem SPLConqueror-internen Format abhängig.
- SPLConqueror/splc2py ist nur der Generator für Konfigurationen; ich exportiere das Ergebnis anschließend in ein **kanonisches, tool-agnostisches Format** (Adapter-Prinzip).

Vorschlag (kanonisches Format):
- Datei: `postgresql-messungen/Sampling/samplings/configs.csv`
- Inhalt:
  - eine Zeile pro Konfiguration
  - Spalten = alle Optionen (Binary + Numeric)
  - zusätzlich: `config_id` als laufende Nummer im finalen Set

Codierung:
- Binary: 0/1
- Numeric: gemessener/gesetzter Wert (bei diskreten Stufen: exakt eine der Stufen)

Reproduzierbarkeit:
- zusätzlich ein `postgresql-messungen/Sampling/samplings/configs.meta.json` mit:
  - Sampling-Strategie + Parameter
  - Seed(s)
  - Zeitstempel
  - Tool-Versionen (mindestens Git-Commit/Tag des Sampling-Codes)

### B.3 Sampling-Strategien (Startpunkt)
Ich starte bewusst mit zwei Strategien:

1) **Random Sampling**
- Idee: zufällige Auswahl gültiger Konfigurationen.
- Vorteil: simpel, baseline, gut für erste Pilotmessungen.

2) **Distance-based / distribution-aware Sampling**
- Idee: Konfigurationen so wählen, dass sie „diverser“ sind (im Konfigurationsraum verteilt).
- Vorteil: potenziell bessere Abdeckung bei gleichem Budget.

Wichtig (Designentscheidung):
- In der Masterthesis-Pipeline wird distance-based Sampling generiert, aber anschließend auf vorhandene Messpunkte gemappt.
- Für meine Messkampagne soll das Ergebnis **direkt** die zu messenden Konfigurationen sein.

Einordnung zur Vorgehensweise meines Betreuers (aus Text + Pipeline ableitbar):
- Sampling-Strategien werden als **separate Strategien** betrachtet (z.B. random-based vs. coverage-based wie distance-based/option-wise).
- Für zusätzliche Konfigurationsmengen (z.B. Kalibrierungsset bei induktiven CP-Varianten) wird im Text explizit ein **random-based** Set genutzt.
- Es wird darauf geachtet, dass die Mengen disjunkt bleiben.

Hybrid-Ansatz (für meine Messkampagne möglich):
- Da ich **keinen** Strategie-Vergleich durchführen will, ist ein Hybrid-Ansatz grundsätzlich möglich.
- Beispiel-Idee: `configs = dedup(distance_based ∪ random)` (Union beider Mengen, Duplikate entfernen).
- Ziel: bessere Abdeckung des Konfigurationsraums bei begrenztem Messbudget.
- Status: bewusst als **Arbeitshypothese**; ich werde mir dazu weitere Arbeiten anschauen, um zu prüfen, welche Hybrid-Ansätze sinnvoll/üblich sind und wie sie parametrisiert werden.

Anmerkungen aus der Mühlbauer-Arbeit (Workload-Paper; Konfigurationen):
- Im Paper-Text wird ein **Ensemble/Hybrid-Sampling** explizit beschrieben: Kombination aus coverage-basierten Strategien (u.a. option-wise, negative option-wise, pairwise) plus zusätzlicher (distance-based) Random-Augmentierung.
- Der konkrete Ansatz ist konzeptionell konsistent mit einem Schema wie `S = dedup(S_ow ∪ S_now ∪ S_pairwise ∪ S_random_distance)`.
- Im lokalen Artefaktstand ist für die meisten Systeme allerdings primär das **Ergebnis** (fertige `sample.csv`) sichtbar; die Generator-Implementierung/Parameter/Seeds für das Ensemble sind nicht vollständig nachvollziehbar.
- Für meinen Kontext ist das trotzdem eine gute **inhaltliche Bestätigung**, dass ein Hybrid-Ansatz üblich/plausibel ist, wenn man den Konfigurationsraum mit begrenztem Messbudget abdecken will.

### B.4 Umgang mit Numeric-Optionen
Offene Designfrage, aber mit klarer Präferenz:
- Präferenz: **diskrete Stufen** (analog zu TwinsOrFalseFriends), um:
  - Wiederholbarkeit zu sichern
  - Konfigurationsgleichheit über Workloads hinweg sauber zu definieren

#### B.4.1 Konkretes Vorgehen (Numeric nach Binary-Sampling)
Für PostgreSQL werden die Konfigurationen praktisch in zwei Schritten aufgebaut:

1) **Binary sampeln** (z.B. via SPLConqueror/splc2py): Ergebnis sind Konfigurationen mit nur Binary-Optionen.
2) **Numeric ergänzen**: Für jede binäre Konfiguration wird anschließend ein vollständiger Numeric-Tuple (alle Numeric-Optionen) zugewiesen.

Erlaubte Werte (Stufen):
- Die erlaubten Numeric-Werte werden **aus** `FeatureModel.xml` abgeleitet (z.B. über `minValue`/`maxValue` und `stepFunction`).
- Ergebnis ist pro Numeric-Option eine **endliche** Werteliste (Stufen); für PostgreSQL sind das typischerweise wenige Stufen pro Option.

Zuweisungs-/Sampling-Varianten (reproduzierbar):
- **Seeded random (stochastisch, aber reproduzierbar):** Wir wählen pro binärer Konfiguration einen Numeric-Tuple uniform zufällig aus allen erlaubten Tuples (Seed wird geloggt).

Entscheidung für die erste Version:
- Für die erste Implementierung nutzen wir nur `seeded-random`.
- Ein zweiter Modus wie `round-robin` ist aktuell nicht geplant.

Wichtig:
- Numeric-Stufen werden **nicht** als „gegenseitig ausschließende Binary-Features“ (One-Hot) modelliert, sondern als Zahlenwerte, die aus den erlaubten Stufen gewählt werden.
- Die konkrete Zuweisungsregel (inkl. Seed/Verfahren) wird in `configs.meta.json` dokumentiert.

Wenn doch kontinuierlich:
- dann muss sichergestellt sein, dass:
  - die Werte zuverlässig gesetzt werden können
  - die Mess- und Auswertelogik „fast gleiche Werte“ nicht fälschlich als unterschiedliche Konfigurationen behandelt

### B.5 Seeds / Determinismus
Entscheidung:
- Sampling soll deterministisch reproduzierbar sein.

Konsequenzen:
- Seed wird *einmal* pro Sampling-Run festgelegt und in Metadaten gespeichert.
- Keine versteckten Zufallsziehungen ohne Logging.

### B.6 SPLConqueror-Sampling (Plan)
Kurzform-Ziel:
- Einmalig **offline** (lokal/VM) eine kanonische Konfigurationsliste `configs.csv` (plus `configs.meta.json`) erzeugen, die später als Input für die Messkampagne dient.

Kurzform-Vorgehen:
- SPLConqueror wird über Python via `splc2py` als Generator genutzt.
- Der Generator wird lokal als eigenständiges Skript mit zentraler Konfiguration in `sampling-config.json` ausgeführt.
- Wir erzeugen zwei Teilmengen und vereinigen sie:
  - `S_random`: `binary="random"` mit `numConfigs` + `seed`
  - `S_da_bin`: `hybrid="distribution-aware"` mit `numConfigs` + `seed`
- Danach: Union + Deduplizierung auf dem vollständigen Optionsvektor.

Numeric in Kurzform:
- `distribution-aware` ist in SPLConqueror laut Doku aktuell **binary-only**; Numeric wird daher **nachgelagert** ergänzt.
- Erlaubte Numeric-Stufen werden aus `FeatureModel.xml` abgeleitet; anschließend wird jeder binären Konfiguration reproduzierbar per `seeded-random` ein Numeric-Tuple zugewiesen.

Budgetierung/Reproduzierbarkeit:
- Budget pro Teilmenge über `numConfigs` (z.B. 50/50).
- Seeds werden festgelegt und in `configs.meta.json` dokumentiert.
- Falls „genau N unique“ benötigt: leicht oversamplen, danach deterministisch kürzen (Regel in Metadaten).

Identifikation der Konfigurationen:
- Nachdem das finale deduplizierte Set feststeht, werden die Konfigurationen einfach von `1` bis `n` durchnummeriert.
- Eine Hash-basierte `config_id` ist für diesen Zweck nicht nötig.

Output-Kontrakt:
- Export als `configs.csv` (alle Binary + Numeric + `config_id`) und `configs.meta.json` (Strategien, Seeds, Numeric-Zuweisungsregel, Deduplizierung, Counts).

Details:
- Konkrete Calls, Docker-Setup und `splc2py`-Details stehen in `BachelorarbeitEZ/postgresql-messungen/Sampling/splconqueror-nutzung.md`.

---

## C) TODOs / Next Steps
Dieser Block fasst alle offenen Punkte zusammen, die als nächste konkrete Schritte abgearbeitet werden können.

Workloads & Messungen (nur Platzhalter, später detailliert):
- Workload-Auswahl für RQ1 (viele unabhängige Workloads).
- Workload-„Leiter“ für RQ2 (kleine, kontrollierte Änderungen).
- Messausführung planen: `configs.csv` × `workload_id` × Wiederholungen via Slurm.
