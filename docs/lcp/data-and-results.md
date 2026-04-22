## Daten, Inputs/Outputs und Artefakte (aus Code abgeleitet)

Dieses Kapitel beschreibt die **Datenstrukturen**, die das Artefakt erwartet, und die **Outputs**, die es produziert.
Die Begriffe folgen dem Code (siehe auch [`algorithm.md`](algorithm.md)).

### Kern-Inputs für LCP (Regression-Score-Fall wie in den Beispielen)

#### 1) Scores / Nonconformity-Werte `V`

- **Bedeutung**: Nicht-Konformitätsmaß pro Kalibrationspunkt (z.B. \(|y-\hat\mu(x)|\) oder \(|y|\) in den Simulationsbeispielen).
- **Form**: Vektor der Länge `n0` (Kalibrationsgröße).
- **Sortierung**: In den Beispielen wird `V` **aufsteigend sortiert** und die Distanzmatrix entsprechend permutiert.

Beispiel (Kalibrationsscores als \(|y|\), Sortierung via `order(eps)`):

```22:27:Coding/LCP-main/man/examples/example1.R
eps = abs(ycalibration)
order1 = order(eps)
alpha = .05
# H is the ordered pair-wise distance matrix
myLCR = LCPmodule$new(H =D[order1, order1], V = eps[order1], h = .2, alpha = alpha, type = "distance")
```

#### 2) Localizer über Kalibrationspunkte `H` (oder Distanzmatrix `D`)

Für `type="distance"` wird `H` im Artefakt als **Distanzmatrix** interpretiert und intern in Gewichte transformiert:

```258:264:Coding/LCP-main/R/LCP.R
if(self$type == "distance"){
  self$Hdistance = exp(-self$H/self$h)
  self$Qcumsum = t(apply(self$Hdistance,1,cumsum))
}else if(self$type == "neighbor"){
  self$Hrank = t(apply(self$H,1,rank, ties_method = "random"))
  self$idx_boundary = apply(self$Hrank,1,function(z) which(z == self$h))
  self$distance_boundary = apply(self$H, 1, function(z) sort(z)[self$h])
```

- **Form**: quadratische Matrix `n0 × n0` (Kalibration gegen Kalibration), in derselben Reihenfolge wie `V`.
- **Wichtig**: In den Beispielen ist `D[i,j] = |x_i - x_j|`.

```12:17:Coding/LCP-main/man/examples/example1.R
D = matrix(0, n0, n0)
Dnew = matrix(0, m, n0)
DnewT = matrix(0, n0, m)
for(i in 1:n0){
  D[i,] = abs(xcalibration[i] - xcalibration)
}
```

#### 3) Localizer zwischen Test- und Kalibrationspunkten (`Hnew`, `HnewT`)

- **Bedeutung**: Distanzen/Gewichte von Testpunkten zu Kalibrationspunkten (und umgekehrt, transponiert).
- **Form**:
  - `Hnew`: `m × n0` (m Testpunkte, n0 Kalibration)
  - `HnewT`: `n0 × m`
- **Reihenfolge**: Kalibrationsdimension muss zur (sortierten) `V`-/`H`-Reihenfolge passen (in Beispielen `[, order1]` bzw. `[order1, ]`).

```18:34:Coding/LCP-main/man/examples/example1.R
for(i in 1:m){
  Dnew[i,] = abs(xtest[i] - xcalibration)
  DnewT[,i] = abs(xtest[i] - xcalibration)
}
eps = abs(ycalibration)
order1 = order(eps)
alpha = .05
# H is the ordered pair-wise distance matrix
myLCR = LCPmodule$new(H =D[order1, order1], V = eps[order1], h = .2, alpha = alpha, type = "distance")
...
myLCR$LCP_construction(Hnew =Dnew[,order1], HnewT = DnewT[order1,])
```

### Kern-Outputs

#### 1) Lokale Schwelle `band_V` (R6-Feld: `band_V`)

Nach `LCP_construction()` steht pro Testpunkt eine Schwelle \(\delta(x)\) zur Verfügung:

```304:306:Coding/LCP-main/R/LCP.R
self$band_V = ret$deltaLCP
self$Smat = ret$Smat
```

Im Score-Setting \(|y-\hat\mu(x)|\) entspricht das typischerweise der **Intervallhalbbreite**:
\[
\hat\mu(x) \pm \delta(x)
\]

In den Beispielen wird \(\hat\mu(x)=0\) angenommen (Simulation mit symmetrischem Fehler), daher:

```35:41:Coding/LCP-main/man/examples/example1.R
deltaLCP = myLCR$band_V
qLL = -deltaLCP
qLU = +deltaLCP

deltaCP = quantile(eps, 1-alpha)
qL =  -rep(deltaCP, m)
qU = rep(deltaCP,m)
```

#### 2) `Smat`/`alphas`: lokal gewichtete CDF-Matrix

`Smat` ist (Observed) die vom C++-Kern zurückgegebene Matrix `alphas`:

- **Form**: `m × (n0+1)` (wegen `Inf`-Erweiterung von `V`)
- **Semantik (Inferred aus Nutzung)**: pro Testpunkt eine monotone „CDF über Kandidaten-Scores“; daraus wird via `LCP_alpha(...)` das gewünschte Quantil extrahiert.

Details in [`cpp-core.md`](cpp-core.md) und [`r-lcp.md`](r-lcp.md).

### Beispiel-spezifische Artefakte

- Die Beispielskripte erstellen **Plots** und zeigen drei Kurven:
  - Truth-Intervall (aus Simulator bekannt)
  - klassisches CP-Intervall (konstant)
  - LCP-Intervall (lokal variierend)

```43:55:Coding/LCP-main/man/examples/example1.R
ll = order(xtest)
plot(xtest[ll], ytest[ll], type = "p", pch = ".", ylim = c(-3, 4), xlab = 'X', ylab = 'Y')
points(xtest[ll], PItruth[ll,1], type = 'l')
points(xtest[ll], PItruth[ll,2], type = 'l')
...
legend("topleft", legend = c("Truth", "CP", "LCP"), lty = 1, col = c("black","blue","red"), bty = "n")
```

