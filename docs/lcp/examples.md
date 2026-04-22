## Beispiele (`LCP-main/man/examples/`)

Das Artefakt enthält zwei Beispielskripte unter `man/examples/`, die die Nutzung von `LCPmodule` demonstrieren:

- `example1.R`: LCP mit **festem** Bandwidth-Parameter `h`
- `example2.R`: LCP mit **auto-getunetem** `h`

Beide Beispiele nutzen simulierte 1D-Daten aus `sim_data_generator_1D_example2(...)` (aus `R/LCPhelpers.R`).

---

## Beispiel 1: `man/examples/example1.R` – LCP mit festem `h`

**Ziel**: Demonstriert den Unterschied zwischen
- klassischer CP (konstante Intervallbreite) und
- LCP (lokal variierende Intervallbreite)

auf heteroskedastischen Simulationsdaten.

**Code-Referenz (Gesamt)**: `man/examples/example1.R` Zeilen 1–57

### Schritt-für-Schritt

#### 1) Simulation erzeugen

```1:10:Coding/LCP-main/man/examples/example1.R
set.seed(2021)
n <- 1000; n0 <- 1000; m <- 1000
data = sim_data_generator_1D_example2(sim_name = "1D_setA", n = n, n0 = n0, m = m)
...
PItruth = data$truePI
```

**Bedeutung**:
- `sim_name="1D_setA"` → Noise-Scale \(s(x)=|\sin(x)|\)
- `PItruth` ist das analytische Ground-Truth-Intervall (Normalquantile * \(s(x)\))

#### 2) Distanzmatrizen bauen (Kalibration↔Kalibration, Test↔Kalibration)

```12:21:Coding/LCP-main/man/examples/example1.R
D = matrix(0, n0, n0)
Dnew = matrix(0, m, n0)
DnewT = matrix(0, n0, m)
for(i in 1:n0){
  D[i,] = abs(xcalibration[i] - xcalibration)
}
for(i in 1:m){
  Dnew[i,] = abs(xtest[i] - xcalibration)
  DnewT[,i] = abs(xtest[i] - xcalibration)
}
```

**Bedeutung**:
- Distanz in 1D: \(d(x,x')=|x-x'|\)
- `DnewT` ist hier faktisch die Transponierte von `Dnew` (aber explizit gebaut)

#### 3) Score definieren und sortieren (wichtig!)

```22:27:Coding/LCP-main/man/examples/example1.R
eps = abs(ycalibration)
order1 = order(eps)
alpha = .05
myLCR = LCPmodule$new(H =D[order1, order1], V = eps[order1], h = .2, alpha = alpha, type = "distance")
```

**Bedeutung**:
- Nonconformity-Score ist \(V = |Y|\) (weil \(\hat\mu(x)=0\) im Simulator).
- Das Artefakt erwartet `V` sortiert und `H`/`D` entsprechend permutiert.

#### 4) Precomputations durchführen

```27:30:Coding/LCP-main/man/examples/example1.R
myLCR$lower_idx()
myLCR$cumsum_unnormalized()
```

**Bedeutung**:
- `lower_idx()` berechnet `id_low` (Tie-Handling) auf `V+Inf`
- `cumsum_unnormalized()` transformiert `H` via `exp(-D/h)` und berechnet `Qcumsum`, `q_low`, `qn`

#### 5) Inferenz für Testpunkte

```31:34:Coding/LCP-main/man/examples/example1.R
myLCR$LCP_construction(Hnew =Dnew[,order1], HnewT = DnewT[order1,])
deltaLCP = myLCR$band_V
```

**Bedeutung**:
- `Hnew`/`HnewT` werden in der Score-Sortierung übergeben.
- Output `deltaLCP` ist die lokale Schwelle \(\delta(x)\) pro Testpunkt.

#### 6) Prediction Intervals (LCP vs CP) bauen und plotten

```35:55:Coding/LCP-main/man/examples/example1.R
qLL = -deltaLCP
qLU = +deltaLCP

deltaCP = quantile(eps, 1-alpha)
qL =  -rep(deltaCP, m)
qU = rep(deltaCP,m)
...
legend("topleft", legend = c("Truth", "CP", "LCP"), lty = 1, col = c("black","blue","red"), bty = "n")
```

**Interpretation**:
- CP liefert ein konstantes Intervall (gleicher `deltaCP` für alle `x`).
- LCP liefert ein Intervall, dessen Breite von `x` abhängt (über Distanzen/Gewichte).

---

## Beispiel 2: `man/examples/example2.R` – Auto-Tuning von `h`

**Ziel**: Zeigt, wie `autoTune_distance` (via `LCPmodule$LCP_auto_tune`) ein `h` aus einem Grid auswählt.

**Code-Referenz (Gesamt)**: `man/examples/example2.R` Zeilen 1–57

### Schritt-für-Schritt (nur Unterschiede zu Beispiel 1)

#### 1) Auto-Tuning-Daten („CV“-Set) definieren

```26:33:Coding/LCP-main/man/examples/example2.R
Vcv = abs(ytrain)
Dcv = matrix(0, n, n)
for(i in 1:n){
  Dcv[i,] = abs(xtrain[i] - xtrain)
}
max0 = max(Dcv)*2; min0 =quantile(Dcv, 0.01)
hs = exp(seq(log(min0), log(max0), length.out = 20))
```

**Bedeutung**:
- `Vcv`/`Dcv` werden für das Auto-Tuning genutzt (unabhängig von `eps`/`D` aus Kalibration).
- `hs` ist ein logarithmisch gleichabständiges Grid zwischen kleinem und großem Distanzmaßstab.

#### 2) Auto-Tuning ausführen und `h` setzen

```34:38:Coding/LCP-main/man/examples/example2.R
myLCR = LCPmodule$new(H =D[order1, order1], V = eps[order1], h = .2, alpha = alpha, type = "distance")
auto_ret = myLCR$LCP_auto_tune(V0 =Vcv, H0 =Dcv, hs = hs, B = 2, delta =alpha/2, lambda = 1, trace = TRUE)
myLCR$h = auto_ret$h
myLCR$lower_idx()
```

**Bedeutung**:
- `auto_ret$h` ist das ausgewählte Bandwidth (oder `NA`).
- Nach dem Setzen von `h` müssen `lower_idx()` und `cumsum_unnormalized()` erneut ausgeführt werden, weil `exp(-D/h)` sich ändert.

#### 3) Inferenz & Plot

`example2.R` plottet „Truth“ vs „LCP“ (kein CP-Baseline-Plot).

---

## Wie adaptiert man die Beispiele auf echte Regression?

Die Beispiele umgehen ein Regressionsmodell, indem sie \( \hat\mu(x)=0 \) und \(V=|Y|\) nutzen.
Für echte Daten ist das typische Muster:

1. Fit ein Regressionsmodell auf Train.
2. Berechne auf Kalibration Residuen \(r_i = y_i - \hat\mu(x_i)\).
3. Setze \(V_i = |r_i|\) (oder ein anderes Score-Design).
4. Baue eine Distanzfunktion auf `x` (Feature-Space) und erzeuge `D`, `Dnew`.
5. Wende LCP an und konstruiere Intervall(e) um \(\hat\mu(x)\), z.B. \([\hat\mu(x)-\delta(x), \hat\mu(x)+\delta(x)]\).

Die im Artefakt sichtbare Implementierung liefert primär \(\delta(x)\) (Score-Schwelle).

