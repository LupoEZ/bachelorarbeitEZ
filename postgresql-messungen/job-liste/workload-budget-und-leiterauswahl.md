---
title: "Workload-Budget und Leiterauswahl"
scope: "PostgreSQL Messkampagne / Job-Liste (BachelorarbeitEZ)"
status: "living"
created: 2026-06-02
---

# Workload-Budget und Leiterauswahl

Ziel dieser Notiz: kompakte Entscheidungsgrundlage für die spätere Auswahl der **finalen Workload-Config**. Dokumentiert werden hier das aktuelle Budget-Modell, die daraus folgende Messstrategie sowie die Konsequenzen für die Auswahl von Workload-Leitern.

## Ausgangslage

Für die PostgreSQL-Messkampagne gelten aktuell zwei zentrale Randbedingungen:

- Das Budget für die Anzahl unterschiedlicher **Workloads pro PostgreSQL-Konfiguration** soll auf **300** begrenzt bleiben.
- Gleichzeitig soll laut Betreuung **nicht nur eine kleine Teilmenge**, sondern langfristig **möglichst viele PostgreSQL-Konfigurationen** gemessen werden.

Daraus folgt: Das Workload-Budget pro Konfiguration ist knapp, die Gesamtzahl der später messbaren PostgreSQL-Konfigurationen kann aber deutlich größer werden, wenn die Messkampagne lang genug läuft.

## Arbeitsannahmen für die Planung

Aktuelle Planungsannahmen:

- **300 Workloads pro PostgreSQL-Konfiguration**
- **10 Nodes** als konservative Untergrenze für die Cluster-Nutzung
- Aus der bisherigen Hochrechnung: ungefähr **300 Runs pro Tag und Node**

Daraus ergibt sich näherungsweise:

- **3000 Runs pro Tag** bei 10 Nodes
- Bei **300 Workloads pro PostgreSQL-Konfiguration** lassen sich damit ungefähr **10 PostgreSQL-Konfigurationen pro Tag** messen

## Geplante Messstrategie

Der aktuell naheliegende Ablauf ist zweistufig:

1. Zunächst wird mit **100 PostgreSQL-Konfigurationen** gestartet.
2. Diese ersten Messungen dienen als frühe Datengrundlage für:
   - Auswertung und Plausibilisierung
   - Weiterentwicklung der Analyse-Pipeline
   - Arbeit an der schriftlichen Ausarbeitung
3. Währenddessen können weitere Messungen im Cluster weiterlaufen.

Mit den obigen Annahmen ergibt sich für die ersten **100 PostgreSQL-Konfigurationen**:

- **100 Konfigurationen × 300 Workloads = 30.000 Runs**
- Bei ungefähr **3000 Runs pro Tag** entspricht das grob **10 Tagen Rechenzeit**

Diese 100 Konfigurationen sind damit ein sinnvoller erster Messblock, ohne dass sie bereits das endgültige Gesamtvolumen der Kampagne begrenzen.

## Konsequenz für die Workload-Auswahl

Das Budget von **300 Workloads pro PostgreSQL-Konfiguration** ist die zentrale harte Randbedingung für die finale `workload-configuration.json`.

Wenn alle vorgesehenen Leitern gleichmäßig berücksichtigt würden, ergibt sich aktuell:

- **4 Benchmark-Typen**: `tpcc`, `ycsb`, `smallbank`, `voter`
- `tpcc`, `ycsb`, `smallbank` jeweils mit:
  - `terminals`
  - `scalefactor`
  - `weights-mix`
- `voter` mit:
  - `terminals`

Damit ergeben sich insgesamt **10 Leitern**:

- `tpcc`: 3 Leitern
- `ycsb`: 3 Leitern
- `smallbank`: 3 Leitern
- `voter`: 1 Leiter

Wenn diese **10 Leitern** gleichmäßig auf das Budget von **300 Workloads** verteilt würden, blieben:

- **300 / 10 = 30 Stufen pro Leiter**

Das ist als grobe Obergrenze attraktiv, bedeutet aber **nicht**, dass automatisch alle Leitern in gleicher Tiefe sinnvoll sind.

## Aktuell verfügbare Leiter-Räume

Aus der aktuellen Workload-Config und den zugehörigen Benchmark-Notizen ergeben sich folgende Leiter-Möglichkeiten:

### TPC-C

- `terminals`: **4 bis 64**
- `scalefactor`: **1 bis 16**
- `weights-mix`: **5 Weights**

### YCSB

- `terminals`: **1 bis 96**
- `scalefactor`: **50 bis 1200**
- `weights-mix`: **6 Weights**

### SmallBank

- `terminals`: **1 bis 96**
- `scalefactor`: **1 bis 10**
- `weights-mix`: **6 Weights**

### Voter

- `terminals`: **1 bis 96**

## Besondere Rolle der Weight-Mix-Leitern

Die `weights-mix`-Leitern unterscheiden sich konzeptionell von `terminals`- oder `scalefactor`-Leitern:

- Es wird **genau ein Weight** gezielt variiert.
- Die übrigen Weights werden so angepasst, dass die Summe konsistent bleibt und das Verhältnis der verbleibenden Weights erhalten wird.

Dadurch entsteht nicht nur **eine** Mix-Leiter pro Benchmark, sondern **potenziell eine eigene Leiter pro veränderbarem Weight**.

Beispielhafte Größenordnung:

- Variation eines Weights von **0 % bis 100 %**
- bei **5 %-Schritten**:
  - **21 Stufen pro Weight**
- bei **10 %-Schritten**:
  - **11 Stufen pro Weight**

Das zeigt: Gerade im Bereich `weights-mix` wächst der mögliche Suchraum sehr schnell. Schon wenige Benchmarks mit mehreren veränderbaren Weights können das Gesamtbudget von 300 Workloads stark beanspruchen.

## Warum wahrscheinlich nicht alle Leitern sinnvoll sind

Aus dem Budget folgt unmittelbar:

- Es gibt **mehr potenziell interessante Leitern**, als realistisch gleichzeitig tief gemessen werden können.
- Es ist daher wahrscheinlich sinnvoller, **nur einen inhaltlich starken Teil** aller möglichen Leitern auszuwählen, statt jede theoretisch mögliche Leiter aufzunehmen.

Beispiel für eine selektivere Strategie:

- **2 `terminals`-Leitern**
- **2 `scalefactor`-Leitern**
- **3 `weights-mix`-Leitern**

Eine solche Auswahl würde das Budget stärker auf die vermutlich interessantesten Leitern konzentrieren und pro ausgewählter Leiter mehr Stufen oder gezieltere Varianten erlauben.

## Vorläufiges Entscheidungskriterium

Für die eigentliche Auswahl reicht die reine Anzahl möglicher Leiter noch nicht aus. Entscheidend ist, **welche Leitern in den bereits gemessenen Daten tatsächlich informative Unterschiede zeigen**.

Praktisch relevante Fragen sind dabei:

- Gibt es von Stufe zu Stufe überhaupt erkennbare Änderungen?
- Sind die Änderungen groß genug, um später in der Auswertung relevant zu sein?
- Gibt es Leitern, deren benachbarte Stufen fast identisches Verhalten zeigen?
- Gibt es Leitern mit interessanten Schwellen, lokalen Brüchen oder klaren Trends?

Eine Leiter, bei der die Unterschiede zwischen benachbarten Stufen sehr klein oder kaum auswertbar sind, ist für die spätere Datenauswertung wahrscheinlich weniger wertvoll als eine Leiter mit klaren, interpretierbaren Veränderungen.

## Zwischenfazit

Der aktuelle Planungsstand ist:

- **300 Workloads pro PostgreSQL-Konfiguration** bleiben das Zielbudget.
- Die erste große Messkampagne kann mit **100 PostgreSQL-Konfigurationen** starten.
- Das entspricht grob **30.000 Runs** und damit ungefähr **10 Tagen Rechenzeit** bei 10 Nodes.
- Es existieren bereits **mehrere konkurrierende Leiter-Kandidaten**, insbesondere durch die vielen möglichen `weights-mix`-Varianten.
- Daher ist es sehr wahrscheinlich sinnvoll, **nicht alle möglichen Leitern**, sondern nur eine gezielt ausgewählte Teilmenge in die finale Workload-Config zu übernehmen.

## Ergebnis des Leiter-Check-Experiments

Der zwischenzeitlich durchgeführte Leiter-Check hatte das Ziel, **alle praktisch verfügbaren Leitern einmal in grober Form** zu testen, um daraus datenbasiert die interessantesten Kandidaten für die finale `RQ2`-Messkampagne auszuwählen.

Dafür wurden alle betrachteten Leiter mit wenigen PostgreSQL-Konfigurationen und gröberen Stufen vermessen. Die anschließende Auswertung basierte auf:

- globaler Variation innerhalb einer Leiter (z. B. `min`/`max` relativ zum mittleren Niveau)
- lokalen Änderungen zwischen benachbarten Stufen
- einer anschließenden qualitativen Einordnung der Leiter im Hinblick auf Interpretierbarkeit, Robustheit und Relevanz für `RQ2`

### Wichtige Erkenntnisse aus dem Experiment

- Die frühere Benennungsproblematik bei sehr langen Run-Namen wurde durch die verkürzten `step_id`s beseitigt.
- Viele zuvor beobachtete Einzelfehler (`empty measurement`, einzelne `out of shared memory`-Fälle) waren **nicht stabil reproduzierbar** und werden daher aktuell eher als situativ betrachtet.
- Ein klar problematischer Ausreißer blieb bestehen: `ycsb_weights_scanrecord_mix11` schlug weiterhin konsistent fehl und ist damit als problematische extreme Stufe zu behandeln.

### Inhaltliche Schlussfolgerung

Die Auswertung zeigt deutlich:

- Für `RQ2` ist es wichtiger, **genügend PostgreSQL-Konfigurationen als Trainingsdatenbasis** zu behalten, als möglichst viele Workloads gleichzeitig aufzunehmen.
- Das begrenzte Workload-Budget sollte daher lieber auf **weniger, aber inhaltlich stärkere Leitern** konzentriert werden.
- Eine reine Gleichverteilung über alle möglichen Leitern wäre methodisch unattraktiv, weil dadurch pro Leiter nur wenig Tiefe verbleibt.

Daraus folgt als neue Arbeitsannahme:

- statt möglichst vieler Leitern soll eine **kleine, gezielt verteilte Auswahl** betrachtet werden
- diese Auswahl soll sowohl **numerische** als auch **strukturelle** Workload-Änderungen abdecken

## Datenbasierte Reduktion auf 7 Leitern

Als praktikabler und inhaltlich sinnvoller Kompromiss wurde eine Auswahl von insgesamt **7 Leitern** festgelegt:

- **4 numerische Leitern**
  - 2x `terminals`
  - 2x `scalefactor`
- **3 strukturelle Leitern**
  - 3x `weights-mix`

Diese Zahl erlaubt es, das Workload-Budget deutlich stärker auf die relevantesten Leiter-Typen zu konzentrieren und gleichzeitig eine sinnvolle Verteilung über die Benchmarks beizubehalten.

## Auswahl der numerischen Leitern

### Terminals

Für `terminals` werden zwei Leitern betrachtet:

- `voter.terminals`
- `ycsb.terminals`

Begründung:

- `voter` besitzt ausschließlich eine `terminals`-Leiter und ist damit für diese Kategorie gesetzt.
- Unter den übrigen Kandidaten zeigten `ycsb` und `smallbank` die interessanteren Ergebnisse, während `tpcc.terminals` weniger attraktiv war.
- Zwischen `ycsb` und `smallbank` lag `ycsb` in der Tendenz vorne und wurde deshalb ausgewählt.

### Scalefactor

Für `scalefactor` werden zwei Leitern betrachtet:

- `tpcc.scalefactor`
- `smallbank.scalefactor`

Begründung:

- Beide Leitern zeigten interessantere Daten als `ycsb.scalefactor`.
- Bei `ycsb.scalefactor` traten zusätzlich wiederholt praktische Probleme und eine höhere operative Unsicherheit auf.
- Die Entscheidung gegen `ycsb.scalefactor` ist daher sowohl datenbasiert als auch pragmatisch motiviert.

## Auswahl der strukturellen Leitern (`weights-mix`)

Für die `weights-mix`-Leitern wurden insgesamt **17 Kandidaten** betrachtet. Die Tendenz der Auswertung zeigt dabei recht klar:

- `tpcc` und `ycsb` liefern insgesamt die interessanteren `weights-mix`-Leitern
- `smallbank` liegt im direkten Vergleich meist dahinter
- trotzdem soll `smallbank` in der finalen Auswahl strukturell vertreten bleiben, damit nicht nur zwei Benchmarks die `RQ2`-Analyse dominieren

Die grobe Priorisierung der `weights-mix`-Leitern wurde wie folgt festgehalten:

1. `tpcc.weights_delivery`
2. `tpcc.weights_orderstatus`
3. `ycsb.weights_deleterecord`
4. `ycsb.weights_scanrecord`
5. `ycsb.weights_readrecord`
6. `ycsb.weights_insertrecord`
7. `ycsb.weights_readmodifywriterecord`
8. `ycsb.weights_updaterecord`
9. `tpcc.weights_stocklevel`
10. `tpcc.weights_neworder`
11. `tpcc.weights_payment`
12. `smallbank.weights_balance`
13. `smallbank.weights_transactsavings`
14. `smallbank.weights_amalgamate`
15. `smallbank.weights_sendpayment`
16. `smallbank.weights_depositchecking`
17. `smallbank.weights_writecheck`

## Finale Vorauswahl für die RQ2-Workload-Config

Aus der Kombination von Datenlage, Budgetrestriktion und Benchmark-Verteilung ergibt sich aktuell folgende bevorzugte Auswahl:

### Numerische Leitern

- `voter.terminals`
- `ycsb.terminals`
- `tpcc.scalefactor`
- `smallbank.scalefactor`

### Strukturelle Leitern

- `tpcc.weights_delivery`
- `ycsb.weights_deleterecord`
- `smallbank.weights_balance`

## Begründung der finalen Vorauswahl

Diese Auswahl erscheint aktuell am sinnvollsten, weil sie gleichzeitig:

- das Budget klar reduziert
- genügend PostgreSQL-Konfigurationen für die spätere Modellbildung freihält
- numerische und strukturelle Änderungen kombiniert
- alle Benchmarks sinnvoll verteilt berücksichtigt
- bei den `weights-mix`-Leitern nicht ausschließlich auf einen einzelnen Benchmark fokussiert

Damit ist die Auswahl **nicht nur nach maximaler Signalstärke**, sondern auch nach **inhaltlicher Ausgewogenheit** getroffen.

## Aktualisiertes Fazit

Der bisherige Stand ist damit:

- Das ursprüngliche Budget von **300 Workloads pro PostgreSQL-Konfiguration** bleibt bestehen.
- Die Leiter-Check-Messung wurde erfolgreich genutzt, um die große Zahl möglicher Leitern datenbasiert zu reduzieren.
- Für die finale `RQ2`-Messung soll aktuell mit **7 Leitern** geplant werden:
  - 2x `terminals`
  - 2x `scalefactor`
  - 3x `weights-mix`
- Die aktuell bevorzugte Vorauswahl lautet:
  - `voter.terminals`
  - `ycsb.terminals`
  - `tpcc.scalefactor`
  - `smallbank.scalefactor`
  - `tpcc.weights_delivery`
  - `ycsb.weights_deleterecord`
  - `smallbank.weights_balance`

## Nächster inhaltlicher Schritt

Die nächste Entscheidung sollte auf dieser Auswahl aufbauen:

- aus den 7 ausgewählten Leitern die **konkrete finale Workload-Config** ableiten
- die Zahl der Stufen pro Leiter im Rahmen des Budgets festlegen
- dabei problematische Extremstufen (z. B. `ycsb_weights_scanrecord_mix11`) bewusst ausschließen

Diese Notiz dient damit nicht mehr nur als Budget-Referenz, sondern zugleich als aktuelle Entscheidungsgrundlage für die finale Auswahl der `RQ2`-Workload-Leitern.

## Erste konkrete Stufenabschätzung für die 7 ausgewählten Leitern

Nach der Reduktion auf 7 Leitern wurde zusätzlich eine erste grobe Abschätzung vorgenommen, wie viele Workloads pro ausgewählter Leiter mit sinnvollen Schrittweiten ungefähr entstehen könnten.

Ziel dieser Abschätzung ist **noch nicht** die endgültige Festlegung der finalen `workload-configuration.json`, sondern eine erste Plausibilisierung:

- Bleibt die Auswahl klar unter dem Budget von 300 Workloads?
- Gibt es noch Spielraum für feinere Stufungen oder zusätzliche Leitern?
- Ist die Auswahl groß genug, um informative Unterschiede zu erzeugen, aber klein genug, um viele PostgreSQL-Konfigurationen messen zu können?

### Voter-Terminals

- Im Leiter-Check betrachtet von **8 bis 96** in **8er-Schritten**
- Niedrigere Werte wurden bereits vorher ausprobiert, praktisch also ein sinnvoller Bereich von **1 bis 96**
- Bei einer feineren Betrachtung in **4er-Schritten** von **4 bis 96** ergeben sich:
  - **24 Workloads**

### SmallBank-Scalefactor

- Im Leiter-Check betrachtet von **1 bis 10** in **1er-Schritten**
- Frühere Läufe zeigten bereits, dass **`sf20` sicher zu hoch** ist
- Ein zusätzlicher gezielter Grenztest bestätigte anschließend:
  - alle Runs mit **`sf <= 10`** funktionierten
  - alle Runs mit **`sf > 10`** scheiterten reproduzierbar
- Die Fehlursache war dabei konsistent `too many clients already` beim SmallBank-Load
- Für die aktuelle finale Planung wird `smallbank.scalefactor` daher **klar auf `1` bis `10` begrenzt**
- Daraus ergeben sich aktuell:
  - **10 Workloads**

### SmallBank-Weights-Balance

- Im Leiter-Check betrachtet von **0 % bis 100 %** in **10 %-Schritten**
- Da alle betrachteten Stufen problemlos liefen, kann die Schrittweite plausibel auf **5 %** reduziert werden
- Daraus ergeben sich:
  - **21 Workloads**

### TPCC-Scalefactor

- In der bisherigen Betrachtung wurden kleinere und gröbere Stufen bereits ausprobiert
- Bei einer feineren Abstufung in **2er-Schritten** ergibt sich als erste Abschätzung:
  - **32 Workloads**

### TPCC-Weights-Delivery

- Im Leiter-Check betrachtet von **0 % bis 100 %** in **10 %-Schritten**
- Da alle betrachteten Stufen problemlos liefen, erscheint eine Verfeinerung auf **5 %-Schritte** sinnvoll
- Daraus ergeben sich:
  - **21 Workloads**

### YCSB-Terminals

- Im Leiter-Check betrachtet von **8 bis 96** in **8er-Schritten**
- Bei einer feineren Betrachtung in **4er-Schritten** von **4 bis 96** ergeben sich:
  - **24 Workloads**

### YCSB-Weights-DeleteRecord

- Im Leiter-Check betrachtet von **0 % bis 100 %** in **10 %-Schritten**
- Da alle betrachteten Stufen problemlos liefen, erscheint eine Verfeinerung auf **5 %-Schritte** sinnvoll
- Daraus ergeben sich:
  - **21 Workloads**

## Erste Gesamtrechnung

Aus dieser ersten groben Abschätzung ergibt sich aktuell:

- `voter.terminals`: **24**
- `smallbank.scalefactor`: **10**
- `smallbank.weights_balance`: **21**
- `tpcc.scalefactor`: **32**
- `tpcc.weights_delivery`: **21**
- `ycsb.terminals`: **24**
- `ycsb.weights_deleterecord`: **21**

Gesamtsumme:

- **153 Workloads**

## Interpretation dieser Abschätzung

Diese erste Rechnung liegt damit **deutlich unter** dem ursprünglichen Zielbudget von **300 Workloads pro PostgreSQL-Konfiguration**.

Daraus folgen mehrere wichtige Punkte:

- Die aktuelle Auswahl von 7 Leitern ist nicht nur inhaltlich plausibel, sondern auch **praktisch gut tragbar**.
- Es bleibt weiterhin **deutlicher Spielraum**, um später einzelne Leitern feiner zu stufen oder bei Bedarf weitere Leitern ergänzend aufzunehmen.
- Gleichzeitig eröffnet die geringere Workload-Zahl die Möglichkeit, **deutlich mehr PostgreSQL-Konfigurationen** in die Messkampagne aufzunehmen.

In der aktuellen Interpretation ist diese Reduktion daher ein guter Kompromiss:

- genug Workloads, um interessante Leiter-Effekte für `RQ2` zu messen
- aber wenige genug, um die Zahl der messbaren PostgreSQL-Konfigurationen stark zu erhöhen

## Vorläufiges Arbeitsfazit für die finale Konfiguration

Die derzeitige Tendenz lautet damit:

- Die Auswahl von 7 Leitern ist ein **guter erster finaler Kern** für die `RQ2`-Workload-Config.
- Mit einer ersten Abschätzung von **153 Workloads** bleibt die Planung klar innerhalb des Budgets.
- Zusätzliche Leitern oder feinere Stufungen können später weiterhin ergänzt werden, falls sich dies in der weiteren Planung als sinnvoll erweist.

Damit ist die aktuelle Auswahl nicht nur datenbasiert priorisiert, sondern auch budgetär ausreichend konservativ, um als belastbarer Ausgangspunkt für die finale Konfiguration zu dienen.
