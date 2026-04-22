## Struktur des Artefakts (`LCP-main`)

Das Artefakt ist ein **R-Package** namens `LCP`, das einen Kernalgorithmus in **C++ (Rcpp + Armadillo)** implementiert und eine **R6-basierte R-API** bereitstellt.

### Grobe Ordner-/Dateiübersicht

```text
LCP-main/
  README.md
  DESCRIPTION
  NAMESPACE
  R/
    LCP.R
    LCPhelpers.R
    RcppExports.R
  src/
    LCPcpp.cpp
    RcppExports.cpp
    inits.c
    Makevars
  man/
    examples/
      example1.R
      example2.R
    sim_data_generator_1D_example1.Rd
    sim_data_generator_1D_example2.Rd
```

### Rollen der wichtigsten Dateien

- **`README.md`**: sehr kurze „Install/Examples“-Notiz; verweist auf Beispielskripte und externe Experiment-Repos.
- **`DESCRIPTION`**: R-Package-Metadaten (Name, Imports, LinkingTo). Relevante Dependencies: `Rcpp`, `RcppArmadillo`.
- **`NAMESPACE`**: Export-Regeln; das Paket exportiert Funktionen per `exportPattern("^[[:alpha:]]+")`.

### R-Schicht (`R/`)

- **`R/LCP.R`**: Zentrale R-API:
  - Hilfsfunktionen wie `LCP_alpha()`
  - Auto-Tuning von `h` (`autoTune_distance()`)
  - Wrapper-Funktion `LCP_construction_path()` als einheitlicher Entry-Point für „distance“ vs. „neighbor“
  - **R6-Klasse `LCPmodule`** als Haupt-Interface für Nutzer (Setup → Precompute → Inferenz).
- **`R/LCPhelpers.R`**: Hilfsfunktionen (Distanzfunktion, Default-Distanzkonstruktion, Simulatoren für Beispiele).
- **`R/RcppExports.R`**: automatisch generierte R-Wrapper (`.Call`) für die C++-Exports aus `src/`.

### Native Schicht (`src/`)

- **`src/LCPcpp.cpp`**: Implementiert die Kernoperationen in C++/Armadillo:
  - `id_low_search()` (Tie-Handling/Lower-Index)
  - `q_low_compute()` (Vorberechnung für die Pfadkonstruktion)
  - `LCP_construction_path_distance()` (Hauptalgorithmus: berechnet lokal gewichtete CDF-Werte über Kandidaten `V`)
  - `LCP_construction_distance_loop()` (Hilfsroutine für Auto-Tuning; führt die Pfadkonstruktion iterativ aus)
- **`src/RcppExports.cpp`**: automatisch generierte C++-Wrapper für `.Call`.
- **`src/inits.c`**: Registrierung der `.Call`-Routinen (R-Init).
- **`src/Makevars`**: Compiler-Flags (u.a. `CXX_STD = CXX11`, OpenMP-Flags).

### Beispiele & „man“-Dokumentation (`man/`)

- **`man/examples/example1.R`**: minimales End-to-End Beispiel mit **fixem** Bandwidth-Parameter `h`.
- **`man/examples/example2.R`**: Beispiel mit **Auto-Tuning** von `h` über ein Grid.
- **`man/sim_data_generator_1D_example*.Rd`**: automatisch generierte Hilfe-Seiten für die Simulatorfunktionen aus `R/LCPhelpers.R`.

### Entry-Points im Sinne von „Wie nutzt man das Paket?“

1. **(Nutzerseitig)** `LCPmodule` instanziieren und Precomputations ausführen.
2. **(Algorithmisch)** C++ Funktion `LCP_construction_path_distance()` liefert pro Testpunkt lokal gewichtete CDF-Werte (Matrix `alphas`), daraus wird ein lokales Quantil/Schwellwert \(\delta(x)\) bestimmt.
3. **(Beispiele)** zeigen die Datenaufbereitung (Distanzen, Sortierung nach Scores, Konstruktion der Prediction-Intervals).

Details zu Datenfluss und Reimplementierungs-Checkliste:
- [`algorithm.md`](algorithm.md)
- [`examples.md`](examples.md)

