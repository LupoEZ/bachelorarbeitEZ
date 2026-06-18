# XZ: Corpora-, Leiter- und Budget-Plan

## Zweck dieser Notiz
Diese Notiz hält den aktuellen Planungsstand zur Auswahl der tatsächlichen `xz`-Workloads fest.

Sie dokumentiert insbesondere:
- welche Budgetgrenzen aus dem aktuellen Arbeitsstand plausibel erscheinen,
- wie sich daraus eine grobe Obergrenze für die Anzahl der `xz`-Workloads ableiten lässt,
- welche Basis-Corpora aktuell als besonders relevant erscheinen,
- wie `RQ1`-Workloads und `RQ2`-Leitern unter diesem Budget zusammengedacht werden können,
- und welcher explorative Zwischenschritt vor einer finalen Festlegung sinnvoll ist.

Die Notiz ist bewusst als Arbeits- und Entscheidungsdokument formuliert.
Sie beschreibt den aktuellen Gedankengang, nicht bereits endgültig festgelegte Experimentparameter.

---

## 1. Ausgangspunkt: Warum die Workload-Frage jetzt zentral wird

Die erste technische Machbarkeitsprüfung für `xz` ist weit genug fortgeschritten:
- Sampling ist vorhanden,
- der `xz`-Orchestrator und das `runner_script.sh` laufen,
- erste End-to-End-Messungen mit `measurement.json` und `energy/`-Artefakten waren erfolgreich.

Damit verschiebt sich der Engpass:
- nicht mehr primär auf die technische Durchführbarkeit,
- sondern auf die Frage, **welche Workloads unter dem verfügbaren Messbudget tatsächlich sinnvoll betrachtet werden können**.

Gerade für `xz` ist diese Frage besonders wichtig, weil:
- der Konfigurationsraum mit mehr als `150000` möglichen Konfigurationen sehr groß ist,
- Workloads für `RQ1` und `RQ2` aus demselben Gesamtbudget bezahlt werden müssen,
- und erste Testläufe gezeigt haben, dass einzelne Runs nicht trivial kurz sind.

---

## 2. Beobachtungen aus dem aktuellen Stand

## 2.1 Erste Laufzeithinweise
Die ersten kleinen `xz`-Testläufe zeigen:
- mindestens ein Run lag bereits über `5` Minuten,
- mehrere andere Runs lagen darunter,
- aus dieser sehr kleinen Stichprobe lässt sich noch keine belastbare mittlere Laufzeit ableiten.

Wichtig ist deshalb nicht die konkrete Zahl aus diesen ersten Runs, sondern die Schlussfolgerung:
- `xz`-Messungen sind nicht automatisch "sehr kurz",
- und für größere Messkampagnen muss konservativ mit nennenswerter Laufzeit gerechnet werden.

## 2.2 PostgreSQL als Budget-Referenz
Für `PostgreSQL` liegt bereits eine realistischere Referenz aus der laufenden Messkampagne vor:
- ungefähr `864` Konfigurationen
- mal `153` Workloads
- ergibt ungefähr `130k` Messungen

Diese Kampagne dauert mit der bisherigen Infrastruktur ungefähr einen Monat.

Als grobe Arbeitsreferenz ergibt sich daraus:
- **`130k` Messungen sollten für `xz` nach Möglichkeit nicht überschritten werden.**

Diese Zahl ist keine harte physikalische Grenze, aber eine sinnvolle Planungsobergrenze.

---

## 3. Erste Budgetableitung für `xz`

## 3.1 Konfigurationsseite
Das aktuelle `xz`-Featuremodell erzeugt ungefähr `153600` mögliche Konfigurationen.

Eine Vollmessung ist damit offensichtlich nicht realistisch.

Selbst wenn nur `1 %` des Konfigurationsraums betrachtet würden, ergäbe das bereits:
- ungefähr `1500` Konfigurationen

## 3.2 Workloadseite unter Budget
Wenn man die grobe Obergrenze von `130k` Messungen annimmt und gleichzeitig etwa `1500` Konfigurationen betrachten möchte, ergibt sich:

- `130000 / 1500 ≈ 90` (aufgerundet)

Praktisch bedeutet das:
- realistisch bleibt dann nur eine Größenordnung von ungefähr **`90` Workloads**,
- wenn die Zahl der Konfigurationen tatsächlich im Bereich von `1500` liegen soll.

Diese `90` Workloads sind dabei **kein reines `RQ1`-Budget**.
Sie müssen aufgeteilt werden auf:
- verschiedene Basis-Corpora,
- `RQ1`-Workloads,
- `RQ2`-Leitern,
- und deren einzelne Leiterstufen.

## 3.3 Konsequenz
Die eigentliche Schwierigkeit ist daher nicht nur:
- welche Corpora interessant wären,

sondern vor allem:
- wie wenige Corpora und Leiterfamilien gewählt werden müssen, damit unter dem Budget überhaupt noch sinnvolle Tiefenanalysen möglich bleiben.

---

## 4. Gemeinsames Budget für `RQ1` und `RQ2`

## 4.1 Grundproblem
`RQ1` und `RQ2` konkurrieren bei `xz` direkt um dasselbe Workload-Budget.

Denn aus Sicht der Messpipeline gilt immer:
- Gesamtzahl der Messungen = Anzahl Konfigurationen × Anzahl betrachteter Workloads

Dabei zählen:
- unterschiedliche Basis-Corpora,
- unterschiedliche Varianten eines Corpus,
- und unterschiedliche Leiterstufen

jeweils als eigene Workloads.

## 4.2 Interpretationsspielraum für `RQ1`
Ein wichtiger aktueller Gedanke ist:
- Für `RQ1` müssen Workloads nicht zwingend völlig unabhängige neue Corpora sein.

Argumentierbar wäre auch:
- zwei deutlich verschiedene Varianten eines Basis-Corpus können als unterschiedliche Workloads für `RQ1` zählen,
- sofern sie in ihrer Inputcharakteristik hinreichend weit auseinanderliegen.

Beispielhaft:
- zwei stark verschiedene Varianten von `Silesia`
- zwei stark verschiedene Varianten von `Canterbury`
- zwei stark verschiedene Varianten von `enwik8`

Damit ließen sich aus nur wenigen Basis-Corpora bereits mehrere `RQ1`-Workloads gewinnen.

## 4.3 Vorteil dieser Sichtweise
Diese Interpretation hilft aus Budgetsicht, weil:
- nicht zu viele vollständig verschiedene Corpora benötigt werden,
- gleichzeitig aber mehrere klar unterscheidbare Workloads für `RQ1` argumentierbar bleiben,
- und dadurch mehr Raum für tiefere `RQ2`-Leitern übrig bleibt.

---

## 5. Aktuell bevorzugte Basis-Corpora

Der derzeitige Arbeitsvorschlag ist, sich zunächst auf drei Basis-Corpora zu konzentrieren:

- `Silesia`
- `Canterbury`
- `enwik8`

## 5.1 Warum gerade diese drei?

### `Silesia`
- etablierter und heterogener Kompressions-Corpus
- bereits im bisherigen `xz`-Kontext zentral
- plausibel für mehrere Leiterideen, insbesondere Größe und Zusammensetzung

### `Canterbury`
- klassischer Benchmark mit mehreren Teilbereichen und natürlicher Struktur
- gut geeignet, um über Teilcorpora oder Mischungen nachzudenken
- methodisch interessant als zweiter, anders strukturierter Corpus

### `enwik8`
- sehr klar definierter, reproduzierbarer Text-Corpus
- besonders attraktiv für einfache Größenleitern
- zugleich deutlich anders als die stärker gemischten Multi-Datei-Corpora

## 5.2 Aktuelle Arbeitsannahme
Diese drei Corpora erscheinen aktuell als guter Mittelweg:
- klein genug, um die Planung beherrschbar zu halten,
- breit genug, um für `RQ1` unterschiedliche Inputcharakteristika abzudecken,
- und unterschiedlich genug, um nicht nur Varianten desselben Corpus zu betrachten.

Das ist derzeit aber noch eine **Arbeitsannahme**, keine endgültige Festlegung.

---

## 6. Denkmodell für `RQ1`

## 6.1 Nicht nur "ein Corpus = ein Workload"
Für `RQ1` ist aktuell bewusst nicht vorgesehen, nur exakt einen Workload pro Corpus zu zählen.

Stattdessen ist die Überlegung:
- pro Basis-Corpus könnten `2` oder vielleicht `3` deutlich verschiedene Varianten betrachtet werden,
- sofern diese Varianten sinnvoll begründet werden können.

## 6.2 Beispielhafte Größenordnung
Wenn pro Basis-Corpus zunächst `2` klar verschiedene Varianten betrachtet würden, ergäbe das bei drei Basis-Corpora:

- `3 × 2 = 6` `RQ1`-Workloads

Falls sich später zeigt, dass `3` Varianten pro Corpus sinnvoller sind, ergäbe das:

- `3 × 3 = 9` `RQ1`-Workloads

Diese Größenordnung wirkt aktuell deutlich realistischer als eine breite Sammlung vieler verschiedener Corpora.

## 6.3 Methodischer Vorteil
Diese Sichtweise hat zwei Vorteile:
- `RQ1` bleibt mit wenigen Basis-Corpora argumentierbar,
- und das Budget wird nicht schon vollständig durch eine zu breite Corpus-Auswahl aufgebraucht.

---

## 7. Denkmodell für `RQ2`

## 7.1 Leitern statt einzelner Workloads
Für `RQ2` sollen Workloads entlang kontrollierter Leitern variiert werden.

Der aktuelle Gedanke ist:
- nicht sofort viele Leitern festzulegen,
- sondern pro Basis-Corpus zunächst einige plausible Leiterideen zu skizzieren und explorativ zu testen.

## 7.2 Beispielhafte Leiterarten
Je nach Corpus könnten unter anderem betrachtet werden:

- **Größenleiter**
  - z. B. `5 %`, `25 %`, `50 %`, `75 %`, `100 %`

- **Strukturleiter**
  - z. B. unterschiedliche Zusammensetzungen oder Dateimischungen bei ähnlicher Gesamtgröße

- **Zusammensetzungsleiter**
  - z. B. graduell veränderte Anteile bestimmter Dateitypen oder Corpus-Bestandteile

## 7.3 Offene Budgetformel
Sobald mehrere Leitern und mehrere Stufen pro Leiter betrachtet werden, wächst die Workloadzahl sehr schnell.

Das lässt sich grob so lesen:

- Gesamtworkloads `≈` Anzahl Basis-Corpora × Anzahl Leiterfamilien × Anzahl Leiterstufen

Diese Formel ist nur eine Denkhilfe, aber sie zeigt:
- schon wenige zusätzliche Leiter oder Stufen können das Workload-Budget schnell aufbrauchen.

---

## 8. Explorative Zwischenphase vor der finalen Festlegung

## 8.1 Motivation
Der aktuelle Stand reicht noch nicht aus, um die finalen `RQ1`- und `RQ2`-Workloads verbindlich festzulegen.

Es fehlen noch:
- belastbarere Informationen über typische Laufzeiten,
- erste Hinweise, welche Leiter überhaupt sichtbare Unterschiede erzeugen,
- und ein besseres Gefühl dafür, welche Varianten methodisch und praktisch tragfähig sind.

## 8.2 Geplanter explorativer Schritt
Deshalb ist aktuell folgende Zwischenphase plausibel:

1. Nur wenige Basis-Corpora festlegen
   - zunächst `Silesia`, `Canterbury`, `enwik8`

2. Für jedes dieser Corpora mögliche Leitern skizzieren
   - z. B. Größenleiter und Strukturleiter

3. Konkrete Leiterstufen definieren
   - ähnlich wie bei den PostgreSQL-Workloads über eine kleine Konfigurationsbeschreibung
   - also reproduzierbar, explizit und später skriptbar

4. Alle Leiterstufen zunächst mit nur `10` Konfigurationen messen
   - nicht als finale Kampagne,
   - sondern als explorativer Testlauf

5. Ergebnisse auswerten
   - Welche Leitern zeigen tatsächlich Unterschiede?
   - Welche Leiterstufen sind zu ähnlich?
   - Welche Läufe dauern unpraktisch lang?
   - Welche Varianten erscheinen für `RQ1` oder `RQ2` methodisch am interessantesten?

## 8.3 Erwarteter Nutzen dieser Zwischenphase
Diese explorative Phase liefert zwei Dinge gleichzeitig:

- eine erste inhaltliche Einschätzung, welche Leiter- und Corpusideen tatsächlich interessant sind,
- und eine neue Stichprobe realer Benchmarklaufzeiten als bessere Grundlage für das Gesamtbudget.

Damit ist sie deutlich wertvoller als eine frühe starre Festlegung nur auf Basis theoretischer Überlegungen.

---

## 9. Vorläufige Arbeitsrichtung

Auf Basis des aktuellen Stands erscheint folgende Richtung plausibel:

1. Als Basis-Corpora zunächst nur
   - `Silesia`
   - `Canterbury`
   - `enwik8`

2. Die aktuell priorisierten Leiter konkret in messbare Workload-Varianten überführen
   - `Silesia`: `Leave-One-File-Out` und `Leave-One-Category-Out`
   - `Canterbury`: `Leave-One-Directory-Out`
   - `enwik8`: Größenleiter

3. Diese Workloads zunächst nur mit `10` Konfigurationen ausprobieren
   - als technische und methodische Exploration

4. Falls die Ergebnisse für alle Varianten interessant wirken, die gesamte Workload-Menge zunächst beibehalten
   - im aktuellen Stand spricht vieles dafür, alle `34` definierten Workloads weiter zu betrachten

5. Die freiwerdende Budgetreserve auf der Konfigurationsseite nutzen
   - statt nur grob `~1 %` des Konfigurationsraums anzuvisieren, erscheint perspektivisch eher eine Größenordnung von etwa `~4000` Konfigurationen plausibel

6. Vor der finalen Entscheidung jedoch einen Zwischenstopp mit `500` Konfigurationen einplanen
   - erst diese erste Erweiterungsstufe messen
   - danach anhand realer Laufzeiten und Ressourcenverbräuche entscheiden, wie weit weiter skaliert werden soll

---

## 10. Was an diesem Punkt noch nicht festgelegt ist

Bewusst offen bleiben aktuell:

- ob wirklich nur diese drei Basis-Corpora verwendet werden,
- wie viele Varianten pro Corpus für `RQ1` am Ende sinnvoll sind,
- ob wirklich alle `34` aktuell definierten Workloads auch in der größeren Messphase unverändert beibehalten werden,
- wie viele Konfigurationen nach dem `500`-Konfigurations-Zwischenlauf tatsächlich sinnvoll sind,
- und ob die grobe Obergrenze von `130k` Messungen später noch weiter abgesenkt werden sollte (oder vielleicht erhöht werden kann).

---

## 11. Konkrete nächste Schritte

Aus dieser Notiz ergeben sich aktuell die folgenden praktischen Folgeschritte:

1. Die bereits definierten `34` Workloads als aktuelle Arbeitsmenge beibehalten
2. Das Sampling um eine erste größere Stufe auf `500` Konfigurationen erweitern
3. Dafür eine `extend-samples`-Funktionalität für das `xz`-Sampling bereitstellen
4. Den `500`-Konfigurations-Zwischenlauf messen und die realen Laufzeiten auswerten
5. Danach entscheiden, ob eine Zielgröße in der Größenordnung von etwa `4000` Konfigurationen tragfähig ist
6. Erst im Anschluss die spätere inhaltliche Aufteilung zwischen `RQ1` und `RQ2` endgültig festziehen
