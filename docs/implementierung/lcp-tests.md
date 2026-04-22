# LCP Tests (Python) + Docker-Orakel (R) – Ablauf & Interpretation

## Zweck dieser Doku

Diese Notiz dokumentiert **wie** die LCP-Validierung in diesem Repo praktisch ausgeführt wird:

- **Python-Implementierung**: `BachelorarbeitEZ/code/uq/lcp.py`
- **Test-Suite** (Unit + Orakeltests): `BachelorarbeitEZ/code/tests/test_lcp_guan.py`
- **Docker-Orakel** (R-Referenzimplementierung): `BachelorarbeitEZ/lcp_oracle/`
- **Upstream-Referenz**: `Coding/LCP-main/` (R + Rcpp/C++)

Sie ergänzt die Strategie-Notiz:
- `BachelorarbeitEZ/docs/implementierung/lcp-validierung-und-orakeltests.md`

Ziel: Ohne R/C++ Code-Review beurteilen zu müssen, wird die Python-Implementierung per **Golden Tests** gegen das ausführbare Referenz-Package (Guan) geprüft.

---

## Quickstart (lokal mit Docker)

### 1) Docker-Image für das R-Orakel bauen (einmalig)

Aus Repo-Root `Coding/`:

```bash
docker build -f BachelorarbeitEZ/lcp_oracle/Dockerfile -t bachelorarbeit-ez-lcp-oracle:1 .
```

Damit existiert lokal ein Image, in dem das Referenz-R-Package `LCP` aus `Coding/LCP-main/` installiert ist.

### 2) Tests starten

Die Tests sind als `unittest` geschrieben (kein `pytest` nötig):

```bash
python -m unittest discover -s BachelorarbeitEZ/code/tests -p "test_lcp_guan.py" -v
```

Hinweis: Falls du mehrere Python-Interpreter/venvs hast, nutze den Interpreter aus deiner `.venv`.

---

## Was passiert beim Testlauf? (End-to-End)

Beim Start von `unittest` passiert grob:

1. Python lädt `test_lcp_guan.py`.
2. `unittest` findet alle Methoden `test_*` in den `unittest.TestCase`-Klassen.
3. Tests werden nacheinander ausgeführt.
4. Am Ende steht ein Summary (`OK`, `FAILED`, oder `skipped`-Hinweise).

### Docker-Orakeltests: Container-Lebenszyklus

Wichtig: Die Tests starten i.d.R. **keinen dauerhaft laufenden Container**, sondern pro Orakeltest einen kurzlebigen Container:

- Aufruf via `docker run --rm ...`
- Der Container liest CSV Inputs, rechnet `band_V` im R-Package, schreibt CSV Output
- Container beendet sich und wird durch `--rm` wieder gelöscht

Damit ist der Orakelteil gut isoliert und replizierbar.

---

## Test für Test: Was wird geprüft?

Alle Tests sind in `BachelorarbeitEZ/code/tests/test_lcp_guan.py` definiert.

### 1) Helper-Invariante

**Test:** `TestGuanLcpHelpers.test_id_low_search_with_ties`

- Prüft das Tie-Verhalten der Hilfsfunktion `id_low`.
- Betroffene Python-Funktion: `uq.lcp._id_low_search`.
- Erwartung: Exakte Übereinstimmung mit dem erwarteten Indexvektor.

**Warum relevant?**
Tie-Handling/Index-Logik ist eine typische Fehlerquelle (Off-by-one), die sich später in `delta(x)` niederschlägt.

### 2) Reduktion auf globales Conformal bei konstanten Gewichten

**Test:** `TestGuanLcpDistance.test_reduces_to_global_conformal_for_constant_weights`

- Setzt Distanzmatrizen `D` und `D_new` auf Null.
- Dadurch werden die Gewichte effektiv konstant/uniform.
- Erwartung: `delta` ist für alle Testpunkte identisch und entspricht einer globalen Conformal-Quantilschwelle (bis auf finite-sample Konventionen).

**Warum relevant?**
Das ist eine Sanity-Property: wenn die Lokalisierung „keinen Unterschied machen kann“, muss LCP auf das globale Verhalten kollabieren.

### 3) Cross-Check gegen naive Python-Referenz

**Test:** `TestGuanLcpDistance.test_small_instance_matches_naive_reference`

- Vergleicht die schnelle Implementierung (`uq.lcp._distance_band`) gegen eine absichtlich langsame Referenz `_naive_lcp_distance_band`.
- Erwartung: Exakt gleiche Ergebnisse (hier `atol=0`).

**Warum relevant?**
Diese Prüfung findet reine Implementationsfehler im Python-Core, ohne externe Dependencies.

### 4) Simulation-Sanity: Coverage & lokale Adaptivität

**Test:** `TestGuanLcpDistance.test_simulation_example1_fixed_h_reasonable_coverage_and_local_adaptivity`

- Inspiriert von `Coding/LCP-main/man/examples/example1.R`.
- Erzeugt heteroscedastische 1D Daten (Python-Analogie der Datenstruktur).
- Prüft:
  - Coverage ist „vernünftig“ nahe `1 - alpha`.
  - `delta(x)` variiert lokal.
  - In Regionen mit höherem Noise sind die Bänder im Mittel größer.

**Warum relevant?**
Das ist eine praktische End-to-End Plausibilität: LCP soll lokale Unsicherheit reflektieren.

---

## Golden Tests mit Original-Package (Docker-Orakel)

Die Orakeltests sind in der Klasse `TestGuanLcpOracleDocker`.

### Gemeinsame Vorbedingungen (Skip-Logik)

Beide Orakeltests prüfen vorab:

- `docker` ist installiert und erreichbar (`docker version` muss funktionieren)
- Das Image existiert lokal

Wenn nicht, wird der Test **geskippt** (nicht als Fehler gezählt).

**Image-Tag:**
- Default: `bachelorarbeit-ez-lcp-oracle:1`
- Überschreibbar via Env-Var:

```bash
set LCP_ORACLE_DOCKER_IMAGE=bachelorarbeit-ez-lcp-oracle:1
```

(Windows `cmd`-Syntax; in PowerShell entsprechend `$env:LCP_ORACLE_DOCKER_IMAGE=...`.)

### Orakeltest A (Stufe 2): kleines deterministisches Beispiel

**Test:** `test_docker_oracle_matches_python_small_instance`

**Ablauf:**
1. Python erzeugt deterministische Inputs: `V`, `D` (n×n), `D_new` (m×n), plus `alpha`, `h`.
2. Python berechnet `delta_py` via:
   - `GuanLcp(spec).fit(calib_scores=V, calib_distances=D).predict_band(test_distances=D_new)`
3. Python schreibt CSVs in ein Temp-Verzeichnis.
4. Python startet Docker:
   - bind-mount Temp-Verzeichnis nach `/io`
   - ruft im Container das Orakel-Rscript auf (Entry Point)
5. R-Orakel schreibt `/io/band_V.csv`.
6. Python liest `delta_r` aus CSV.
7. Vergleich:
   - `np.testing.assert_allclose(delta_py, delta_r, atol=1e-8, rtol=0)`

**Was wird validiert?**
Die numerische Übereinstimmung des Kernoutputs `delta(x)` zwischen Python und dem Referenz-Package.

### Orakeltest B (Stufe 3): Beispiel1-Stil (upstream-naher Pfad)

**Test:** `test_docker_oracle_matches_python_example1_style`

**Charakteristika:**
- Parameter wie in `example1.R`: `alpha=0.05`, `h=0.2`
- Distanzlocalizer wie im Beispiel: `D_cal[i,j] = |x_cal[i] - x_cal[j]|`, `D_new[i,j] = |x_test[i] - x_cal[j]|`
- Dimensionen sind aus Laufzeitgründen kleiner als im Original.

**Ablauf & Vergleich:**
Wie Orakeltest A, nur mit den `example1`-ähnlichen Matrizen/Parametern.

**Warum das stark ist:**
Dieser Test deckt den typischen Nutzungsweg aus dem offiziellen Beispiel ab (Sortierung + distance-LCP + `band_V`).

---

## Wie rechnet das R-Orakel intern? (Wichtig: Sortierung/Reordering)

Das Orakel ist bewusst minimal gehalten und folgt dem Pfad aus `example1.R`.

Code:
- Dockerfile: `BachelorarbeitEZ/lcp_oracle/Dockerfile`
- Rscript: `BachelorarbeitEZ/lcp_oracle/oracle_lcp_distance.R`

Kernpunkte:

1. R liest `V`, `D`, `Dnew` aus CSV.
2. R bildet `order1 <- order(V)`.
3. R reorder’t:
   - `V_sorted <- V[order1]`
   - `D_sorted <- D[order1, order1]`
   - `Dnew_sorted <- Dnew[, order1]`
4. R ruft auf:
   - `LCPmodule$new(H = D_sorted, V = V_sorted, h = h, alpha = alpha, type = "distance")`
   - `lower_idx()`
   - `cumsum_unnormalized()`
   - `LCP_construction(Hnew = Dnew_sorted, HnewT = t(Dnew_sorted))`
5. Ergebnis `band_V` wird als CSV ausgegeben.

**Warum ist das Reordering zentral?**
Die Referenzimplementierung erwartet konsistente Sortierung nach `V`. Genau hier passieren oft Fehler (falsches Mapping), die der Golden Test zuverlässig detektiert.

---

## Ergebnisinterpretation (Ende des Laufs)

### Erfolgsfall
- `unittest` endet mit `OK`.
- Wenn Docker verfügbar und Image vorhanden ist, sind auch die Orakeltests grün.

### Skip-Fall (Docker fehlt)
- Orakeltests werden als `skipped` markiert.
- Der Run kann trotzdem insgesamt `OK` sein.

### Fehlerfall (Mismatch)
- Ein Orakeltest schlägt fehl, typischerweise via `assert_allclose`.
- Interpretation: Für gleiche Inputs berechnen Python und Referenz-Package unterschiedliche `delta(x)`.
  Das ist ein starker Hinweis auf einen Bug (z.B. Sortierung, Tie-Handling, CDF/Quantil-Konvention).

---

## Troubleshooting (typische Probleme)

### Docker mount funktioniert nicht (Windows)
- Docker Desktop benötigt ggf. File Sharing/Permissions für das Laufwerk/Verzeichnis.
- Fehlermeldungen tauchen dann meist beim `docker run -v ...` auf.

### Image nicht gefunden
- Baue das Image:

```bash
docker build -f BachelorarbeitEZ/lcp_oracle/Dockerfile -t bachelorarbeit-ez-lcp-oracle:1 .
```

### Cluster/Slurm ohne Docker
- Auf HPC/Slurm-Compute-Nodes ist Docker oft nicht erlaubt.
- Dann sind die Orakeltests lokal/VM gedacht; im Cluster würden sie (korrekt) skippen.

---

## Weiterführende Referenzen

- Validierungsstrategie: `BachelorarbeitEZ/docs/implementierung/lcp-validierung-und-orakeltests.md`
- LCP Python Implementierung: `BachelorarbeitEZ/code/uq/lcp.py`
- Orakel Docker Setup: `BachelorarbeitEZ/lcp_oracle/README.md`
- Upstream Beispiel: `Coding/LCP-main/man/examples/example1.R`
- Umgebungen/Requirements (allgemein): `BachelorarbeitEZ/docs/implementierung/environments-and-requirements.md`
