---
title: "XZ-Corpora: Einordnung, Inhalte und Leiterideen"
scope: "xz-Messungen (BachelorarbeitEZ)"
status: "living"
created: 2026-06-17
---

# XZ-Corpora: Einordnung, Inhalte und Leiterideen

Ziel dieser Datei: Konsolidierte Arbeitsdokumentation zu den fuer `xz` betrachteten Corpora.

Pro Corpus werden festgehalten:

- was das Corpus allgemein ist,
- woraus es konkret besteht,
- und welche Workload-Leitern fuer `RQ2` prinzipiell denkbar sind.

Wichtiger methodischer Rahmen:

- Bei `xz` sind die Corpora selbst die Workloads.
- Fuer `RQ1` sind daher verschiedene Corpora oder deutlich verschiedene Corpus-Varianten relevant.
- Fuer `RQ2` muessen Corpora so variiert werden, dass kontrollierte, reproduzierbare und moeglichst graduelle Workload-Aenderungen entstehen.
- Wie bereits bei den PostgreSQL-Workloads gilt auch hier: keine vorschnellen Kreuzprodukte vieler Aenderungsachsen, sondern bevorzugt klar definierte einzelne Leitern.

# 1. Silesia

## 1.1 Was ist `Silesia` allgemein?

`Silesia` ist ein etablierter Corpus fuer verlustfreie Datenkompression. Laut der offiziellen Beschreibung wurde er zusammengestellt, um modernere und praktisch relevantere Datentypen abzudecken als aeltere Standard-Corpora wie `Calgary` oder `Canterbury`.

Die leitende Idee hinter `Silesia` ist, nicht nur kleine englische Textdateien zu benchmarken, sondern einen gemischten Datenbestand zu betrachten, der verschiedene heute relevante Datenarten repraesentiert. Dazu gehoeren insbesondere:

- grosse Textdateien,
- HTML- und XML-Daten,
- ausfuehrbare Programme und tarred Software-Projekte,
- Datenbankdateien,
- sowie medizinische Bilddaten.

Gerade fuer `xz` ist `Silesia` deshalb interessant, weil das Corpus sehr heterogen ist und dadurch ein realistischeres Mischszenario als reine Single-Type-Corpora repraesentiert. Gleichzeitig liegt genau darin auch die Schwierigkeit fuer `RQ2`: Heterogene, praxisnahe Daten sind methodisch attraktiv, aber deutlich schwerer kontrolliert und fein-granular zu variieren als synthetische oder stark einheitliche Inputs.

Quelle:

- Offizielle Corpus-Beschreibung: [Silesia compression corpus](https://sun.aei.polsl.pl/~sdeor/index.php?page=silesia)

## 1.2 Genauer Inhalt des Corpus

Der vollstaendige `Silesia`-Corpus besteht aus `12` Dateien mit zusammen `211,938,580` Bytes Rohgroesse. Die einzelnen Dateien liegen nicht in Unterordnern, sondern direkt als Sammlung heterogener Einzelartefakte vor. Inhaltlich deckt das Corpus mehrere unterschiedliche Datenfamilien ab.

### Gesamtueberblick

| Datei | Typ | Rohgroesse [B] | Inhaltliche Kurzbeschreibung |
|---|---|---:|---|
| `dickens` | Plain Text | `10,192,446` | Sammlung von Werken von Charles Dickens |
| `mozilla` | tarred application contents / executables / mixed files | `51,220,480` | tarrierter Mozilla-1.0-Anwendungsbestand fuer Tru64 UNIX |
| `mr` | Medizinisches Bild (DICOM) | `9,970,564` | MRT-Kopfaufnahme mit 19 Ebenen |
| `nci` | Chemische Datenbank (SDF) | `33,553,445` | Ausschnitt einer chemischen Struktur-Datenbank |
| `ooffice` | Executable / DLL | `6,152,192` | DLL aus OpenOffice.org 1.01 |
| `osdb` | Datenbankdatei (MySQL) | `10,085,684` | Beispiel-Datenbankdatei aus dem Open Source Database Benchmark |
| `reymont` | Unkomprimiertes PDF | `6,627,202` | Buch "Chlopi" von Wladyslaw Reymont als unkomprimiertes PDF |
| `samba` | tarred source tree | `21,606,400` | tarrierter Samba-2.2.3-Quellcode inkl. Dokumentation/Grafiken |
| `sao` | Binaere Katalogdaten | `7,251,944` | SAO-Sternkatalog mit binaeren Records |
| `webster` | HTML | `41,458,703` | Webster Unabridged Dictionary als HTML-Sammlung |
| `xml` | XML-Sammlung | `5,345,280` | Konkatenation mehrerer XML-Dateien |
| `x-ray` | Medizinisches Bild | `8,474,240` | Graustufen-Roentgenbild einer Kinderhand |

### Dateien im Detail

#### `dickens`

- Typ: grosser Plain-Text-Bestand
- Groesse: `10,192,446` Bytes
- Inhalt: Sammlung von `14` literarischen Werken von Charles Dickens aus `Project Gutenberg`
- Datencharakter: zusammenhaengender natuerlicher Text in englischer Sprache
- Relevanz fuer `xz`:
  - klassischer, stark komprimierbarer Texttyp
  - repraesentiert eine relativ homogene Textdatei ohne Containerformat
- Methodische Beobachtung:
  - fuer groessenbasierte Teilmengen ist diese Datei vergleichsweise einfach zu variieren
  - z. B. ueber praefixbasierte oder kapitel-/zeilenbasierte Zuschnitte

#### `mozilla`

- Typ: gemischter tarrierter Anwendungsbestand
- Groesse: `51,220,480` Bytes
- Inhalt: tarrierte Inhalte einer Mozilla-1.0-Installation fuer Tru64 UNIX
- Enthaltene Datentypen laut Quelle: Executables, `jar`-Archive, HTML, XML, Text und weitere Dateitypen
- Datencharakter:
  - grosse, intern heterogene Containerdatei
  - repraesentiert ein reales Software-Artefakt mit gemischten Bestaenden
- Relevanz fuer `xz`:
  - sehr praxisnah fuer "mixed software artifacts"
  - als groesste Einzeldatei ein gewichtiger Bestandteil des Gesamtcorpus
- Methodische Beobachtung:
  - kontrollierte Verkleinerung ist schwierig, solange nur die tarrierte Gesamtdarstellung genutzt wird
  - ein einfaches Abschneiden von Bytes wuerde die interne Struktur zerstoeren und keinen sauberen, interpretierbaren Workload ergeben

#### `mr`

- Typ: medizinisches Bild in `DICOM`
- Groesse: `9,970,564` Bytes
- Inhalt: Magnetresonanztomographie eines Kopfes mit `19` Ebenen
- Datencharakter:
  - bildgebendes medizinisches Format
  - strukturiertes Binardokument
- Relevanz fuer `xz`:
  - repraesentiert nicht-textuelle, nicht-programmatische und nicht-datenbankartige Binardaten
  - erhoeht die Heterogenitaet des Corpus deutlich
- Methodische Beobachtung:
  - groessenbasierte Variation ist nicht trivial
  - sinnvolle Teilmengen muessten eher ueber fachlich interpretierbare Unterstrukturen erfolgen, falls das Format das zulaesst

#### `nci`

- Typ: chemische Datenbank in `SDF`
- Groesse: `33,553,445` Bytes
- Inhalt: Ausschnitt aus einer groesseren chemischen Struktur-Datenbank mit Struktur-, Komponenten-, Koordinaten- und Eigenschaftsinformationen
- Datencharakter:
  - strukturierte wissenschaftliche Datensaetze
  - laut Quelle als Record-orientierte Teilmenge aus einer groesseren Datei gewonnen
- Relevanz fuer `xz`:
  - repraesentiert grosse strukturierte Datenbank-/Datensatzdaten
  - inhaltlich deutlich anders als Text, Bilder oder Executables
- Methodische Beobachtung:
  - koennte prinzipiell ueber Record-Grenzen oder Dateipraefixe variiert werden, falls die Formatstruktur erhalten bleibt
  - dafuer waere aber formatsensible Vorbereitung noetig

#### `ooffice`

- Typ: DLL / Executable
- Groesse: `6,152,192` Bytes
- Inhalt: eine Dynamic Link Library aus OpenOffice.org `1.01`
- Datencharakter:
  - einzelnes binäres Programm-/Bibliotheksartefakt
- Relevanz fuer `xz`:
  - repraesentiert kompilierte Software-Binardaten
  - sinnvoller Kontrast zu Text-, HTML- und XML-Dateien
- Methodische Beobachtung:
  - kontrollierte Verkleinerung ist praktisch nicht sinnvoll, wenn die Datei als semantisch intaktes Artefakt erhalten bleiben soll
  - als Bestandteil von Zusammensetzungsleitern dagegen gut nutzbar

#### `osdb`

- Typ: MySQL-Datenbankdatei
- Groesse: `10,085,684` Bytes
- Inhalt: Datei `hundred.med` aus dem Open Source Database Benchmark
- Datencharakter:
  - relationale Datenbankdaten in einem konkreten Datenbankformat
- Relevanz fuer `xz`:
  - repraesentiert reale Datenbankdaten und damit eine heute sehr relevante Datenkategorie
- Methodische Beobachtung:
  - kontrollierte Groessenvariation ist ohne Formatwissen schwierig
  - als fester Anteil in Mischungsleitern methodisch wesentlich einfacher handhabbar

#### `reymont`

- Typ: unkomprimiertes PDF
- Groesse: `6,627,202` Bytes
- Inhalt: das Buch "Chlopi" von Wladyslaw Reymont
- Datencharakter:
  - textzentriertes Dokument in einem Containerformat
  - laut Quelle bewusst unkomprimiert bereitgestellt
- Relevanz fuer `xz`:
  - interessant, weil PDF zwar Text repraesentiert, aber formatseitig deutlich anders ist als Plain Text oder HTML
- Methodische Beobachtung:
  - semantisch saubere Teilmengen sind schwieriger als bei Plain Text
  - formatwahrende Zuschnitte waeren moeglich, aber deutlich aufwaendiger

#### `samba`

- Typ: tarrierter Source Tree
- Groesse: `21,606,400` Bytes
- Inhalt: tarrierter Quellcode von Samba `2.2.3`, inklusive Dokumentation und Grafiken
- Datencharakter:
  - gemischtes Software-Projekt mit vielen Dateien unterschiedlicher Typen
  - innerhalb des Tar-Containers bereits strukturell divers
- Relevanz fuer `xz`:
  - repraesentiert eine praxisnahe Source-Distribution
  - bietet einen anderen Software-Datentyp als `mozilla`
- Methodische Beobachtung:
  - fuer feingranulare Groessenleiter in der tarrierten Form schwer direkt nutzbar
  - in entpackter Form waeren strukturellere Variationen denkbar, z. B. Teilbaeume oder Dateityp-Mischungen

#### `sao`

- Typ: binaere Katalogdaten
- Groesse: `7,251,944` Bytes
- Inhalt: SAO-Sternkatalog mit Informationen zu `258,996` Sternen
- Datencharakter:
  - binäre Record-Struktur aus einem wissenschaftlichen Katalog
- Relevanz fuer `xz`:
  - repraesentiert strukturierte wissenschaftliche Binardaten
  - unterscheidet sich deutlich von Datenbankdateien und medizinischen Bildern
- Methodische Beobachtung:
  - eventuell ueber Records segmentierbar
  - ohne sichere Record-Grenzen aber heikel fuer reproduzierbare Teilmengenbildung

#### `webster`

- Typ: HTML
- Groesse: `41,458,703` Bytes
- Inhalt: elektronische Version des `1913 Webster Unabridged Dictionary`
- Datencharakter:
  - grosse HTML-Sammlung mit stark textlastigem Inhalt und Markup
- Relevanz fuer `xz`:
  - repraesentiert textuelle Daten mit HTML-Struktur
  - inhaltlich zwischen Plain Text und XML einzuordnen
- Methodische Beobachtung:
  - groessenbasierte Teilmengen sind prinzipiell leichter als bei binaeren Artefakten
  - fuer strukturelle Variationen koennte man Text- versus Markup-Anteile mitdenken, falls die Quelle das zulaesst

#### `xml`

- Typ: XML-Sammlung
- Groesse: `5,345,280` Bytes
- Inhalt: Konkatenation von `11` XML-Dateien
- Datencharakter:
  - textuelles, aber strukturell stark markiertes Datenformat
- Relevanz fuer `xz`:
  - repraesentiert explizit strukturierte Dokumentdaten
  - sinnvoller Gegenpol zu Plain Text und HTML
- Methodische Beobachtung:
  - groessenbasierte Teilmengen koennten ueber ganze XML-Dateien gebildet werden, falls die Einzeldateien verfuegbar sind
  - in der vorliegenden konkatenierten Form ist die Granularitaet aber begrenzt

#### `x-ray`

- Typ: medizinisches Bild
- Groesse: `8,474,240` Bytes
- Inhalt: 12-Bit-Graustufen-Roentgenbild einer Kinderhand
- Datencharakter:
  - nicht-textuelle Bilddaten
- Relevanz fuer `xz`:
  - repraesentiert medizinische Bilddaten als weitere wichtige Datenfamilie
  - erhoeht die inhaltliche Breite des Corpus
- Methodische Beobachtung:
  - kontrollierte Verkleinerung oder Teilmengenbildung ist ohne formatspezifische Transformation schwierig
  - als fester Typanteil fuer Zusammensetzungsleitern aber gut geeignet

### Inhaltliche Struktur des Corpus als Datentyp-Gruppen

Fuer spaetere Leiterideen ist die folgende inhaltliche Gruppierung besonders nuetzlich:

- Text und textnahe Dokumente:
  - `dickens`
  - `reymont`
  - `webster`
  - `xml`
- Software-Artefakte:
  - `mozilla`
  - `ooffice`
  - `samba`
- Datenbank- und Katalogdaten:
  - `nci`
  - `osdb`
  - `sao`
- Medizinische Bilddaten:
  - `mr`
  - `x-ray`

Diese Gruppierung ist nicht nur beschreibend, sondern methodisch wichtig: Sie liefert die natuerlichsten Kandidaten fuer spaetere Zusammensetzungsleitern.

## 1.3 Moegliche Leitern fuer `Silesia`

## Grundbeobachtung

`Silesia` ist fuer `RQ2` methodisch interessant, aber zugleich schwierig. Der Corpus ist gerade deshalb attraktiv, weil er viele unterschiedliche Datentypen kombiniert. Genau diese Heterogenitaet erschwert jedoch fein-granulare und sauber kontrollierte Workload-Variationen.

Die zentrale Spannung lautet daher:

- als realistischer Benchmark ist `Silesia` stark,
- als Grundlage fuer sehr feinkoernige, graduelle Leitern ist `Silesia` deutlich schwieriger als homogenere oder synthetisch konstruierte Corpora.

### 1) Groessenleiter

#### Idee

Die naheliegendste Leiter ist eine Groessenleiter relativ zum Vollcorpus, z. B.:

- `10 %`
- `20 %`
- `30 %`
- ...
- `100 %`

Ziel waere dabei, die Gesamtgroesse graduell zu veraendern, ohne die inhaltliche Zusammensetzung des Corpus vollstaendig zu verzerren.

#### Wunschbild

Die sauberste Idealvorstellung waere:

- jede Einzeldatei wird proportional verkleinert,
- sodass die Typzusammensetzung des Gesamtcorpus moeglichst konstant bleibt.

Beispiel:

- `dickens` wird um `10 %` reduziert,
- `mozilla` wird um `10 %` reduziert,
- `mr` wird um `10 %` reduziert,
- usw.

#### Methodisches Problem

Genau dieses Wunschbild ist bei `Silesia` schwer umzusetzen, weil die Dateien sehr unterschiedliche Formate und interne Strukturen haben:

- Bei Plain Text koennte man noch relativ einfach ueber Zeilen, Kapitel oder Textpraefixe arbeiten.
- Bei HTML oder XML waere eine Verkleinerung noch denkbar, aber nur dann sauber, wenn Strukturgrenzen respektiert werden.
- Bei PDFs, Executables, DLLs, tar-Containern, DICOM-Dateien oder binaeren Katalog-/Datenbankformaten ist ein einfaches "10 % abschneiden" methodisch nicht sauber.

Ein reines Byte-Trunkieren waere zwar technisch leicht, aber als Workload-Definition problematisch:

- es kann interne Dateistrukturen zerstoeren,
- fuehrt zu schwer interpretierbaren Artefakten,
- und macht die Leiter inhaltlich wenig sauber begruendbar.

#### Vorlaeufige Einschaetzung

Eine Groessenleiter ist fuer `Silesia` **konzeptionell sehr naheliegend**, aber in der Form "alle Dateien proportional verkleinern" derzeit **noch kein direkt ausfuehrungsreifes Design**.

Realistisch denkbare Richtungen waeren spaeter:

- Arbeit mit semantisch sauberen Teilmengen nur fuer die dafuer geeigneten Dateitypen,
- oder Groessenleitern nicht auf Dateiebene, sondern ueber Auswahl ganzer Dateien bzw. Dateigruppen.

Letzteres waere methodisch grober, aber deutlich robuster.

### 2) Zusammensetzungsleiter

#### Idee

Eine zweite sehr plausible Leiter ist eine Zusammensetzungsleiter. Dabei wird nicht primaer die Gesamtgroesse veraendert, sondern der Anteil bestimmter Datentyp-Gruppen innerhalb des Corpus.

Beispielhafte Fragen:

- Was passiert, wenn der Textanteil sinkt?
- Was passiert, wenn Software-Artefakte dominieren?
- Was passiert, wenn medizinische Bilddaten einen groesseren oder kleineren Anteil haben?

#### Warum diese Leiter bei `Silesia` besonders naheliegt

Die offizielle Beschreibung von `Silesia` gruppiert die Dateien selbst bereits in unterschiedliche moderne Datentypen. Das Corpus ist also inhaltlich bereits so aufgebaut, dass sich Mischungsverhaeltnisse als natuerliche Strukturachse anbieten.

Dadurch ist eine Zusammensetzungsleiter fuer `Silesia` inhaltlich oft besser begruendbar als eine sehr feine Groessenleiter.

#### Methodisches Problem

Auch hier gibt es eine wichtige Schwierigkeit:

- Wenn ein Datentyp-Anteil steigen soll, kann das in einem festen Corpus nicht beliebig durch "mehr davon" geschehen.
- Praktisch laesst sich ein Anteil meist nur dadurch vergroessern, dass andere Typen entfernt oder reduziert werden.

Damit aendern sich oft gleichzeitig:

- die Zusammensetzung,
- und die Gesamtgroesse.

Das heisst:

- eine "reine" Zusammensetzungsleiter bei konstanter Groesse ist mit `Silesia` nicht trivial,
- insbesondere wenn keine kuenstlichen Duplikationen oder zusaetzlichen externen Daten eingebracht werden sollen.

#### Vorlaeufige Einschaetzung

Trotzdem erscheint diese Leiter fuer `Silesia` aktuell **besonders vielversprechend**, sofern sie bewusst grob und reproduzierbar definiert wird, zum Beispiel:

- ueber Auswahl oder Reduktion ganzer Dateigruppen,
- oder ueber feste Corpus-Varianten mit unterschiedlich starkem Fokus auf
  - Text,
  - Software-Artefakte,
  - Datenbank-/Katalogdaten,
  - medizinische Bilddaten.

Damit waere die Leiter weniger fein-granular, aber methodisch deutlich klarer.

### 3) Dateigruppen-Leiter als praktischere Variante

Eine pragmatische Zwischenform zwischen Groessen- und Zusammensetzungsleiter ist eine Leiter ueber Dateigruppen oder Dateiset-Varianten.

Beispielhafte Varianten:

- Vollcorpus
- Corpus ohne medizinische Bilder
- Corpus ohne Software-Artefakte
- textlastige Variante
- softwarelastige Variante

Vorteile:

- leicht reproduzierbar,
- keine formatzerstoerenden Eingriffe in Einzeldateien,
- natuerlich aus der Corpus-Struktur ableitbar.

Nachteile:

- deutlich grobere Stufen,
- Aenderungen sind nicht immer fein graduell,
- oft veraendern sich Gesamtgroesse und Zusammensetzung gleichzeitig.

#### Vorlaeufige Einschaetzung

Falls `Silesia` fuer `RQ2` genutzt werden soll, ist diese Art von Leiter aktuell wahrscheinlich die **praktischste und wissenschaftlich am ehesten sauber begruendbare Richtung**.

### 4) Was fuer `Silesia` aktuell eher unguenstig wirkt

Derzeit eher unguenstig erscheinen:

- sehr fein-granulare Groessenleitern mit proportionaler Verkleinerung aller Dateien,
- Leitern, die auf Byte-Trunkierung heterogener Binaerdateien beruhen,
- und stark kombinatorische Designs, bei denen gleichzeitig Groesse und Zusammensetzung ueber viele Achsen variiert werden.

Das waere entweder technisch fragil oder methodisch schwer sauber zu interpretieren.

### 5) Vorlaeufiges Fazit zu `Silesia`

`Silesia` ist als Workload fuer `RQ1` sehr stark, weil es ein realistisch heterogenes Kompressionsszenario repraesentiert.

Fuer `RQ2` ist `Silesia` dagegen nicht unmoeglich, aber anspruchsvoll:

- eine einfache Groessenleiter ist konzeptionell attraktiv, aber praktisch schwierig,
- eine Zusammensetzungsleiter erscheint inhaltlich natuerlicher,
- und eine Leiter ueber grob definierte Dateigruppen oder Corpus-Varianten ist aktuell vermutlich der robusteste Ansatz.

Die zentrale offene Frage fuer spaetere Konkretisierung lautet daher:

- welche Variationsform noch fein genug fuer `RQ2` ist,
- ohne die Reproduzierbarkeit und inhaltliche Interpretierbarkeit zu verlieren.

# 2. Canterbury

## 2.1 Was ist `Canterbury` allgemein?

Das `Canterbury`-Corpus ist ein klassischer und weit verbreiteter Benchmark fuer verlustfreie Datenkompression. Laut offizieller Beschreibung wurde es als verbesserte Nachfolge zum aelteren `Calgary`-Corpus entwickelt und soll Dateien enthalten, deren Verhalten fuer existierende Kompressionsalgorithmen moeglichst "typisch" ist.

Fuer die hier betrachtete `xz`-Perspektive ist wichtig, dass `Canterbury` nicht nur aus einem einzigen homogenen Dateisatz besteht, sondern aus mehreren Teilmengen mit jeweils unterschiedlicher Zielsetzung:

- `cantrbry` als eigentliche Hauptbenchmark-Sammlung,
- `artificl` als Sammlung kuenstlicher/pathologischer Dateien,
- `large` als Sammlung groesserer Dateien,
- `misc` als kleine Zusatzsammlung,
- `calgary` als historische Vergleichssammlung.

Genau hier liegt fuer die Bachelorarbeit ein wichtiger Unterschied zu mancher Vorarbeit: Statt einzelne Teilmengen wie `large` isoliert als eigenstaendige Workloads zu betrachten, kann das gesamte `Canterbury`-Verzeichnis als **ein gemeinsames Corpus** aufgefasst werden. Das erhoeht die Heterogenitaet und die Gesamtgroesse des Workloads, reduziert aber gleichzeitig die Zahl getrennter Corpora und schafft zusaetzliche Freiheitsgrade fuer `RQ2`, weil nun auch die bereits vorhandene Unterstruktur des Corpus selbst als Variationsachse genutzt werden kann.

Quelle:

- Offizielle Beschreibungsseite: [The Canterbury Corpus](https://corpus.canterbury.ac.nz/descriptions/)

## 2.2 Genauer Inhalt des Corpus

Im lokalen Bestand liegt `Canterbury` als Verzeichnis mit mehreren Unterordnern vor. Diese Unterordner entsprechen nicht bloss technischer Ablage, sondern bereits inhaltlich unterschiedlichen Teilcorpora. Gerade fuer spaetere Leiterideen ist diese Struktur zentral.

### Unterordner im Ueberblick

| Unterordner | Rolle im Corpus | Anzahl Dateien | Gesamtgroesse [B] |
|---|---|---:|---:|
| `cantrbry` | Hauptbenchmark des Canterbury Corpus | `11` | `2,810,784` |
| `artificl` | kuenstliche/pathologische Dateien | `4` | `300,001` |
| `large` | groessere Dateien fuer realistischere Groessen-/Speedmessung | `3` | `11,159,482` |
| `misc` | kleine Zusatzsammlung | `1` | `1,000,000` |
| `calgary` | historische Vergleichssammlung | `18` | `3,251,493` |

Wichtige Einordnung zum lokalen Bestand:

- Fuer dieses Kapitel ist ausschliesslich der **tatsaechlich lokal vorliegende Bestand** unter `xz-messungen/corpora/canterbury/` massgeblich.
- Falls die offizielle Website zusaetzliche Dateien beschreibt, die lokal nicht enthalten sind, wird das nur als kurze Notiz direkt beim jeweiligen Unterordner festgehalten.

### `cantrbry` - Hauptbenchmark

Dies ist die eigentliche Kernsammlung des Canterbury Corpus. Im lokal vorliegenden Bestand enthaelt `cantrbry` `11` Dateien mit zusammen `2,810,784` Bytes.

#### Dateien in `cantrbry`

| Datei | Typ | Groesse [B] | Beschreibung |
|---|---|---:|---|
| `alice29.txt` | Text | `152,089` | englischer literarischer Text |
| `asyoulik.txt` | Play/Text | `125,179` | Shakespeare-Text |
| `cp.html` | HTML | `24,603` | HTML-Quelltext |
| `fields.c` | C source | `11,150` | C-Quellcode |
| `grammar.lsp` | Lisp source | `3,721` | Lisp-Quellcode |
| `kennedy.xls` | Excel Spreadsheet | `1,029,744` | Tabellenkalkulationsdatei |
| `lcet10.txt` | Technical writing | `426,754` | technischer Text |
| `plrabn12.txt` | Poetry | `481,861` | poetischer/literarischer Text |
| `ptt5` | CCITT test set / fax | `513,216` | Fax-/Bilddaten |
| `sum` | SPARC Executable | `38,240` | Executable |
| `xargs.1` | Manual page | `4,227` | GNU-Manpage |

#### Methodische Einordnung von `cantrbry`

Die Hauptsammlung ist vergleichsweise kompakt, aber bereits deutlich heterogen. Sie kombiniert:

- mehrere Textsorten,
- HTML,
- Quellcode,
- Dokument-/Tabellenformate,
- Fax-/Bilddaten,
- sowie ein Executable.

Damit eignet sich `cantrbry` sowohl als textlastiger Bestandteil des Gesamtcorpus als auch als eigene Strukturgruppe innerhalb des groesseren Canterbury-Workloads.

### `artificl` - kuenstliche/pathologische Dateien

Der Unterordner `artificl` enthaelt bewusst konstruierte Dateien, an denen Kompressionsverfahren Extrem- oder Randverhalten zeigen koennen. Laut offizieller Beschreibung soll diese Teilmenge gerade **nicht** als reprasentativer Durchschnittsbenchmark verstanden werden, sondern als Test fuer Ausreisser, pathologische Faelle oder triviale/extreme Struktur.

#### Dateien in `artificl`

| Datei | Typ | Groesse [B] | Beschreibung |
|---|---|---:|---|
| `a.txt` | Mini-Text | `1` | nur ein einzelnes Zeichen `a` |
| `aaa.txt` | stark repetitiver Text | `100,000` | `a` 100.000-mal wiederholt |
| `alphabet.txt` | repetitives Muster | `100,000` | wiederholtes Alphabet |
| `random.txt` | pseudo-zufaelliger Text | `100,000` | zufaellige Zeichen aus Alphabet der Groesse 64 |

#### Methodische Einordnung von `artificl`

Diese Teilmenge ist fuer `RQ2` besonders interessant, weil sie bereits eine Art Extrempunkt-Sammlung darstellt:

- sehr hohe Redundanz,
- sehr geringe Redundanz,
- triviale Kleinheit,
- bewusst untypische Struktur.

Als repraesentative "normale" Kompressionsdaten ist `artificl` weniger geeignet, aber gerade als verstellbare Corpus-Komponente kann dieser Unterordner fuer strukturelle Leitern interessant sein.

### `large` - groessere Dateien

Der Unterordner `large` enthaelt relativ grosse Dateien. Laut Quelle ist diese Teilmenge besonders nuetzlich fuer Verfahren, die mehr Daten brauchen, um sich "einzuschwingen", oder fuer sehr schnelle Verfahren, bei denen Geschwindigkeitsmessungen auf kleinen Dateien zu instabil waeren.

#### Dateien in `large`

| Datei | Typ | Groesse [B] | Beschreibung |
|---|---|---:|---|
| `E.coli` | Genomdaten | `4,638,690` | komplettes Genom des Bakteriums E. coli |
| `bible.txt` | Text | `4,047,392` | King-James-Bibel |
| `world192.txt` | Sachtext / Faktensammlung | `2,473,400` | CIA World Fact Book |

#### Methodische Einordnung von `large`

Diese Teilmenge ist fuer deine Sicht auf Canterbury besonders wichtig:

- In Vorarbeiten wurden Teile wie `large` teilweise separat als eigener Workload betrachtet.
- In der hier geplanten Dokumentation wird `large` jedoch als Unterkomponente des groesseren Gesamtcorpus verstanden.

Gerade dadurch wird `large` zugleich:

- ein grosser Anteil des Gesamtgewichts von Canterbury,
- und ein naheliegender Hebel fuer spaetere Groessen- oder Strukturleitern.

### `misc` - Zusatzsammlung

Der Unterordner `misc` enthaelt aktuell eine einzelne Datei:

| Datei | Typ | Groesse [B] | Beschreibung |
|---|---|---:|---|
| `pi.txt` | numerischer Text | `1,000,000` | erste eine Million Stellen von pi |

#### Methodische Einordnung von `misc`

`misc` ist klein genug, um nicht die Gesamtstruktur des Corpus zu dominieren, aber gross genug, um als eigener textartiger Sonderfall relevant zu sein. Da `pi.txt` stark strukturiert, aber nicht natuerlichsprachlich ist, unterscheidet sich diese Datei sinnvoll von literarischen oder technischen Texten.

### `calgary` - historische Vergleichssammlung

Der Unterordner `calgary` repraesentiert das aeltere, historisch einflussreiche Calgary Corpus. Laut offizieller Beschreibung ist es heute inhaltlich eher veraltet, bleibt aber als Vergleichsgrundlage relevant. Im lokal vorliegenden Bestand enthaelt `calgary` `18` Dateien mit zusammen `3,251,493` Bytes.

#### Dateien in `calgary`

| Datei | Typ | Groesse [B] | Beschreibung |
|---|---|---:|---|
| `bib` | Bibliography | `111,261` | bibliographische Daten |
| `book1` | Fiction book | `768,771` | literarischer Text |
| `book2` | Non-fiction / troff | `610,856` | Sachtext im troff-Format |
| `geo` | Geophysical data | `102,400` | geophysikalische Messdaten |
| `news` | USENET batch file | `377,109` | News-/Nachrichtenbatch |
| `obj1` | Object code | `21,504` | Objektcode fuer VAX |
| `obj2` | Object code | `246,814` | Objektcode fuer Apple Mac |
| `paper1` | Technical paper | `53,161` | technischer Text |
| `paper2` | Technical paper | `82,199` | technischer Text |
| `paper3` | Technical paper | `46,526` | technischer Text |
| `paper4` | Technical paper | `13,286` | technischer Text |
| `paper5` | Technical paper | `11,954` | technischer Text |
| `paper6` | Technical paper | `38,105` | technischer Text |
| `pic` | Fax picture | `513,216` | Schwarzweiss-Faxbild |
| `progc` | C source | `39,611` | C-Quellcode |
| `progl` | Lisp source | `71,646` | Lisp-Quellcode |
| `progp` | Pascal source | `49,379` | Pascal-Quellcode |
| `trans` | Transcript | `93,695` | Mitschnitt einer Terminal-Sitzung |

#### Kurze Notiz zur offiziellen Dokumentation

Auf der offiziellen Canterbury-Beschreibungsseite werden fuer `calgary` keine zusaetzlichen Dateien beschrieben, die im lokal vorliegenden Corpus fehlen. Die Seite weist allerdings darauf hin, dass `paper3` bis `paper6` historisch teils nicht mehr zum Calgary-Corpus gezaehlt werden; im lokal vorliegenden Download sind diese Dateien jedoch enthalten und werden deshalb hier als Teil des tatsaechlich verwendeten Bestands dokumentiert.

#### Methodische Einordnung von `calgary`

`calgary` wirkt innerhalb des groesseren Canterbury-Workloads wie eine historische, text- und code-lastige Teilsammlung. Dadurch kann dieser Unterordner:

- als eigener Strukturblock in Zusammensetzungsleitern dienen,
- oder je nach spaeterer Entscheidung bewusst ausgeklammert werden, falls nur die moderneren Canterbury-Teilcorpora betrachtet werden sollen.

## 2.3 Moegliche Leitern fuer `Canterbury`

## Grundbeobachtung

Fuer `Canterbury` liegt die Ausgangslage aehnlich wie bei `Silesia`, aber mit einem wichtigen Vorteil: Das Corpus ist bereits in sinnvolle Unterordner zerlegt. Dadurch gibt es fuer `RQ2` neben daten- oder dateitypbasierten Leitern eine zusaetzliche natuerliche Strukturachse auf Ebene der Teilcorpora.

Gerade wenn das gesamte `Canterbury`-Verzeichnis als **ein** Corpus betrachtet wird, entstehen dadurch mehrere plausible Leiterideen:

- Groessenleitern,
- Zusammensetzungsleitern,
- und Unterordner-/Teilcorpus-Leitern.

### 1) Groessenleiter

#### Idee

Wie bei `Silesia` liegt eine Groessenleiter ueber den Gesamtumfang des Corpus nahe, zum Beispiel:

- `10 %`
- `20 %`
- `30 %`
- ...
- `100 %`

Auch hier stellt sich die Frage, wie genau eine solche Groessenanpassung technisch und methodisch definiert werden soll.

#### Zwei naheliegende Varianten

Fuer `Canterbury` sind mindestens zwei unterschiedliche Definitionen denkbar:

- **globale Groessenanpassung auf Dateiebene**
  - jede Datei wird proportional verkleinert
- **Groessenanpassung pro Unterordner**
  - jede Teilmenge wie `artificl`, `cantrbry`, `large`, `misc`, `calgary` wird proportional reduziert

Diese beiden Varianten wirken auf den ersten Blick aehnlich, sind aber nicht identisch:

- Bei globaler Reduktion bleiben die Gewichte einzelner Dateien relativ direkt erhalten.
- Bei unterordnerbasierter Reduktion bleibt eher die grobe Teilcorpus-Struktur erhalten.

#### Praktischer Vorteil gegenueber `Silesia`

Im Vergleich zu `Silesia` enthaelt `Canterbury` viele Textdateien, Quellcodedateien und andere relativ einfach bearbeitbare textartige Dateien. Fuer diese Dateien sind groessenbasierte Zuschnitte deutlich leichter vorstellbar.

#### Fortbestehendes Problem

Trotzdem verschwindet das Grundproblem nicht vollstaendig:

- auch in `Canterbury` gibt es Dateitypen, die nicht trivial sinnvoll verkleinert werden koennen,
- etwa Spreadsheet-, Fax-/Bild- oder Executable-Dateien,
- und bereits kleine Dateien reagieren auf proportionale Reduktionen schnell unguenstig oder verlieren fast ihren gesamten Informationsgehalt.

#### Vorlaeufige Einschaetzung

Eine Groessenleiter wirkt fuer `Canterbury` **machbarer als fuer `Silesia`**, aber nur dann wirklich sauber, wenn die Reduktionsregeln explizit und reproduzierbar festgelegt werden.

Besonders wichtig wird spaeter die Designentscheidung:

- Datei-zentrierte Reduktion,
- oder Teilcorpus-zentrierte Reduktion.

Das ist nicht nur ein technisches Detail, sondern kann die inhaltliche Interpretation der Leiter spuerbar veraendern.

### 2) Zusammensetzungsleiter

#### Idee

Wie bei `Silesia` ist auch fuer `Canterbury` eine Zusammensetzungsleiter plausibel. Hier wuerde nicht primaer die Gesamtgroesse veraendert, sondern der Anteil bestimmter Bestandteile des Corpus.

Fuer `Canterbury` gibt es dafuer sogar zwei natuerliche Granularitaeten:

- nach Datentypen bzw. Dateiklassen,
- nach Unterordnern bzw. Teilcorpora.

#### Variante A: Zusammensetzung nach Datentypen

Hier koennte man zum Beispiel Anteile veraendern von:

- natuerlichsprachlichen Texten,
- technischem Text,
- Quellcode,
- HTML/XML-aehnlichen Strukturen,
- kuenstlichen/pathologischen Dateien,
- Bild-/Binary-/Executable-Artefakten.

Diese Sicht ist inhaltlich nahe an der Kompressionsperspektive, aber in der praktischen Umsetzung etwas aufwaendiger, weil zunaechst eine klare Klassifikation aller Dateien noetig ist.

#### Variante B: Zusammensetzung nach Unterordnern

Diese Variante ist fuer `Canterbury` besonders attraktiv, weil die Teilcorpora bereits vorstrukturiert sind. Man koennte beispielsweise untersuchen, was passiert, wenn:

- `artificl` schrittweise reduziert wird,
- `large` weniger oder mehr Gewicht im Gesamtcorpus hat,
- `calgary` als historische Komponente zurueckgenommen wird,
- oder `cantrbry` als Hauptbenchmark dominiert.

Diese Strukturachse ist wahrscheinlich die staerkste spezifische Besonderheit von `Canterbury` gegenueber `Silesia`.

#### Methodisches Problem

Auch hier gilt die bekannte Einschraenkung:

- Wenn ein Anteil steigen soll, muss in einem festen Corpus meist ein anderer Anteil sinken.
- Dadurch aendern sich Zusammensetzung und Gesamtgroesse oft gleichzeitig.

Falls die Groesse konstant gehalten werden soll, muesste spaeter sehr bewusst definiert werden, ob:

- andere Teile entfernt,
- andere Teile ebenfalls verkleinert,
- oder Inhalte dupliziert/ersetzt werden.

Letzteres waere allerdings methodisch deutlich kritischer.

#### Vorlaeufige Einschaetzung

Fuer `Canterbury` erscheint eine Zusammensetzungsleiter **besonders vielversprechend**, vor allem in der Form von Unterordner- oder Teilcorpus-basierten Varianten. Diese sind reproduzierbar, natuerlich aus der Corpus-Struktur ableitbar und besser begruendbar als stark kuenstliche Manipulationen einzelner Dateien.

### 3) Unterordner-Leiter als spezifische Canterbury-Staerke

Eine besonders naheliegende Leiter fuer `Canterbury` ist die Variation ganzer Unterordner oder deren Gewichte. Diese Idee ist enger als eine allgemeine Zusammensetzungsleiter und passt sehr gut zum vorliegenden Corpus-Design.

Beispielhafte Richtungen:

- `artificl` schrittweise verkleinern, Rest unveraendert lassen
- `large` als dominanten Anteil schrittweise reduzieren oder hervorheben
- `calgary` als historischen Block ganz oder teilweise herausnehmen
- `cantrbry` als Kernbenchmark fix lassen und nur Zusatzbloecke variieren

Vorteile:

- sehr natuerliche und corpusnahe Definition,
- gute Reproduzierbarkeit,
- wenig Bedarf an formatzerstoerenden Eingriffen in einzelne Dateien,
- methodisch gut dokumentierbar.

Nachteile:

- oft grobere Stufen,
- Gesamtgroesse und Struktur veraendern sich gleichzeitig,
- manche Unterordner enthalten nur wenige Dateien und erlauben daher nur begrenzte Feinheit.

#### Vorlaeufige Einschaetzung

Wenn `Canterbury` als Gesamtcorpus genutzt wird, ist diese Unterordner-Leiter aktuell vermutlich die **charakteristischste und praktisch sinnvollste RQ2-Achse**.

### 4) Was fuer `Canterbury` aktuell eher unguenstig wirkt

Derzeit eher unguenstig erscheinen:

- sehr feine proportionale Reduktionen ueber alle Dateien hinweg, ohne dateitypspezifische Regeln,
- Byte-Trunkierung von nicht-textuellen oder kleinen Dateien,
- und stark kombinatorische Designs, bei denen gleichzeitig Unterordner, Dateitypen und Gesamtgroesse ueber viele Achsen variiert werden.

Dadurch wuerde die spaetere Interpretation schnell unklar oder die technische Aufbereitung unnoetig fragil.

### 5) Vorlaeufiges Fazit zu `Canterbury`

`Canterbury` ist als Gesamtcorpus fuer die Arbeit attraktiv, weil es gegenueber einer isolierten Betrachtung einzelner Teilmengen:

- heterogener ist,
- etwas groesser ist,
- weniger getrennte Corpora benoetigt,
- und zugleich mehr plausible `RQ2`-Leiter bietet.

Im Vergleich zu `Silesia` ist `Canterbury` fuer `RQ2` etwas dankbarer, weil die vorhandene Unterordnerstruktur bereits eine natuerliche organisatorische und inhaltliche Leitachse liefert.

Die im Moment plausibelsten Richtungen sind daher:

- eine Groessenleiter mit klar definierter Reduktionslogik,
- eine Zusammensetzungsleiter ueber Teilcorpora,
- und besonders eine Unterordner-basierte Leiter, bei der einzelne Corpus-Bloecke systematisch reduziert oder gewichtet werden.

# 3. enwik8

## 3.1 Was ist `enwik8` allgemein?

`enwik8` ist ein etablierter Einzeldatei-Benchmark aus dem Umfeld der Large Text Compression Benchmark und der Hutter Prize Benchmarks. Laut Quelle besteht `enwik8` aus den ersten `100,000,000` Bytes eines englischen Wikipedia-Dumps im XML-Format. Inhaltlich handelt es sich also nicht um "sauberen" Fliesstext, sondern um UTF-8-kodiertes Wikipedia-XML mit Artikeltext, Markup, Links, Metadaten und weiteren strukturellen Bestandteilen.

Fuer die `xz`-Messungen ist `enwik8` besonders interessant, weil es einen klar definierten, reproduzierbaren und grossen textnahen Workload darstellt, der sich deutlich von den heterogenen Multi-Datei-Corpora `Silesia` und `Canterbury` unterscheidet. Gleichzeitig ist `enwik8` gerade wegen seiner Einfachheit als **eine einzelne grosse XML-Datei** methodisch gut handhabbar.

Quelle:

- Offizielle Beschreibung: [About the Test Data](https://mattmahoney.net/dc/textdata.html)

## 3.2 Genauer Inhalt des Corpus

Im lokal vorliegenden Bestand besteht `enwik8` aus genau **einer Datei**:

| Datei | Typ | Groesse [B] | Beschreibung |
|---|---|---:|---|
| `enwik8` | UTF-8 XML | `100,000,000` | erste `100,000,000` Bytes des englischen Wikipedia-Dumps |

Inhaltlich ist diese Datei ein Ausschnitt aus einem Wikipedia-XML-Dump und enthaelt laut Quelle vor allem:

- englischen Artikeltext,
- XML-Struktur,
- Wikipedia-spezifisches Markup,
- Metadaten wie Titel, IDs, Timestamps und Contributor-Informationen,
- interne und externe Links,
- sowie weitere eingebettete textuelle Strukturfragmente wie Kategorien, Referenzen und Kommentare.

Die Quelle betont dabei mehrere Eigenschaften, die fuer die Einordnung wichtig sind:

- die Datei ist UTF-8-kodiert,
- sie ist XML-basiert,
- sie enthaelt nicht nur natuerlichsprachlichen Text, sondern auch viel strukturelles und semantisches Markup,
- und `enwik8` ist gerade die **erste 100-MB-Praefixmenge** eines groesseren Wikipedia-Dumps.

Methodisch bedeutet das:

- `enwik8` ist deutlich homogener als `Silesia` oder das gesamte `Canterbury`,
- aber nicht identisch mit "reinem Text",
- sondern ein Mix aus sichtbarem Text und Wikipedia-/XML-Struktur innerhalb einer einzigen Datei.

### Kurze Notiz zur offiziellen Dokumentation

Die Quelle beschreibt neben `enwik8` auch groessere oder abgeleitete Varianten wie `enwik9`, `fil9` und `text8`. Diese gehoeren jedoch **nicht** zum lokal vorliegenden `enwik8`-Corpus und werden deshalb hier nicht als Bestandteil des verwendeten Workloads dokumentiert.

## 3.3 Moegliche Leitern fuer `enwik8`

### Grundbeobachtung

Im Vergleich zu `Silesia` und `Canterbury` ist `enwik8` fuer `RQ2` konzeptionell deutlich einfacher. Der Grund ist, dass hier nur eine einzige grosse XML-Datei vorliegt. Gleichzeitig ist dadurch aber die Zahl sinnvoller Strukturachsen kleiner.

Dein zentraler Punkt ist hier methodisch sehr plausibel:

- eine echte **strukturelle Leiter** waere nur mit tieferem Domaenenwissen und zusatzlicher Analyse des Wikipedia-XMLs sauber definierbar,
- und dieser Aufwand steht aktuell nicht im Verhaeltnis zum Nutzen.

Deshalb ist fuer `enwik8` vor allem eine **Groessenleiter** realistisch.

### 1) Groessenleiter

#### Idee

Da `enwik8` bereits als Praefix eines groesseren Dumps definiert ist, bietet sich eine Groessenleiter ueber unterschiedlich lange Praefixe besonders natuerlich an, zum Beispiel:

- `10 %`
- `20 %`
- `30 %`
- ...
- `100 %`

Das waere hier deutlich einfacher als bei heterogenen Corpora mit vielen unterschiedlichen Dateitypen.

#### Warum diese Leiter hier gut passt

Bei `enwik8` gibt es mehrere Vorteile:

- nur eine einzelne Datei,
- textnahe und strukturell regelmaessige XML-Daten,
- keine Mischung aus Executables, Bildern, PDFs oder Datenbankdateien,
- und bereits in der Benchmark-Definition selbst eine starke Orientierung an Dateilaenge bzw. Praefixgroesse.

Dadurch ist eine Groessenreduktion hier nicht nur technisch leicht umsetzbar, sondern auch methodisch gut begruendbar.

#### Praktische Umsetzbarkeit

Im Gegensatz zu vielen anderen Dateien in `Silesia` oder `Canterbury` kann `enwik8` relativ einfach durch Abschneiden auf eine Zielgroesse reduziert werden.

Dabei bleibt allerdings zu beachten:

- Ein XML-Dokument wird durch einfaches Trunkieren typischerweise nicht mehr wohlgeformt sein.
- Fuer den Kompressionsbenchmark muss das jedoch nicht zwingend ein Problem sein, solange `xz` nur Bytefolgen komprimiert und keine XML-Validitaet verlangt.

Das heisst:

- als **Kompressions-Workload** ist eine Praefix-basierte Groessenleiter sehr gut machbar,
- als semantisch vollstaendige XML-Teildokumente waeren diese Stufen dagegen nicht unbedingt zu verstehen.

#### Vorlaeufige Einschaetzung

Eine Praefix-basierte Groessenleiter ist fuer `enwik8` aktuell die **naheliegendste, sauberste und praktischste RQ2-Leiter**.

### 2) Strukturelle Leiter

#### Idee

Theoretisch waeren auch strukturelle Leitern denkbar, etwa ueber:

- unterschiedliche Anteile von XML-Markup versus eigentlichem Artikeltext,
- bestimmte Wikipedia-spezifische Elemente wie Redirects, Kategorien oder Referenzen,
- oder unterschiedliche Arten von Artikelinhalten.

#### Warum das aktuell unguenstig ist

Solche Leitern waeren nur dann sinnvoll, wenn das Corpus vorher tiefer analysiert und gezielt transformiert wird. Dafuer muesste man zum Beispiel:

- XML-Strukturen systematisch parsen,
- relevante Bestandteile identifizieren,
- Transformationsregeln definieren,
- und sicherstellen, dass die resultierenden Varianten methodisch nachvollziehbar und reproduzierbar bleiben.

Das waere fuer den aktuellen Zweck zu aufwendig.

#### Vorlaeufige Einschaetzung

Eine strukturelle Leiter ist fuer `enwik8` **theoretisch denkbar**, aber im aktuellen Arbeitsstand **nicht die priorisierte Richtung**.

### 3) Was fuer `enwik8` aktuell am sinnvollsten wirkt

Am sinnvollsten wirkt derzeit:

- eine einfache, klar definierte Groessenleiter ueber Dateipraefixe,
- mit wenigen gut nachvollziehbaren Stufen,
- und ohne zusaetzliche inhaltliche Transformation des XML-Inhalts.

Eher unguenstig erscheinen aktuell:

- strukturelle Leitern ohne vorgaengige Corpus-Analyse,
- aufwendige XML-spezifische Bereinigungsschritte nur fuer `RQ2`,
- oder Designs, die `enwik8` kuenstlich in viele semantische Untertypen zerlegen wollen.

### 4) Vorlaeufiges Fazit zu `enwik8`

`enwik8` ist als Workload fuer die Arbeit vor allem deshalb wertvoll, weil es:

- gross,
- klar definiert,
- reproduzierbar,
- textnah,
- und technisch sehr einfach handhabbar ist.

Im Unterschied zu `Silesia` und `Canterbury` liegt die Staerke von `enwik8` nicht in hoher Heterogenitaet, sondern in seiner Einfachheit als grosser, einheitlicher XML-Workload.

Fuer `RQ2` folgt daraus aktuell eine klare Prioritaet:

- **Groessenleiter ja**,
- **strukturelle Leiter nur mit erheblichem Zusatzaufwand und daher vorerst eher nein**.
