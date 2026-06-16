# XZ-Messungen: Workloads, Leitern und Messworkflow

## Ziel dieser Notiz
Diese Notiz hält den aktuellen Arbeitsstand für `xz` als mögliches zweites Softwaresystem der Bachelorarbeit fest.

Der Fokus liegt auf:
- der Rolle von `xz` im Kontext von `RQ1` und `RQ2`
- der Frage, wie geeignete Workloads für `xz` aussehen können
- der Idee, etablierte Kompressions-Corpora als Basis zu nutzen
- einem praktikablen Messworkflow mit separatem Orchestrator und Runner-Skript

Die Notiz ist bewusst konzeptuell gehalten. Sie soll als Planungsgrundlage dienen, nicht als finale Implementationsspezifikation.

## Warum `xz` interessant ist
`xz` ist ein Dateikompressor aus der Domäne der verlustfreien Dateikompression. Für die Bachelorarbeit ist diese Domäne attraktiv, weil:
- sie klar verschieden zur bereits betrachteten Datenbankdomäne (`PostgreSQL`) ist
- Messungen relativ einfach und schnell durchfuehrbar sind
- die Eingaben als Dateien oder Dateikorpora klar greifbar sind
- sich Workloads prinzipiell kontrolliert variieren lassen

Zusaetzlich ist `xz` bereits in frueheren Arbeiten im Umfeld vertreten:
- in `Mühlbauer Arbeit` als betrachtetes Softwaresystem
- in `Lesoil Arbeit` als analysiertes System in der Input-/Workload-Perspektive

## Bezug zu den Forschungsfragen
### RQ1
Fuer `RQ1` braucht es mehrere unterschiedliche Workloads, um zu untersuchen, ob und wie sich Unsicherheiten zwischen verschiedenen Workload-Typen unterscheiden.

Bei `xz` bedeutet das naheliegend:
- verschiedene Corpora
- verschiedene Dateitypen oder Corpus-Zusammensetzungen
- verschiedene Inputfamilien mit klar unterschiedlichen Kompressionseigenschaften

### RQ2
Fuer `RQ2` muessen Workloads nicht nur unterschiedlich, sondern gezielt und graduell veraenderbar sein.

Bei `xz` ist ein Workload im Kern die zu komprimierende Datei bzw. das zu komprimierende Archiv. Fuer `RQ2` muss daher eine Leiter definiert werden, in der sich genau eine relevante Eingabeeigenschaft schrittweise aendert.

Wichtig:
- Die Workloads fuer `RQ2` sollten nicht komplett willkuerlich oder rein synthetisch wirken.
- Gleichzeitig muessen sie kontrollierbar genug sein, um eine klare Workload-Achse zu bilden.

## Was in frueheren Arbeiten fuer `xz` sichtbar ist
### Mühlbauer Arbeit
Im Artefakt von `Mühlbauer` wird `xz` ueber feste Workload-Dateien/Korpora gemessen. Sichtbar sind unter anderem:
- `silesia`
- `artificl`
- `enwik8`
- `misc`
- `vmlinux`
- `uiq2-*`

Die Messlogik dort ist:
- eine Menge gesampelter `xz`-Konfigurationen
- pro Workload eine Liste konkreter CLI-Aufrufe
- Messung von Laufzeit, CPU-Zeit und Speicher

Damit ist die Arbeit eine gute Referenz dafuer, wie `xz` praktisch gemessen werden kann.

### Lesoil Arbeit
In `Lesoil Arbeit` erscheint `xz` in der Analyseperspektive als System mit:
- Input-Dimension
- Konfigurationsdimension
- Performance-Spalten `size` und `time`

Die genaue Rohdatenkette fuer `xz` liegt im lokalen Workspace nicht vollstaendig vor, aber das Notebook zeigt klar:
- `xz` wird als workload-sensitives System behandelt
- Inputs werden als eigene Einheiten modelliert
- die Analyse erfolgt pro Input ueber mehrere Konfigurationen

## Grundidee fuer Workloads bei `xz`
Ein Workload fuer `xz` ist die Datei oder das Archiv, das komprimiert wird.

Das ist der zentrale Unterschied zu `PostgreSQL`:
- Bei `PostgreSQL` ist ein Workload ein deklaratives Benchmark-Szenario.
- Bei `xz` ist ein Workload primaer ein Input-Artefakt.

Deshalb braucht die Workload-Planung fuer `xz` einen klaren Umgang mit Eingabedateien und deren Eigenschaften.

## Problem rein selbst erzeugter Workloads
Rein kuenstlich erzeugte Dateien sind fuer eine Bachelorarbeit nur eingeschraenkt attraktiv, wenn sie nicht gut begruendet werden koennen.

Beispiel:
- Eine beliebige Textdatei 1000-mal zu wiederholen ist zwar technisch einfach, wirkt aber schwach begruendet, wenn etablierte Kompressionsarbeiten mit anerkannten Corpora wie `Silesia` arbeiten.

Deshalb ist ein besserer Ansatz:
- etablierte Corpora als Ausgangsbasis nutzen
- Varianten davon fuer `RQ2` kontrolliert ableiten

## Vorschlag: Etablierte Corpora als Basis
### Idee
Fuer `RQ1` koennen verschiedene etablierte Corpora als verschiedene Workload-Typen verwendet werden.

Fuer `RQ2` werden daraus kontrollierte, reproduzierbare Varianten abgeleitet.

Damit ergibt sich ein Mittelweg:
- wissenschaftlich besser anschlussfaehig als rein frei erfundene Inputs
- trotzdem parametrisierbar genug fuer eine Workload-Leiter

### Mögliche Corpus-Kandidaten
- `Silesia`
- `Canterbury`
- `Large Canterbury`
- `enwik8`
- weitere etablierte Sammlungen aus der Kompressionsdomäne

## Silesia als Ausgangspunkt
### Was ist Silesia?
`Silesia` ist ein etablierter Benchmark-Corpus fuer verlustfreie Kompression. Der Corpus wurde dafuer zusammengestellt, moderne, realistische Datentypen abzudecken, statt nur alte oder sehr kleine Standardbeispiele zu verwenden.

Der Corpus ist in der Kompressionsforschung verbreitet und wird auch in frueheren Artefakten im Umfeld verwendet.

Wichtige Eigenschaften:
- mehrere Dateien
- unterschiedliche Datentypen
- realistische Inhalte
- typischer Einsatz zur Bewertung von Kompressionsverfahren

### Warum Silesia interessant ist
`Silesia` ist attraktiv, weil der Corpus:
- in der Domäne etabliert ist
- bereits im Umfeld der Arbeit verwendet wurde
- realistische Daten statt rein kuenstlicher Inputs bietet
- sich als Basis fuer kontrollierte Varianten eignet

## Leitidee fuer RQ2 mit Silesia
Die Grundidee ist nicht, `Silesia` beliebig zu "verbiegen", sondern kontrollierte Varianten zu erzeugen, die auf dem Corpus basieren.

So bleibt die Verbindung zu einem anerkannten Benchmark erhalten, waehrend trotzdem eine graduelle Workload-Achse entsteht.

## Praktikable Leiter-Ideen auf Basis von Silesia
### 1. Umfangsleiter
Die konservativste und am leichtesten zu begruendende Variante.

Idee:
- nicht immer den kompletten Corpus verwenden
- stattdessen feste, reproduzierbare Teilmengen bilden

Beispiele:
- kleine Teilmenge
- mittlere Teilmenge
- grosse Teilmenge
- kompletter Corpus

Moegliche Operationalisierung:
- erste `k` Dateien in festgelegter Reihenfolge
- oder Teilmengen mit festem Zielvolumen in MB

Vorteile:
- sehr gut erklaerbar
- reale Daten bleiben unveraendert
- klare Leiter ueber Corpus-Groesse bzw. Corpus-Umfang

Nachteile:
- veraendert primaer den Umfang, nicht den inhaltlichen Charakter des Corpus

### 2. Zusammensetzungsleiter
Hier bleibt die Groessenordnung aehnlich, aber die Mischung der Inhalte aendert sich.

Moegliche Idee:
- text-/html-lastige Teilmenge
- binaer-/exe-lastige Teilmenge
- gemischte Teilmenge
- graduelle Uebergaenge zwischen diesen Mischungen

Vorteile:
- staerker am Workload-Charakter orientiert
- potentiell sehr interessant fuer workload-sensitive Unsicherheiten

Nachteile:
- aufwendiger zu definieren
- benoetigt klare und gut begruendete Klassifikation der Dateien

### 3. Archivstrukturleiter
Hier wird der Inhalt weitgehend gleich gehalten, aber die Packaging-Struktur geaendert.

Beispiel:
- ein grosses Archiv
- mehrere mittelgrosse Archive
- viele kleine Dateien

Vorteile:
- kontrollierte Variation der Inputstruktur

Nachteile:
- methodisch nur sinnvoll, wenn klar argumentiert werden kann, dass dies eine relevante Workload-Achse fuer `xz` darstellt

### 4. Kontrollierte Stoerungsleiter
Prinzip:
- Basis ist ein etablierter Corpus
- schrittweise wird ein kleiner Anteil an Veraenderung eingebracht, z. B. Rauschen

Diese Variante ist denkbar, aber fuer eine Bachelorarbeit riskanter, weil sie methodisch staerker begruendet werden muss.

Aktuelle Einschaetzung:
- fuer den Einstieg eher nicht erste Wahl

## Empfehlung fuer den Einstieg
Wenn `xz` in die Bachelorarbeit aufgenommen wird, erscheint aktuell folgende Strategie am praktikabelsten:

### Fuer RQ1
Unterschiedliche Corpora als unterschiedliche Workload-Typen:
- z. B. `Silesia`, `Canterbury`, `enwik8`, weitere etablierte Sammlungen

### Fuer RQ2
Zunaechst eine konservative Leiter auf Basis eines etablierten Corpus:
- bevorzugt `Silesia`
- primaer ueber Corpus-Umfang
- optional spaeter ueber Corpus-Zusammensetzung

Diese Wahl hat mehrere Vorteile:
- geringe kuenstliche Konstruktion
- gute Anschlussfaehigkeit an existierende Kompressionsarbeiten
- einfache Automatisierbarkeit
- klare Erklaerbarkeit im Methodikteil

## Wie Workloads praktisch erzeugt werden koennten
Ziel ist, nicht viele Workloads manuell zu bauen, sondern einen reproduzierbaren Generierungsschritt zu haben.

### Grundprinzip
Es gibt:
- Basis-Corpora als Inputquellen
- eine kleine Konfigurationsbeschreibung fuer Workload-Leitern
- ein Generierungsskript, das daraus konkrete Workload-Artefakte erzeugt

### Ergebnis der Generierung
Der Generator wuerde:
- konkrete Dateien oder Archive erzeugen
- eindeutige `workload_id`s vergeben
- Metadaten fuer jeden Workload mitschreiben

Beispielhafte Metadaten:
- `workload_id`
- `corpus`
- `family`
- `ladder_id`
- `step_id`
- `source_files`
- `target_size_mb`
- `selection_rule`
- ggf. `seed`

### Wichtiger methodischer Punkt
Fuer `RQ2` sollte pro Leiter moeglichst genau eine Eingabedimension variiert werden.

Gut:
- nur Umfang veraendern
- nur Zusammensetzung veraendern

Schlecht:
- gleichzeitig Umfang, Zusammensetzung und Struktur veraendern

## Messworkflow fuer `xz`
### Grundidee
Der Messworkflow fuer `xz` soll getrennt vom PostgreSQL-Workflow aufgebaut werden:
- separater Orchestrator
- separates Runner-Skript

Es geht explizit nicht darum, den PostgreSQL-Workflow zu verallgemeinern, sondern eine Kopie davon fuer `xz` anzupassen.

### Rolle des Orchestrators
Ein separater `xz`-Orchestrator koennte:
- `xz`-Konfigurationen aus einer CSV lesen
- Workload-Definitionen bzw. bereits erzeugte Workload-Artefakte einlesen
- das Kreuzprodukt `config_id × workload_id` aufbauen
- pro Run einen Run-Ordner mit Hilfsdateien anlegen
- `run_ids.txt`, Run-Plan und Slurm-Array vorbereiten

Im Unterschied zu PostgreSQL wuerde der Orchestrator nicht:
- `postgresql.conf` erzeugen
- OLTPBench-XML rendern

Stattdessen wuerde er pro Run eher erzeugen:
- Run-Metadaten
- konkrete CLI-Parameter fuer `xz`
- Referenzen auf die zu messende Eingabedatei

### Rolle des Runner-Skripts
Ein separater `xz`-Runner koennte:
- `run_id` als einziges Argument bekommen
- den zugehoerigen Run-Ordner finden
- `xz`-Binary und Inputdatei nach Scratch kopieren
- den konkreten `xz`-Befehl ausfuehren
- Laufzeit, Speicher und ggf. Kompressionsratio erfassen
- Logs und Resultate in den persistenten Run-Ordner zurueckschreiben

Damit bleibt die Cluster-/Scratch-/Logging-Logik dem PostgreSQL-Runner aehnlich, aber die fachliche Mitte ist deutlich einfacher:
- kein DB-Server
- kein Harness wie OLTPBench
- stattdessen ein CLI-Lauf auf einer Datei

## Welche Messgroessen fuer `xz` naheliegend sind
Naheliegende Metriken sind:
- Laufzeit
- User-/Kernel-Zeit
- Speicherverbrauch
- Inputgroesse
- komprimierte Groesse
- Kompressionsverhaeltnis

Optional:
- Energie, falls das vorhandene Energie-Messsetup wiederverwendbar ist

## Mentales Modell: Unterschied zu PostgreSQL
### PostgreSQL
- Workload = deklaratives Benchmark-Szenario
- Runner muss Datenbank starten und OLTPBench ausfuehren

### XZ
- Workload = Datei oder Archiv
- Runner fuehrt ein konkretes CLI-Experiment auf diesem Input aus

Das macht `xz` in der Ausfuehrung einfacher, verschiebt aber mehr methodische Verantwortung in die Workload-Erarbeitung.

## Vorlaeufige Arbeitsentscheidung
Wenn `xz` als zweites Softwaresystem aufgenommen wird, ist aktuell folgende Richtung am plausibelsten:

1. `RQ1` ueber mehrere etablierte Corpora
2. `RQ2` ueber kontrollierte Varianten eines etablierten Corpus
3. bevorzugt konservative Varianten ueber Umfang und spaeter eventuell Zusammensetzung
4. separater `xz`-Orchestrator und separater `xz`-Runner als Kopien des PostgreSQL-Workflows

## Offene Punkte
- Welche Corpora sollen fuer `RQ1` final verwendet werden?
- Ist `Silesia` allein als `RQ2`-Basis genug oder sollte mindestens ein zweiter Corpus betrachtet werden?
- Welche Leiter ist methodisch am besten:
  - Umfang
  - Zusammensetzung
  - Struktur
- Welche konkrete Granularitaet ist sinnvoll:
  - Anzahl Stufen
  - Groessenbereiche
  - Teilmengenbildung
- Soll fuer `xz` nur `time` betrachtet werden oder auch Ratio und Speicher?
- Soll Energiemessung direkt von Anfang an mitgedacht werden?

## Aktuelle Empfehlung
Als naechster Schritt sollte aus dieser Notiz eine erste konkrete Arbeitsdefinition fuer `xz` abgeleitet werden:

- Auswahl von 3 bis 5 Corpora fuer `RQ1`
- Festlegung von 1 bis 2 Leitern fuer `RQ2`
- bevorzugt Start mit `Silesia` und einer Umfangsleiter
- danach Skizze fuer `xz`-Workload-Konfiguration, Orchestrator-Eingaben und Runner-Kontrakt

## Übersicht potenzieller Corpora für `xz`

### Silesia
**Typ:** Etablierter Kompressionsbenchmark mit realen Daten

**Inhalt:**
- Mischung verschiedener Dateitypen
- Text
- XML
- Binärdateien
- Executables
- Bilder

**Vorteile:**
- In der Kompressionsforschung weit verbreitet
- Bereits in früheren Arbeiten im Umfeld verwendet
- Hohe Heterogenität der Daten

**Mögliche Leiter für RQ2:**
- Umfangsleiter (Teilmenge → kompletter Corpus)
- Zusammensetzungsleiter (Anteil bestimmter Dateitypen variieren)

---

### Canterbury Corpus
**Typ:** Etablierter Kompressionsbenchmark mit realen und künstlichen Daten

**Inhalt:**
- Textdokumente
- Quellcode
- Binärdateien
- Künstliche Daten (z. B. `artificl`)
- Mehrere Teilcorpora unterschiedlicher Größe und Struktur
- Canterbury Corpus und Large Canterbury Corpus

**Vorteile:**
- Klassischer und weit verbreiteter Benchmark der Kompressionsforschung
- Bereits in früheren Arbeiten im Umfeld verwendet
- Enthält sowohl reale als auch künstliche Daten
- Einfach öffentlich verfügbar und reproduzierbar
- Natürliche Unterteilung in mehrere Teilcorpora

**Mögliche Leiter für RQ2:**
- Umfangsleiter (schrittweise mehr Dateien bzw. Teilcorpora hinzufügen)
- Zusammensetzungsleiter (Anteil von Text-, Binär- und künstlichen Daten variieren)
- Diversitätsleiter (homogene Teilcorpora → gemischter Gesamtcorpus)

**Besonderheit:**
- Im Gegensatz zu Silesia liegt der Fokus weniger auf der Variation innerhalb eines einzelnen Corpus.
- Stattdessen können die verschiedenen Teilcorpora des Canterbury-Ökosystems (z. B. `artificl`, `misc`, `large` und weitere Canterbury-Dateien) genutzt werden, um kontrollierte Änderungen der Workload-Zusammensetzung zu erzeugen.

---

### enwik8
**Typ:** Text-Corpus

**Inhalt:**
- Erste 100 MB eines Wikipedia-Dumps
- Reiner Text

**Vorteile:**
- Sehr einfach reproduzierbar
- Standardbenchmark in der Kompressionsforschung
- Gut kontrollierbare Eingabegröße

**Mögliche Leiter für RQ2:**
- Größenleiter (1 MB → 5 MB → 10 MB → ... → 100 MB)

---

### fannie_mae_500k
**Typ:** Strukturierter Tabellendatensatz

**Inhalt:**
- Kredit- und Hypothekendaten
- Numerische und kategorische Attribute
- Große Anzahl von Datensätzen

**Vorteile:**
- Deutlich andere Domäne als klassische Kompressions-Corpora
- Ermöglicht sowohl Größen- als auch Strukturvariationen

**Mögliche Leiter für RQ2:**
- Größenleiter (Anzahl Datensätze erhöhen)
- Strukturleiter (Regionen, Zeiträume oder Kredittypen schrittweise variieren)

---

### uiq2
**Typ:** Künstlich generierte Zufallsdaten

**Inhalt:**
- Kontrolliert erzeugte Noise-Daten
- Praktisch keine semantische Struktur

**Vorteile:**
- Vollständig kontrollierbare Eingabeeigenschaften
- Einfach reproduzierbar

**Mögliche Leiter für RQ2:**
- Größenleiter (`uiq2-4`, `uiq2-8`, `uiq2-16`, `uiq2-32`, ...)
- Entropieleiter (unterschiedliche Komprimierbarkeit bzw. Zufälligkeit)

---

### Vorläufige Einschätzung

**Besonders interessant für RQ1 (unterschiedliche Workload-Typen):**
- Silesia
- enwik8
- fannie_mae_500k
- uiq2

**Besonders interessant für RQ2 (graduelle Workload-Änderungen):**
- Silesia (Zusammensetzungsleiter)
- fannie_mae_500k (Strukturleiter)
- uiq2 (Entropieleiter)
- enwik8 (Größenleiter)

