# poppler, lingeling & nodejs Messungen: Datenformate und „richtig lesen“ (Lesoil et al.)

Ziel: Genau wie bei `muehlbauer-arbeit/lrzip-and-jump3r-measurements.md` möchtest du für Lesoil et al. **vorerst existierende Messungen** nutzen. Dieses Dokument erklärt deshalb:

- **wo** die relevanten Messdaten für `poppler`, `lingeling`, `nodejs` liegen,
- **wie** sie strukturiert sind (CSV-Schema/Keys),
- **wie** man sie korrekt interpretiert und zu einem “workload-sensitiven” Datensatz zusammenführt,
- **welche Fallstricke** es gibt (fehlende IDs, Nullwerte/Timeouts, Namensvarianten).

## TL;DR (für schnelles Arbeiten)
- Primäre Datenquelle für Auswertung im Artefakt-Stil: `Coding/input_sensitivity/data/<system>/` (ein CSV pro Input).
- Sekundär/zusätzlich: `Coding/Lesoil Arbeit/Measurement Daten/<system>/` (lokaler Snapshot/Extract; kann Duplikate enthalten).
- Workload/Input-ID ist typischerweise der **Dateiname** (ohne `.csv`), z.B. `0`, `1004` (poppler/nodejs) oder `g2-ACG-15-10p1` (lingeling).
- `poppler` & `lingeling`: explizite `configurationID`-Spalte vorhanden.
- `nodejs`: keine `configurationID`-Spalte sichtbar; eine Zeile entspricht einer Konfiguration, ID ist **implizit** (Row-Index) oder über die Options-Spalten rekonstruierbar.

---

## 1) Wo liegen die Messungen?

### 1.1 „Kanonische“ Messdaten (für Artefakt-Auswertung)
- `poppler`: `Coding/input_sensitivity/data/poppler/*.csv`
- `lingeling`: `Coding/input_sensitivity/data/lingeling/*.csv`
- `nodejs`: `Coding/input_sensitivity/data/nodejs/*.csv`

Pattern (Observed): **ein CSV pro Input**.

### 1.2 Lokaler Snapshot / Extract (Inputs/Skripte/Outputs sichtbar gemacht)
User-Note: `Coding/Lesoil Arbeit/` wurde lokal angelegt und enthält u.a. aus Docker-Containern extrahierte Inhalte sowie teils aus `input_sensitivity/` kopierte Daten.

Messdaten dort:
- `poppler`: `Coding/Lesoil Arbeit/Measurement Daten/poppler/*.csv`
- `lingeling`: `Coding/Lesoil Arbeit/Measurement Daten/lingeling/*.csv`
- `nodejs`: `Coding/Lesoil Arbeit/Measurement Daten/nodejs/*.csv`

Zusätzliche Input-Features (“properties”):
- `poppler`: `Coding/Lesoil Arbeit/Measurement Daten/poppler/others/properties.csv`
- `lingeling`: `Coding/Lesoil Arbeit/Measurement Daten/lingeling/others/properties.csv`
- `nodejs`: `Coding/Lesoil Arbeit/Measurement Daten/nodejs/others/properties.csv`

---

## 2) poppler: Wie sehen die Daten aus und wie liest man sie?

### 2.1 Messdateien (Schema)
Observed Header (Beispiel aus `input_sensitivity/data/poppler/0.csv`):
- `configurationID, format, j, jp2, jbig2, ccitt, size, time`

Interpretation (Observed/Inferred):
- **Input-ID**: Dateiname der CSV (`0.csv`, `1004.csv`, …) entspricht dem Input (PDF) im Artefakt.
- **`configurationID`**: ID der Konfiguration (kann genutzt werden, um Konfigurationen über Inputs hinweg zu alignen).
- **Konfigurationsfeatures**:
  - `format` (kategorial; z.B. `tiff`, `png`)
  - Flags `j`, `jp2`, `jbig2`, `ccitt` (binär 0/1)
- **Performance**:
  - `time` (Zeitmetrik; Einheit nicht im CSV ausgewiesen)
  - `size` (Output-Größe; Kontext: Extraction/Conversion)

### 2.2 “Richtig lesen” (praktische Sicht)
Für workload-sensitives Modeling willst du i.d.R. eine “lange Tabelle”:
- Lese alle CSVs ein und füge eine Spalte `input_id` (aus Dateiname) hinzu.
- Concatenate (append) zu einer Tabelle \(config, input) → `time`/`size`.

Wichtiger Punkt: `configurationID` ist pro Datei wiederverwendet; typischer Join-Key über Inputs ist:
- `(input_id, configurationID)` als eindeutiger Schlüssel pro Messung.

### 2.3 Input-Features (optional, aber hilfreich)
`Lesoil Arbeit/Measurement Daten/poppler/others/properties.csv` enthält pro Input u.a.:
- PDF-Größe, Page-Layout/Anzahl Seiten, Image-Statistiken.

Das ist nützlich, wenn du später **Workload-Features** für Cluster/Erklärungen/Stratifizierung nutzen willst.

---

## 3) lingeling: Wie sehen die Daten aus und wie liest man sie?

### 3.1 Messdateien (Schema)
Observed Header (Beispiel aus `input_sensitivity/data/lingeling/g2-ACG-15-10p1.csv`):
- `configurationID, --boost, --carduse, --decompose, --gluescale, --lkhd, --memlim, --minimize, --prbsimple, --sweepirr, --sweepred, conflicts, cps, reductions`

Interpretation (Observed/Inferred):
- **Input-ID**: Dateiname (SAT-Instanz / CNF) z.B. `g2-ACG-15-10p1`.
- **`configurationID`**: Konfigurations-ID.
- **Konfigurationsfeatures**: mehrere lingeling Flags/Parameter (teilweise numerisch codiert).
- **Performance**: `conflicts`, `cps`, `reductions`.

### 3.2 Fallstrick: Nullwerte / “nicht gelöst”
In Stichproben sind für manche Inputs Messzeilen mit `conflicts=0`, `cps=0.0`, `reductions=0` sichtbar. Das kann z.B. bedeuten:
- Timeout/Abbruch,
- oder ein Preprocessing/Parsing-Problem,
- oder bewusstes Encoding “nicht gemessen”.

Für Analysen solltest du deshalb:
- prüfen, wie häufig `0`-Vektoren auftreten,
- und überlegen, ob du sie als Missing/Timeout behandelst (statt als echte Performance).

### 3.3 Input-Features
`Lesoil Arbeit/Measurement Daten/lingeling/others/properties.csv` liefert pro Input u.a. Größenmerkmale (nbOR/nbAND/nbVAR/size). Das eignet sich gut als Workload-Feature-Vektor.

---

## 4) nodejs: Wie sehen die Daten aus und wie liest man sie?

### 4.1 Messdateien (Schema)
Observed Header (Beispiel aus `input_sensitivity/data/nodejs/0.csv`):
- `--jitless, --experimental-wasm-modules, --experimental-vm-modules, --preserve-symlinks-main, --no-warnings, --node-memory-debug, ops`

Interpretation (Observed):
- **Input-ID**: Dateiname der CSV (`0.csv`, `100.csv`, …). Im Container-Kontext existiert zusätzlich eine `listInputs.txt`, die Benchmark-Konfigurationen beschreibt.
- **Konfigurationsfeatures**: Runtime-Flags (0/1).
- **Performance**: `ops` (Operations pro Zeiteinheit; Einheit abhängig vom Benchmark-Harness).

### 4.2 Fallstrick: Keine `configurationID`
Im Gegensatz zu `poppler`/`lingeling` gibt es in der Stichprobe **keine** explizite Konfigurations-ID.

Praktische Optionen für saubere Datenmodellierung:
- **Option A (empfohlen für “pro Input”-Modelle)**: arbeite pro Input-Datei unabhängig; jede Zeile ist eine Konfiguration \(x) mit Target `ops`.
- **Option B (für Cross-Input-Alignment)**: konstruiere eine `config_signature` als String aus den Options-Spalten und nutze sie als “quasi config_id”.

### 4.3 Input-Features
`Lesoil Arbeit/Measurement Daten/nodejs/others/properties.csv` enthält pro Input u.a.:
- `csize`, `#LOCs`, Zählungen syntaktischer Elemente (z.B. `for_statement`, `if_statement`, …).

Das sind klassische Workload-Features, die sich gut für Gruppierung/Stratifizierung eignen.

---

## 5) Wie nutze ich poppler/lingeling/nodejs Daten für deine Bachelorarbeit (Unsicherheiten)
Für workload-sensitives UQ (z.B. Conformal Prediction) ist eine klare Sicht hilfreich:

- **Workload-separat**:
  - Für jede Input-Datei \(w\): Datensatz \(D_w = \{(x_i, y_i)\}\)
  - Trainiere Modell + CP pro \(w) und vergleiche Unsicherheitsmetriken über Workloads.
- **Workload-Features optional**:
  - Nutze `others/properties.csv`, um Workloads zu gruppieren (z.B. “ähnliche PDFs” bei poppler, ähnliche CNF-Größen bei lingeling, ähnliche Code-Metriken bei nodejs).

---

## 6) Open Questions (für robuste eigene Analysen)
- **Einheiten/Skalen**:
  - `poppler time`: Sekunden? “realtime” vs. “time” taucht in unterschiedlichen Kontexten auf.
  - `nodejs ops`: hängt vom Benchmark ab; evtl. heterogene Skalen über Inputs.
- **Deduplizierung**: Inwiefern sind `Lesoil Arbeit/Measurement Daten/*` identisch zu `input_sensitivity/data/*` (Duplikate vs. andere Version/Subset)?
- **Timeout-Encoding**: Wie sind “nicht gelöste” / abgebrochene Runs in den CSVs kodiert (insb. `lingeling` mit Nullen)?

## Provenance
- Artifact path (Daten, primär): `Coding/input_sensitivity/data/`
- Artifact path (lokaler Snapshot): `Coding/Lesoil Arbeit/Measurement Daten/`
- Documentation generated: 2026-01-19
- Notes: Read-only Dokumentation; keine Ausführung; Aussagen als Observed/Inferred gekennzeichnet.

