## LCP (Localized Conformal Prediction) – Dokumentation des Code-Artefakts

Diese Dokumentation erklärt das Code-Artefakt in `Coding/LCP-main/` (R-Package mit Rcpp/C++) Schritt für Schritt.
Ziel ist eine **implementierungsorientierte Beschreibung**: Ein unabhängiger Software-Entwickler soll den Algorithmus anhand dieser Doku in einer beliebigen Programmiersprache nachbauen können.

Die Doku basiert **ausschließlich auf beobachtbarem Repo-Inhalt** (Code + Artefaktdateien) und verweist bei Theorie/Beweisen auf das Paper (siehe „Provenance“).

### Quickstart (Lesereihenfolge)

- **Algorithmus und Datenfluss**: [`algorithm.md`](algorithm.md), [`data-and-results.md`](data-and-results.md)
- **R-API (öffentliche Oberfläche)**: [`r-lcp.md`](r-lcp.md), [`r-helpers.md`](r-helpers.md), [`r-rcpp-exports.md`](r-rcpp-exports.md)
- **C++-Kern (entscheidend für Reimplementierung)**: [`cpp-core.md`](cpp-core.md)
- **Beispiele + erwartetes Verhalten**: [`examples.md`](examples.md)
- **Verifikation einer Neuimplementierung**: [`verification-tests.md`](verification-tests.md)

### Dokument-Index

- [`structure.md`](structure.md): Artefaktstruktur, Entry-Points, Rollen der Dateien
- [`run-and-reproduce.md`](run-and-reproduce.md): Installation/Build-Annahmen (soweit im Artefakt sichtbar)
- [`data-and-results.md`](data-and-results.md): Inputs/Outputs, Datenstrukturen, Artefakte
- [`algorithm.md`](algorithm.md): Sprachunabhängige Algorithmus-Spezifikation (aus Code abgeleitet)
- [`r-lcp.md`](r-lcp.md): Detaillierte Erklärung von `R/LCP.R` (inkl. `LCPmodule` R6-Klasse)
- [`r-helpers.md`](r-helpers.md): Detaillierte Erklärung von `R/LCPhelpers.R`
- [`r-rcpp-exports.md`](r-rcpp-exports.md): R-Wrapper für C++ Funktionen (`R/RcppExports.R`)
- [`cpp-core.md`](cpp-core.md): Detaillierte Erklärung von `src/LCPcpp.cpp` (C++/Armadillo Kern)
- [`native-build-and-registration.md`](native-build-and-registration.md): Registrierung/Build (`src/Makevars`, `src/inits.c`, `src/RcppExports.cpp`)
- [`examples.md`](examples.md): Walkthrough der Beispielskripte in `man/examples/`
- [`verification-tests.md`](verification-tests.md): Testideen zur Verifikation einer Neuimplementierung
- [`coverage.md`](coverage.md): Was wurde gelesen/abgedeckt; Open Questions

### TL;DR: Was implementiert das Artefakt?

- **Problem**: Conformal Prediction liefert typischerweise **marginale** Coverage-Garantien. In heterogenen Feature-Räumen sind global uniforme Intervalle oft ineffizient.
- **LCP-Idee**: Verwende eine **Localizer-Funktion** (Distanz-/Nachbarschaftsbasiert), um Konformitäts-Scores **lokal** zu gewichten, und kalibriere dabei so, dass die (marginale) CP-Garantie erhalten bleibt.
- **Implementierungs-Kern**: Das Artefakt berechnet für jeden Testpunkt eine lokal gewichtete CDF/Quantil-Schwelle über Kandidaten-Scores \(V\) (inkl. mathematischer Korrektur, nicht nur „weighted quantile“).

### Wichtige Begriffe (wie im Code)

- **`V`**: (sortierte) Nonconformity-Scores/Residual-Magnituden; im Code stets um `Inf` erweitert.
- **`H`**: Localizer-Matrix über Kalibrationspunkte (entweder Distanzmatrix oder bereits Gewichte).
- **`h`**: Lokalisierungsparameter (Bandwidth oder Nachbarschaftsgröße, abhängig von `type`).
- **`Hnew`, `HnewT`**: Localizer zwischen Test- und Kalibrationspunkten (typisch `m×n0` und `n0×m`).
- **`alphas`/`Smat`**: lokal berechnete CDF-Werte über Kandidaten `V` (pro Testpunkt).
- **`band_V`**: resultierende Score-Schwelle \(\delta(x)\) pro Testpunkt (z.B. Intervallhalbbreite bei \(|y-\hat\mu(x)|\)).

### Hinweise / Auffälligkeiten (Observed)

- Einige Funktionen in `R/LCPhelpers.R` wirken **nicht lauffähig** (mehrere Tippfehler in `train_test_split`). Die Kernpfade der Beispiele nutzen diese Funktion nicht; Details in [`r-helpers.md`](r-helpers.md).
- Der `type="neighbor"` Pfad in `R/LCP.R` referenziert Boundary-Informationen (`size_boundary`), die im Artefakt nicht vollständig initialisiert werden. Details in [`r-lcp.md`](r-lcp.md) und [`coverage.md`](coverage.md).

### Provenance

- **Artifact path**: `Coding/LCP-main/`
- **Paper summary (Obsidian)**: `Bachelorarbeit Obsidian/Paper Zusammenfassungen/Localized conformal prediction - a generalized inference framework for conformal prediction.md`
- **Documentation generated**: 2026-02-06

