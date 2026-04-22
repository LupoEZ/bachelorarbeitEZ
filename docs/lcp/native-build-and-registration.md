## Native Build & Registration (Rcpp, Makevars, NAMESPACE)

Dieses Kapitel erklärt, wie die nativen C++ Funktionen in das R-Package eingebunden sind.
Das ist wichtig, wenn man den Algorithmus in einer anderen Sprache nachbaut, weil es zeigt, **welche** Funktionen den Kern bilden und **wie** sie aus R aufgerufen werden.

---

### Package-Interface: `DESCRIPTION` und `NAMESPACE`

#### `DESCRIPTION`

Relevante Zeilen:

```1:12:Coding/LCP-main/DESCRIPTION
Package: LCP
...
Imports: Rcpp (>= 1.0.7), Rcpp 
LinkingTo: Rcpp, RcppArmadillo
```

**Observed**:
- `LinkingTo: RcppArmadillo` → der Kern nutzt Armadillo (siehe `src/LCPcpp.cpp`).
- `License` ist nicht ausgefüllt („What license is it under?“) → Open Question.

#### `NAMESPACE`

```1:3:Coding/LCP-main/NAMESPACE
useDynLib(LCP, .registration=TRUE)
importFrom(Rcpp, evalCpp)
exportPattern("^[[:alpha:]]+")
```

**Observed**:
- `useDynLib(LCP, .registration=TRUE)` erwartet, dass native Symbole per `R_init_LCP` registriert werden (siehe `src/inits.c`).
- `exportPattern("^[[:alpha:]]+")` exportiert alle „alphabetischen“ Namen; damit sind z.B. `LCPmodule`, `LCP_alpha`, `sim_data_generator_...` für Nutzer verfügbar.

---

### Compiler/Linker: `src/Makevars`

```11:14:Coding/LCP-main/src/Makevars
CXX_STD = CXX11

PKG_CXXFLAGS = $(SHLIB_OPENMP_CXXFLAGS) 
PKG_LIBS = $(SHLIB_OPENMP_CXXFLAGS) $(LAPACK_LIBS) $(BLAS_LIBS) $(FLIBS)
```

**Observed**:
- C++11 wird erzwungen.
- OpenMP Flags werden genutzt (zumindest vorgesehen); Armadillo kann OpenMP nutzen, je nach Build-Umgebung.

---

### Rcpp Export-Wrapper: `src/RcppExports.cpp`

Diese Datei ist automatisch generiert und stellt C-ABI Funktionen bereit, die R via `.Call(...)` aufruft.

**Code-Referenz**: `src/RcppExports.cpp` Zeilen 14–65

Beispiel: Wrapper für `id_low_search`:

```14:24:Coding/LCP-main/src/RcppExports.cpp
// id_low_search
arma::vec id_low_search(arma::vec& V);
RcppExport SEXP _LCP_id_low_search(SEXP VSEXP) {
BEGIN_RCPP
    Rcpp::RObject rcpp_result_gen;
    Rcpp::RNGScope rcpp_rngScope_gen;
    Rcpp::traits::input_parameter< arma::vec& >::type V(VSEXP);
    rcpp_result_gen = Rcpp::wrap(id_low_search(V));
    return rcpp_result_gen;
END_RCPP
}
```

**Observed**:
- Die Wrapper-Namen folgen dem Pattern `_LCP_<funktion>`.
- `Rcpp::RNGScope` wird gesetzt (R-RNG-Scope korrekt für C++ Code).

---

### Registrierung der `.Call`-Symbole: `src/inits.c`

Diese Datei registriert die `_LCP_*` Wrapper-Funktionen bei Paket-Load.

**Code-Referenz**: `src/inits.c` Zeilen 10–28

```16:21:Coding/LCP-main/src/inits.c
static const R_CallMethodDef CallEntries[] = {
    {"_LCP_id_low_search",                  (DL_FUNC) &_LCP_id_low_search,                  1},
    {"_LCP_LCP_construction_distance_loop", (DL_FUNC) &_LCP_LCP_construction_distance_loop, 3},
    {"_LCP_LCP_construction_path_distance", (DL_FUNC) &_LCP_LCP_construction_path_distance, 6},
    {"_LCP_q_low_compute",                  (DL_FUNC) &_LCP_q_low_compute,                  2},
    {NULL, NULL, 0}
};
```

Und im Init:

```24:28:Coding/LCP-main/src/inits.c
void R_init_LCP(DllInfo *dll)
{
    R_registerRoutines(dll, NULL, CallEntries, NULL, NULL);
    R_useDynamicSymbols(dll, FALSE);
}
```

**Observed**:
- `.registration=TRUE` aus `NAMESPACE` wird erfüllt: nur registrierte Symbole sind verfügbar.
- `R_useDynamicSymbols(dll, FALSE)` sperrt nicht-registrierte dynamische Symbole (Best Practice).

---

### R-seitige `.Call` Wrapper: `R/RcppExports.R`

R ruft diese registrierten Symbole auf, z.B.:

```4:14:Coding/LCP-main/R/RcppExports.R
id_low_search <- function(V) {
    .Call(`_LCP_id_low_search`, V)
}
...
LCP_construction_path_distance <- function(V, id_low, q_low, qn, Hnew, HnewT) {
    .Call(`_LCP_LCP_construction_path_distance`, V, id_low, q_low, qn, Hnew, HnewT)
}
```

---

## Was ist für eine Neuimplementierung relevant?

- Der **Algorithmus-Kern** ist vollständig in `src/LCPcpp.cpp` enthalten.
- Die nativen Schnittstellen zeigen, welche Funktionen „API-stabil“ gedacht sind:
  - `id_low_search`, `q_low_compute`
  - `LCP_construction_path_distance`
  - `LCP_construction_distance_loop` (Auto-Tuning)
- Die R-Schicht (`R/LCP.R`) orchestriert Sortierung, Exponential-Transformation (`exp(-d/h)`), und Quantil-Extraktion (`LCP_alpha`).

