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

## Nächster inhaltlicher Schritt

Die nächste Entscheidung sollte **datenbasiert** erfolgen:

- bereits gemessene Leitern vergleichen
- Unterschiede zwischen Leiterstufen bewerten
- daraus eine priorisierte Auswahl für die finale `workload-configuration.json` ableiten

Diese Notiz dient damit als Referenz für die Budget- und Auswahlfrage, bevor die eigentliche finale Workload-Konfiguration festgezogen wird.
