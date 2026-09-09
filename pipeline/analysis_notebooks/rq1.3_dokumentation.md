# RQ1.3 – Konzept: Workload-Gruppen auf Basis von Performance-Profilen

Dieses Dokument beschreibt das **konzeptuelle** Vorgehen für RQ1.3:
Gruppierung von Workloads anhand ähnlicher Performance-Profile sowie eine
eigene Erweiterung zur Bewertung, ob entstehende Gruppen auch **relevant
unterschiedlich** sind.

Der Fokus liegt auf der **Performance-Gruppierung**. Unsicherheits-Gruppierungen
können später analog aufgebaut werden, sind hier aber nicht Gegenstand.

---

## 1. Ausgangspunkt: Vorgehen von Lesoil et al.

Lesoil et al. untersuchen in ihrer Arbeit zur Input-Sensitivität unter anderem,
ob sich Inputs (z. B. Videos, Programme, Dateien) anhand ihrer
**Performance-Verteilungen über Konfigurationen** gruppieren lassen
(in ihrer Arbeit typischerweise als RQ4 formuliert).

### 1.1 Grundidee

Die zentrale Annahme lautet:

> Inputs mit ähnlichen Performance-Profilen über Konfigurationen lassen sich
> zu Gruppen zusammenfassen. Innerhalb einer Gruppe verhalten sich Inputs
> ähnlich; zwischen Gruppen können sich Verhalten und relevante
> Konfigurationseinflüsse unterscheiden.

Ziel ist damit nicht nur Visualisierung, sondern eine operative Strukturierung
des Input-Raums.

### 1.2 Ablauf in der Originalarbeit

Lesoil et al. gehen im Kern in drei Schritten vor:

#### Schritt A – Ähnlichkeit über Spearman-Rangkorrelation

Für jedes Paar von Inputs $i$ und $j$ wird die Spearman-Rangkorrelation
zwischen ihren Performance-Vektoren berechnet.

- Entität: Input / Workload
- Achse des Vergleichs: Konfigurationen
- Wert: **gemessene Performance** (nicht Modellvorhersage)

Konzeptionell:

$$
\text{corr}(i,j) = \mathrm{Spearman}\big(P_i, P_j\big)
$$

wobei $P_i$ die gemessene Performance von Input $i$ über alle betrachteten
Konfigurationen ist.

Ergebnis ist eine symmetrische Korrelationsmatrix Input × Input.

#### Schritt B – Hierarchisches Clustering und Gruppenbildung

Auf Basis der Korrelationsmatrix wird hierarchisches Clustering durchgeführt:

- Linkage: **Ward**
- Distanz: standardmäßig euklidisch auf der Korrelationsstruktur
- Schnitt in eine manuell gewählte Anzahl Gruppen (`n_clusters`)

Begründung bei Lesoil et al. für Ward (sinngemäß):

- Single-Link erzeugt viele sehr kleine Gruppen
- Centroid/Average spaltet eher homogene Gruppen
- Complete-Link erzeugt eher unausgewogene Gruppen

Die Anzahl der Gruppen wird **manuell** festgelegt und systemspezifisch
gewählt.

Zusätzlich wird die Korrelationsstruktur typischerweise als Clustermap
visualisiert (Korrelationsheatmap + Dendrogramm). Clustering und Plot basieren
dabei auf derselben hierarchischen Berechnung.

#### Schritt C – Beschreibung der Gruppen durch Kennzahlen

Nach dem Schnitt in Gruppen berechnen Lesoil et al. **pro Gruppe** eine Reihe
von Indikatoren und vergleichen deren Mittelwerte deskriptiv zwischen Gruppen.
Einen formalen Signifikanztest zwischen Gruppen nutzen sie in der betrachteten
RQ4-Auswertung nicht; der Vergleich ist im Wesentlichen deskriptiv
(„compare their average value in the different groups“).

Die Indikatoren lassen sich grob in drei Bereiche teilen:

1. **Input-Meta-Properties**
   - systemspezifische Eigenschaften der Inputs
   - Beispiele: Spatial/Temporal Complexity bei Videos, LOC bei Programmen,
     Dateigröße etc.
   - Aggregation: Mittelwert (teilweise mit Std) über die Inputs einer Gruppe

2. **Konfigurationseinfluss (Feature-Importances / Effekte)**
   - pro Input innerhalb der Gruppe werden Modelle auf die Performance gefittet
   - Random-Forest-Importances und/oder lineare Koeffizienten
   - Aggregation: Verteilung bzw. Mean/Std der Importances/Koeffizienten über
     die Inputs der Gruppe
   - Zweck: Welche Optionen wirken in dieser Gruppe besonders stark?

3. **Performance-Verhalten**
   - Intra-Gruppen-Korrelationen
   - mittleres Performance-Niveau
   - Performance-Ratios (Transferierbarkeit guter Konfigurationen innerhalb
     der Gruppe)

Für die vorliegende Adaption ist vor allem Punkt 3 zentral, weil er direkt das
Performance-Verhalten der Gruppen beschreibt.

---

## 2. Adaption für diese Bachelorarbeit

### 2.1 Was übernommen wird

Aus Lesoil et al. wird die mathematische Grundstruktur übernommen:

1. Spearman-Rangkorrelation Workload × Workload über Konfigurationen
2. Hierarchisches Clustering mit Ward
3. Schnitt des Dendrogramms in Gruppen
4. Berechnung gruppenbezogener Performance-Kennzahlen

Fachliche Entsprechungen:

| Lesoil et al. | Diese Arbeit |
|---|---|
| Input / Video / Programm | Workload |
| Performance-Dimension `dim` | gemessene Performance `y_true` |
| Konfigurationen | `config_id` |
| Gruppen von Inputs | Gruppen von Workloads |

Wichtig: Auch hier basiert die **Performance-Gruppierung** auf gemessenen
Werten (`y_true`), nicht auf Vorhersagen eines Machine-Learning-Modells und
nicht auf Conformal-Prediction-Intervallen. Dadurch ist die
Performance-Gruppierung unabhängig von `model` und `cp_method`.

### 2.2 Was bewusst anders gemacht wird

Lesoil et al. wählen die Gruppenanzahl manuell und beschreiben Gruppen danach
deskriptiv. Für diese Arbeit ist das nicht ausreichend, weil eine rein formale
Clusterzerlegung wenig bringt, wenn die entstehenden Gruppen inhaltlich kaum
trennscharf sind.

Deshalb zwei zentrale Anpassungen:

#### Anpassung 1 – Iterative Bestimmung der Gruppenanzahl

Statt einer fest vorgegebenen Gruppenzahl:

1. Starte mit $k = 2$ Gruppen.
2. Prüfe, ob die Gruppen nach einer klaren Regel **relevant unterschiedlich**
   sind.
3. Falls ja: erhöhe auf $k = 3$ und prüfe erneut.
4. Wiederhole, solange die Gruppen weiterhin relevant unterschiedlich sind.
5. Stoppe beim letzten gültigen $k$.

Obere Schranke:

$$
k_{\max} = \left\lfloor \frac{n_{\text{workloads}}}{2} \right\rfloor
$$

Falls bereits $k = 2$ keine relevanten Unterschiede liefert:

- Ergebnis der betrachteten Workload-Menge:
  **keine relevanten Performance-Gruppen**

#### Anpassung 2 – Explizite Bewertungsregel „relevant unterschiedlich“

Zusätzlich zur Gruppenbildung wird definiert, wann zwei Gruppen als
unterschiedlich gelten. Die Regel ist bewusst einfach und interpretierbar,
nicht als statistisch optimaler Test gedacht.

Zielantworten pro Workload-Menge:

- Gibt es überhaupt Gruppen, die sich relevant unterscheiden?
- Wie viele solcher Gruppen gibt es maximal?

### 2.3 Betrachtete Workload-Mengen

Die Gruppierung erfolgt getrennt für fachlich sinnvolle Workload-Mengen, z. B.:

- gesamtes System ohne Ladder-Struktur
- bei Ladder-Systemen zusätzlich je Workload-Ladder
- optional zusätzlich der globale Raum über alle Workloads eines
  Ladder-Systems

Die genaue operative Aufteilung der Analyse-Räume ist eine
Implementierungsfrage; konzeptionell gilt:

> Jede Workload-Menge wird separat geclustert und separat auf relevante
> Unterschiedlichkeit geprüft.

---

## 3. Performance-Verhalten von Gruppen und Vergleichbarkeit

Dieser Abschnitt beschreibt ausführlich:

1. welche **Performance-Charaktereigenschaften** einer Gruppe analog zu Lesoil
   et al. berechnet werden,
2. wie daraus ein **einfacher Vergleich** zwischen Gruppen gebaut wird.

### 3.1 Drei Charaktereigenschaften des Performance-Verhaltens

Aus dem Performance-Teil von Lesoil et al. werden drei Eigenschaften
übernommen. Sie beantworten unterschiedliche Fragen und dürfen nicht
vermischt werden.

#### Eigenschaft 1 – Form / Profilähnlichkeit (Intra-Korrelation)

**Frage:**  
Haben die Workloads innerhalb einer Gruppe ähnliche Performance-Profile über
Konfigurationen?

**Berechnung analog Lesoil:**

1. Betrachte alle Workloads einer Gruppe $G$.
2. Nimm alle paarweisen Spearman-Korrelationen zwischen diesen Workloads.
3. Aggregiere diese Korrelationswerte, zentral über den Mittelwert:

$$
C_G = \mathrm{mean}\{\mathrm{Spearman}(P_u, P_v) \mid u,v \in G\}
$$

Optional können zusätzlich Std oder Quartile berichtet werden; für die
Entscheidungsregel reicht zunächst $C_G$.

**Interpretation:**

- hoher $C_G$: Gruppe ist intern homogen bezüglich der Rangfolge über
  Konfigurationen
- niedriger $C_G$: Gruppe ist intern inkonsistent

Diese Kennzahl misst die **Form** der Profile, nicht deren absolute Höhe.

#### Eigenschaft 2 – Niveau / absolute Performance-Höhe

**Frage:**  
Liegt die Gruppe insgesamt eher bei hohen oder niedrigen Performance-Werten?

**Berechnung analog dem Niveau-Gedanken bei Lesoil:**

1. Für jeden Workload $w$ in Gruppe $G$:
   Mittelwert der gemessenen Performance über Konfigurationen:

$$
\ell_w = \mathrm{mean}(y_{\text{true}}(w,\cdot))
$$

2. Für die Gruppe:

$$
L_G = \mathrm{mean}\{\ell_w \mid w \in G\}
$$

Optional zusätzlich Std über die Workloads der Gruppe.

**Interpretation:**

- $L_G$ beschreibt das mittlere Performance-Niveau der Gruppe
- zwei Gruppen können ähnlich korreliert sein, aber auf sehr unterschiedlichem
  Niveau liegen

Diese Kennzahl misst die **Höhe**, nicht die Rangstruktur.

#### Eigenschaft 3 – Transferierbarkeit (Performance-Ratios)

**Frage:**  
Lässt sich eine gute Konfiguration innerhalb der Gruppe von einem Workload auf
einen anderen übertragen?

**Berechnung analog Lesoil (`get_ratios`-Idee):**

Für Workloads derselben Gruppe:

1. Wähle Target-Workload $T$.
2. Bestimme dessen beste Performance $\max(T)$.
3. Wähle Source-Workload $S$ aus derselben Gruppe.
4. Nimm die Konfiguration, die bei $S$ am besten war.
5. Evaluiere diese Konfiguration bei $T$.
6. Bilde das Ratio:

$$
r = \frac{\text{beste Performance von } T}
         {\text{Performance der von } S \text{ übertragenen Config bei } T}
$$

7. Filtere ungültige oder extrem verzerrende Ratios.
8. Aggregiere über viele solche Paare zum Gruppenkennwert:

$$
R_G = \mathrm{mean}(\text{Ratios innerhalb von } G)
$$

Optional: Std und Perzentile der Ratio-Verteilung.

**Interpretation:**

- Ratio nahe 1: gute Configs sind innerhalb der Gruppe gut übertragbar
- großes Ratio: Transfer innerhalb der Gruppe funktioniert schlecht

Diese Kennzahl misst **praktische Übertragbarkeit**, nicht nur Korrelation.

### 3.2 Warum genau diese drei Eigenschaften?

Zusammen decken sie das Performance-Verhalten einer Gruppe ab:

| Eigenschaft | Misst | Typische Aussage |
|---|---|---|
| Intra-Korrelation $C_G$ | Form / Homogenität | „Profile sehen ähnlich aus“ |
| Niveau $L_G$ | absolute Höhe | „Gruppe liegt höher/niedriger“ |
| Ratio $R_G$ | Transfer | „gute Configs bleiben in der Gruppe brauchbar“ |

Damit kann man später begründen, *warum* zwei Gruppen unterschiedlich sind,
ohne sich auf eine einzelne Kennzahl zu verlassen.

### 3.3 Vergleich zweier Gruppen

Für zwei Gruppen $A$ und $B$ werden die drei Kennwerte verglichen.
Jede Eigenschaft liefert einen booleschen Indikator „unterscheidet sich“.

#### Score / Unterschied je Eigenschaft

**Form:**

$$
\Delta_C(A,B) = |C_A - C_B|
$$

Relevant unterschiedlich, wenn:

$$
\Delta_C(A,B) \ge x_C
$$

**Niveau:**

Skalierungsfreundlicher Faktorvergleich:

$$
\Delta_L(A,B) = \frac{\max(L_A, L_B)}{\min(|L_A|, |L_B|) + \varepsilon}
$$

Relevant unterschiedlich, wenn:

$$
\Delta_L(A,B) \ge x_L
$$

**Transfer:**

$$
\Delta_R(A,B) = |R_A - R_B|
$$

Relevant unterschiedlich, wenn:

$$
\Delta_R(A,B) \ge x_R
$$

Die Schwellen $x_C$, $x_L$, $x_R$ sind bewusst einfache, später
kalibrierbare Parameter.

#### Entscheidung auf Paarebene

Zwei Gruppen gelten als relevant unterschiedlich, wenn sie sich in mindestens
$m$ der drei Eigenschaften unterscheiden:

- konservativer Start: $m = 3$
- mögliche Lockerung: $m = 2$

Formal:

$$
\mathrm{different}(A,B)
=
\big[
\mathbf{1}[\Delta_C \ge x_C]
+
\mathbf{1}[\Delta_L \ge x_L]
+
\mathbf{1}[\Delta_R \ge x_R]
\big]
\ge m
$$

### 3.4 Entscheidung auf Schnittebene ($k$ Gruppen)

Für einen Schnitt mit $k$ Gruppen werden alle Gruppenpaare geprüft.

Konservative Regel zum Start:

> Der Schnitt mit $k$ Gruppen ist gültig, wenn **alle** Paare relevant
> unterschiedlich sind.

Weichere Alternative für später:

> Der Schnitt ist gültig, wenn mindestens ein Anteil $p$ der Paare relevant
> unterschiedlich ist.

Zusätzlicher Soft-Guard für interne Kohärenz:

> Jede Gruppe sollte eine Mindest-Intra-Korrelation besitzen, z. B.
> $C_G \ge c_{\min}$.  
> Sonst gilt die Gruppe als zu inkohärent, auch wenn sie sich im Niveau von
> anderen Gruppen unterscheidet.

### 3.5 Iterativer Suchablauf für die Gruppenanzahl

Für eine feste Workload-Menge:

1. Berechne Spearman-Korrelationsmatrix über `y_true`.
2. Berechne Ward-Linkage einmal.
3. Für $k = 2, 3, \dots, k_{\max}$:
   - schneide denselben Linkage-Baum in $k$ Gruppen
   - berechne $C_G$, $L_G$, $R_G$ für jede Gruppe
   - prüfe alle Gruppenpaare auf relevante Unterschiedlichkeit
   - prüfe optional den Soft-Guard zur Intra-Homogenität
4. Merke das größte $k$, das die Regel noch erfüllt.
5. Falls schon $k = 2$ scheitert: keine relevanten Gruppen.

Damit ist das Ergebnis interpretierbar als:

- entweder „keine trennscharfen Performance-Gruppen“
- oder „es gibt $k^*$ Gruppen, die sich nach den gewählten
  Performance-Charakteren relevant unterscheiden“

### 3.6 Vorgeschlagene Startparameter

Die folgenden Werte sind Startvorschläge und Teil des Konzepts, nicht
endgültige Wahrheiten:

| Parameter | Bedeutung | Startvorschlag |
|---|---|---|
| $x_C$ | Mindestunterschied der Intra-Korrelation | $0.15$ |
| $x_L$ | Mindestfaktorunterschied des Niveaus | $1.5$ |
| $x_R$ | Mindestunterschied der mittleren Ratios | $0.25$ |
| $m$ | Anzahl nötiger unterschiedlicher Eigenschaften | zuerst $3$, alternativ $2$ |
| $c_{\min}$ | Mindest-Intra-Korrelation je Gruppe | $0.5$ |
| Paarregel | Wann ist ein $k$-Schnitt gültig? | alle Paare müssen bestehen |
| $k_{\max}$ | obere Gruppengrenze | $\lfloor n/2 \rfloor$ |

Kalibrierungshinweis:

- Wenn das Verfahren zu oft „keine Gruppen“ liefert, zuerst $m$ von 3 auf 2
  lockern.
- Schwellen erst danach anpassen, nicht alle Parameter gleichzeitig.

### 3.7 Abgrenzung: Was dieses Konzept bewusst nicht ist

- kein formaler Signifikanztest zwischen Gruppen
- keine Übernahme von Lesoils Feature-Importance-Analyse als
  Entscheidungsregel
- keine Nutzung von Input-Meta-Properties als Pflichtkriterium für
  „unterschiedlich“
- keine Behauptung, dass Ward allein bereits inhaltlich relevante Gruppen
  liefert

Stattdessen:

> Clustering liefert Kandidatengruppen; die drei Performance-Charaktere
> entscheiden, ob diese Kandidaten für die Auswertung trennscharf genug sind.

---

## 4. Kurzfassung

Lesoil et al.:

1. Spearman auf gemessener Performance
2. Ward-Clustering
3. manueller Gruppenschnitt
4. deskriptive Gruppenbeschreibung

Diese Arbeit (Performance-Teil von RQ1.3):

1. Spearman auf `y_true`
2. Ward-Clustering
3. iterativer Schnitt ab $k=2$ bis maximal $\lfloor n/2 \rfloor$
4. Bewertung der Schnitte über drei Performance-Charaktere:
   - Form (Intra-Korrelation)
   - Niveau (mittleres `y_true`)
   - Transfer (Performance-Ratios)
5. Gruppen gelten nur dann als relevant, wenn sie sich in ausreichend vielen
   dieser Charaktere klar unterscheiden

Damit bleibt die Mathematik nah an Lesoil et al., ergänzt aber ein explizites,
einfaches Kriterium dafür, ob gefundene Gruppen überhaupt einen fachlichen
Unterschied tragen.
