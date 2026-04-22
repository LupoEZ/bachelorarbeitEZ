# Auswahlentscheidung: lrzip vs. jump3r (für deine Bachelorarbeit)

Ziel dieser Notiz: Aus **praktischer** (Machbarkeit, Aufwand, Datenhandling) und **theoretischer** Sicht (Statistik/CP-Anforderungen, Aussagekraft) begründet entscheiden, welches der beiden Systeme (**lrzip** oder **jump3r**) sich am besten/einfachsten für deine Bachelorarbeit eignet – basierend auf deinem Plan (`Bachelorarbeit Obsidian/Überarbeiteter Plan.md`) und den im Artefakt vorhandenen Daten.

Du hast zusätzlich klargestellt:
- Du nutzt zunächst **existierende Messungen**.
- Später evtl. **neue Messungen** (neue Umgebung).
- Für RQ2 wäre **granulare Workload-Variation** nützlich, aber nicht Pflicht.
- Workload-Dateien müssen später **nicht identisch/weiter erreichbar** sein (bei Re-Messung kannst du neue Workloads bauen; bei Nutzung existierender Messungen brauchst du sie nicht).

---

## 1) Observed: Harte Fakten aus dem Artefakt (Dashboard-CSV)

Quelle:  
`Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/dashboard/resources/<system>/`

### Datenumfang & Struktur (vollständig gemessenes Grid)
- **lrzip**
  - Konfigurationen: **191**
  - Workloads: **13**
  - Messungen: **2483** Zeilen (= 191 × 13), **keine** Duplikate, **keine** fehlenden config×workload Kombinationen
  - Features: **11**, davon **11 binär-like**, **0 non-binary** (in der Dashboard-`sample.csv`)
  - `measurements.csv` hat **9 Spalten** (inkl. Zeit + weitere Ressourcenmetriken + `partition`)

- **jump3r**
  - Konfigurationen: **4196**
  - Workloads: **6**
  - Messungen: **25176** Zeilen (= 4196 × 6), **keine** Duplikate, **keine** fehlenden config×workload Kombinationen
  - Features: **16**, davon **13 binär-like**, **3 non-binary**
  - `measurements.csv` hat **3 Spalten** (`time,workload,config_id`) → sehr „clean“

Interpretation:
- Beide Systeme sind im Dashboard als **vollständiges config×workload Grid** vorhanden. Das ist ideal für Workload-Vergleiche.
- jump3r hat um Größenordnungen **mehr** Konfigurationen (4196 vs. 191).

---

## 2) Bewertungskriterien (aus deinem Plan abgeleitet)

### 2.1 Für den Start (existierende Messungen nutzen)
Wichtig sind:
- **Datenqualität/Komplettheit**: fehlende Kombinationen, Duplikate, Schema-Komplexität.
- **Stichprobengröße pro Workload**: Für ML + Conformal Prediction (CP) brauchst du genug Daten für Train/Calib/Test.
- **Preprocessing-Aufwand**: Feature-Typen, Sonderfelder, potenzielle Leakage-Fallen.

### 2.2 Für später (eigene neue Messungen)
Wichtig sind:
- **Mess-Toolchain-Komplexität**: Build/Instrumentation, Cluster-Job-Schnitt.
- **Workload-Design**: Wie einfach kann man Workloads generieren/parametrisieren (metrisch/strukturell) für RQ2?
- **Reproduzierbarkeit**: Automatisierbarkeit, deterministische Inputs, kontrollierbares Rauschen.

---

## 3) Praktische Sicht: Welche Wahl ist „am einfachsten“?

### 3.1 Datenhandling & Analyse-Setup (existierende Messungen)
**Vorteil jump3r**:
- **Sehr simples Messschema** (nur `time,workload,config_id`).
- Sehr große Sample Size pro Workload (**4196**), was dir:
  - stabilere Modelle,
  - bessere CP-Kalibration,
  - robustere statistische Tests ermöglicht.

**Nachteil jump3r**:
- Features sind gemischt (binär + 3 non-binary) → brauchst sauberes Encoding (aber das ist Standard).

**Vorteil lrzip**:
- Features sind in der Dashboard-Sicht **rein binär-like** → sehr „einfach“ für lineare/RF Modelle.
- Viele Workloads (13) → reichere Workload-Vergleichsmatrix.

**Nachteil lrzip** (für deine geplante CP/Unsicherheit-Auswertung):
- Pro Workload nur **191** Datenpunkte. Das ist für CP grundsätzlich möglich, aber:
  - Train/Calib/Test Splits werden klein,
  - Unsicherheitsmetriken (Coverage/Width) werden noisier,
  - Subgruppenanalysen (z.B. „lokale Stabilität“) werden schnell instabil.
- `measurements.csv` enthält u.a. eine **`partition`**-Spalte. Die Semantik ist im Artefakt nicht eindeutig erklärt; falls das eine Messbatch-/Fold-Struktur ist, könnte sie bei Splits relevant werden (Leakage-Risiko).

**Zwischenfazit (praktisch, Startphase)**:
- Für einen schnellen, sauberen Start mit belastbarer Statistik ist **jump3r klar einfacher**.

### 3.2 Späteres Re-Messen (Toolchain)
Beide Systeme sind grundsätzlich messbar, aber mit unterschiedlicher Toolchain:
- **jump3r**: Java/JAR, Java-Coverage via JaCoCo (im Artefakt sichtbar), Workloads sind Audio-Dateien.
- **lrzip**: C/C++ Build, ggf. Instrumentation via Clang/LLVM (im Artefakt sichtbar), Workloads sind „Dateien zum Komprimieren“.

In beiden Fällen gilt (und das ist wichtig für deinen Hinweis):
- Du musst die originalen Workloads nicht 1:1 wiederbeschaffen; du kannst **neue Workload-Sets** bauen, solange du sie sauber dokumentierst.

---

## 4) Theoretische Sicht: Was unterstützt deine Forschungsfragen besser?

### 4.1 RQ1 (Workload-Sensitivität von Unsicherheiten)
Für CP/Unsicherheitsmetriken brauchst du:
- genug Daten pro Workload für Calibration,
- stabile Schätzungen, damit Unterschiede zwischen Workloads nicht von Sampling-Noise dominiert werden.

**jump3r ist hier theoretisch im Vorteil**, weil:
- 4196 Punkte pro Workload erlauben vernünftige Splits (z.B. 60/20/20) und trotzdem große Calib-Sets.

**lrzip ist theoretisch möglich**, aber:
- mit 191 Punkten pro Workload sind CP-Metriken empfindlicher gegenüber Split-Wahl.

### 4.2 CP-spezifische Implikation (Betreuer-Ergebnisse + deine geplanten CP-Methoden)
Du hast als internes Ergebnisdokument aus der Arbeit deines Betreuers notiert, dass Conformal Prediction (CP) stark von der **absoluten Datenmenge** abhängt und insbesondere die **Größe des Kalibrierungssets** zentral ist (siehe Obsidian-Notiz `Bachelorarbeit Obsidian/Inhaltliche Notizen/Wie viele Messungen braucht Conformal Prediction.md` im Kontext der Masterarbeit von Stefan Jahns).

Wichtige Konsequenzen für deine Systemwahl – bezogen auf deinen Plan (CV+ + Localized CP):
- **Absolute Stichprobengröße zählt**: Kleine Datensätze liefern oft **instabile empirische Coverage** und damit unzuverlässige Unsicherheitsvergleiche zwischen Workloads.
- **Kalibrierungsgröße bleibt relevant**:
  - Auch wenn du nicht CQR nutzt: CP-Verfahren brauchen ein „Signal“ aus genügend Beispielen, damit Intervalle stabil sind.
  - Bei kleinen \(n\) dominieren Split-Varianz und Zufallseffekte (du müsstest das dann explizit über viele Seeds/Resampling abfedern).
- **CV+** (geplant): Hilft oft gegenüber sehr kleinen, fixen Calib-Sets, weil es über mehrere Folds aggregiert – ist aber trotzdem von ausreichendem \(n\) abhängig.
- **Localized CP** (geplant): Ist tendenziell **datenhungriger**, weil du Intervalle „lokal“/konditional stabil schätzen willst (z.B. Nachbarschaften/Regionen im Konfigurationsraum). Dafür ist ein großes \(n\) pro Workload besonders wertvoll.

Einordnung auf Basis der Observed Datengrößen:
- `jump3r`: **4196** Messpunkte pro Workload → sehr gute Basis für CV+ und vor allem für Localized-Auswertungen.
- `lrzip`: **191** Messpunkte pro Workload → CP ist möglich, aber Localized-Auswertungen werden schnell instabil (kleine lokale Nachbarschaften, hohe Varianz).

### 4.3 RQ2 (gezielte Workload-Änderungen)
Dein Plan sagt: nützlich wären Workloads, die sich **metrisch oder strukturell granular** verändern lassen.

**lrzip (starkes Plus für RQ2)**:
- Dateien lassen sich sehr gut „metrisch“ variieren (Größe, Kompressibilität/Entropie, Wiederholung/Redundanz, Format).
- Das passt sehr gut zu „graduellen Änderungen“ (z.B. Größe 1MB → 2MB → 4MB …, oder Entropie-Levels).

**jump3r (auch gut, aber anders)**:
- Audio-Workloads lassen sich ebenfalls variieren (Dauer, Kanäle, Frequenzspektrum, Rauschen), aber das ist oft domänenspezifischer (Audio-Pipeline) und kann zusätzliche Vorverarbeitung erfordern.

**Zwischenfazit RQ2**:
- Wenn RQ2 zentral wird und du wirklich kontrollierte „Workload-Gradienten“ bauen willst, ist **lrzip tendenziell der dankbarere Kandidat**.

---

## 5) Empfehlung (begründet) + Vorgehensvorschlag

### Empfehlung
**Für den Einstieg (existierende Messungen + RQ1 Fokus): wähle `jump3r` als primäres System.**

Begründung (praktisch + theoretisch, aus Observed Fakten):
- **Stichprobengröße**: 4196 configs pro Workload (vs. 191 bei lrzip) → deutlich bessere Basis für CP-Kalibration und stabile Unsicherheitsmetriken.
- **Sauberes Schema**: `jump3r/measurements.csv` ist minimal (`time,workload,config_id`) → weniger Preprocessing-Overhead und weniger Interpretationsrisiken.
- **Komplettes Grid**: Keine fehlenden config×workload Kombinationen → Workload-Vergleiche sind einfach und fair.
- **CP-Methoden-Fit (CV+ + Localized)**: Deine geplanten Verfahren profitieren stark von großem \(n\); das spricht klar für jump3r in Phase 1.

**Wenn/ sobald RQ2 (Workload-Gradienten) später wichtig wird: nimm `lrzip` als sekundäres System (oder als RQ2-Fokus-System).**

Begründung:
- **Workload-Granularität** (metrisch): Dateien lassen sich sehr kontrolliert über Größe/Entropie/Redundanz variieren, ohne „originale“ Workloads zu brauchen.
- **Mehr Workloads im existierenden Datensatz** (13) → reichere Workload-Landschaft, falls du später Workload-Gruppierung etc. analysierst.

### Praktischer Fahrplan (phased, passend zu deinem Plan)
- **Phase 1 (schnell & robust)**: `jump3r` mit existierenden Messungen
  - Ziel: RQ1 sauber beantworten (Workload-Sensitivität von Unsicherheiten).
  - Vorteil: starke Statistik, wenig Datenstress.
- **Phase 2 (optional, wenn Zeit/Scope)**: `lrzip` ergänzen
  - Ziel: Generalisierung / „zweite Domäne“ (Kompression vs Audio), oder Workload-Gruppenvergleich.
  - Achtung: kleinere Sample Size pro Workload → CP-Setup sorgfältig wählen.
- **Phase 3 (falls eigene Messungen für RQ2)**: kontrollierte Workload-Variationen
  - Für lrzip: synthetische Workloads (Größe/Entropie) → sehr gut für graduelle Variationen.
  - Für jump3r: synthetische Audio-Workloads (Dauer/Sweep/Rauschen) → möglich, aber domänenspezifischer.

---

## 6) Zusätzliche Gesichtspunkte (für deine Arbeit sinnvoll)

### 6.1 CP/Unsicherheiten brauchen „genug Calibration“
Da du CP einsetzen willst:
- Bei **lrzip** sind Calibration-Sets schnell klein (191 Punkte/workload). Du solltest dann:
  - Splits und ggf. CV+/Repeated-Splits sauber begründen,
  - Varianz über Seeds berichten.
- Bei **jump3r** ist das deutlich entspannter.

### 6.2 Feature-Typen & Modellwahl
- lrzip ist (im Dashboard-Sample) rein binär-like → lineare Modelle sind sehr interpretierbar.
- jump3r hat einige non-binary Features → du brauchst Encoding/Standardisierung, aber das ist Standard.

### 6.3 Re-Messung ohne „alte“ Workloads ist ok (dein Hinweis)
Für deine Arbeit ist entscheidend:
- **Wenn du existierende Messungen nutzt**: Workload-Dateien müssen nicht verfügbar sein; du zitierst nur die Provenance.
- **Wenn du neu misst**: du dokumentierst dein neues Workload-Set sauber; Identität zu den Original-Workloads ist nicht zwingend.

---

## 7) Open Questions / Risiken
- Was bedeutet `partition` in `lrzip/measurements.csv` genau? Falls das eine Batch-/Fold-Struktur ist, könnte das für Splits relevant sein.
- Welche Metrik nutzt du final als Zielvariable (nur `time`, oder auch Ressourcenmetriken)? (Bei lrzip gäbe es mehr Auswahl, aber das erhöht Komplexität.)

## Provenance
- Datenbasis: `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/dashboard/resources/lrzip|jump3r/`
- Plan-Kontext: `Bachelorarbeit Obsidian/Überarbeiteter Plan.md`
- Documentation generated: 2026-01-19
