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
- gültige Konfigurationen mit SPLConqueror via `splc2py` erzeugt,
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
- Numeric-Werte werden direkt aus den diskreten Stufen des Feature Models ergänzt.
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

### Bevorzugte Konfigurationsform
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

### Zweck dieses Schritts
- Der Generator bleibt ein einfacher, vorgeschalteter Einmal-Schritt.
- Dateipfade und Run-Parameter sind zentral dokumentiert.
- Es gibt keine unnötige CLI-Schicht für etwas, das nicht als allgemeines Laufzeit-Tool gedacht ist.

### Done-Kriterium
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

### Zweck dieses Schritts
- `splc2py` kommuniziert nicht direkt mit einem lokal installierten SPLConqueror, sondern startet Container über das Docker-SDK.
- Ohne funktionierende Docker-Umgebung schlägt der erste echte Sampling-Call sofort fehl.

### Minimaler Setup-Check
- Docker läuft lokal.
- Das Image `sjahns/splc` ist vorhanden oder kann gepullt werden.
- Ein kurzer Python-Test mit Docker liefert keine Verbindungsfehler.

### Done-Kriterium
- Das lokale System kann das SPLConqueror-Image starten.
- Der spätere `Sampler(vm, "docker")`-Pfad ist operativ vorbereitet.

---

### Schritt 3: Feature Model laden und Struktur extrahieren
Implementiere danach das Einlesen des Variability Models.

Der Code soll:
- `FeatureModel.xml` mit `xml.etree.ElementTree` laden,
- `FeatureModel` aus `splc2py.fmodel` initialisieren,
- die Reihenfolge der Binary- und Numeric-Optionen erfassen,
- prüfen, ob das Modell mindestens eine Binary-Option enthält,
- die benötigten Informationen für spätere Normalisierung bereitstellen.

### Zu extrahierende Informationen
- Liste `binary_options`
- Liste `numeric_options`
- geordnete Gesamtliste für den finalen CSV-Export

### Zweck dieses Schritts
- Die Spaltenreihenfolge wird früh festgelegt.
- Alle späteren Tabellenoperationen nutzen dieselbe kanonische Struktur.

### Done-Kriterium
- Das Skript kann die Optionslisten ausgeben oder intern bereitstellen.
- Fehler beim Laden des XML werden sauber gemeldet.

---

### Schritt 4: Binary-Samples mit `splc2py` erzeugen
Erst wenn das Feature Model sauber geladen ist, wird die Sampling-Integration umgesetzt.

Der Code soll zwei getrennte Sampling-Calls implementieren:
- Random Sampling über `binary="random"`
- Distribution-aware Sampling über `hybrid="distribution-aware"`

### Geplante Aufrufe
- Random: `params={"seed": random_seed, "numConfigs": random_count}`
- Distribution-aware: `params={"seed": distance_seed, "numConfigs": distance_count}`
- Rückgabeformat: `formatting="dict"`

### Implementierungsdetails
- `Sampler(vm, "docker")` verwenden
- beide Teilmengen separat speichern
- Rohanzahlen direkt erfassen
- leere Ergebnisse als Fehler behandeln

### Zweck dieses Schritts
- Die beiden Strategien bleiben nachvollziehbar getrennt.
- Spätere Metadaten können die Herkunft jeder Teilmenge dokumentieren.
- Die Nutzung von `splc2py` bleibt auf diesen vorgeschalteten Generierungsschritt begrenzt.

### Done-Kriterium
- Beide Sampling-Strategien liefern Python-Datenstrukturen zurück.
- Fehler aus Docker oder `splc2py` werden nicht verschluckt, sondern verständlich berichtet.

---

### Schritt 5: SPLConqueror-Outputs in kanonische Tabellenform normalisieren
Die `splc2py`-Rückgaben müssen in ein einheitliches Schema gebracht werden.

Der Code soll:
- jede Teilmenge in ein DataFrame oder eine gleichwertige Tabellenstruktur umwandeln,
- fehlende Binary-Spalten mit `0` ergänzen,
- Numeric-Spalten zunächst explizit vorbereiten,
- Datentypen vereinheitlichen,
- die Spaltenreihenfolge erzwingen.

### Normalisierungskonventionen
- Binary immer Integer `0/1`
- Numeric als Zahl, noch ohne finale Ergänzung falls im Sample nicht enthalten
- keine implizite Spaltenreihenfolge aus dem Sampler übernehmen

### Zweck dieses Schritts
- Die späteren Union-, Dedup- und Export-Schritte werden robust.
- Unterschiede im Sampler-Output beeinflussen nicht das Artefaktformat.

### Done-Kriterium
- Beide Teilmengen liegen in derselben tabellarischen Struktur vor.
- Alle Binary-Spalten sind vorhanden.

---

### Schritt 6: Numeric-Domänen aus dem Feature Model ableiten
Jetzt wird die Diskretisierung der Numeric-Optionen explizit im Code verankert.

Der Code soll:
- für jede Numeric-Option die erlaubten diskreten Werte aus dem Feature Model extrahieren,
- diese Werte in einer stabilen internen Struktur ablegen,
- prüfen, ob jede Numeric-Option mindestens einen erlaubten Wert besitzt,
- die kartesische Produktmenge aller Numeric-Tuples erzeugen.

### Erwartetes Ergebnis
- `numeric_value_map: option -> [werte]`
- `numeric_tuples: vollständige Liste aller erlaubten Numeric-Kombinationen`

### Zweck dieses Schritts
- Numeric-Ergänzung basiert direkt auf dem Modell statt auf implizitem Wissen.
- Das Verhalten des Generators bleibt nachvollziehbar und reproduzierbar.

### Done-Kriterium
- Die erlaubten Werte je Numeric-Option sind programmatisch verfügbar.
- Die Anzahl möglicher Numeric-Tuples ist bekannt.

---

### Schritt 7: Numeric-Werte vollständig ergänzen
Nach dem Binary-Sampling werden alle Konfigurationen zu vollständigen Konfigurationen erweitert.

Für die erste Version wird genau **eine** klare Regel implementiert:
- `seeded-random`

### Implementierungslogik
- jede binäre Konfiguration erhält genau einen Numeric-Tuple,
- die Auswahl erfolgt reproduzierbar anhand des Numeric-Seeds,
- das Ergebnis enthält danach keine leeren Numeric-Spalten mehr.

### Zweck dieses Schritts
- Das Artefakt wird direkt messbar.
- Numeric-Verhalten ist explizit und in Metadaten beschreibbar.

### Done-Kriterium
- Alle Konfigurationen enthalten alle Numeric-Werte.
- Die Zuweisung ist bei gleichem Seed deterministisch reproduzierbar.

---

### Schritt 8: Hybridmenge bilden und deduplizieren
Jetzt werden die beiden Teilmengen zusammengeführt.

Der Code soll:
- Random- und Distribution-aware-Teilmenge zusammenführen,
- über den vollständigen Optionsvektor deduplizieren,
- die Anzahl vor und nach Dedup erfassen,
- optional deterministisch auf eine Zielgröße kürzen.

### Wichtige Regel
- Dedup niemals über `config_id`, weil diese erst danach berechnet wird.
- Dedup immer über alle Binary- und Numeric-Spalten.

### Optionale Kürzung
Wenn `limit_final_configs` in der Konfiguration gesetzt ist:
- nach Dedup deterministisch sortieren,
- anschließend auf die Zielgröße kürzen,
- die Kürzungsregel in den Metadaten festhalten.

### Zweck dieses Schritts
- Das finale Sample ist eine echte Hybrid-Union.
- Das Messbudget bleibt kontrollierbar.

### Done-Kriterium
- Die finale Konfigurationstabelle enthält nur noch eindeutige Zeilen.
- Roh- und Endanzahlen sind bekannt.

---

### Schritt 9: `config_id` einfach durchnummerieren
Nachdem das finale eindeutige Set feststeht, wird die `config_id` einfach als laufende Nummer vergeben.

Der Code soll:
- die finale Konfigurationstabelle nach einer festen Regel sortieren,
- danach die Zeilen von `1` bis `n` durchnummerieren,
- die `config_id` als zusätzliche Spalte anhängen.

### Wichtige Voraussetzung
- Die Nummerierung passiert **erst nach** Dedup und einer festen Sortierung.
- Dadurch bleibt die `config_id` bei identischer Eingabekonfiguration reproduzierbar.

### Zweck dieses Schritts
- Konfigurationen bleiben über Runs und Folgeartefakte referenzierbar.
- Spätere Messdateien können stabil auf `config_id` aufbauen.

### Done-Kriterium
- Jede finale Zeile besitzt eine nicht-leere `config_id`.
- Die finale Tabelle enthält `config_id = 1..n` ohne Lücken.

---

### Schritt 10: `configs.csv` schreiben
Der CSV-Export ist der eigentliche Artefakt-Output.

Der Code soll:
- die finale Spaltenreihenfolge fest erzwingen,
- `config_id` als letzte Spalte schreiben,
- Zielordner bei Bedarf anlegen,
- ein konsistentes CSV-Format verwenden.

### Exportregeln
- Spaltenreihenfolge: alle Binary, dann alle Numeric, dann `config_id`
- keine Index-Spalte
- keine fehlenden Werte

### Zweck dieses Schritts
- Die Konfigurationsliste wird zum stabilen Input für die Messkampagne.
- Ab diesem Punkt ist der Sampling-Schritt fachlich abgeschlossen; die Folgeprozesse arbeiten nur noch mit dem exportierten Artefakt.

### Done-Kriterium
- `configs.csv` ist lesbar und vollständig.
- Die Anzahl exportierter Zeilen entspricht der finalen Konfigurationstabelle.

---

### Schritt 11: `configs.meta.json` schreiben
Parallel zum CSV muss der Generator seine Provenance dokumentieren.

Der Code soll mindestens folgende Metadaten schreiben:
- `created_utc`: UTC-Zeitpunkt der Erzeugung der Konfigurationsliste
- `input_feature_model_path`: verwendeter Pfad zum Feature Model
- `output_csv_path`: Pfad der erzeugten `configs.csv`
- `output_meta_path`: Pfad der erzeugten `configs.meta.json`
- `strategies`: dokumentiert die beiden verwendeten Sampling-Strategien samt Parametern
- `numeric_assignment`: beschreibt, wie Numeric-Tuples zugewiesen wurden
- `counts`: hält Rohanzahlen, Union-Größe und Endgröße fest
- `dedup_columns`: benennt die Spalten, über die dedupliziert wurde
- `config_id_scheme`: dokumentiert, dass die finale Menge einfach von `1` bis `n` nummeriert wurde
- `python_version`: dokumentiert die verwendete Python-Version
- `platform`: dokumentiert Betriebssystem bzw. Laufzeitumgebung
- `package_versions`: dokumentiert relevante Python-Pakete, insbesondere `splc2py` und `docker`
- `seeds_and_budgets`: bündelt alle verwendeten Seeds und Zielgrößen
- `run_purpose`: Hinweis, dass der Run ein vorgeschalteter Offline-Generierungsschritt war

### Strategien-Struktur
- Random mit `binary`, `seed`, `numConfigs`
- Distribution-aware mit `hybrid`, `seed`, `numConfigs`

### Zweck dieses Schritts
- Jeder Run ist nachvollziehbar.
- Das Artefakt erfüllt die Reproduzierbarkeitsanforderungen der Arbeit.

### Done-Kriterium
- `configs.meta.json` liegt neben `configs.csv`.
- Alle verwendeten Seeds und Pfade sind dokumentiert.

---

### Schritt 12: Fehlerbehandlung und Vorbedingungen ergänzen
Erst nach dem Happy Path sollten die wichtigsten Fehlerszenarien sauber behandelt werden.

Der Code soll klare Fehlermeldungen für folgende Fälle liefern:
- Feature Model fehlt oder ist unlesbar
- Konfigurationsdatei fehlt oder ist unlesbar
- `splc2py` oder Docker ist nicht verfügbar
- Sampling liefert leere Ergebnisse
- Numeric-Domänen können nicht extrahiert werden
- Exportpfade sind nicht beschreibbar

### Zweck dieses Schritts
- Der Generator scheitert nicht still.
- Operative Probleme lassen sich schneller diagnostizieren.

### Done-Kriterium
- Typische Fehlerfälle enden mit verständlichen Meldungen und nicht mit kryptischen Tracebacks allein.

---

### Schritt 13: Smoke-Test und Debugging mit dem echten Feature Model ausführen
Nach Implementierung folgt ein kurzer Realitätscheck mit Fokus auf Debugging statt formaler Test-Suite.

Der erste Smoke-Test soll:
- das echte PostgreSQL-Feature-Model verwenden,
- kleine Budgets nutzen, zum Beispiel `10 + 10`,
- die Ausgabedateien erzeugen,
- prüfen, ob Format und Metadaten korrekt sind.

### Zu prüfen
- existieren `configs.csv` und `configs.meta.json`
- stimmen die Spalten
- gibt es keine fehlenden Werte
- sind alle `config_id` eindeutig
- ist der Run bei gleichen Seeds reproduzierbar

### Zweck dieses Schritts
- Validierung gegen den tatsächlichen Anwendungsfall.
- Der Fokus liegt auf pragmatischem Debugging, nicht auf einer separaten Test-Infrastruktur.

### Done-Kriterium
- Ein kleiner Offline-Run funktioniert Ende-zu-Ende.

---

## Reihenfolge der Implementierung in komprimierter Form
1. Skript und Konfigurationsquelle anlegen.
2. Docker-Umgebung für SPLConqueror vorbereiten.
3. Feature Model laden und Optionslisten extrahieren.
4. `splc2py`-Sampling für beide Strategien anbinden.
5. Outputs in kanonische Tabellenform bringen.
6. Numeric-Domänen aus dem Modell extrahieren.
7. Numeric-Tuples zuweisen.
8. Hybridmenge deduplizieren und optional kürzen.
9. `config_id` nummerieren.
10. CSV exportieren.
11. Metadaten exportieren.
12. Fehlerbehandlung ergänzen.
13. Smoke-Test mit kleinem Budget durchführen.

---

## Minimale erste Version
Falls die Implementierung in zwei Iterationen geteilt werden soll, ist die sinnvolle Minimalversion:
- eigenständiges Skript im Sampling-Ordner
- Konfiguration über `sampling-config.json`
- Docker-Setup für `splc2py`
- echter `splc2py`-Aufruf für Random und Distribution-aware
- einfache Numeric-Zuweisung mit `seeded-random`
- Dedup
- `config_id`
- Export von CSV und Meta

Nicht zwingend in Iteration 1:
- optionale Zielgrößenkappung

---

## Offene Entscheidungen vor oder während der Implementierung
Diese Punkte sollten im Code entweder direkt entschieden oder als explizite Defaults umgesetzt werden:

- Output liegt zunächst unter `postgresql-messungen/Sampling/samplings/`.
- Die erste Version verwendet für Numeric-Zuweisung ausschließlich `seeded-random`.
- `config_id` wird nach feststehendem finalem Set einfach als `1..n` nummeriert.
- Die zentrale Konfiguration liegt in `sampling-config.json`.
- Doppelte Konfigurationen werden nach dem Zusammenführen der Teilmengen einfach entfernt; kein Sonderverhalten darüber hinaus in Version 1.

---

## Erwarteter Nutzen des Generators
Nach Umsetzung dieses Plans existiert ein klar reproduzierbarer Schritt zwischen Konfigurationsraum und Messkampagne:
- Das Feature Model wird in eine messbare Konfigurationsliste überführt.
- Die Sampling-Entscheidungen sind transparent dokumentiert.
- Spätere Messskripte können direkt auf `configs.csv` aufsetzen, ohne SPLConqueror oder `splc2py` zu kennen.
- Die Arbeit trennt sauber zwischen einmaliger Konfigurationsgenerierung und eigentlicher Workload-Messung.