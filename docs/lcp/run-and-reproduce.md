## Setup, Installation und Reproduzierbarkeit (Observed)

Dieses Kapitel dokumentiert nur, was im Artefakt `Coding/LCP-main/` erkennbar ist (keine Ausführung/keine zusätzlichen Annahmen).

### Installation

In `LCP-main/README.md` wird die Installation aus GitHub beschrieben:

```1:6:Coding/LCP-main/README.md
## Installation

install_github("LeyingGuan/LCP")
```

**Observed (implizit)**:
- `install_github()` ist typischerweise Teil von `devtools` oder `remotes` (im Artefakt selbst nicht explizit genannt).

### Abhängigkeiten (Package-Metadaten)

Aus `DESCRIPTION`:

```1:13:Coding/LCP-main/DESCRIPTION
Package: LCP
Type: Package
Title: Localized conformal prediction.
Version: 1.0
Date: 2021-10-13
Author: Leying Guan
Maintainer: Leying Guan <leying.guan@yale.edu>
Description: Implementation of localized conformal prediction.
License: What license is it under?
Imports: Rcpp (>= 1.0.7), Rcpp 
LinkingTo: Rcpp, RcppArmadillo
RoxygenNote: 7.1.1
```

**Observed**:
- Rcpp/RcppArmadillo werden genutzt, da der Kernalgorithmus in C++ implementiert ist.
- Die License-Zeile ist im Artefakt **nicht ausgefüllt** („What license is it under?“) → siehe `coverage.md`/Open Questions.

**Auffälligkeit (Observed)**:
- `R/LCP.R` nutzt `library(R6)` (und definiert eine `R6Class`), aber `R6` taucht in `DESCRIPTION` nicht als Import auf.

### Build/Compiler-Annahmen (Native Code)

`src/Makevars` setzt C++11 und bindet OpenMP-Flags ein:

```11:14:Coding/LCP-main/src/Makevars
CXX_STD = CXX11

PKG_CXXFLAGS = $(SHLIB_OPENMP_CXXFLAGS) 
PKG_LIBS = $(SHLIB_OPENMP_CXXFLAGS) $(LAPACK_LIBS) $(BLAS_LIBS) $(FLIBS)
```

**Implikation (Inferred, aber direkt aus Datei ableitbar)**:
- Installation erfordert eine funktionierende Toolchain zum Kompilieren von Rcpp/C++ Code.
  - Unter Windows z.B. Rtools; unter Linux/macOS System-Compiler.

### Ausführung der Beispiele

`README.md` verweist auf Beispielskripte unter `man/examples/`:

```8:13:Coding/LCP-main/README.md
## Performing LCP construction
You can find two examples using LCP under man/examples.

1. Example 1 performs LCP with user-specified h.
2. Example 2 performs LCP with auto-tuned h. 
```

Praktisch bedeutet das (Observed/Inferred):
- Die Dateien `man/examples/example1.R` und `man/examples/example2.R` können in einer R-Session gesourced werden.
- Sie erwarten, dass die exportierten Funktionen (`sim_data_generator_*`, `LCPmodule`, Rcpp-Exports) verfügbar sind (d.h. Paket installiert/geladen).

### Reproduzierbarkeit / Randomness (Observed)

- **Beispiele** setzen explizit Seeds (`set.seed(2021)`):
  - `man/examples/example1.R` und `example2.R` (Details in `examples.md`).
- **Nachbarschafts-Localizer** (`type="neighbor"`) nutzt Randomisierung bei Ties (`ties.method = "random"`) und `rbinom(...)` in Boundary-Handling.
- **Auto-Tuning** (`autoTune_distance`) nutzt `sample(...)` in Schleifen (Bootstrap/Resampling-artig). Ohne gesetzten Seed ist das nicht deterministisch.

### Common Failure Modes (Observed)

- Unklare/fehlende Abhängigkeiten im `DESCRIPTION` (z.B. `R6`) können Installationsprobleme verursachen.
- Der `type="neighbor"` Pfad wirkt im Artefakt unvollständig initialisiert (Boundary-Infos) → siehe `r-lcp.md`.

