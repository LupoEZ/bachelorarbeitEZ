## Algorithmus-Spezifikation (sprachunabhängig, aus Code abgeleitet)

Dieses Kapitel beschreibt den **Algorithmus**, den das Artefakt implementiert, ohne an R/C++ gebunden zu sein.
Die Darstellung folgt eng den tatsächlich implementierten Schritten, damit eine Neuimplementierung (z.B. Python/Java/C#/Rust) möglich ist.

### Kontext: Was liefert das Artefakt konkret?

Das Artefakt implementiert einen Kernbaustein für **Localized Conformal Prediction (LCP)**:

- Input: sortierte Nonconformity-Scores \(V\) (Kalibration) und ein Localizer (Distanz/Nachbarschaft) zwischen Punkten.
- Output: pro Testpunkt eine **lokale Schwelle** \(\delta(x)\) (im Code `band_V`), die typischerweise als Intervall-Halbbreite für ein symmetrisches Prediction Interval genutzt wird.

In den beigelegten Beispielen ist der Score \(V=|Y|\) (d.h. \(\hat\mu(x)=0\)), daher ist das Prediction Interval:
\[
[\,-\delta(x), +\delta(x)\,]
\]

### Notation (wie im Code)

- \(n_0\): Anzahl Kalibrationspunkte (im Code `n0`, bzw. `self$n` in `LCPmodule`).
- \(m\): Anzahl Testpunkte.
- \(V \in \mathbb{R}^{n_0}\): Kalibrations-Scores (müssen **sortiert** werden).
- \(V^+ = (V_1,\dots,V_{n_0}, +\infty)\): im Code wird `V` stets um `Inf` erweitert.
- `alpha`: Miscoverage-Level (z.B. 0.05). Im Code wird das Quantil über `1-alpha` gewählt.
- Distanz-/Localizer-Matrix:
  - `D`: \(n_0 \times n_0\) Distanzen zwischen Kalibrationspunkten.
  - `Dnew`: \(m \times n_0\) Distanzen Test → Kalibration.
  - `DnewT`: \(n_0 \times m\) Distanzen Kalibration → Test (in Beispielen identisch zu `t(Dnew)`).

### Voraussetzung 1: Sortierung und konsistente Permutation

Der Algorithmus setzt voraus, dass `V` **aufsteigend sortiert** ist und alle Localizer-Matrizen in derselben Ordnung stehen.

Observed in Beispielen:
- `order1 = order(eps)` und dann `V = eps[order1]` sowie `D = D[order1, order1]` und `Dnew = Dnew[, order1]`.

Code-Referenz:
- `man/examples/example1.R` (Sortierung & Permutation): Zeilen 22–34
- `R/LCP.R` (Auto-Tuning sortiert ebenfalls): Zeilen 50–53

### Voraussetzung 2: Localizer-Transformation (distance vs. neighbor)

Der Code unterstützt zwei Modi (`type`):

#### `type="distance"`

Eine Distanzmatrix wird in Gewichte transformiert:
\[
W_{ij} = \exp(-D_{ij}/h)
\]

Code-Referenz:
- `R/LCP.R` (Gewichtstransformation): Zeilen 258–261, 280–283

#### `type="neighbor"`

Im Code ist ein k-NN-artiger Localizer vorgesehen (0/1 Gewichte nach Rank), inklusive Randomisierung bei Ties.
Dieser Pfad ist im Artefakt **nicht vollständig konsistent** initialisiert (Details in `r-lcp.md` / `coverage.md`).

Code-Referenz:
- `R/LCP.R` (neighbor Pfade): Zeilen 143–188 und 261–271

### Baustein A: `id_low` (Tie-Handling / „lower index“)

Für jedes Kandidaten-Score-Element \(V^+[k]\) wird ein Index `id_low[k]` berechnet, der die Anzahl strikt kleinerer Scores repräsentiert.
Intuition: In einem sortierten Vektor bleibt `id_low` innerhalb von Ties konstant und springt erst bei einem größeren Wert.

Code-Referenz:
- `src/LCPcpp.cpp` `id_low_search`: Zeilen 13–24
- `R/RcppExports.R` Wrapper: Zeilen 4–6

Pseudocode (konzeptionell):

```text
function id_low_search(V_plus_sorted):
    it = -1
    for i in 0..len(V_plus_sorted)-1:
        while V_plus_sorted[it+1] < V_plus_sorted[i]:
            it += 1
        id_low[i] = it
    return id_low
```

### Baustein B: gewichtete kumulative Summen `Qcumsum`, `q_low`, `qn`

Aus der Gewichts-Matrix \(W\) zwischen Kalibrationspunkten wird pro Zeile eine kumulative Summe gebildet:

- `Qcumsum[i,k] = sum_{j=0..k} W[i,j]` (Spalten sind in `V`-Sortierung)
- `qn[i] = Qcumsum[i, n0-1]` (Gesamtgewicht der Zeile)
- `q_low[i] = Qcumsum[i, id_low[i]]` (Gewichtsmass strikt unterhalb des eigenen Scores)

Code-Referenzen:
- `R/LCP.R` (Qcumsum/qlow0/qn0): Zeilen 257–277
- `src/LCPcpp.cpp` `q_low_compute`: Zeilen 27–36

Pseudocode:

```text
function build_row_cumsums(W):
    for i in 0..n0-1:
        Qcumsum[i,0] = W[i,0]
        for k in 1..n0-1:
            Qcumsum[i,k] = Qcumsum[i,k-1] + W[i,k]
    return Qcumsum

function q_low_compute(id_low_without_inf, Qcumsum):
    for i in 0..n0-1:
        if id_low[i] >= 0:
            q_low[i] = Qcumsum[i, id_low[i]]
        else:
            q_low[i] = 0
    return q_low
```

### Kernalgorithmus: `LCP_construction_path_distance`

Dieser Schritt berechnet für jeden Testpunkt \(x\) eine Matrix `alphas` über Kandidatenwerte in `V^+`.
Im R-Code wird daraus via `LCP_alpha` ein lokales Quantil \(\delta(x)\) bestimmt.

Code-Referenzen:
- C++ Kern: `src/LCPcpp.cpp` Zeilen 44–159
- R Aufrufpfad: `R/LCP.R` Zeilen 189–197 und 279–307

#### Input

- `V_plus`: Länge \(n_0+1\), letzter Eintrag `Inf`
- `id_low`: Länge \(n_0+1\)
- `q_low`, `qn`: Länge \(n_0\)
- `Hnew`: Matrix \(m \times n_0\) (Gewichte Test → Kalibration, in Score-Sortierung)
- `HnewT`: Matrix \(n_0 \times m\) (Gewichte Kalibration → Test)

#### Output

- `alphas`: Matrix \(m \times (n_0+1)\)

#### High-Level-Idee (direkt aus Code)

1. **Test→Kalibration kumulieren**: für jeden Kandidaten-Schwellenindex \(k\) wird die kumulierte Gewichtsmass `theta[test,k]` über alle Kalibrationspunkte mit Score ≤ \(V^+[k]\) aufgebaut (unter Tie-Handling via `id_low`).
2. **Kalibration→(Kalibration+Test) normalisieren**:
   - Pro Kalibrationspunkt wird eine lokale „lower-mass“ mit/ohne Testgewicht berechnet (`p1`, `p2`).
3. **Zähllogik**: Es werden drei Indexmengen (`A1`, `A2`, `A3`) gebildet und anschließend für jeden Kandidaten \(k\) gezählt, wie viele Elemente die Schwelle unterschreiten.
4. **CDF-artige Kurve**: `alphas[test,k]` ist der normierte Zählwert \((\#)/ (n_0+1)\).

#### Pseudocode (mechanisch äquivalent zur Implementierung)

```text
function LCP_construction_path_distance(V_plus, id_low, q_low, qn, Hnew, HnewT):
    m  = number_of_rows(Hnew)
    n  = length(V_plus)          # n = n0 + 1
    n0 = n - 1

    # 1) Build theta[:,k] = cumulative test→calibration weight mass up to id_low(k)
    theta = zeros(m, n)
    for k in 1..n-1:
        theta[:,k] = theta[:,k-1]
        if id_low[k] - id_low[k-1] > 0:
            for j in (id_low[k-1]+1) .. id_low[k]:
                theta[:,k] += Hnew[:,j]   # add column j (weights to calibration point j)

    qn_new = theta[:,n0]   # per-test total weight to all calibration points

    alphas = zeros(m, n)
    for t in 0..m-1:
        normalizers[j] = qn[j] + HnewT[j,t]         for all calibration j
        p1[j] = (q_low[j] + HnewT[j,t]) / normalizers[j]
        p2[j] =  q_low[j]               / normalizers[j]

        # normalized theta thresholds
        ttheta[k]  = theta[t,k] / (qn_new[t] + 1)   for k in 0..n0
        ttheta0[j] = theta[t,j] / (qn_new[t] + 1)   for j in 0..n0-1

        A1 = { j | p1[j] <  ttheta0[j] }
        A2 = { j | p2[j] >= ttheta0[j] }
        A3 = { j | p2[j] <  ttheta0[j] <= p1[j] }

        list1 = sort( p1[j]    for j in A1 )
        list2 = sort( p2[j]    for j in A2 )
        list3 = sort( id_low[j] for j in A3 )

        # two-pointer counting (counts of elements < threshold)
        for k in 0..n0:
            c1 = count(x in list1 where x < ttheta[k])
            c2 = count(x in list2 where x < ttheta[k])
            c3 = count(x in list3 where x < id_low[k])
            alphas[t,k] = (c1 + c2 + c3) / (n0 + 1)

    return alphas
```

### Quantil-Extraktion: `LCP_alpha` → \(\delta(x)\)

`LCP_alpha` sucht den **größten** Kandidatenwert `vs[k]`, für den `alphas[k] < target` gilt.
Im Code wird `target = 1 - alpha` gesetzt (z.B. 0.95).

Code-Referenz:
- `R/LCP.R` `LCP_alpha`: Zeilen 2–33
- `R/LCP.R` Nutzung: Zeilen 193–195, 185–187, 99–101

Pseudocode:

```text
function LCP_alpha(vs, alphas, target):
    idx = { k | alphas[k] < target }
    if idx is empty:
        return +infinity
    else:
        return vs[max(idx)]
```

### Auto-Tuning von `h` (distance) – `autoTune_distance`

Der Code enthält eine Heuristik, die `h` aus einem Grid `hs` auswählt.
Die Zielfunktion basiert auf:
- **Wahrscheinlichkeit**, dass \(\delta(x)=\infty\) wird (unbrauchbar breite Intervalle)
- **mittlerer** \(\delta(x)\) (nur über finite Werte)
- optional: **Streuung** der \(\delta(x)\) (als Regularisierung mit `lambda`)

Code-Referenz:
- `R/LCP.R` `autoTune_distance`: Zeilen 36–139

Pseudocode (vereinfacht, aber strukturell identisch):

```text
function autoTune_distance(V, n, hs, D, alpha, delta, B, lambda):
    sort V ascending and permute D accordingly
    thr = max(V)

    # Stage 1: estimate mean infinite-prob and mean finite threshold per h
    for b in 1..B1:
        I = sample indices size n1 without replacement
        Vb, Db = V[I], D[I,I]
        for each h in hs:
            W = exp(-Db/h)
            Qcumsum = row_cumsums(W)
            alphas_loocv = LCP_construction_distance_loop(Vb, Qcumsum, W)
            tmp[i] = LCP_alpha(vs = Vb without i plus Inf, alphas = alphas_loocv[i,:], target=1-alpha)
            prob_inf[h] += mean(tmp > thr)
            mean_fin[h] += mean(tmp[tmp <= thr])

    # Stage 2: (optional) bootstrap SD estimation if lambda>0
    if lambda > 0:
        for b in 1..B:
            I = sample indices size n with replacement
            Vb = V[I] plus Inf
            build id_low, q_low, qn from bootstrap sample
            for each h:
                compute W, Wnew, WnewT from distances
                alphas = LCP_construction_path_distance(...)
                tmp = LCP_alpha(vs=Vb, alphas=alphas, target=1-alpha)   # vector over all points
                store tmp
        estimate sd[h] from stored tmp

    score[h] = mean_fin[h] + lambda * sd[h]
    select smallest score[h] among hs with prob_inf[h] <= delta
    return best h (or NA)
```

### Open Questions / Unklarheiten (Observed)

- `type="neighbor"` erscheint im Artefakt unvollständig (Boundary-Infos). Für eine Neuimplementierung ist der `distance`-Pfad der robuste Kern.
- `LCPmodule$invert_func` wird in `R/LCP.R` gesetzt, aber nicht genutzt (kein Mapping von \(\delta\) zu einem \(y\)-Intervall jenseits des symmetrischen Score-Falls).

