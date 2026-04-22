---
title: "Implementierungsplan – Konfigurationssampling-Generator (PostgreSQL)"
scope: "Schritt-für-Schritt-Plan für die Implementierung des Offline-Samplings in BachelorarbeitEZ"
status: "draft"
created: 2026-03-06
---

# Implementierungsplan – Konfigurationssampling-Generator (PostgreSQL)

## Ziel des Dokuments
Dieses Dokument beschreibt die konkrete Implementierungsreihenfolge für den Code, der aus dem PostgreSQL-`FeatureModel.xml` eine reproduzierbare, messbare Konfigurationsliste erzeugt.

Ziel ist ein **Offline-Generator**, der:
- den Distribution-aware-Zweig mit SPLConqueror via `splc2py` erzeugt,
- den Random-Zweig **vollständig selbst im Generator** erzeugt,
- beide Zweige als vollständige Konfigurationen im gemischten Konfigurationsraum zusammenführt,
- Binary- und Numeric-Optionen in ein einheitliches Format bringt,
- eine deduplizierte Hybridmenge bildet,
- eine stabile `config_id` erzeugt,
- `configs.csv` und `configs.meta.json` schreibt.

Das Ergebnis ist der **Sampling-Artefakt-Generator** für die spätere Messkampagne `Konfiguration × Workload`. Der Generator selbst läuft lokal oder auf einer VM, nicht auf dem Slurm-Cluster.

Wichtige Abgrenzung:
- Der Sampling-Code ist **kein Bestandteil der späteren Analyse-Pipeline**.
- Der Sampling-Code ist **kein Bestandteil der Slurm-Messausführung**.
- Der Generator wird im Idealfall **einmal** ausgeführt, um die zu messenden Konfigurationen zu erzeugen.
- Danach dienen nur noch die erzeugten Artefakte `configs.csv` und `configs.meta.json` als Grundlage für die Neumessungen.
- Weder die spätere Pipeline noch die Cluster-Jobs sollen SPLConqueror, `splc2py` oder diesen Generator direkt verwenden.

---

## Zielzustand nach der Implementierung

### Input
- `BachelorarbeitEZ/postgresql-messungen/Sampling/FeatureModel.xml`

### Output
- `BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/configs.csv`
- `BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/configs.meta.json`

### Erwartete Eigenschaften des Outputs
- eine Zeile pro Konfiguration
- vollständiger Optionsvektor je Zeile
- Binary als `0/1`
- Numeric als konkrete diskrete Werte
- keine fehlenden Werte
- keine doppelten Konfigurationen
- `config_id` einfach als laufende Nummer `1..n`
- vollständige Run-Metadaten zur Reproduzierbarkeit

---

## Empfohlene Zielstruktur im Artefakt

Die Implementierung sollte bewusst **außerhalb** der eigentlichen Pipeline-Struktur liegen und direkt im PostgreSQL-Sampling-Bereich abgelegt werden.

### Vorgeschlagene Dateien
- `BachelorarbeitEZ/postgresql-messungen/Sampling/generate_postgresql_configs.py`
  - Hauptlogik des Sampling-Generators
- `BachelorarbeitEZ/postgresql-messungen/Sampling/sampling-config.json`
  - externe Konfigurationsdatei für Seeds, Budgets, Pfade und Sampling-Modi
- `BachelorarbeitEZ/postgresql-messungen/Sampling/samplings/`
  - Ausgabeordner für erzeugte Konfigurationslisten und Metadaten

### Warum diese Struktur
- Der Code bleibt im Artefakt selbst enthalten.
- Die Sampling-Logik bleibt klar getrennt von Messausführung, Slurm-Skripten und Analyse-Pipeline.
- Die Ablage signalisiert bereits strukturell, dass es sich um einen vorgeschalteten Einmal-Schritt handelt.

---

## Implementierungsprinzipien
- Kein Mapping auf bestehende Messdaten.
- Kein Snapping auf historische Numeric-Werte.
- Sampling ist einmalige Offline-Erzeugung eines stabilen Artefakts.
- Keine Integration in die spätere Pipeline.
- Keine Verwendung des Sampling-Codes in Slurm-Jobs.
- Der **Distribution-aware-Zweig** wird über SPLConqueror erzeugt und behält die dort gelieferten Numeric-Werte.
- Der **Random-Zweig** wird vollständig im eigenen Code erzeugt und soll direkt vollständige Konfigurationen liefern.
- Es wird **keine künstliche Symmetrisierung** zwischen beiden Zweigen erzwungen.
- Ziel ist eine ungefähr hälftige Erzeugung aus beiden Strategien; kleine Abweichungen nach Dedup sind akzeptiert.
- Reproduzierbarkeit ist Pflicht: Seeds, Versionen, UTC-Timestamp und Pfade werden geloggt.
- Einstellungen werden **nicht** per CLI-Parameter gesteuert.
- Einstellungen werden entweder als Python-Konstanten im Skript oder bevorzugt in einer externen JSON-Datei festgelegt.
- JSON ist hier zweckmäßig, weil es mit Python 3.10.1 ohne zusätzliche Abhängigkeiten verarbeitet werden kann.

---

## Schritt-für-Schritt-Plan

### Schritt 1: Zielskript und Konfigurationsquelle festlegen
Implementiere zuerst die äußere Form des Generators.

Der erste Code-Schritt soll:
- ein eigenständiges Python-Skript anlegen,
- eine feste Konfigurationsquelle definieren,
- Default-Pfade auf den PostgreSQL-Fall setzen,
- Seeds, Budgets und Modi entweder als Python-Konstanten oder über eine JSON-Datei bereitstellen.

#### Bevorzugte Konfigurationsform
Bevorzugt wird eine Datei `sampling-config.json`, zum Beispiel mit:
- `feature_model_path`: Pfad zum verwendeten PostgreSQL-`FeatureModel.xml`
- `output_csv_path`: Zielpfad für die finale `configs.csv`
- `output_meta_path`: Zielpfad für die finale `configs.meta.json`
- `random_count`: Anzahl der gewünschten Random-Samples vor Dedup
- `random_seed`: Seed für den Random-Sampling-Call
- `distance_count`: Anzahl der gewünschten Distribution-aware-Samples vor Dedup
- `distance_seed`: Seed für den Distribution-aware-Sampling-Call
- `numeric_mode`: Regel zur Ergänzung der Numeric-Werte, in Version 1 fest auf `seeded-random`
- `numeric_seed`: Seed für die Zuweisung der Numeric-Tuples
- `limit_final_configs` optional: obere Grenze für die finale Anzahl eindeutiger Konfigurationen nach Dedup

#### Zweck dieses Schritts
- Der Generator bleibt ein einfacher, vorgeschalteter Einmal-Schritt.
- Dateipfade und Run-Parameter sind zentral dokumentiert.
- Es gibt keine unnötige CLI-Schicht für etwas, das nicht als allgemeines Laufzeit-Tool gedacht ist.

#### Done-Kriterium
- Das Skript hat eine klar definierte Konfigurationsquelle.
- Default-Pfade zeigen auf PostgreSQL.
- Die gewählten Einstellungen werden intern als Run-Konfiguration bereitgestellt.

---

### Schritt 2: Docker-Umgebung für `splc2py` vorbereiten
Bevor der eigentliche Sampling-Code genutzt werden kann, muss das Docker-Backend für SPLConqueror lokal funktionsfähig sein.

Der Schritt umfasst:
- Docker Desktop oder eine äquivalente Docker-Laufzeit lokal verfügbar machen,
- prüfen, dass Docker-Container lokal gestartet werden können,
- das von `splc2py` erwartete Image `sjahns/splc` lokal verfügbar machen,
- mit einem kleinen Test verifizieren, dass Python auf Docker zugreifen kann.

#### Zweck dieses Schritts
- `splc2py` kommuniziert nicht direkt mit einem lokal installierten SPLConqueror, sondern startet Container über das Docker-SDK.
- Ohne funktionierende Docker-Umgebung schlägt der erste echte Sampling-Call sofort fehl.

#### Minimaler Setup-Check
- Docker läuft lokal.
- Das Image `sjahns/splc` ist vorhanden oder kann gepullt werden.
- Ein kurzer Python-Test mit Docker liefert keine Verbindungsfehler.

#### Done-Kriterium
- Das lokale System kann das SPLConqueror-Image starten.
- Der spätere `Sampler(vm, "docker")`-Pfad ist operativ vorbereitet.

---

### Schritt 3: Feature Model laden und Struktur extrahieren
Implementiere danach das Einlesen des Variability Models.

Der Code soll:
- `FeatureModel.xml` mit `xml.etree.ElementTree` laden,
- `FeatureModel` aus `splc2py.fmodel` initialisieren,
- die Reihenfolge der Binary- und Numeric-Optionen erfassen,
- die benötigten Informationen für spätere Normalisierung bereitstellen.

#### Zu extrahierende Informationen
- Liste `binary_options`
- Liste `numeric_options`
- geordnete Gesamtliste für den finalen CSV-Export

#### Zweck dieses Schritts
- Die Spaltenreihenfolge wird früh festgelegt.
- Alle späteren Tabellenoperationen nutzen dieselbe kanonische Struktur.

#### Done-Kriterium
- Das Skript kann die Optionslisten ausgeben oder intern bereitstellen.
- Fehler beim Laden des XML werden sauber gemeldet.

---

### Schritt 4: Distance-Based Sampling mit `splc2py` erzeugen
Erst wenn das Feature Model sauber geladen ist, wird die SPLC-Integration für den Distance-Based-Zweig umgesetzt.

Der Code soll genau den Teil implementieren, der für den **Distribution-aware-Zweig** benötigt wird:
- Distribution-aware Sampling über `hybrid="distribution-aware"`

#### Geplanter Aufruf
- Distribution-aware: `params={"seed": distance_seed, "numConfigs": distance_count}`
- Rückgabeformat: `formatting="dict"`

#### Implementierungsdetails
- `Sampler(vm, "docker")` verwenden
- die erzeugte Teilmenge separat speichern
- Rohanzahl direkt erfassen
- leere Ergebnisse als Fehler behandeln

#### Erwartete Charakteristik der Teilmenge
- `distribution-aware` liefert in der verwendeten Toolchain bereits **vollständige Konfigurationen** mit Binary- und Numeric-Werten.

#### Zweck dieses Schritts
- Die Nutzung von `splc2py` bleibt auf den Teil begrenzt, für den wir SPLConqueror tatsächlich benötigen.
- Der Distance-Based-Zweig bleibt klar von der später eigenen Random-Logik getrennt.
- Spätere Metadaten können die Herkunft dieser Teilmenge separat dokumentieren.

#### Done-Kriterium
- Der Distribution-aware-Sampling-Call liefert eine Python-Datenstruktur zurück.
- Fehler aus Docker oder `splc2py` werden nicht verschluckt, sondern verständlich berichtet.

---

### Schritt 5: Distance-Based Output in kanonische Tabellenform normalisieren
Die `splc2py`-Rückgabe für den Distribution-aware-Zweig muss in das spätere Artefakt-Schema überführt werden.

Der Code soll:
- die SPLC-Teilmenge in ein DataFrame oder eine gleichwertige Tabellenstruktur umwandeln,
- fehlende Binary-Spalten mit `0` ergänzen,
- Datentypen vereinheitlichen,
- die Spaltenreihenfolge erzwingen.

#### Normalisierungskonventionen
- Binary immer Integer `0/1`
- Numeric als konkrete Zahl aus dem SPLC-Output
- keine implizite Spaltenreihenfolge aus dem Sampler übernehmen

#### Zweck dieses Schritts
- Der Distance-Based-Zweig liegt danach in genau dem Schema vor, das später auch für die selbst erzeugten Random-Konfigurationen verwendet wird.
- Die späteren Union-, Dedup- und Export-Schritte werden robust.

#### Done-Kriterium
- Die Distribution-aware-Teilmenge liegt in einer kanonischen tabellarischen Struktur vor.
- Alle erwarteten Binary-Spalten sind vorhanden.

---

### Schritt 6: Random-Based Sampling vollständig selbst implementieren
Der Random-Zweig wird bewusst **außerhalb von SPLConqueror** im eigenen Generator erzeugt.

Der Code soll in diesem Schritt die komplette Random-Erzeugung implementieren:
- die für Random Sampling benötigten Domänen aus dem Feature Model ableiten,
- gültige vollständige Konfigurationen im eigenen Code erzeugen,
- Binary- und Numeric-Werte direkt gemeinsam bestimmen,
- die resultierende Random-Teilmenge bereits im kanonischen Zielschema bereitstellen.

#### Wichtige Einordnung
- Die genaue interne Logik des Random-Samplings wird in diesem Schritt festgelegt.
- Die Dokumentation legt hier bewusst nur fest, **dass** Random vollständig selbst erzeugt wird, nicht bereits **wie** die konkrete Ziehungslogik im Detail aussieht.
- Numeric-Werte müssen für den Random-Zweig nicht nachträglich in einem separaten Schritt ergänzt werden, sondern sollen bereits Teil der erzeugten vollständigen Konfiguration sein.

#### Zweck dieses Schritts
- Der Random-Zweig wird methodisch sauber vom SPLC-basierten Distance-Based-Zweig getrennt.
- Wir vermeiden eine Schein-Symmetrie, bei der Random zunächst nur teilweise erzeugt und erst später vervollständigt würde.
- Das Verhalten des Random-Zweigs kann unabhängig von SPLC nachvollzogen und angepasst werden.

#### Done-Kriterium
- Die Random-Teilmenge liegt als vollständige Menge gültiger Konfigurationen vor.
- Der Random-Zweig verwendet kein SPLC-basiertes Sampling mehr.

---

### Schritt 7: Hybridmenge bilden und deduplizieren
Jetzt werden die beiden Teilmengen zusammengeführt.

Der Code soll:
- Random- und Distribution-aware-Teilmenge zusammenführen,
- über den vollständigen Optionsvektor deduplizieren,
- die Anzahl vor und nach Dedup erfassen,
- optional deterministisch auf eine Zielgröße kürzen.

#### Wichtige Regel
- Dedup niemals über `config_id`, weil diese erst danach berechnet wird.
- Dedup immer über alle Binary- und Numeric-Spalten.

#### Optionale Kürzung
Wenn `limit_final_configs` in der Konfiguration gesetzt ist:
- nach Dedup deterministisch sortieren,
- anschließend auf die Zielgröße kürzen,
- die Kürzungsregel in den Metadaten festhalten.

#### Wichtige Einordnung zur Verteilung
- Die Erzeugungsabsicht ist ungefähr `random_count` zu `distance_count`.
- Nach Deduplizierung kann die Verteilung leicht davon abweichen.
- In Version 1 gibt es **keine Auffülllogik**, um exakt wieder auf eine 1:1-Verteilung zu kommen.

#### Zweck dieses Schritts
- Das finale Sample ist eine echte Hybrid-Union.
- Das Messbudget bleibt kontrollierbar.

#### Done-Kriterium
- Die finale Konfigurationstabelle enthält nur noch eindeutige Zeilen.
- Roh- und Endanzahlen sind bekannt.

---

### Schritt 8: `config_id` einfach durchnummerieren
Nachdem das finale eindeutige Set feststeht, wird die `config_id` einfach als laufende Nummer vergeben.

Der Code soll:
- die finale Konfigurationstabelle nach einer festen Regel sortieren,
- danach die Zeilen von `1` bis `n` durchnummerieren,
- die `config_id` als zusätzliche Spalte anhängen.

#### Wichtige Voraussetzung
- Die Nummerierung passiert **erst nach** Dedup und einer festen Sortierung.
- Dadurch bleibt die `config_id` bei identischer Eingabekonfiguration reproduzierbar.

#### Zweck dieses Schritts
- Konfigurationen bleiben über Runs und Folgeartefakte referenzierbar.
- Spätere Messdateien können stabil auf `config_id` aufbauen.

#### Done-Kriterium
- Jede finale Zeile besitzt eine nicht-leere `config_id`.
- Die finale Tabelle enthält `config_id = 1..n` ohne Lücken.

---

### Schritt 9: `configs.csv` schreiben
Der CSV-Export ist der eigentliche Artefakt-Output.

Der Code soll:
- die finale Spaltenreihenfolge fest erzwingen,
- `config_id` als letzte Spalte schreiben,
- Zielordner bei Bedarf anlegen,
- ein konsistentes CSV-Format verwenden.

#### Exportregeln
- Spaltenreihenfolge: alle Binary, dann alle Numeric, dann `config_id`
- keine Index-Spalte
- keine fehlenden Werte

#### Zweck dieses Schritts
- Die Konfigurationsliste wird zum stabilen Input für die Messkampagne.
- Ab diesem Punkt ist der Sampling-Schritt fachlich abgeschlossen; die Folgeprozesse arbeiten nur noch mit dem exportierten Artefakt.

#### Done-Kriterium
- `configs.csv` ist lesbar und vollständig.
- Die Anzahl exportierter Zeilen entspricht der finalen Konfigurationstabelle.

---

### Schritt 10: `configs.meta.json` schreiben
Parallel zum CSV muss der Generator seine Provenance dokumentieren.

Der Code soll mindestens folgende Metadaten schreiben:
- `created_utc`: UTC-Zeitpunkt der Erzeugung der Konfigurationsliste
- `input_feature_model_path`: verwendeter Pfad zum Feature Model
- `output_csv_path`: Pfad der erzeugten `configs.csv`
- `output_meta_path`: Pfad der erzeugten `configs.meta.json`
- `strategies`: dokumentiert die beiden verwendeten Sampling-Strategien samt Parametern
- `random_generation`: beschreibt auf hoher Ebene, wie der Random-Zweig vollständig im eigenen Code erzeugt wurde
- `counts`: hält Rohanzahlen, Union-Größe und Endgröße fest
- `dedup_columns`: benennt die Spalten, über die dedupliziert wurde
- `config_id_scheme`: dokumentiert, dass die finale Menge einfach von `1` bis `n` nummeriert wurde
- `python_version`: dokumentiert die verwendete Python-Version
- `platform`: dokumentiert Betriebssystem bzw. Laufzeitumgebung
- `package_versions`: dokumentiert relevante Python-Pakete, insbesondere `splc2py` und `docker`
- `seeds_and_budgets`: bündelt alle verwendeten Seeds und Zielgrößen
- `run_purpose`: Hinweis, dass der Run ein vorgeschalteter Offline-Generierungsschritt war

#### Strategien-Struktur
- Random mit eigener Generatorlogik und den dafür verwendeten Parametern
- Distribution-aware mit `hybrid`, `seed`, `numConfigs`

#### Erwartete Zusatzinfos in den Metadaten
- Beim Random-Zweig: vollständige Konfigurationen aus eigener Generatorlogik
- Beim Distribution-aware-Zweig: vollständige Konfiguration direkt aus SPLConqueror
- Hinweis, dass kleine Abweichungen von der geplanten 1:1-Erzeugungsverteilung nach Dedup akzeptiert werden

#### Zweck dieses Schritts
- Jeder Run ist nachvollziehbar.
- Das Artefakt erfüllt die Reproduzierbarkeitsanforderungen der Arbeit.

#### Done-Kriterium
- `configs.meta.json` liegt neben `configs.csv`.
- Alle verwendeten Seeds und Pfade sind dokumentiert.

---

### Schritt 11: Fehlerbehandlung und Vorbedingungen ergänzen
Erst nach dem Happy Path sollten die wichtigsten Fehlerszenarien sauber behandelt werden.

Der Code soll klare Fehlermeldungen für folgende Fälle liefern:
- Feature Model fehlt oder ist unlesbar
- Konfigurationsdatei fehlt oder ist unlesbar
- `splc2py` oder Docker ist nicht verfügbar
- Sampling liefert leere Ergebnisse
- Numeric-Domänen können nicht extrahiert werden
- Exportpfade sind nicht beschreibbar

#### Zweck dieses Schritts
- Der Generator scheitert nicht still.
- Operative Probleme lassen sich schneller diagnostizieren.

#### Done-Kriterium
- Typische Fehlerfälle enden mit verständlichen Meldungen und nicht mit kryptischen Tracebacks allein.

---

### Schritt 12: Smoke-Test und Debugging mit dem echten Feature Model ausführen
Nach Implementierung folgt ein kurzer Realitätscheck mit Fokus auf Debugging statt formaler Test-Suite.

Der erste Smoke-Test soll:
- das echte PostgreSQL-Feature-Model verwenden,
- kleine Budgets nutzen, zum Beispiel `10 + 10`,
- die Ausgabedateien erzeugen,
- prüfen, ob Format und Metadaten korrekt sind.

#### Zu prüfen
- existieren `configs.csv` und `configs.meta.json`
- stimmen die Spalten
- gibt es keine fehlenden Werte
- sind alle `config_id` eindeutig
- ist der Run bei gleichen Seeds reproduzierbar

#### Zweck dieses Schritts
- Validierung gegen den tatsächlichen Anwendungsfall.
- Der Fokus liegt auf pragmatischem Debugging, nicht auf einer separaten Test-Infrastruktur.

#### Done-Kriterium
- Ein kleiner Offline-Run funktioniert Ende-zu-Ende.

---

## Reihenfolge der Implementierung in komprimierter Form
1. Skript und Konfigurationsquelle anlegen.
2. Docker-Umgebung für SPLConqueror vorbereiten.
3. Feature Model laden und Optionslisten extrahieren.
4. `splc2py` nur für Distance-Based Sampling anbinden.
5. Distance-Based Output in kanonische Tabellenform bringen.
6. Random-Based Sampling vollständig selbst implementieren.
7. Hybridmenge deduplizieren und optional kürzen.
8. `config_id` nummerieren.
9. CSV exportieren.
10. Metadaten exportieren.
11. Fehlerbehandlung ergänzen.
12. Smoke-Test mit kleinem Budget durchführen.

---

## Minimale erste Version
Falls die Implementierung in zwei Iterationen geteilt werden soll, ist die sinnvolle Minimalversion:
- eigenständiges Skript im Sampling-Ordner
- Konfiguration über `sampling-config.json`
- Docker-Setup für `splc2py`
- echter `splc2py`-Aufruf nur für Distribution-aware
- eigene Random-Erzeugung für vollständige Konfigurationen
- Übernahme der vollständigen Distribution-aware-Konfigurationen direkt aus SPLConqueror
- Dedup
- `config_id`
- Export von CSV und Meta

Nicht zwingend in Iteration 1:
- optionale Zielgrößenkappung

---

## Offene Entscheidungen vor oder während der Implementierung
Diese Punkte sollten im Code entweder direkt entschieden oder als explizite Defaults umgesetzt werden:

- Output liegt zunächst unter `postgresql-messungen/Sampling/samplings/`.
- Die genaue Ziehungslogik für den selbst implementierten Random-Zweig wird erst im relevanten Implementierungsschritt festgelegt.
- Der Distribution-aware-Zweig behält die von SPLConqueror gelieferten Numeric-Werte.
- `config_id` wird nach feststehendem finalem Set einfach als `1..n` nummeriert.
- Die zentrale Konfiguration liegt in `sampling-config.json`.
- Doppelte Konfigurationen werden nach dem Zusammenführen der Teilmengen einfach entfernt; kein Sonderverhalten darüber hinaus in Version 1.
- Eine exakt wiederhergestellte 1:1-Verteilung nach Dedup ist in Version 1 nicht erforderlich.

---

## Erwarteter Nutzen des Generators
Nach Umsetzung dieses Plans existiert ein klar reproduzierbarer Schritt zwischen Konfigurationsraum und Messkampagne:
- Das Feature Model wird in eine messbare Konfigurationsliste überführt.
- Die Sampling-Entscheidungen sind transparent dokumentiert.
- Der Random-Zweig ist methodisch als eigenständige Generierungslogik von SPLC getrennt.
- Spätere Messskripte können direkt auf `configs.csv` aufsetzen, ohne SPLConqueror oder `splc2py` zu kennen.
- Die Arbeit trennt sauber zwischen einmaliger Konfigurationsgenerierung und eigentlicher Workload-Messung.