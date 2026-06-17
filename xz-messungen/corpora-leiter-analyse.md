# Ideen und Methodik für Workload-Leitern bei `xz`

## Ausgangsproblem

Für RQ2 sollen Workloads gezielt und möglichst eindimensional verändert werden, um den Einfluss konkreter Workload-Änderungen auf Unsicherheitsmetriken zu untersuchen.

Im Gegensatz zu PostgreSQL existiert bei `xz` jedoch keine offensichtliche natürliche Workload-Achse wie beispielsweise:

* Datenbankgröße
* Anzahl Benutzer
* Query-Mix

Da ein Workload bei `xz` primär aus den zu komprimierenden Eingabedateien besteht, müssen mögliche Workload-Leitern explizit konstruiert werden.

---

# Erkenntnis 1: Größenleiter auf heterogenen Corpora ist schwierig

## Ursprüngliche Idee

Für einen Corpus wie Silesia:

```text
100 % -> 90 % -> 80 % -> ... -> 10 %
```

Dabei sollte jede Datei proportional reduziert werden.

Beispiel:

```text
dickens   -> 90 %
mozilla   -> 90 %
xml       -> 90 %
...
```

Ziel:

* relative Zusammensetzung des Corpus erhalten
* nur die Gesamtgröße verändern

## Problem

Nicht alle Dateitypen lassen sich sinnvoll verkleinern.

Einfaches Abschneiden der letzten Bytes:

```text
Datei -> Datei ohne letzte 10 %
```

führt zu:

* zerstörten PDFs
* zerstörten Archiven
* zerstörten Binaries

Zwar kann `xz` solche Dateien trotzdem komprimieren, da `xz` nur einen Byte-Stream betrachtet, jedoch verändert sich dabei möglicherweise die statistische Struktur der Daten.

Dadurch wird potentiell mehr verändert als nur die Größe.

---

# Erkenntnis 2: Random Byte Removal ist problematisch

Alternative Idee:

```text
zufällige 10 % der Bytes entfernen
```

Problem:

`xz` basiert auf LZMA und nutzt lokale Wiederholungsmuster.

Durch zufälliges Entfernen einzelner Bytes:

* werden lokale Strukturen zerstört
* ändern sich Wiederholungsmuster
* verändert sich die Komprimierbarkeit künstlich

Deshalb ist byteweises zufälliges Entfernen methodisch problematisch.

## Bessere Alternative

Falls Dateien reduziert werden sollen:

```text
Blockweises Sampling
```

Beispielsweise:

* 256 KB Blöcke
* 1 MB Blöcke

und anschließend:

```text
10 % der Blöcke entfernen
```

Dadurch bleiben lokale Muster weitgehend erhalten.

---

# Erkenntnis 3: Kompositions-Leitern sind methodisch sauber, aber aufwendig

## Idee

Nicht die Gesamtgröße verändern, sondern die Zusammensetzung.

Beispiel:

* Anteil Textdaten
* Anteil Binärdaten
* Anteil XML

Problem:

Wenn Textdateien verkleinert werden, schrumpft gleichzeitig der gesamte Corpus.

Damit ändern sich zwei Dimensionen gleichzeitig:

1. Zusammensetzung
2. Gesamtgröße

## Lösungsidee

Verwendung eines reduzierten Basis-Corpus.

Beispiel:

```text
Silesia_r50
```

Alle Dateien werden zunächst auf 50 % reduziert.

Danach wird gezielt nur eine Kategorie verändert.

Beispiel:

```text
Textanteil:
20 MB -> 18 MB -> 16 MB -> ...
```

Die verlorene Größe wird durch andere Dateien wieder aufgefüllt.

Dadurch bleibt:

```text
Corpusgröße = konstant
```

während sich ausschließlich die Zusammensetzung verändert.

## Bewertung

Methodisch sehr sauber, aber:

* hoher Implementierungsaufwand
* zusätzliche Generierungslogik notwendig
* möglicherweise zu aufwendig für eine Bachelorarbeit

---

# Erkenntnis 4: Leave-One-Out-Ansätze sind deutlich einfacher

Statt künstliche Leitern zu konstruieren, können einzelne Bestandteile eines Corpus entfernt werden.

Dies entspricht einer Sensitivitätsanalyse.

---

# Silesia

## Leave-One-File-Out

Basis:

```text
W0 = vollständiger Silesia Corpus
```

Varianten:

```text
W1 = ohne dickens
W2 = ohne mozilla
...
W12 = ohne x-ray
```

Vorteile:

* einfach generierbar
* reproduzierbar
* reale Daten
* keine künstliche Manipulation

---

## Leave-One-Category-Out

Mögliche Kategorisierung:

| Kategorie               | Dateien                   |
| ----------------------- | ------------------------- |
| Text                    | dickens, reymont, webster |
| Strukturierte Dokumente | xml, mozilla              |
| Binärdaten              | mr, x-ray, sao, nci       |
| Software/Daten          | samba, osdb               |
| Office                  | ooffice                   |

Workloads:

```text
W0 = kompletter Corpus
W1 = ohne Text
W2 = ohne strukturierte Dokumente
W3 = ohne Binärdaten
W4 = ohne Software/Daten
W5 = ohne Office
```

Diese Variante erscheint aktuell attraktiver als Leave-One-File-Out, da die Änderungen stärker und besser interpretierbar sind.

---

# Canterbury

Canterbury besitzt bereits eine natürliche Struktur über Unterverzeichnisse.

Beispielsweise:

```text
cantrbry
artificial
html
images
source
```

## Leave-One-Directory-Out

Workloads:

```text
W0 = kompletter Canterbury Corpus

W1 = ohne cantrbry
W2 = ohne artificial
W3 = ohne html
W4 = ohne images
W5 = ohne source
```

Vorteile:

* sehr geringe Implementierungskosten
* natürliche Kategorien bereits vorhanden
* gute Interpretierbarkeit

## Leave-One-File-Out

Würde ca. 35 Workloads erzeugen.

Bewertung:

* vermutlich zu fein
* einzelne Dateien oft zu klein
* wahrscheinlich weniger aussagekräftig

Aktuelle Präferenz:

```text
Leave-One-Directory-Out
```

---

# enwik8

`enwik8` unterscheidet sich von den anderen Corpora:

* nur eine Datei
* ein Datentyp
* homogene Struktur

Dadurch eignet sich `enwik8` besonders gut für eine echte Größenleiter.

## Größenleiter

Beispiel:

```text
100 %
90 %
80 %
70 %
...
10 %
```

## Wichtig

Die XML-Struktur sollte möglichst erhalten bleiben.

Besser:

```text
100 % der Artikel
90 % der Artikel
80 % der Artikel
...
```

als:

```text
Datei abschneiden
```

Dadurch bleibt:

* XML valide
* Datentyp konstant
* Workload realistisch

---

# Aktuelle Gesamtbewertung

Die derzeit vielversprechendste Richtung erscheint:

## PostgreSQL

Echte Workload-Leitern:

* Scale Factor
* Query Mix
* ähnliche Parameter

## enwik8

Größenleiter:

```text
100 % -> 90 % -> ... -> 10 %
```

## Silesia

Leave-One-Category-Out

## Canterbury

Leave-One-Directory-Out

Diese Ansätze:

* sind deutlich einfacher umzusetzen
* benötigen kaum künstliche Workload-Generierung
* bleiben eng an etablierten Corpora
* erlauben trotzdem gezielte Untersuchungen von Workload-Sensitivität und Unsicherheitsänderungen
