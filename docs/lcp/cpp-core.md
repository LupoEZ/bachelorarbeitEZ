## Datei: `LCP-main/src/LCPcpp.cpp` (C++/Armadillo Kern)

Diese Datei implementiert den **entscheidenden Kernalgorithmus** in C++ (via RcppArmadillo).
Für eine sprachunabhängige Reimplementierung ist dieses Kapitel das wichtigste zusammen mit [`algorithm.md`](algorithm.md).

**Code-Referenz (Datei)**: `src/LCPcpp.cpp` Zeilen 1–204

---

## Allgemeine Vorbedingungen (Observed aus Nutzung)

- `V` muss **sortiert** sein (nicht absteigend), und der letzte Eintrag ist `Inf`.
  - Der Code kommentiert explizit, dass `V` „extended“ ist (Zeilen 9–11, 38–41).
- `Hnew`/`HnewT` sind **Gewichte** (nicht Distanzen); im R-Wrapper werden Distanzen vorher exponentiert (`exp(-D/h)`).
- Dimensionen:
  - \(n = len(V)\), \(n_0 = n-1\)
  - `Hnew`: \(m \times n_0\)
  - `HnewT`: \(n_0 \times m\)

---

## 1) `arma::vec id_low_search(arma::vec& V)`

**Zweck**: Berechnet für jedes `V[i]` den Index des **letzten strikt kleineren** Elements.
Das ist die zentrale Tie-Handling-Struktur (`id_low`), die in R „lower index“ genannt wird.

**Code-Referenz**: `src/LCPcpp.cpp` Zeilen 13–24

**Mechanik (Observed)**:
- `it` startet bei `-1`.
- Für jedes `i` wird `it` so lange erhöht, wie `V[it+1] < V[i]`.
- `id_low[i] = it`.

Pseudocode:

```text
function id_low_search(V_plus_sorted):
    it = -1
    for i in 0..n-1:
        while V_plus_sorted[it+1] < V_plus_sorted[i]:
            it += 1
        id_low[i] = it
    return id_low
```

**Interpretation**:
- Wenn `V` strikt steigt: `id_low[i] = i-1`.
- Bei Ties (z.B. `V[i]==V[i-1]`): `id_low[i]` bleibt gleich wie bei `i-1`.

---

## 2) `arma::vec q_low_compute(arma::vec& id_low, arma::mat& Qcumsum)`

**Zweck**: Extrahiert pro Zeile den kumulativen Gewichtswert bis `id_low(i)`.

**Code-Referenz**: `src/LCPcpp.cpp` Zeilen 27–36

**Mechanik (Observed)**:
- `q_low[i] = 0`, wenn `id_low[i] < 0`
- sonst `q_low[i] = Qcumsum(i, id_low(i))`

Pseudocode:

```text
function q_low_compute(id_low, Qcumsum):
    for i in 0..len(id_low)-1:
        if id_low[i] >= 0:
            q_low[i] = Qcumsum[i, id_low[i]]
        else:
            q_low[i] = 0
    return q_low
```

---

## 3) `List LCP_construction_path_distance(...)` (Hauptalgorithmus)

**Zweck**: Berechnet `alphas` (Matrix) für `m` Testpunkte und `n` Kandidatenwerte in `V` (inkl. `Inf`).

**Code-Referenz**: `src/LCPcpp.cpp` Zeilen 44–159

### Signatur & Inputs

```44:48:Coding/LCP-main/src/LCPcpp.cpp
List LCP_construction_path_distance(arma::vec& V, arma::vec& id_low, arma::vec& q_low, arma::vec& qn, arma::mat& Hnew, arma::mat& HnewT){
  int m = Hnew.n_rows;
  int n = V.n_elem;
  int n0 = n-1;
```

**Inputs (Semantik)**:
- `V`: `V_plus` (sortiert, letzte Komponente `Inf`)
- `id_low`: lower-index Struktur zu `V`
- `q_low`: pro Kalibrationspunkt Gewichtsmass strikt unterhalb des eigenen Scores
- `qn`: pro Kalibrationspunkt Gesamtgewicht (Row-Sum)
- `Hnew`: Gewichte Test→Kalibration
- `HnewT`: Gewichte Kalibration→Test

### Output

Der Rückgabewert ist eine `List` mit:
- `alphas`: Matrix \(m \times n\)
- `vs`: `V` (durchgereicht)

Code-Referenz: `src/LCPcpp.cpp` Zeilen 157–158

### Schritt 1: `theta` aufbauen (Test→Kalibration kumuliert)

**Idee (Observed)**:
`theta[t,k]` wird für jeden Testpunkt `t` und Kandidatenindex `k` aufgebaut, indem immer dann Gewichtsspalten von `Hnew` addiert werden, wenn `id_low[k]` steigt.

Code-Referenz: `src/LCPcpp.cpp` Zeilen 56–66

Pseudocode:

```text
theta = zeros(m, n)
for k in 1..n-1:
    theta[:,k] = theta[:,k-1]
    if id_low[k] > id_low[k-1]:
        for j in (id_low[k-1]+1) .. id_low[k]:
            theta[:,k] += Hnew[:,j]
qn_new = theta[:,n0]
```

**Interpretation (Inferred aus Struktur)**:
- `qn_new[t]` ist die Gesamtgewichtsumme von Testpunkt `t` zu allen Kalibrationspunkten (unnormalisiert).

### Schritt 2: pro Testpunkt `t` die Zähllogik ausführen

Code-Referenz: `src/LCPcpp.cpp` Zeilen 68–155

Der Code berechnet pro Kalibrationspunkt `j` zwei normalisierte Größen:

```69:73:Coding/LCP-main/src/LCPcpp.cpp
arma::vec normalizers = qn + HnewT.col(i);
arma::vec p1 = (q_low+HnewT.col(i))/normalizers;
arma::vec p2 = q_low/normalizers;
```

Dann wird die testpunkt-spezifische Schwelle `ttheta` normalisiert:

```80:83:Coding/LCP-main/src/LCPcpp.cpp
ttheta_i(n0) =theta(i, n0);
ttheta_i = ttheta_i/(qn_new(i)+1.0);
ttheta_i0 = ttheta_i0/(qn_new(i)+1.0);
```

Anschließend werden drei Indexmengen gebildet:

```84:90:Coding/LCP-main/src/LCPcpp.cpp
arma::uvec idA1 = find(p1 < ttheta_i0);
arma::uvec idA2 = find(p2 >= ttheta_i0);
arma::uvec idA3 = find((p2 < ttheta_i0) && (p1 >= ttheta_i0));
...
arma::vec pA3 = id_low(idA3);
```

**Hinweis (Observed/Open Question)**:
- In Armadillo ist elementweises AND üblicherweise `%` (z.B. `(cond1) % (cond2)`). Hier steht `&&` (Zeile 86). Das ist für eine Reimplementierung relevant: gemeint ist inhaltlich die Schnittmenge der beiden Bedingungen.

### Schritt 3: Sortieren + Two-Pointer Counting

Der Code sortiert die Listen `pA1`, `pA2`, `pA3` und iteriert dann `k=0..n-1`.
Für jedes `k` erhöht er Zeiger, solange die Listenwerte unter der aktuellen Schwelle liegen und setzt:
\[
alphas[t,k] = \frac{itA1 + itA2 + itA3}{n_0 + 1}
\]

Code-Referenz: `src/LCPcpp.cpp` Zeilen 94–155

Pseudocode (konzeptionell identisch):

```text
list1 = sort(p1[A1])
list2 = sort(p2[A2])
list3 = sort(id_low[A3])

for k in 0..n0:
    c1 = count(list1 < ttheta[k])
    c2 = count(list2 < ttheta[k])
    c3 = count(list3 < id_low[k])
    alphas[t,k] = (c1 + c2 + c3) / (n0 + 1)
```

**Implementierungsdetail (Observed)**:
- Statt jedes Mal neu zu zählen, nutzt der Code Pointer (`itA1`, `itA2`, `itA3`) und läuft `k` monoton hoch.
- Der Code nutzt häufig `&` statt `&&` in Bedingungen (z.B. Zeile 120). Für boolsche Werte funktioniert das, aber ohne Short-Circuit.

---

## 4) `List LCP_construction_distance_loop(...)` (LOO-Hilfsroutine)

**Zweck**: Führt `LCP_construction_path_distance` „leave-one-out“ für jedes Element aus.
Wird in `autoTune_distance` genutzt, um Mittelwerte/Inf-Wahrscheinlichkeit zu schätzen.

**Code-Referenz**: `src/LCPcpp.cpp` Zeilen 162–201

**Mechanik (Observed)**:
- Für jedes `i` wird ein neues Problem konstruiert, in dem Punkt `i` aus der Kalibrationsmenge entfernt wird.
- Dabei werden `q_low` und `id_low` angepasst, falls die entfernte Beobachtung unterhalb einer Tie-Gruppe liegt.
- `Hnew`/`HnewT` werden aus der ursprünglichen `H` entnommen, so dass der entfernte Punkt als Testpunkt behandelt wird.

Pseudocode (Struktur):

```text
function LCP_construction_distance_loop(V_plus, Qcumsum, H):
    id_low = id_low_search(V_plus)
    q_low  = q_low_compute(id_low, Qcumsum)
    for i in 0..n-1:
        build Vi, id_low_i, q_low_i, qn_i by removing element i
        build Hnew, HnewT from H rows/cols involving i
        Vi[last] = Inf
        id_low_i[last] = n-2
        alphas[i,:] = LCP_construction_path_distance(Vi, id_low_i, q_low_i, qn_i, Hnew, HnewT).alphas[0,:]
    return {alphas, vs=V_plus}
```

**Code-Hinweise (Observed)**:
- Die Adjustierung `if(i <= id_low(i2))` (Zeilen 183–186) reduziert `q_low_i` und `id_low_i`, um die entfernte Spalte korrekt „aus den lower-masses“ zu entfernen.

---

## Reimplementierungs-Checkliste (C++-Kern)

- **Indexing**: In C++ ist alles 0-basiert; in R ist vieles 1-basiert. Bei Neuimplementierung konsistent bleiben.
- **Sortierung**: `V` und alle Distanz-/Gewichts-Matrizen müssen in derselben Ordnung liegen.
- **Inf**: Letzter Kandidat muss `+∞` sein, sonst kann `LCP_alpha` keinen „Inf“-Fall modellieren.
- **Numerik**: `exp(-d/h)` kann bei großen `d/h` unterlaufen; ggf. stabile Repräsentation nötig (abhängig von Zielumgebung).

