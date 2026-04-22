# Auswahlentscheidung: poppler vs. lingeling vs. nodejs (Lesoil et al.) – für deine Bachelorarbeit

Ziel dieser Notiz: Aus **praktischer** (Machbarkeit, Datenhandling, Reproduzierbarkeit) und **theoretischer** Sicht (Stichprobengröße für ML + Conformal Prediction, Aussagekraft für RQ1/RQ2) begründet entscheiden, welches der drei Systeme (**poppler**, **lingeling** oder **nodejs**) du für deine Bachelorarbeit nutzen solltest – basierend auf deinem Plan (`Bachelorarbeit Obsidian/Überarbeiteter Plan.md`) und den in `Coding/` vorhandenen Lesoil-Artefakten.

## Klarstellungen (gelten analog zu `lrzip-vs-jump3r-selection.md`)
- Du startest mit **existierenden Messungen** (keine Neumessung in dieser Phase).
- Später sind **eigene Messungen** möglich (neue Umgebung).
- Für RQ2 wäre eine **granulare Workload-Variation** sehr nützlich, aber nicht zwingend sofort.
- Unterschied zu Mühlbauer: In diesem Lesoil-Kontext liegen Workloads/Inputs (nach deinem Verständnis und deinem lokalen Snapshot) **größtenteils im Artefakt** vor bzw. wurden von dir aus Containern extrahiert (`Coding/Lesoil Arbeit/…`). Das erleichtert spätere Neumessungen/Workload-Design.

---

## 1) Observed: Harte Fakten aus dem Lesoil-Artefakt (existierende Messungen)

Primäre Datenbasis (für „existierende Messungen“):
`Coding/input_sensitivity/data/<system>/*.csv` (ein CSV pro Input/Workload).

### Datenumfang (Workloads) und Konfigurationen pro Workload
Observed (Datei-Anzahl + Zeilenanzahl pro exemplarischer CSV; in diesen drei Systemen konstant über Stichproben):
- **poppler**
  - Workloads (CSVs): **1480**
  - Konfigurationen pro Workload: **16** (Datei hat 17 Zeilen inkl. Header)
  - Zielgrößen (Schema): `time`, `size`
- **lingeling**
  - Workloads (CSVs): **351**
  - Konfigurationen pro Workload: **100** (Datei hat 101 Zeilen inkl. Header)
  - Zielgrößen (Schema): `conflicts`, `cps`, `reductions`
  - Observed Risiko: Manche Workloads enthalten offenbar **nur Nullwerte** in den Performance-Spalten (z.B. `g2-ACG-15-10p1.csv` zeigt für alle Konfigurationen `0, 0.0, 0`). Andere Workloads haben „normale“ Werte (z.B. `mp1-rubikcube012.csv`).
- **nodejs**
  - Workloads (CSVs): **1932**
  - Konfigurationen pro Workload: **50** (Datei hat 51 Zeilen inkl. Header)
  - Zielgröße (Schema): `ops`
  - Keine explizite `configurationID`-Spalte in den Mess-CSV-Stichproben; Konfigurationen sind durch die Options-Spalten identifizierbar (siehe „Fallstricke“).

### Input-/Workload-Features (für spätere RQ2-Gruppierung/Erklärungen)
Observed im lokalen Snapshot (User-Note): `Coding/Lesoil Arbeit/Measurement Daten/<system>/others/properties.csv`:
- **poppler**: PDF-Merkmale (`pdfsize`, `nbpages`, `imagesize`, `nbimage`, …)
- **lingeling**: Instanz-Größe (`nbOR`, `nbAND`, `nbVAR`, `size`, …)
- **nodejs**: Code-/Strukturmerkmale (`csize`, `#LOCs`, syntaktische Zählwerte wie `for_statement`, `if_statement`, …)

---

## 2) Bewertungskriterien (aus deinem Plan abgeleitet)

### 2.1 Für RQ1 (Workload-Sensitivität von Unsicherheiten)
Für CP/Unsicherheitsmetriken brauchst du **genug Daten pro Workload** (Train/Calib/Test), damit Coverage/Intervallbreite stabil sind.

Heuristik (praktisch):
- \(n=16) pro Workload ist sehr klein für CP (Calib wird winzig).
- \(n=50) ist machbar, aber immer noch begrenzt.
- \(n=100) ist deutlich entspannter und erlaubt robustere Splits/CV-Varianten.

#### Ergänzung aus der Masterarbeit deines Betreuers (FF1: Einfluss der Datenmenge)
Aus `Bachelorarbeit Obsidian/Inhaltliche Notizen/Wie viele Messungen braucht Conformal Prediction.md` (Observed Zusammenfassung) und der Masterarbeitszusammenfassung (Stefan Jahns):
- Entscheidend ist primär die **absolute Stichprobengröße** (nicht „relativ zum Konfigurationsraum“).
- Sehr kleine Datensätze liefern oft **instabile empirische Coverage**.
- Besonders wichtig ist die **Größe des Kalibrierungssets** (je kleiner, desto unzuverlässiger die Quantile/Intervalle).
- Es gibt **keine feste Schwelle** „ab \(n=X) ist CP valide“, aber: zu kleine \(n) sind ein klarer Risikofaktor.

Konsequenz für die Systemwahl in Lesoil:
- `poppler` (16 configs/workload) ist aus CP-Sicht **hoch riskant** (Calib wird extrem klein).
- `nodejs` (50 configs/workload) ist **machbar**, aber erwartbar split-/seed-sensitiv.
- `lingeling` (100 configs/workload) ist am ehesten geeignet, **stabile** CP-Intervalle zu kalibrieren.

### 2.2 Für RQ2 (gezielte Workload-Änderungen)
Wichtig ist, ob du Workloads **metrisch/strukturell** graduell variieren kannst – idealerweise ohne sehr domänenspezifische Toolchains.

Unterschiedliche Wege:
- „Naturales Kontinuum“: viele vorhandene Workloads decken eine Skala ab (z.B. PDF-Seitenzahl).
- „Parametrische Generierung“: Workloads sind aus Parametern ableitbar (z.B. Benchmark-Konfiguration).
- „Synthetisch“: du generierst Workloads (z.B. CNFs) gezielt.

---

## 3) Praktische Sicht: Datenhandling & typische Fallstricke

### 3.1 poppler
**Stärken**
- Sehr viele Workloads (1480).
- Konfigurationsraum extrem klein (16 configs) → Datenhandling simpel.
- Workload-Features (PDF-Merkmale) sind vorhanden (lokaler Snapshot) → sehr gut zum Sortieren/Clustern/„Workload-Gradienten“ auswählen.

**Schwächen (für RQ1/CP kritisch)**
- Nur 16 Konfigurationen pro Workload → CP-Kalibration/Test wird sehr klein und stark split-sensitiv.
- Konfigurationsset ist (Observed) eher „konstruiert/balanced“ als random (siehe `poppler_options.ipynb` im Container-Kontext). Für RQ1 kann das ok sein, reduziert aber die Varianz „über Konfigurationen“.

### 3.2 lingeling
**Stärken**
- 100 Konfigurationen pro Workload → beste Basis der drei Kandidaten für ML + CP.
- Workload-Features (Instanzgröße) sind vorhanden (lokaler Snapshot) → gut für RQ2-Design via Größen-Skala oder Gruppierung.

**Schwächen/Risiken**
- Observed: Es gibt Workloads mit durchgehend 0/0.0/0 in den Performance-Spalten (Interpretation: Timeout/Fehler/„nicht gelöst“; genaue Semantik ist nicht dokumentiert).
  - Das kann Analysen verzerren (RQ1 und RQ2), wenn du nicht sauber filterst/labelst.
  - Praktisch brauchst du einen „Data quality gate“: Workloads ohne sinnvolle Performancewerte ausschließen oder separat behandeln.

### 3.3 nodejs
**Stärken**
- Sehr viele Workloads (1932) → reiches Workload-Spektrum.
- 50 Konfigurationen pro Workload → für CP machbar (aber nicht „komfortabel“).
- Workload-Features sind vorhanden (lokaler Snapshot).
- RQ2-Potenzial: Node.js Benchmarks sind typischerweise parametrisch; im Container-Setup existiert eine `listInputs.txt` (Benchmark-Konfigurationen als Textzeilen). Das deutet an, dass sich Workloads später relativ gut über Parameter verändern lassen (aber das ist ohne Ausführung nur teilweise belegbar).

**Schwächen/Fallstrick**
- In Mess-CSV-Stichproben fehlt eine `configurationID`; Konfigurationsidentität ist über die Options-Spalten zu definieren (oder du führst eine `config_signature` ein).
  - Für reine „pro Workload“-Modelle ist das kein Problem.
  - Für „cross-workload“ Joins/Alignments musst du sauber mit `config_signature` arbeiten.

---

## 4) Theoretische Sicht: Welche Wahl unterstützt RQ1 vs. RQ2 besser?

### 4.1 RQ1 (Workload-Sensitivität von Unsicherheiten)
**Bestes Fundament**: **lingeling**, weil \(n \approx 100\) pro Workload die stabilsten CP-Splits erlaubt.

**Zweitbeste Option**: **nodejs**, weil \(n \approx 50\) pro Workload machbar ist, aber deutlich stärker split-/seed-sensitiv als lingeling.

**Schwächste Option**: **poppler**, weil \(n \approx 16\) pro Workload für CP in der Praxis sehr eng ist (kleine Calib/Test Sets).

#### Einfluss deines geplanten CP-Setups: Localized + CV+
Du planst laut deinem Vorgehen:
- **Localized Conformal Prediction** (lokale/feature-stratifizierte Betrachtung)
- **CV+ (CrossValidation+)** als robuste CP-Variante

Konsequenzen für die Auswahl (Interpretation, aber stark durch Betreuer-Resultate gestützt):
- **Localized CP reduziert die „effektive“ Datenmenge** pro Testpunkt/Region (du kalibrierst mit Nachbarschaften/Clustern/Weights statt dem ganzen Workload-Datensatz).
  - Damit werden kleine \(n) noch problematischer: `poppler` wird praktisch kaum kalibrierbar; `nodejs` wird schnell wacklig; `lingeling` bleibt am ehesten tragfähig.
- **CV+ stabilisiert** Intervalle gegenüber einem einzelnen Split, **ersetzt aber keine Datenmenge**:
  - Bei sehr kleinem \(n) bleiben Fold-spezifische Calib-Sets winzig.
  - Bei mittlerem \(n) (nodejs) ist CV+ hilfreich, aber die Varianz kann weiterhin groß sein.
  - Bei \(n≈100) (lingeling) ist CV+ am sinnvollsten/robustesten.

### 4.2 RQ2 (gezielte Workload-Änderungen)
**poppler**: sehr gut für „Workload-Gradienten“ aus existierenden Daten (z.B. PDFs nach `nbpages`, `pdfsize`, `nbimage` sortieren). Das ist eher „observational RQ2“ (du variierst entlang natürlicher Skalen), nicht zwingend synthetisch.

**nodejs**: vermutlich gut, wenn du später Workloads parametrisch variieren willst (Benchmark-Params), aber dafür müsstest du die Messpipeline erneut ausführen.

**lingeling**: möglich über Instanzgrößen/Properties; synthetische CNF-Generierung wäre denkbar, ist aber ohne zusätzliches Tooling weniger „plug-and-play“.

---

## 5) Empfehlung (begründet) + Vorgehensvorschlag

### Empfehlung für deine Bachelorarbeit (ein System auswählen)
**Wenn RQ1 (Unsicherheitsvergleich über Workloads) dein Hauptfokus ist – und du Localized + CV+ nutzen willst: wähle `lingeling`.**

Begründung (Observed Fakten):
- Beste Datenbasis pro Workload: **100 Konfigurationen**.
- Workload-Features vorhanden (für späteres RQ2-Design).

Wichtige Bedingung:
- Du brauchst einen klaren Umgang mit „Null-Workloads“ (Filter/Timeout-Handling), sonst drohen Artefakte.

**Wenn RQ2 (kontrollierte Workload-Variation) wirklich zentral wird und du stark auf viele Workloads setzt: `nodejs` ist die Alternative** (aber dann musst du Localized/CV+ gegen \(n≈50) pro Workload abwägen).

Begründung:
- Sehr viele Workloads (**1932**), Workload-Features vorhanden.
- Parametrisches Workload-Design wirkt plausibel (Benchmark-Config-Strings), aber ist ohne Ausführung nicht vollständig verifizierbar.

**`poppler` würde ich nur wählen, wenn du bewusst mit extrem kleinem Konfigurationsraum arbeiten willst** (z.B. Fokus auf Workload-Effekte bei quasi-fixem Config-Space) **und** du akzeptierst, dass CP (insb. Localized/CV+) mit \(n=16) pro Workload voraussichtlich sehr instabil wird. Für CP-basierte Unsicherheitsanalysen ist es daher der riskanteste Kandidat.

### Praktischer Fahrplan (phased)
- **Phase 1 (Start, existierende Messungen)**:
  - Kandidat `lingeling` oder `nodejs` (abhängig von RQ1 vs RQ2 Priorität).
  - Früh einen Data-Quality-Check definieren (insb. lingeling: Null-Workloads).
- **Phase 2 (RQ2 optional, mit vorhandenen Workload-Features)**:
  - Wähle Workload-Subsets entlang einer Skala:
    - poppler: `nbpages`/`pdfsize`
    - lingeling: `nbVAR`/`size`
    - nodejs: `#LOCs`/`csize`/AST-counts
- **Phase 3 (eigene Messungen)**:
  - Da Workloads in deinem Snapshot vorliegen, kannst du (falls nötig) später Neumessungen kontrollierter durchführen.

---

## 6) Open Questions / Risiken
- **lingeling Nullwerte**: Sind das Timeouts? Abbrüche? „UNSAT/SAT“-Encoding? (Das muss vor Modellierung klar entschieden werden.)
- **nodejs Workload-Semantik**: Entspricht jede `*.csv` einer Benchmark-Konfiguration aus `listInputs.txt` (Container-Kontext) und ist die Parameter-Variation “einfach genug” für RQ2?
- **Zielvariable**: Welche Performance-Metrik nutzt du final (poppler: `time` vs `size`; lingeling: `conflicts` vs `cps` vs `reductions`)? (Für UQ ist eine klare, stabile Zielvariable wichtig.)
- **Localized CP Design**: Wie definierst du „Lokalität“ (über Workload-Features? über Konfigurationsfeatures? über Cluster)? Das beeinflusst die effektive Kalibrierungsmenge und damit Interval-Stabilität.
- **CV+ Parameter**: Wie viele Folds sind bei \(n=50) bzw. \(n=100) pro Workload sinnvoll, ohne dass Calib-Sets zu klein werden?

## Provenance
- Datenbasis: `Coding/input_sensitivity/data/poppler|lingeling|nodejs/`
- Workload-Properties (lokaler Snapshot): `Coding/Lesoil Arbeit/Measurement Daten/*/others/properties.csv`
- Plan-Kontext: `Bachelorarbeit Obsidian/Überarbeiteter Plan.md`
- Betreuer-Kontext:
  - `Bachelorarbeit Obsidian/Inhaltliche Notizen/Wie viele Messungen braucht Conformal Prediction.md`
  - `Bachelorarbeit Obsidian/Paper Zusammenfassungen/Masterarbeit Stefan Jahns - Quantifizierung von Unsicherheit in Vorhersagen nicht-funktionalerEigenschaften konfigurierbarerSoftwaresysteme mitConformal-Prediction.md`
- Documentation generated: 2026-01-19

