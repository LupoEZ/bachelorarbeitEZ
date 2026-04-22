## Datei: `LCP-main/R/RcppExports.R` (R ↔ C++ Bridge)

Diese Datei ist **automatisch generiert** (`Rcpp::compileAttributes()`) und stellt R-Funktionen bereit, die via `.Call(...)` die nativen C++-Routinen aufrufen.

**Code-Referenz**: `R/RcppExports.R` Zeilen 1–20

---

### Überblick: Exportierte native Funktionen

Die Datei stellt vier Funktionen bereit:

1. `id_low_search(V)`
2. `q_low_compute(id_low, Qcumsum)`
3. `LCP_construction_path_distance(V, id_low, q_low, qn, Hnew, HnewT)`
4. `LCP_construction_distance_loop(V, Qcumsum, H)`

Jede Funktion ist ein dünner Wrapper um einen `_LCP_*` Symbolnamen, der in `src/inits.c` registriert wird.

---

### `id_low_search(V)`

**Zweck**: Berechnet `id_low` (Tie-Handling) für einen sortierten, `Inf`-erweiterten Score-Vektor.

**R-Code-Referenz**: `R/RcppExports.R` Zeilen 4–6  
**C++-Referenz**: `src/LCPcpp.cpp` Zeilen 13–24

Pseudocode (R-Wrapper):

```text
function id_low_search(V):
    return .Call("_LCP_id_low_search", V)
```

---

### `q_low_compute(id_low, Qcumsum)`

**Zweck**: Extrahiert für jede Zeile \(i\) aus einer kumulativen Gewichts-Matrix `Qcumsum` den Wert an Position `id_low[i]`.

**R-Code-Referenz**: `R/RcppExports.R` Zeilen 8–10  
**C++-Referenz**: `src/LCPcpp.cpp` Zeilen 27–36

Pseudocode:

```text
function q_low_compute(id_low, Qcumsum):
    return .Call("_LCP_q_low_compute", id_low, Qcumsum)
```

---

### `LCP_construction_path_distance(V, id_low, q_low, qn, Hnew, HnewT)`

**Zweck**: Kernalgorithmus (distance-Formulierung), berechnet `alphas` (CDF-artige Kurven) für m Testpunkte.

**R-Code-Referenz**: `R/RcppExports.R` Zeilen 12–14  
**C++-Referenz**: `src/LCPcpp.cpp` Zeilen 44–159  
**Algorithmus-Erklärung**: [`algorithm.md`](algorithm.md), [`cpp-core.md`](cpp-core.md)

Pseudocode:

```text
function LCP_construction_path_distance(V, id_low, q_low, qn, Hnew, HnewT):
    return .Call("_LCP_LCP_construction_path_distance", V, id_low, q_low, qn, Hnew, HnewT)
```

**Output-Shape (Observed)**:
- Rückgabe ist eine R-`list` mit Elementen:
  - `alphas`: Matrix \(m \times (n_0+1)\)
  - `vs`: `V` (durch C++ zurückgereicht)

---

### `LCP_construction_distance_loop(V, Qcumsum, H)`

**Zweck**: Hilfsroutine, die für jedes Trainingselement einmal „leave-one-out“ die Pfadkonstruktion ausführt.
Wird im Auto-Tuning (`autoTune_distance`) genutzt.

**R-Code-Referenz**: `R/RcppExports.R` Zeilen 16–18  
**C++-Referenz**: `src/LCPcpp.cpp` Zeilen 162–201  
**Aufruf in R**: `R/LCP.R` Zeile 66

Pseudocode:

```text
function LCP_construction_distance_loop(V, Qcumsum, H):
    return .Call("_LCP_LCP_construction_distance_loop", V, Qcumsum, H)
```

---

## Wie werden die Symbole gefunden? (Registration)

Die tatsächlichen `_LCP_*` Symbolnamen werden in `src/inits.c` registriert.
Siehe [`native-build-and-registration.md`](native-build-and-registration.md).

