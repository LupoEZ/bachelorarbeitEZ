## Datei: `LCP-main/R/LCPhelpers.R` (Hilfsfunktionen & Simulatoren)

Diese Datei enthält unterstützende Funktionen, die teils für Beispiele genutzt werden (Simulation), teils als Hilfs-API im Paket liegen (Distanz, Default-Distanzkonstruktion).

---

### `dist(x, x1)`

**Zweck**: Distanz zwischen einem Punkt/Vector `x1` und einer Menge `x`.

**Verhalten (Observed)**:
- Wenn `x` skalar oder \(n\times 1\): gibt elementweise \(|x-x1|\) zurück.
- Wenn `x` Matrix \(n\times p\) (mit \(p>1\)):
  - berechnet pro Zeile \(i\): \(\sqrt{\frac{1}{p}\sum_j (x_{ij}-x1_j)^2}\)
  - also euklidische Distanz, normalisiert durch \(p\) (RMS-artig).

**Code-Referenz**: `R/LCPhelpers.R` Zeilen 1–16

Pseudocode:

```text
function dist(x, x1):
    if x is vector OR x has 1 column:
        return abs(x - x1)
    else:
        tmp[i] = sqrt( (1/p) * sum_j (x[i,j] - x1[j])^2 )
        return tmp
```

---

### `train_test_split(x, y, test_ratio, random_state=NULL)`

**Zweck (Intended)**: Teilt Daten in Train/Test auf, optional mit reproduzierbarem Seed.

**Code-Referenz**: `R/LCPhelpers.R` Zeilen 18–47

**Observed Issues (wichtig für Reimplementierung / Nutzung)**:
- `set.seed(seed, ...)` verwendet `seed`, aber Parameter heißt `random_state` (Zeile 30).
- `lltrain = setdiff(1:n, ll_test)` referenziert `ll_test` (Zeile 36), aber Variable heißt `lltest`.
- `return(list(xtrain = xtrian, ...))` referenziert `xtrian` (Zeile 45), aber Variable heißt `xtrain`.

Diese Funktion ist daher in der vorliegenden Form sehr wahrscheinlich **nicht lauffähig**, ohne Korrekturen.

**Semantik (aus Code ableitbar)**:
- Wählt `ceil(n * test_ratio)` Indizes zufällig als Test.
- Train sind die restlichen Indizes.
- Stellt sicher, dass bei `p==1` die Outputs Matrixform behalten.
- Bei gesetztem Seed wird der globale RNG-Zustand in `.GlobalEnv$.Random.seed` gesichert und am Ende wiederhergestellt.

Pseudocode (korrigiert auf Basis der intendierten Struktur):

```text
function train_test_split(x, y, test_ratio, random_state=None):
    if random_state is not None:
        save current RNG state
        set RNG seed to random_state

    n = len(y)
    p = ncol(x)
    n_test = ceil(n * test_ratio)
    idx_test = sample(1..n, n_test, without_replacement)
    idx_train = setdiff(1..n, idx_test)

    x_train = x[idx_train, :]
    y_train = y[idx_train]
    x_test  = x[idx_test, :]
    y_test  = y[idx_test]

    if p == 1:
        ensure x_train and x_test are matrices with 1 column

    restore RNG state (if saved)
    return {xtrain, ytrain, xtest, ytest}
```

---

### `LCPdefault_distance(utangent, uorthogonal, estimated_sds, xtrain, xcalibration, xtest)`

**Zweck (Observed)**: Konstruiert eine **kombinierte Distanzmatrix** (Kalibration/Kalibration und Test/Kalibration) aus mehreren Komponenten:

- `Hdist1`: Distanz in einem „SD-Raum“ (basierend auf `estimated_sds`)
- `Hdist2`: Distanz in Projektion auf `utangent` (optional)
- `Hdist3`: Distanz in Projektion auf `uorthogonal` (optional)

und skaliert/gewichtet diese Komponenten über empirische Mittelwerte (`s01`, `s023`) sowie ein Gewicht `w`.

**Outputs (Observed)**:
- `Hcv`: Trainings-Distanzmatrix (für die `xtrain`-Punkte), Dimension \(n\times n\)
- `H`: Kalibrations-Distanzmatrix, Dimension \(n_0\times n_0\)
- `Hnew`: Test→Kalibration, Dimension \(m\times n_0\)
- `HnewT`: Kalibration→Test, Dimension \(n_0\times m\)

**Code-Referenz**: `R/LCPhelpers.R` Zeilen 50–178

**Schritt-für-Schritt (Observed)**:

1. Lese `estimated_sds` als dreiteilige Liste:
   - `z = estimated_sds[[1]]` (Training)
   - `z0 = estimated_sds[[2]]` (Kalibration)
   - `z1 = estimated_sds[[3]]` (Test)
2. Baue `Hdist1` über `dist(z0, z0[j])`, `dist(z1, z0[j])`, `dist(z1, z1[j])`.
3. Optional: baue `Hdist2` über Projektionen \(x \mapsto x^\top u_{\text{tangent}}\).
4. Optional: baue `Hdist3` über Projektionen \(x \mapsto x^\top u_{\text{orthogonal}}\).
5. Skaliere Komponenten:
   - `s01` = Mittelwert off-diagonal von `Hdist1cv`
   - `s02` = Mittelwert off-diagonal von `Hdist2cv` (oder 0)
   - `s03` = Mittelwert off-diagonal von `Hdist3cv` (oder 0)
   - `w = s02/(s02+s03)` (falls `uorthogonal` fehlt: `w=0`)
6. Kombiniere `Hdist2`/`Hdist3` zu `Hdist23 = (1-w)*Hdist2 + w*Hdist3`.
7. Skaliere Gesamtdistanzen:
   - `Hcv = a*Hdist1cv/s01 + Hdist23cv/s023`
   - `tmp = a*Hdist1/s01 + Hdist23/s023`
8. Extrahiere Blöcke aus `tmp`:
   - `H = tmp[1:n0, 1:n0]`
   - `Hnew = tmp[-(1:n0), 1:n0]`
   - `HnewT = tmp[(1:n0), -(1:n0)]`

Pseudocode (konzeptionell):

```text
function LCPdefault_distance(utangent, uorthogonal, estimated_sds, xtrain, xcal, xtest):
    build distance components Hdist1, Hdist2, Hdist3 on (cal + test)
    build corresponding Hdist*cv on training set
    compute scaling s01 and s023 and mixing weight w
    tmp = Hdist1/s01 + Hdist23/s023
    split tmp into H (cal/cal), Hnew (test/cal), HnewT (cal/test)
    return Hcv (train/train), H, Hnew, HnewT
```

**Hinweis (Inferred)**:
- Diese Funktion ist ein „Convenience Builder“ für Distanzen; der Kernalgorithmus erwartet letztlich nur `H`/`Hnew`/`HnewT` (und Score-Sortierung).

---

## Simulatoren für die Beispiele

### `sim_data_generator_1D_example2(sim_name, n=1000, n0=1000, m=1000, alpha=0.05)`

**Zweck**: Erzeugt 1D-Simulationsdaten für `man/examples/example2.R` (Uniform-Inputs).

**Code-Referenz**: `R/LCPhelpers.R` Zeilen 182–227

**Datenmodell (Observed)**:
- Training: `x ~ U(-2,2)`, `y = s(x) * N(0,1)`
- Kalibration: `x0 ~ U(-2,2)`, `y0 = s(x0) * N(0,1)`
- Test: `x1 ~ U(-2,2)` sortiert, `y1 = s(x1) * N(0,1)`
- Noise-Scale `s(x)` hängt von `sim_name` ab:
  - `1D_setA`: \(|\sin(x)|\)
  - `1D_setB`: \(|\cos(x)|\)
  - `1D_setC`: \(|x|\)
  - `1D_setD`: konstant 1
- `truePI`: „Ground Truth“ Prediction Interval für \(Y \sim N(0, s(x)^2)\):
  - Untere Grenze: `qnorm(alpha/2) * s1`
  - Obere Grenze: `qnorm(1-alpha/2) * s1`

Pseudocode:

```text
function sim_data_generator_1D_example2(sim_name, n, n0, m, alpha):
    define s(x) depending on sim_name
    x  = runif(n, -2, 2);    y  = s(x)  * randn(n)
    x0 = runif(n0,-2, 2);    y0 = s(x0) * randn(n0)
    x1 = runif(m, -2, 2); sort x1; y1 = s(x1) * randn(m)
    truePI[:,0] = qnorm(alpha/2)    * s(x1)
    truePI[:,1] = qnorm(1-alpha/2)  * s(x1)
    return matrices xtrain/xcalibration/xtest and y* plus truePI
```

### `sim_data_generator_1D_example1(sim_name, n=1000, n0=1000, m=1000, alpha=0.05)`

**Zweck**: Erzeugt 1D-Simulationsdaten für `man/examples/example1.R` (Normal-Inputs).

**Code-Referenz**: `R/LCPhelpers.R` Zeilen 229–274

Unterschied zu `example2` (Observed):
- `x`, `x0`, `x1` werden mit `rnorm(...)` statt `runif(...)` erzeugt.
- Restliche Struktur (Noise-Scale, truePI) ist analog.

---

## Rd-Dokumentation (man/)

Die Dateien `man/sim_data_generator_1D_example1.Rd` und `man/sim_data_generator_1D_example2.Rd` sind automatisch generiert und spiegeln die Signaturen der beiden Simulatorfunktionen.

