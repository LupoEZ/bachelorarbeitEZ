## Coverage / Traceability

Dieses Dokument beschreibt transparent, welche Teile des Artefakts für die Dokumentation tatsächlich gelesen wurden und welche Punkte im Artefakt unklar/inkonsistent sind.

### Inspected in full (Observed)

**Artefakt `Coding/LCP-main/`:**

- `README.md`
- `DESCRIPTION`
- `NAMESPACE`
- `R/LCP.R`
- `R/LCPhelpers.R`
- `R/RcppExports.R`
- `src/LCPcpp.cpp`
- `src/RcppExports.cpp`
- `src/inits.c`
- `src/Makevars`
- `man/examples/example1.R`
- `man/examples/example2.R`
- `man/sim_data_generator_1D_example1.Rd`
- `man/sim_data_generator_1D_example2.Rd`

**Zusätzlicher Kontext (Obsidian, nicht Teil des Artefakts):**

- `Bachelorarbeit Obsidian/Paper Zusammenfassungen/Localized conformal prediction - a generalized inference framework for conformal prediction.md`

### Skimmed / Excluded

- **Skimmed**: keine (Artefakt ist klein genug).
- **Excluded**: keine (außer: externe Repos, auf die `README.md` verweist; wurden nicht untersucht).

### Nicht ausgeführt (wichtig)

- Es wurden **keine** R-Skripte/Builds ausgeführt und keine numerischen Ergebnisse erzeugt.
- Aussagen über Verhalten basieren auf Code-Inspektion und Beispielskripten („Observed“).

---

## Observed vs. Inferred (Prinzip)

- **Observed**: Direkt aus Quelltext/Dateien abgelesen (Funktionen, Parameter, Schleifen, Rückgabewerte).
- **Inferred**: Interpretation, wofür eine Struktur typischerweise steht (z.B. „CDF-artig“) oder welche Nutzung in einer Regression üblich wäre.

In den Doku-Dateien sind solche Interpretationen als „Inferred“ oder durch Formulierungen wie „typischerweise“ gekennzeichnet.

---

## Open Questions / Inkonsistenzen im Artefakt (Observed)

### 1) Lizenzangabe unklar

In `DESCRIPTION` steht:

```9:9:Coding/LCP-main/DESCRIPTION
License: What license is it under?
```

→ Im Artefakt ist keine klare Lizenzinformation enthalten.

### 2) `neighbor`-Localizer wirkt unvollständig

- `LCP_construction_path` nutzt `size_boundary` (Zeile 169 in `R/LCP.R`), aber im Artefakt ist keine vollständige Initialisierung/Berechnung sichtbar.
- In `LCPmodule$cumsum_unnormalized` wird `rank` mit `ties_method` (underscore) aufgerufen (Zeile 262), was wie ein Tippfehler wirkt.

Konsequenz: Für eine Neuimplementierung ist der `distance`-Pfad der belastbare Kern.

### 3) `train_test_split` ist in der vorliegenden Form fehlerhaft

Mehrere Tippfehler/Variablennamen (siehe `r-helpers.md`) deuten darauf hin, dass die Funktion ohne Fix nicht läuft.

### 4) Dependency-Hinweise nicht vollständig konsistent

- `R/LCP.R` nutzt `library(R6)`, aber `DESCRIPTION` importiert `R6` nicht explizit.
- Roxygen-Kommentar in `R/LCP.R` referenziert `@useDynLib LCPcpp`, während `NAMESPACE` `useDynLib(LCP, ...)` nutzt (vermutlich ein Kommentar-Relikt).

