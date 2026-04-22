## Verifikation einer Neuimplementierung (Testideen)

Dieses Kapitel beschreibt Tests, mit denen ein unabhängiger Entwickler eine Neuimplementierung von LCP (basierend auf diesem Artefakt) verifizieren kann.
Der Fokus liegt auf **Korrektheit** (numerische Übereinstimmung mit dem Artefakt) und **robusten Invarianten** (Property-Tests).

Wichtige Vorbedingung (aus Code abgeleitet): `V` und alle Localizer-Matrizen müssen **konsistent sortiert/permutiert** sein.
Siehe [`algorithm.md`](algorithm.md) und Beispielskripte.

---

## 1) Unit-Tests: kleine Bausteine

### 1.1 `id_low_search`

**Was testen?**
- Tie-Handling: bei identischen `V`-Werten muss `id_low` konstant bleiben.
- Verhalten am Anfang: kleinster Wert → `id_low=-1`.
- `Inf` am Ende: `id_low[last]` sollte (typisch) `n0-1` sein, wenn alle finite Werte < Inf sind.

**Code-Referenz**:
- C++: `src/LCPcpp.cpp` Zeilen 13–24
- R-Wrapper: `R/RcppExports.R` Zeilen 4–6

**Beispiel-Testfall (konzeptionell)**:
- Input: `V_plus = [0.1, 0.1, 0.5, 0.5, 1.0, Inf]`
- Erwartung (0-basiert): `id_low = [-1, -1, 1, 1, 3, 4]`

### 1.2 `q_low_compute`

**Was testen?**
- Für `id_low[i] < 0` muss `q_low[i]=0` sein.
- Sonst exakt `Qcumsum[i, id_low[i]]`.

**Code-Referenz**:
- C++: `src/LCPcpp.cpp` Zeilen 27–36

### 1.3 `LCP_alpha` (Quantil-Extraktion)

**Was testen?**
- Vektor-Fall vs Matrix-Fall.
- Randfall „keine Werte < target“ → `Inf`.
- Konsistenz: wenn `alphas` strikt steigt, ist `LCP_alpha` ein Quantil-Selector.

**Code-Referenz**:
- `R/LCP.R` Zeilen 2–33

---

## 2) Core-Korrektheit: `LCP_construction_path_distance`

### 2.1 Golden-Tests gegen das Artefakt (empfohlen)

**Idee**: Nutze das R-Package (oder direkt die C++-Exports via `.Call`) als **Oracle**.

**Vorgehen**:
1. Erzeuge kleine, deterministische Inputs:
   - `V` (sortiert), `V_plus = c(V, Inf)`
   - `H` (Gewichte zwischen Kalibrationspunkten) oder `D` (Distanzen) + `h`
   - `Hnew`, `HnewT` (Gewichte) oder `Dnew`/`DnewT` + `h`
2. Rufe im Artefakt `LCP_construction_path_distance(...)` auf.
3. Vergleiche `alphas` und/oder `delta` aus deiner Neuimplementierung:
   - `alphas` elementweise innerhalb Toleranz (z.B. `1e-12` für Double)
   - `delta` (Quantil) innerhalb Toleranz

**Code-Referenz**:
- C++ Kern: `src/LCPcpp.cpp` Zeilen 44–159
- R-Wrapper: `R/RcppExports.R` Zeilen 12–14

**Warum klein?**
- Der Algorithmus ist komplex (Zähllogik über drei Mengen). Kleine Fälle sind leichter zu debuggen.

### 2.2 Referenz-Implementierung als Test-Orakel (ohne R)

Wenn kein R-Oracle genutzt werden kann, ist eine robuste Strategie:
- Implementiere zuerst eine **direkte, nicht-optimierte** Version nach dem Pseudocode in [`algorithm.md`](algorithm.md).
- Implementiere anschließend die optimierte/produktive Version.
- Test: Beide müssen auf vielen zufälligen kleinen Instanzen identische Ergebnisse liefern.

Damit isolierst du Fehler in:
- Sortierung/Permutation
- Tie-Handling (`id_low`)
- Zähllogik (`A1/A2/A3`)
- Normalisierung (`qn_new + 1`)

---

## 3) Property-Tests (Invarianten)

### 3.1 Wertebereich

Für jedes Testbeispiel und jedes `k` gilt:
- `0 <= alphas[t,k] <= 1`

Begründung (Observed): `alphas` wird als Zählwert geteilt durch `(n0+1)` gebildet.

**Code-Referenz**:
- `src/LCPcpp.cpp` Zeilen 154–155

### 3.2 Monotonie in `k` (praktisch sehr hilfreich)

In den meisten „CDF-artigen“ Konstruktionen erwartet man:
- `alphas[t,k]` ist nicht fallend in `k` (wenn `V_plus` sortiert ist).

Der Code läuft `k` monoton hoch und zählt Elemente, die Schwellen unterschreiten → das spricht für Monotonie.
Wenn eine Neuimplementierung stark nicht-monoton ist, ist das ein Debug-Signal (z.B. Sortierung kaputt).

**Hinweis**: Formal ist das eine erwartete Eigenschaft, aber aus dem Artefakt nicht als explizite Assertion ersichtlich.

### 3.3 Sortierungs-Regressionstest

Test, dass falsche Sortierung falsche Ergebnisse produziert (oder eine explizite Assertion in der Neuimplementierung triggert):
- Erzeuge `V` und permutiere es zufällig ohne `H` entsprechend zu permutieren.
- Die Neuimplementierung sollte das entweder:
  - als Precondition violation erkennen, oder
  - nachweisbar andere Outputs liefern als der korrekt sortierte Fall.

---

## 4) End-to-End-Tests (Integration)

### 4.1 Beispiel 1 replizieren (Plot nicht notwendig)

Nutze die Daten/Parameter aus `man/examples/example1.R` und verifiziere numerisch:
- `deltaLCP` aus Neuimplementierung ≈ `myLCR$band_V` aus Artefakt
- `deltaCP` Baseline ist das \(1-\alpha\) Quantil von `eps`

**Code-Referenz**:
- Beispiel 1: `man/examples/example1.R` Zeilen 1–42

### 4.2 Beispiel 2 replizieren (Auto-Tuning)

Verifiziere:
- `auto_ret$h` liegt in `hs` oder ist `NA`
- Nach Setzen von `h` und erneuter Precompute liefern beide Implementierungen gleiche `deltaLCP`

**Code-Referenz**:
- Beispiel 2: `man/examples/example2.R` Zeilen 26–44

---

## 5) Tests für Auto-Tuning (`autoTune_distance`)

**Was testen?**
- Output-Form:
  - `Ts` hat Dimension `length(hs) × 3`
  - `h` ist `NA` oder Element aus `hs`
- Determinismus:
  - bei fixem Seed muss `h` reproduzierbar sein (sofern Resampling die einzige Randomness ist)

**Code-Referenz**:
- `R/LCP.R` `autoTune_distance`: Zeilen 36–139

---

## 6) Scope / Nicht-testbar aus Artefakt heraus

- `type="neighbor"`: Der Pfad nutzt Boundary-Informationen (`size_boundary`), die im Artefakt nicht vollständig konsistent initialisiert werden.
  - Eine Neuimplementierung kann diesen Modus implementieren, aber die exakte Referenzsemantik ist in diesem Artefakt nicht vollständig spezifiziert.
  - Siehe Hinweise in [`r-lcp.md`](r-lcp.md) und [`coverage.md`](coverage.md).

