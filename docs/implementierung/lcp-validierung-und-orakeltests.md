# LCP-Validierung (Agent-Code) über Orakeltests

## Motivation / Problem

Für Guan’s *Localized Conformal Prediction* (LCP) existiert in diesem Projekt bereits eine Python-Implementierung.
Diese wurde (teilweise) von einem anderen Agent erzeugt. Ohne tiefes Python-/R-/C++-Know-how ist es schwer, die Korrektheit rein durch Code-Review sicher zu beurteilen.

**Ziel dieser Notiz**: Eine Verifikationsstrategie festhalten, die ohne „Expertenwissen“ auskommt, indem sie eine **ausführbare Referenz** (das R-Package `Coding/LCP-main/`) als **Orakel** verwendet.

Kontext:
- Core-LCP Referenzartefakt (R + Rcpp/C++): `Coding/LCP-main/`
- Paper-Experimente (zusätzliche, schwere Dependencies): `Coding/LCPexperiments-main/`
- Python-Implementierung: `BachelorarbeitEZ/code/uq/lcp.py`

## Kernidee: Nicht raten, sondern testen

Statt inhaltlich „zu glauben“, dass Python und R dasselbe tun, wird die Python-Implementierung durch **Golden-Tests** geprüft:

- Gleiche Eingaben → beide Implementierungen laufen → Outputs werden numerisch verglichen.
- Wenn die Outputs über mehrere Testfälle übereinstimmen, ist das ein starker Hinweis auf Korrektheit.

Diese Strategie funktioniert auch dann, wenn man weder R noch C++ lesen kann.

## Stufenplan zur Validierung

### Stufe 1 — Unit- und Property-Tests (nur Python)

Ziel: Off-by-one, Sortierung, Quantil-Konventionen, Tie-Handling früh abfangen.

Beispiele für Invarianten (erwartetes Verhalten):
- `id_low` ist bei Ties konstant.
- `alphas` (CDF-artige Größen) liegen im Bereich `[0, 1]`.
- Bei konstanten Gewichten reduziert sich LCP auf eine globale Quantil-Schwelle (keine Abhängigkeit vom Testpunkt).

Hinweis: Es existieren bereits Tests als Startpunkt:
- `BachelorarbeitEZ/code/tests/test_lcp_guan.py`

### Stufe 2 — Golden-Test: R als Orakel (entscheidend)

Ziel: Die numerische Kernfunktionalität (Bands/`delta(x)`) gegen `LCP-main` prüfen.

Minimaler Orakel-Testaufbau:
1. Erzeuge kleine, deterministische Inputs (keine riesigen Matrizen):
   - Kalibrations-Scores `V` (Residuenbeträge)
   - Distanzmatrix `D` (Kalibration × Kalibration)
   - Distanzmatrix `Dnew` (Test × Kalibration)
   - Parameter `h`, `alpha`
2. R-Seite (`LCP-main`) berechnet `delta` via:
   - `LCPmodule$new(H=D_sorted, V=V_sorted, h=h, alpha=alpha, type="distance")`
   - `lower_idx()`, `cumsum_unnormalized()`, `LCP_construction(Hnew=Dnew_sorted, HnewT=t(Dnew_sorted))`
   - liest `band_V`
3. Python-Seite berechnet `delta` mit der lokalen Implementierung.
4. Vergleiche numerisch (Toleranz):
   - `max_abs_error`, `mean_abs_error`
   - typische Toleranz: `1e-10` bis `1e-8` (Double/BLAS/OpenMP können leichte Rundungsdiffs erzeugen)

**Wichtig**: Fokus auf `type="distance"`, weil dieser Pfad im Artefakt konsistent und in den Beispielen genutzt ist.

### Stufe 3 — Integrationstest: offizielles LCP-Beispiel replizieren

Ziel: Ein End-to-End-Check mit einem upstream-nahen Setup.

Vorgehen:
- Nimm die Parametrisierung aus `Coding/LCP-main/man/examples/example1.R`.
- Verifiziere numerisch (ohne Plot), dass `deltaLCP` aus Python ≈ `band_V` aus R.

Das ist der praktisch stärkste „Sanity Check“, weil er den typischen Nutzungspfad abdeckt.

## Praktische Umsetzung: Wie koppeln wir Python und R?

Für das Orakel braucht man eine Brücke „Python → R → zurück“.

### Option A: `Rscript`-Wrapper (HPC-robust)

- Python schreibt Inputs in Dateien (z.B. CSV für kleine Fälle).
- Ein kleines `Rscript` lädt `LCP` und schreibt `delta` wieder raus.

Vorteile:
- Einfach im Cluster/Slurm nutzbar.
- Kein R-Embedding in Python nötig.

Nachteile:
- I/O-Overhead (für große Matrizen problematisch).

### Option B: `rpy2` (in-memory, aber HPC-fragil)

- Python ruft R direkt auf (keine Zwischenfiles).

Vorteile:
- Kein großes Dateistaging.

Nachteile:
- Installation/Linking auf HPC oft schwieriger.

**Empfehlung für Validierung**: Option A (Rscript) reicht meistens, weil die Golden-Tests bewusst klein gehalten werden.

## Rolle von `LCPexperiments-main`

`LCPexperiments-main` ist sehr hilfreich als Referenz dafür,
- wie LCP in Regression-Workflows verwendet wird (Score-Design, Intervalle um `y_pred`),
- welche Varianten verglichen werden.

Für die Orakel-Validierung des Kernalgorithmus ist es aber nicht nötig und wegen zusätzlicher Dependencies (R torch/XRPython) eher „schwergewichtig“.

## Offene Punkte / Risiken

- In `LCP-main` und `LCPexperiments-main` ist die Lizenz im `DESCRIPTION` nicht sauber angegeben („What license is it under?“). Für lokale Nutzung ok, für Weitergabe/Abgabe mit ins Artefakt vorher klären.
- Numerische Abweichungen können aus unterschiedlichen BLAS/OpenMP-Settings kommen; deshalb Toleranzen und deterministische Seeds verwenden.

## Nächste Schritte (wenn wir das umsetzen wollen)

1. Einen minimalen Rscript-Orakel-Runner definieren (Input/Output-Schema).
2. Einen Python-Test schreiben, der:
   - Testdaten generiert
   - Rscript ausführt
   - `delta` vergleicht
3. Danach entscheiden, ob:
   - die Python-Implementierung als „validated“ gilt und direkt in die Pipeline integriert wird, oder
   - wir produktiv weiterhin R als Backend nutzen.

---

Stand: 2026-02-12
