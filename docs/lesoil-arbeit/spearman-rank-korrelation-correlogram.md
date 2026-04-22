# Lesoil et al.: Spearman Rank Correlation – Berechnung + Visualisierung (Correlogram mit Dendrogrammen)

Diese Dokumentation erklärt **exakt** (mit Code-Referenzen im Repo), wie Lesoil et al. in ihrem Artefakt die **Spearman-Rank-Korrelationsmatrix** über Inputs/Workloads berechnen und wie daraus die **Visualisierung als (geclusterter) Correlogram-Plot** entsteht.

Der zentrale Use-Case (RQ1) ist: *Bleiben Rankings der Konfigurationen über unterschiedliche Inputs/Workloads konsistent?*

> Wichtig: Die Spearman-Korrelation wird dabei **über Konfigurationen** berechnet.
> Jeder Input/Workload wird als Vektor über Konfigurationen betrachtet (z.B. Performancewerte oder eine andere Metrik pro Konfiguration).


## 1) Datenmodell: Was ist ein „Input/Workload-Vektor“?

In Lesoils RQ1 wird für ein System `ns` und eine Ziel-Dimension `dim` (z.B. `time`, `cps`, `conflicts`, ...) pro Input/Workload `i` ein Vektor

- \(v_i = [m(i,c_1), m(i,c_2), ..., m(i,c_n)]\)

gebildet, wobei \(m(i,c)\) der Messwert der Dimension `dim` für Input/Workload `i` unter Konfiguration `c` ist.

Konkreter im Code: es wird jeweils auf eine Spalte `dim` in einem DataFrame je Input/Workload zugegriffen, z.B.

- `data[ns, i][dim]` und `data[ns, j][dim]`

und daraus wird Spearman berechnet.

Siehe:
- Funktion `plot_correlationmatrix_dendogram(ns, dim)` in input_sensitivity: [input_sensitivity/src/main/Main results.ipynb](../../../input_sensitivity/src/main/Main%20results.ipynb#L193-L259)
- Funktion `get_groups(ns, dim, n_clusters=4)` in Lesoil Arbeit: [Lesoil Arbeit/groups.ipynb](../../../Lesoil%20Arbeit/groups.ipynb#L164-L224)


## 2) Korrelationsmatrix: Spearman über Konfigurationen

Für \(N\) Inputs/Workloads wird eine \(N \times N\) Matrix `corr` konstruiert.

### 2.1 Matrix initialisieren

- `corr = [[0 for x in range(inputs_nb)] for y in range(inputs_nb)]`

Siehe: [input_sensitivity/src/main/Main results.ipynb](../../../input_sensitivity/src/main/Main%20results.ipynb)

Konkreter Code-Block: [Matrix-Berechnung + Plot-Setup](../../../input_sensitivity/src/main/Main%20results.ipynb#L193-L259)

### 2.2 Diagonale setzen

- Für `i == j`: `corr[i][j] = 1`

Interpretation: ein Workload korreliert perfekt mit sich selbst.

### 2.3 Spearman für jedes Paar \((i,j)\)

- Für `i != j`: `corr[i][j] = sc.spearmanr(data[ns, i][dim], data[ns, j][dim]).correlation`

Wichtig:
- `sc.spearmanr(x, y)` arbeitet auf zwei gleich langen Vektoren `x`, `y`.
- In RQ1 sind diese Vektoren die Werte der Metrik `dim` über **Konfigurationen**.
- Spearman korreliert damit **Ranking-Konsistenz** der Konfigurationen zwischen zwei Inputs.

Siehe:
- [input_sensitivity/src/main/Main results.ipynb](../../../input_sensitivity/src/main/Main%20results.ipynb#L193-L259)
- [Lesoil Arbeit/groups.ipynb](../../../Lesoil%20Arbeit/groups.ipynb#L164-L224)


## 3) NaNs behandeln: `fillna(0)`

Nach dem Aufbau wird `corr` in eine DataFrame-Matrix `df` überführt und NaNs werden ersetzt:

- `df = pd.DataFrame(corr)`
- `df = df.fillna(0)`

Motivation im Kommentar: NaN kann entstehen, wenn eine Distribution „degenerate“ ist (z.B. alle Werte gleich), womit Spearman nicht sinnvoll definiert ist.

Siehe:
- [input_sensitivity/src/main/Main results.ipynb](../../../input_sensitivity/src/main/Main%20results.ipynb#L213-L226)
- [Lesoil Arbeit/groups.ipynb](../../../Lesoil%20Arbeit/groups.ipynb#L184-L197)


## 4) Hierarchisches Clustering: `linkage(..., method="ward")`

Zur visuellen Gruppierung ähnlicher Inputs wird hierarchisches Clustering über der Matrix (als DataFrame) verwendet:

- `links = linkage(df, method="ward")`
- `order = leaves_list(links)`

Kommentare im Code begründen „ward“ als Default und nennen Alternativen (single/centroid/average/complete) als weniger geeignet.

Siehe:
- [input_sensitivity/src/main/Main results.ipynb](../../../input_sensitivity/src/main/Main%20results.ipynb#L220-L226)
- Varianten-Funktion (Matrix wird als Argument übergeben): [input_sensitivity/src/other/time.ipynb](../../../input_sensitivity/src/other/time.ipynb#L380-L470)


## 5) Masking: Dreieck ausblenden (Symmetrie der Matrix)

Die Korrelationsmatrix ist symmetrisch; das Artefakt blendet deshalb ein Dreieck aus.

Im Code:

- `mask = np.zeros_like(corr, dtype=np.bool)`
- danach wird (in der geclusterten Ordnung) gesetzt:
  - `if i>j: mask[order[i]][order[j]] = True`

Anschließend wird die `mask` in `sns.clustermap(..., mask=mask, ...)` genutzt.

Hinweis:
- Der Kommentar spricht von „upper triangle“, die konkrete Bedingung `i>j` maskiert aber das eine Dreieck in der gewählten Index-Konvention.
- Entscheidend ist: **ein Dreieck wird ausgeblendet**, um Redundanz zu reduzieren.

Siehe:
- [input_sensitivity/src/main/Main results.ipynb](../../../input_sensitivity/src/main/Main%20results.ipynb#L229-L238)
- [Lesoil Arbeit/groups.ipynb](../../../Lesoil%20Arbeit/groups.ipynb#L200-L209)


## 6) Plot: `seaborn.clustermap` (Correlogram + Dendrogramme)

Die eigentliche Visualisierung ist `sns.clustermap(...)`, das Heatmap + Dendrogramme kombiniert.

Typische Parameter (RQ1):
- `cmap="vlag"` (divergierende Farbskala: negativ/0/positiv)
- `mask=mask`
- `method="ward"`
- `figsize=(13, 13)`
- `vmin=-1` (wichtig: volle Spearman-Spanne \([-1,1]\) sichtbar halten)
- `cbar_kws={"ticks": ...}`

Danach werden die Achsenlabels/Ticks reduziert:
- Ticklabels entfernt (bei vielen Inputs nicht darstellbar)
- `xlabel`/`ylabel` gesetzt (z.B. „Inputs“ / „Input videos“)

Speichern:
- `plt.savefig(...)`

Siehe:
- RQ1 Plot-Funktion: [input_sensitivity/src/main/Main results.ipynb](../../../input_sensitivity/src/main/Main%20results.ipynb#L238-L259)
- Skalen-/Reviewer-Kommentar zu `vmin=-1`: [input_sensitivity/src/other/time.ipynb](../../../input_sensitivity/src/other/time.ipynb#L430-L470)


## 7) (Optional) Gruppen aus dem Dendrogramm: `cut_tree`

Manchmal wird das Dendrogramm nach dem Plot in eine feste Anzahl Gruppen geschnitten:

- `cut_tree(links, n_clusters=k)`

Beispiel:
- In [input_sensitivity/src/other/time.ipynb](../../../input_sensitivity/src/other/time.ipynb#L430-L470) wird direkt `cut_tree(..., n_clusters=4)` zurückgegeben.
- In [Lesoil Arbeit/groups.ipynb](../../../Lesoil%20Arbeit/groups.ipynb#L214-L224) wird die `cut_tree`-Zuweisung in ein Dictionary `group_id -> [input_indices]` umgewandelt.


## 8) Minimaler Algorithmus (als Ablauf, ohne Implementierungsdetails)

1. Pro Input/Workload `i`: hole den Vektor `v_i` (Metrikwerte über Konfigurationen).
2. Baue eine \(N\times N\) Matrix `corr`:
   - `corr[i][j] = 1` falls `i==j`
   - sonst `Spearman(v_i, v_j)`
3. `df = DataFrame(corr)` und `df.fillna(0)`
4. `links = linkage(df, method="ward")`, `order = leaves_list(links)`
5. Maskiere ein Dreieck (symmetrische Redundanz) unter Berücksichtigung von `order`.
6. Plotte `sns.clustermap(df, ...)` und speichere.
7. Optional: `cut_tree(links, n_clusters=k)` für Gruppen.


## 9) Übertragung auf „Intervallbreiten“ (Uncertainty-Metrik) im BachelorarbeitEZ-Artefakt

Wenn du Lesoils Idee für Unsicherheit statt Performance nachbauen willst, ersetzt du in Schritt (1) den Vektor `v_i`:

- Lesoil: `v_i[c] = performance(i, c)`
- UQ-Variante: `v_i[c] = interval_width(i, c)`

In deinem Artefakt wird `interval_width` pro Test-Sample als `pi_upper - pi_lower` gespeichert:
- Berechnung + Write in `predictions_test.csv`: [BachelorarbeitEZ/code/pipeline.py](../../code/pipeline.py#L428-L478)

Wichtig für Spearman:
- Spearman braucht **gepaarte** Werte über dieselben Konfigurationen.
- Das klappt direkt, wenn du für jedes Workload-Paar über dieselbe Menge `config_id` vergleichst.

Splits sind deterministisch über `random_state` (solange die Workload-Daten nach `dropna` identisch sind):
- [BachelorarbeitEZ/code/ml.py](../../code/ml.py#L79-L124)

