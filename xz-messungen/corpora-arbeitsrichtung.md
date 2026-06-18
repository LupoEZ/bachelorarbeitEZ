---
title: "XZ-Corpora: Aktuelle Arbeitsrichtung fuer RQ1 und RQ2"
scope: "xz-Messungen (BachelorarbeitEZ)"
status: "working plan"
created: 2026-06-17
---

# XZ-Corpora: Aktuelle Arbeitsrichtung fuer RQ1 und RQ2

Ziel dieser Datei: Diese Notiz haelt die **aktuelle resultierende Arbeitsrichtung** fuer die `xz`-Corpora fest. Sie soll so geschrieben sein, dass ein Entwickler oder Code-Agent diese Datei allein lesen kann und direkt versteht:

- welche Corpora aktuell betrachtet werden,
- warum genau diese Corpora genutzt werden,
- welche Leiter-Ideen verworfen oder priorisiert wurden,
- welche einfacheren, methodisch machbaren Workload-Varianten fuer `RQ2` aktuell vorgesehen sind,
- wie das verfuegbare Messbudget die Entscheidungen einschraenkt,
- und was als naechstes praktisch umgesetzt werden soll.

Die Datei ersetzt nicht die Hintergrundnotizen vollstaendig, soll aber deren aktuelles Ergebnis in konsolidierter Form zusammenfassen.

## 1. Ausgangslage

Fuer `xz` ist die technische Machbarkeit der Messpipeline inzwischen grundsaetzlich gegeben:

- es gibt ein `FeatureModel.xml`,
- es gibt bereits gesampelte `xz`-Konfigurationen,
- die `xz`-Binary ist gebaut und getestet,
- und erste End-to-End-Messungen mit `measurement.json` und Energie-Artefakten waren erfolgreich.

Damit liegt das Hauptproblem aktuell nicht mehr primaer in der technischen Durchfuehrung, sondern in der **Auswahl sinnvoller Workloads unter begrenztem Budget**.

Im Unterschied zu `PostgreSQL` gibt es bei `xz` keine offensichtliche natuerliche Workload-Achse wie:

- Datenbankgroesse,
- Anzahl Benutzer,
- Query-Mix.

Ein Workload besteht hier primaer aus den zu komprimierenden Eingabedateien. Moegliche Workload-Leitern muessen deshalb explizit aus den Corpora konstruiert werden.

## 2. Budget- und Planungsrahmen

Die aktuelle Arbeitsannahme fuer das Gesamtbudget ist:

- Als grobe Obergrenze sollten `xz`-Messungen nach Moeglichkeit **nicht deutlich ueber `130k` Messungen** liegen.
- Diese Zahl ist aus der laufenden PostgreSQL-Messkampagne abgeleitet und dient als praktische Planungsreferenz.

Auf der Konfigurationsseite gilt:

- das aktuelle `xz`-Featuremodell erzeugt ca. `153,600` moegliche Konfigurationen,
- eine Vollmessung ist damit nicht realistisch,
- selbst `1 %` des Konfigurationsraums wuerde bereits etwa `1,500` Konfigurationen bedeuten.

Wenn man beispielhaft mit etwa `1,500` Konfigurationen rechnet, ergibt sich unter einem Gesamtbudget von etwa `130k` Messungen:

- `130000 / 1500 ≈ 90` Workloads

Wichtige Konsequenz:

- Diese ungefaehr `90` Workloads sind **kein reines `RQ1`-Budget**.
- Sie muessen gemeinsam reichen fuer:
  - unterschiedliche Basis-Corpora,
  - `RQ1`-Workloads,
  - `RQ2`-Leitern,
  - und die einzelnen Leiterstufen.

Damit ist klar:

- Es koennen nicht beliebig viele Corpora parallel betrachtet werden.
- Es koennen auch nicht fuer jedes Corpus viele verschiedene Leiterfamilien mit vielen Stufen aufgesetzt werden.
- Die gewaehlteten Leitern muessen deshalb **einfach, reproduzierbar und budgetfreundlich** sein.

## 3. Ausgewaehlte Basis-Corpora

Die aktuelle Arbeitsrichtung konzentriert sich auf genau drei Basis-Corpora:

- `Silesia`
- `Canterbury`
- `enwik8`

Diese Auswahl bleibt weiterhin sinnvoll, weil sie drei unterschiedliche Typen von Kompressions-Workloads abdeckt:

### `Silesia`

- heterogenes, praxisnahes Multi-Datei-Corpus
- repraesentiert moderne und sehr unterschiedliche Datentypen
- besonders interessant fuer workload-sensitive Effekte

### `Canterbury`

- klassischer Benchmark mit natuerlicher interner Teilstruktur
- enthaelt mehrere Untercorpora mit unterschiedlichem Charakter
- ist methodisch attraktiv, weil seine interne Verzeichnisstruktur bereits eine moegliche Variationsachse liefert

### `enwik8`

- grosse, klar definierte, reproduzierbare Einzeldatei
- textnahes Wikipedia-XML
- deutlich homogener und einfacher als `Silesia` und `Canterbury`

Diese drei Corpora sind aktuell ein guter Mittelweg:

- breit genug fuer `RQ1`,
- unterschiedlich genug fuer interessante Workload-Sensitivitaet,
- aber noch klein genug, um unter dem Budget handhabbar zu bleiben.

## 4. Resultierende methodische Leitidee fuer `RQ2`

Die fruehere Ausgangsidee war, fuer alle Corpora moeglichst "echte" graduelle Leitern zu konstruieren, zum Beispiel:

- `100 % -> 90 % -> 80 % -> ...`

fuer die Corpusgroesse.

Die Analyse hat jedoch gezeigt:

- naive Groessenleitern sind auf heterogenen Corpora methodisch problematisch,
- zufaelliges Entfernen einzelner Bytes ist fuer `xz` besonders unguenstig,
- und methodisch saubere Kompositionsleitern mit konstanter Gesamtgroesse waeren zwar attraktiv, aber fuer die Bachelorarbeit wahrscheinlich zu aufwendig.

Die resultierende Leitidee lautet deshalb:

- **keine kuenstlich komplexen Leitern erzwingen**
- stattdessen pro Corpus die **einfachste noch methodisch sinnvolle und interpretierbare Variationsachse** waehlen

Das fuehrt zu einer asymmetrischen, aber sehr gut begruendbaren Arbeitsrichtung:

- `Silesia`: **Leave-One-Out** + **Leave-One-Category-Out**
- `Canterbury`: **Leave-One-Directory-Out**
- `enwik8`: **Groessenleiter**

## 5. Allgemeine methodische Regeln

Fuer die Umsetzung der `xz`-Leitern gelten aktuell die folgenden methodischen Regeln:

### 5.1 Nicht bevorzugen

Aktuell **nicht** bevorzugt werden:

- proportionale Verkleinerung aller Dateien in heterogenen Corpora,
- Byte-Trunkierung von PDFs, Archiven, Executables oder anderen sensiblen binaeren Formaten,
- zufaelliges Entfernen einzelner Bytes,
- stark kombinatorische Cross-Produkt-Designs mit mehreren gleichzeitig variierten Achsen,
- und aufwendige Generierungslogik nur, um theoretisch "sauberere" Leitern zu erzwingen.

### 5.2 Warum Random Byte Removal vermieden wird

`xz` nutzt `LZMA` und damit lokale Wiederholungsmuster. Zufallseingriffe auf Byte-Ebene:

- zerstoeren lokale Struktur,
- veraendern Wiederholungsmuster,
- und koennen die Komprimierbarkeit kuenstlich veraendern.

Dadurch misst man schnell nicht mehr primaer den Einfluss einer Groessenaenderung, sondern Artefakte der Manipulation.

### 5.3 Wenn Reduktion innerhalb einer Datei noetig ist

Falls Dateien tatsaechlich reduziert werden muessen, ist **blockweises Sampling** methodisch plausibler als zufaelliges Entfernen einzelner Bytes, weil dabei lokale Muster eher erhalten bleiben.

Diese Ueberlegung ist im Moment aber eher eine allgemeine methodische Reserve und **nicht** die primaere Arbeitsrichtung fuer die jetzt priorisierten Leiter.

## 6. Resultierende Arbeitsrichtung pro Corpus

# 6.1 `Silesia`

## Charakter des Corpus

`Silesia` ist ein heterogenes Multi-Datei-Corpus mit sehr unterschiedlichen Datentypen, darunter:

- Text,
- HTML und XML,
- Datenbankdateien,
- medizinische Bilddaten,
- Binaerdaten,
- Software-Artefakte.

Gerade diese Heterogenitaet macht das Corpus fuer `RQ1` stark, erschwert aber feingranulare und "saubere" Groessenleitern erheblich.

## Verwarfene oder nachrangige Leiterideen

Aktuell nicht priorisiert fuer `Silesia`:

- proportionale Groessenleiter ueber alle Dateien,
- feingranulare Datei-zu-Datei-Reduktion,
- bytebasiertes Abschneiden heterogener Dateien,
- oder aufwendige Kompositionsleitern mit kuenstlicher Groessenkompensation.

## Aktuell priorisierte Leiter

Fuer `Silesia` sind aktuell **zwei Richtungen gleich priorisiert**:

- **Leave-One-File-Out**
- **Leave-One-Category-Out**

## Vorgeschlagene Kategorien

Die aktuelle Arbeitskategorisierung ist:

| Kategorie | Dateien |
|---|---|
| Text | `dickens`, `reymont`, `webster` |
| Strukturierte Dokumente | `xml`, `mozilla` |
| Binaerdaten | `mr`, `x-ray`, `sao`, `nci` |
| Software/Daten | `samba`, `osdb` |
| Office | `ooffice` |

## Resultierende Workloads

Aktuelle Zielstruktur fuer `Leave-One-Category-Out`:

```text
W0 = kompletter Silesia-Corpus
W1 = ohne Text
W2 = ohne strukturierte Dokumente
W3 = ohne Binaerdaten
W4 = ohne Software/Daten
W5 = ohne Office
```

Aktuelle Zielstruktur fuer `Leave-One-File-Out`:

```text
W0  = kompletter Silesia-Corpus
W1  = ohne dickens
W2  = ohne mozilla
W3  = ohne mr
W4  = ohne nci
W5  = ohne ooffice
W6  = ohne osdb
W7  = ohne reymont
W8  = ohne samba
W9  = ohne sao
W10 = ohne webster
W11 = ohne xml
W12 = ohne x-ray
```

## Begruendung

`Leave-One-Category-Out` ist aktuell attraktiv, weil diese Leiter:

- einfach generierbar ist,
- reproduzierbar bleibt,
- mit realen Daten arbeitet,
- keine kuenstliche Feinstruktur erzeugt,
- und staerkere, gut interpretierbare Veraenderungen erzeugt.

`Leave-One-File-Out` ist gleichzeitig attraktiv, weil diese Leiter:

- ebenfalls sehr einfach generierbar ist,
- reproduzierbar bleibt,
- vollstaendig an realen Dateien ansetzt,
- und eine feinere Sensitivitaetsanalyse einzelner Corpus-Bestandteile erlaubt.

Wichtiger methodischer Hinweis:

- Beide Leiter veraendern nicht nur die Zusammensetzung, sondern auch die Gesamtgroesse.
- Das wird aktuell akzeptiert, weil die Alternative deutlich aufwendiger waere.

# 6.2 `Canterbury`

## Charakter des Corpus

`Canterbury` wird hier bewusst als **ein gemeinsames Gesamtcorpus** betrachtet, nicht nur als eine Menge getrennter Benchmark-Teile.

Der lokal verwendete Bestand enthaelt die Unterordner:

- `cantrbry`
- `artificl`
- `large`
- `misc`
- `calgary`

Gerade diese natuerliche Struktur ueber Unterverzeichnisse macht `Canterbury` fuer `RQ2` methodisch attraktiv.

## Verwarfene oder nachrangige Leiterideen

Aktuell nicht priorisiert fuer `Canterbury`:

- `Leave-One-File-Out`
- sehr feine Groessenleitern ueber alle Dateien
- dateityp-spezifische Feinstmanipulation vieler Einzeldateien

Der Hauptgrund ist:

- einzelne Dateien waeren oft zu klein,
- die Zahl moeglicher Varianten wuerde schnell ansteigen,
- und die Interpretierbarkeit waere wahrscheinlich schwächer als bei natuerlichen Unterordnern.

## Aktuell priorisierte Leiter

Die aktuell bevorzugte Richtung ist:

- **Leave-One-Directory-Out**

## Resultierende Workloads

Die konkrete Verzeichnisebene muss am tatsaechlichen lokalen Bestand ausgerichtet sein. Aktuell bedeutet das:

```text
W0 = kompletter Canterbury-Corpus
W1 = ohne cantrbry
W2 = ohne artificl
W3 = ohne large
W4 = ohne misc
W5 = ohne calgary
```

## Begruendung

Diese Leiter ist aktuell attraktiv, weil sie:

- sehr geringe Implementierungskosten hat,
- auf natuerlich vorhandenen Kategorien basiert,
- gut interpretierbar bleibt,
- und ohne kuenstliche Dateimanipulation auskommt.

Auch hier gilt:

- Die Gesamtgroesse und die Zusammensetzung aendern sich gleichzeitig.
- Das wird aktuell als akzeptabler Trade-off betrachtet, weil die Leiter dafuer robust, einfach und corpusnah bleibt.

# 6.3 `enwik8`

## Charakter des Corpus

`enwik8` ist eine einzelne Datei mit `100,000,000` Bytes:

- UTF-8-kodiertes Wikipedia-XML
- eine einzelne grosse und relativ homogene Struktur
- deutlich einfacher als `Silesia` und `Canterbury`

Dadurch ist `enwik8` das Corpus, das sich am ehesten fuer eine **echte Groessenleiter** eignet.

## Verwarfene oder nachrangige Leiterideen

Aktuell nicht priorisiert fuer `enwik8`:

- strukturelle Leitern ueber unterschiedliche XML-/Wikipedia-Bestandteile,
- tiefe semantische Aufspaltung nach Artikeltypen,
- oder andere Varianten, die umfangreiches Domaenenwissen und XML-Analyse erfordern.

## Aktuell priorisierte Leiter

Die aktuell bevorzugte Richtung ist:

- **Groessenleiter**

Wichtige Praezisierung:

- nicht einfach nur "Datei hart abschneiden", wenn es eine bessere corpusnahe Variante gibt,
- sondern moeglichst eine Reduktion ueber **Artikelanzahl bzw. vollstaendige XML-Artikelbloecke**.

## Zielidee fuer die Leiter

Die Zielidee ist:

```text
100 % -> 90 % -> 80 % -> ... -> 10 %
```

aber moeglichst interpretiert als:

```text
100 % der Artikel
90 % der Artikel
80 % der Artikel
...
```

nicht bloss als willkuerliches Trunkieren eines Byte-Stroms.

## Begruendung

Diese Form ist attraktiv, weil sie:

- XML moeglichst valide haelt,
- den Datentyp konstant laesst,
- inhaltlich realistischer bleibt,
- und fuer `enwik8` die natuerlichste Art einer kontrollierten Groessenaenderung ist.

Falls sich spaeter herausstellt, dass eine artikelbasierte Reduktion technisch zu aufwendig ist, waere eine praefixbasierte Dateigroessenleiter weiterhin die einfachere Rueckfalloption. Erste Prioritaet hat aber aktuell die artikelbasierte Sicht.

## 7. Konsequenzen fuer `RQ1`

Auch fuer `RQ1` ist aktuell **nicht** vorgesehen, pro Basis-Corpus nur exakt einen Workload zu nutzen.

Stattdessen ist die Arbeitsannahme:

- pro Basis-Corpus sind spaeter `2` oder eventuell `3` deutlich verschiedene Varianten denkbar,
- sofern diese Varianten inhaltlich klar verschieden und methodisch gut begruendbar sind.

Beispielhafte Groessenordnung:

- `3` Corpora x `2` Varianten = `6` `RQ1`-Workloads
- eventuell spaeter `3` Corpora x `3` Varianten = `9` `RQ1`-Workloads

Das ist budgetseitig deutlich realistischer als eine breitere Sammlung vieler weiterer Corpora.

## 8. Konsequenzen fuer `RQ2`

Die aktuelle `RQ2`-Arbeitsrichtung lautet:

- nicht viele Leiterfamilien parallel,
- nicht viele kuenstlich konstruierte Varianten,
- sondern pro Corpus **eine priorisierte, einfache und interpretierbare Leiter**.

Aktueller Stand:

- `Silesia` -> `Leave-One-File-Out` und `Leave-One-Category-Out`
- `Canterbury` -> `Leave-One-Directory-Out`
- `enwik8` -> Groessenleiter

Diese Auswahl ist nicht vollstaendig symmetrisch, aber gerade deshalb plausibel:

- jedes Corpus bekommt die Leiter, die zu seiner Struktur am besten passt,
- statt alle Corpora mit demselben, aber schlechter passenden Schema zu behandeln.

## 9. Explorative Messstrategie

Vor einer finalen grossen Messkampagne soll weiterhin eine explorative Zwischenphase stehen.

Aktuelle Idee:

1. Die oben priorisierten Leiter konkret als Workload-Definitionen festhalten.
2. Die resultierenden Leiterstufen oder Leave-One-Out-Varianten explizit materialisieren.
3. Diese Varianten zunaechst nur mit **`10` Konfigurationen** testen.
4. Danach auswerten:
   - Welche Varianten zeigen ueberhaupt Unterschiede?
   - Welche Varianten sind zu aehnlich?
   - Welche Laeufe dauern unpraktisch lang?
   - Welche Leiter ist fuer `RQ2` wirklich informativ?
5. Wenn die Ergebnisse interessant fuer alle Leiter bleiben, die komplette Workload-Menge fuer die naechste Messphase beibehalten.
6. Danach die naechste Konfigurationsstufe nicht sofort maximal waehlen, sondern zuerst einen Zwischenlauf mit `500` Konfigurationen messen.
7. Auf Basis der realen Laufzeiten entscheiden, wie stark die Konfigurationsmenge anschliessend erweitert werden kann.

Diese Explorationsphase ist wichtig, weil:

- die aktuelle Laufzeitbasis fuer `xz` noch klein ist,
- nicht sicher ist, welche Leiter spaeter wirklich starke Effekte zeigen,
- und das Budget eine fruehe Fehlentscheidung teuer machen wuerde.

Der aktuelle Stand nach der ersten Exploration ist allerdings bereits relativ positiv:

- die Ergebnisse wirken fuer alle `34` definierten Workloads interessant genug,
- sodass aktuell kein unmittelbarer Grund gesehen wird, die Workload-Menge schon jetzt zu reduzieren,
- und dadurch mehr Budget auf der Konfigurationsseite verfuegbar bleibt als in den frueheren groben Schaetzungen.

## 10. Konkrete naechste Schritte

Aus dem aktuellen Ergebnis folgen fuer die praktische Umsetzung die naechsten Schritte:

1. Die aktuell definierten `34` Workloads als Ausgangsmenge fuer die naechste Messphase beibehalten.
2. Die naechste Konfigurationsstufe auf etwa `500` Konfigurationen erweitern.
3. Dafuer eine `extend-samples`-Funktionalitaet fuer das `xz`-Sampling implementieren, damit eine bestehende erste Konfigurationsmenge gezielt um weitere Konfigurationen ergaenzt werden kann.
4. Den `500`-Konfigurations-Zwischenlauf messen und die realen Laufzeiten erneut auswerten.
5. Erst danach entscheiden, ob eine groeßere Zielmenge in der Groessenordnung von etwa `4000` Konfigurationen tragfaehig ist.
6. Die spaetere Zuordnung und inhaltliche Aggregation fuer `RQ1` und `RQ2` nachgelagert behandeln; fuer die Messdurchfuehrung selbst ist zunaechst die stabile Erzeugung und Messung aller definierten Workloads entscheidend.

## 11. Kurzfassung fuer Entwickler/Code-Agenten

Wenn ein Entwickler oder Code-Agent nur die operative Richtung verstehen soll, dann gilt aktuell:

- Nutze genau drei Basis-Corpora: `Silesia`, `Canterbury`, `enwik8`.
- Erfinde keine komplizierten kuenstlichen Leitern fuer alle Corpora.
- Fuer `Silesia` setze auf `Leave-One-File-Out` und `Leave-One-Category-Out`.
- Fuer `Canterbury` setze auf `Leave-One-Directory-Out`, basierend auf den realen lokalen Unterordnern.
- Fuer `enwik8` setze auf eine Groessenleiter, moeglichst artikelbasiert statt rein bytebasiert.
- Behalte aktuell alle `34` definierten Workloads bei.
- Gehe auf der Konfigurationsseite schrittweise vor: zuerst `500` Konfigurationen, danach erst ueber eine groessere Erweiterung entscheiden.
- Plane dafuer eine `extend-samples`-Funktionalitaet, mit der bestehende Konfigurationsmengen erweitert werden koennen.
