## Datei: `LCP-main/R/LCP.R` (R-API + Orchestrierung)

Diese Datei bildet die **R-seitige Hauptoberfläche** des Artefakts:

- Quantil-/Schwellenextraktion (`LCP_alpha`)
- Auto-Tuning des Bandwidth-Parameters `h` (`autoTune_distance`)
- Einheitlicher Pfad-Wrapper (`LCP_construction_path`)
- R6-Klasse `LCPmodule` als User-Interface (Setup → Precompute → Inferenz)

Die numerisch entscheidende Kernlogik liegt in C++ (`src/LCPcpp.cpp`), wird hier aber orchestriert.
Siehe auch [`algorithm.md`](algorithm.md) und [`cpp-core.md`](cpp-core.md).

---

### `LCP_alpha(vs, alphas, alpha)`

**Zweck**: Extrahiert aus einer „CDF-ähnlichen“ Kurve (`alphas`) einen Schwellenwert in der Kandidatenliste `vs`.

**Konzept**:
- Finde alle Indizes \(k\) mit `alphas[k] < alpha`
- Gib `vs[max(k)]` zurück (größter Kandidat unterhalb des Niveaus)
- Falls es keinen solchen Index gibt: `Inf`

**Code-Referenz**: `R/LCP.R` Zeilen 2–33

Pseudocode:

```text
function LCP_alpha(vs, alphas, target):
    if alphas is a vector:
        idx = indices where alphas < target
        return Inf if idx empty else vs[last(idx)]
    else:  # alphas is matrix, compute row-wise
        for each row r:
            idx_r = indices where alphas[r,k] < target
            out[r] = Inf if idx_r empty else vs[last(idx_r)]
        return out
```

**Wichtiges Detail (Observed)**:
- Für Matrix-Input verwendet der Code `apply(alphas<alpha, 1, which)` und behandelt je nach Rückgabetyp (`list` vs `matrix`) zwei Fälle (Zeilen 12–29).

---

### `autoTune_distance(V, n, hs, D, alpha=0.05, delta=0.05, B=10, trace=T, lambda=1)`

**Zweck**: Heuristische Auswahl eines Bandwidth-Parameters `h` (nur für `type="distance"`), basierend auf Resampling/Bootstrap.

**Inputs (Observed)**:
- `V`: Scores (Vektor)
- `n`: Ziel-Sample-Größe (kommt in der Regel aus `LCPmodule$self$n`)
- `hs`: Grid möglicher `h`
- `D`: Distanzmatrix passend zu `V`
- `alpha`: Miscoverage
- `delta`: maximal tolerierte Wahrscheinlichkeit, dass \(\delta(x)=\infty\) (d.h. „unendliche“ Intervalle)
- `lambda`: Gewicht für SD-Regularisierung (wenn `lambda > 0`, wird bootstrap-artig die Streuung geschätzt)

**Outputs**:
- `Ts`: Tabelle je `h` (Grid): `[h, prob_inf, mean(+lambda*sd)]`
- `h`: bestes `h` oder `NA`
- `intermediants`: Zwischenergebnisse (means/sds/probs)

**Code-Referenz**: `R/LCP.R` Zeilen 36–139

Pseudocode (Struktur):

```text
function autoTune_distance(V, n, hs, D, alpha, delta, B, lambda):
    sort V and permute D accordingly
    thr = max(V)
    # Stage 1: estimate prob(Inf) and mean finite delta for each h
    for b in 1..B1:
        I = sample indices (size n1, without replacement)
        for h in hs:
            W = exp(-D[I,I]/h)
            Qcumsum = row_cumsums(W)
            alphas_loocv = LCP_construction_distance_loop(V[I], Qcumsum, W)
            for i in 1..n0:
                delta_i = LCP_alpha(vs=V[I] without i plus Inf, alphas=alphas_loocv[i,:], target=1-alpha)
            prob_inf[h] += mean(delta_i > thr)
            mean_fin[h] += mean(delta_i where delta_i <= thr)
    # Stage 2: optional bootstrap SD estimation if lambda > 0
    # Select smallest mean_fin + lambda*sd among hs with prob_inf <= delta
```

**Implementierungsdetails (Observed)**:
- `V` und `D` werden zu Beginn sortiert/permutiert (Zeilen 50–53).
- `B1` wird auf 1 gesetzt, wenn `n1 >= 2/3*n0` (Zeilen 39–44).
- Für Mittelwert-Schätzung wird `LCP_construction_distance_loop` (C++) verwendet (Zeile 66).
- Für SD-Schätzung wird hingegen der „direkte“ Pfad `LCP_construction_path(...)` benutzt (Zeilen 97–101).

---

### `LCP_construction_path(...)`

**Zweck**: Einheitlicher Wrapper für die Konstruktion von `deltaLCP` und `Smat` (alphas-Matrix).

**Inputs**:
- `V` (bereits `Inf`-erweitert)
- `id_low`, `q_low`, `qn` (Precomputations)
- `Hnew`, `HnewT` (Test↔Kalibration Localizer)
- `type`: `"distance"` oder `"neighbor"`
- `neighbor_size`, `idx_boundary`, `size_boundary`, `distance_boundary`: nur für neighbor-Pfad

**Outputs**:
- `deltaLCP`: pro Testpunkt Schwelle \(\delta(x)\)
- `Smat`: `alphas`-Matrix (CDF-artige Kurve je Testpunkt)

**Code-Referenz**: `R/LCP.R` Zeilen 141–199

Pseudocode (distance-Fall):

```text
function LCP_construction_path_distance_wrapper(alpha, V_plus, id_low, q_low, qn, Hnew, HnewT):
    ret = LCP_construction_path_distance(V_plus, id_low, q_low, qn, Hnew, HnewT)  # C++
    Smat = ret$alphas
    delta = LCP_alpha(vs=V_plus, alphas=Smat, target=1-alpha)
    return (delta, Smat)
```

**Neighbor-Fall (Observed)**:
- Pro Testpunkt wird `Hnew` in k-NN-0/1 transformiert und `HnewT` per Boundary-Regeln zu 0/1 gemacht (Zeilen 153–180).
- Danach wird `LCP_construction_path_distance` (C++) trotzdem aufgerufen (Zeilen 183–184).

**Auffälligkeiten (Observed)**:
- `size_boundary` wird verwendet (Zeile 169), aber im Artefakt ist keine Stelle sichtbar, die `size_boundary` zuverlässig berechnet/initialisiert.
- Für eine robuste Reimplementierung ist der distance-Pfad der klare Kern.

---

## R6-Klasse `LCPmodule` (Haupt-Interface)

**Zweck**: Zustandsobjekt, das (a) Eingaben hält, (b) Precomputations cached, (c) Inferenz für neue Testpunkte ausführt.

**Code-Referenz**: `R/LCP.R` Zeilen 210–319

### Felder (State)

Aus dem Klassendefinitionsblock (Zeilen 214–235):

- `H`: Localizer zwischen Kalibrationspunkten (im distance-Fall: Distanzmatrix)
- `h`: Parameter (Bandwidth oder Nachbarschaftsgröße)
- `V`: Kalibrationsscores, intern um `Inf` erweitert
- `n`: `length(V) - 1` (Kalibrationsgröße)
- `alpha`: Miscoverage-Level
- `type`: `"distance"` oder `"neighbor"`
- Precomputations: `id_low`, `Qcumsum`, `qlow0`, `qn0`
- Outputs: `band_V` (delta), `Smat` (alphas)
- Zusätzlich: `invert_func`, `band_Y` (im Artefakt nicht genutzt)

### `initialize(H, V, h=1, alpha=0.05, type="distance", invert_func=NULL)`

**Zweck**: Konstruktor; speichert Eingaben und setzt Defaults.

**Code-Referenz**: `R/LCP.R` Zeilen 238–252

Pseudocode:

```text
constructor(H, V, h, alpha, type, invert_func):
    self.H = H
    self.h = h
    self.V = concatenate(V, Inf)
    self.n = len(self.V) - 1
    self.alpha = alpha
    self.type = type
    self.invert_func = invert_func if provided else identity
```

**Auffälligkeit (Observed)**:
- `invert_func` wird später in `LCP.R` nicht verwendet → aktuell eher „geplantes Extension-Point“.

### `lower_idx()`

**Zweck**: Berechnet `id_low` für `self$V`.

**Code-Referenz**: `R/LCP.R` Zeilen 254–256

Pseudocode:

```text
method lower_idx():
    self.id_low = id_low_search(self.V)  # Rcpp -> C++
```

### `cumsum_unnormalized()`

**Zweck**: Transformiert `self$H` zu Gewichten (je nach `type`) und berechnet `Qcumsum`, `qlow0`, `qn0`.

**Code-Referenz**: `R/LCP.R` Zeilen 257–277

Distance-Pfad Pseudocode:

```text
method cumsum_unnormalized():
    if type == "distance":
        W = exp(-H / h)
        Qcumsum = rowwise_cumsum(W)
    qlow0 = q_low_compute(id_low[0:n0-1], Qcumsum)
    qn0   = Qcumsum[:, n0]   # last column = total weight
```

Neighbor-Pfad (Observed) & Auffälligkeit:
- Der Code ruft `rank(..., ties_method="random")` auf (Zeile 262). In Base-R heißt das Argument üblicherweise `ties.method`. Das wirkt wie ein Tippfehler.

### `LCP_construction(Hnew, HnewT)`

**Zweck**: Führt die eigentliche Inferenz für neue Testpunkte durch.

**Code-Referenz**: `R/LCP.R` Zeilen 279–307

Distance-Fall Pseudocode:

```text
method LCP_construction(Hnew, HnewT):
    if type == "distance":
        Hnew  = exp(-Hnew / h)
        HnewT = exp(-HnewT / h)
    ensure Hnew is matrix (m x n0), HnewT is matrix (n0 x m)
    ret = LCP_construction_path(alpha=self.alpha, V=self.V, id_low=self.id_low,
                                q_low=self.qlow0, qn=self.qn0, Hnew=Hnew, HnewT=HnewT, type=type, ...)
    self.band_V = ret.deltaLCP
    self.Smat   = ret.Smat
```

**Wichtig (Observed)**:
- Für `type="distance"` erwartet `LCP_construction(...)` als Input **Distanzen**, nicht bereits Gewichte (weil es intern exponentiert).

### `LCP_auto_tune(V0, H0, hs, B=5, delta=0.05, lambda=0, trace=TRUE)`

**Zweck**: Wrapper um `autoTune_distance` (nur für distance).

**Code-Referenz**: `R/LCP.R` Zeilen 309–317

Pseudocode:

```text
method LCP_auto_tune(V0, H0, hs, B, delta, lambda):
    if type != "distance": error
    return autoTune_distance(V=V0, n=self.n, hs=hs, D=H0, alpha=self.alpha,
                             delta=delta, B=B, trace=trace, lambda=lambda)
```

---

## Open Questions / Hinweise für Neuimplementierung

- `neighbor`-Pfad: Boundary-Parameter (`size_boundary`) fehlen/unklar → wenn du k-NN-Lokalität brauchst, ist eine saubere Spezifikation außerhalb dieses Artefakts nötig.
- `band_Y`/`invert_func`: Im Artefakt nicht genutzt. Eine generische Umsetzung müsste definieren, wie aus einem Score-Quantil ein \(y\)-Intervall konstruiert wird (z.B. symmetrisch um \(\hat\mu(x)\), oder quantilregressionsbasiert).

