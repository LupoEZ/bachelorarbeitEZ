# XZ: Arbeitsstand und Schnelleinstieg

## Zweck dieser Notiz
Diese Notiz ist die kompakte Einstiegs- und Referenzdokumentation.

Sie beantwortet schnell:
- warum `xz` als zweites Softwaresystem betrachtet wird,
- wie die Workload-Idee für `RQ2` aktuell aussieht,
- wie das `xz`-Featuremodell entstanden ist,
- welche Dateien aktuell die kanonischen Artefakte für Konfigurationsraum und Vollenumeration sind.

Die längeren Hintergrunddokumente bleiben:
- `README.md`
- `konfigurationen-aus-vorarbeiten.md`

Diese Datei ist bewusst komprimiert und auf schnelles Nachlesen ausgelegt.

---

## 1. Warum `xz` als zweites Softwaresystem?

`xz` wurde als möglicher Kandidat für das zweite Softwaresystem ausgewählt, weil es mehrere Anforderungen aus dem Bachelorarbeitsplan gut erfüllt:

- neue Domäne relativ zu `PostgreSQL`
  - verlustfreie Dateikompression statt Datenbanksystem
- einfache, reproduzierbare CLI-Messungen
- etablierte Referenzen in den betrachteten Vorarbeiten
  - `Mühlbauer et al.`
  - `Lesoil et al.`
- klare Trennung zwischen:
  - Konfiguration des Systems
  - Workload/Input
- gute Eignung für workload-sensitive Fragestellungen

Wichtige praktische Konsequenz:
- `xz` ist technisch deutlich einfacher zu messen als `PostgreSQL`
- der methodische Schwerpunkt verschiebt sich stärker auf die Erarbeitung guter Workloads

Vertiefung:
- `README.md`

---

## 2. Workloads und RQ2-Leitern

## 2.1 Grundidee
Für `xz` ist ein Workload die zu komprimierende Datei bzw. das zu komprimierende Archiv.

Für `RQ1` heißt das:
- verschiedene Workload-Typen = verschiedene Corpora / Inputfamilien

Für `RQ2` heißt das:
- nicht einfach nur andere Dateien,
- sondern kontrollierte, graduell veränderte Varianten eines bestehenden Basis-Corpus

## 2.2 Warum nicht nur rein künstliche Workloads?
Rein selbst erzeugte Fantasie-Workloads wären methodisch schwerer zu begründen.

Deshalb ist die aktuelle Leitidee:
- etablierte Kompressions-Corpora als Basis verwenden
- daraus kontrollierte Varianten ableiten

## 2.3 Aktuelle Corpus-Idee
Besonders relevant sind:
- `Silesia`
- `Canterbury`
- `enwik8`
- `uiq2`
- optional weitere Korpora wie `fannie_mae_500k`

## 2.4 Leitern für RQ2
Die aktuell bevorzugte Richtung ist:

- `RQ1`
  - mehrere etablierte Corpora als verschiedene Workload-Typen

- `RQ2`
  - graduelle Änderungen an einem bestehenden Corpus
  - bevorzugt konservative Leitern, z. B.:
    - Umfangsleiter
    - Zusammensetzungsleiter

### Beispiel `Silesia`
`Silesia` ist aktuell der wichtigste Referenzkandidat für `RQ2`.

Mögliche Leiter-Ideen:
- Umfangsleiter
  - kleine Teilmenge
  - mittlere Teilmenge
  - große Teilmenge
  - kompletter Corpus
- Zusammensetzungsleiter
  - Anteil verschiedener Dateitypen kontrolliert verändern

Aktueller methodischer Stand:
- eher corpus-basierte, wenig künstliche Leitern
- nicht zuerst synthetische Fantasie-Inputs

Vertiefung:
- `README.md`

---

## 3. Featuremodell für `xz`

## 3.1 Warum ein `FeatureModel.xml`?
Für die Arbeit wird `SPL Conqueror` nicht direkt, sondern über `splc2py` genutzt.

Ein zentrales `FeatureModel.xml` ist deshalb nützlich, weil es:
- den Konfigurationsraum kanonisch beschreibt
- Sampling und Vollenumeration ermöglicht
- als zentrale Referenz für Orchestrator, Hilfsskripte und Dokumentation dienen kann

Wichtig:
- für `xz` gab es im betrachteten Workspace kein fertiges publiziertes `FeatureModel.xml`
- daher wurde ein eigenes Modell konstruiert

## 3.2 Primäre Basis: `Mühlbauer et al.`
Das aktuelle `xz`-Featuremodell basiert **hauptsächlich auf** den von `Mühlbauer et al.` modellierten Optionen.

Die wichtigste Quellstelle ist:

- `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/xz/options.json`

Zusätzlich relevant für die Umsetzung:

- `Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/xz/generate_experiment.py`

### Was aus `options.json` übernommen wurde
Das Modell deckt aktuell die von `Mühlbauer` sichtbaren Optionsachsen ab:

- Checksum-/Check-Varianten
  - `crc32`
  - `crc64`
  - `sha256`
  - `none`

- Match-Finder
  - `hc3`
  - `hc4`
  - `bt2`
  - `bt3`
  - `bt4`

- `lc/lp`-Profile
  - die in `options.json` aufgeführten diskreten Profile

- weitere diskrete Stufen
  - `MemoryLimit`
  - `Nice`
  - `Depth`
  - `Dict`
  - `Multithreading`
  - `BlockSize`
  - `PositionBits`

- optionale Zusatzflags
  - `Dist`
  - `FlushTimeout`

## 3.3 Warum das Modell diskret statt numerisch ist
Obwohl manche Optionen semantisch Zahlenwerte sind, wurden sie aktuell überwiegend **als diskrete Wahlgruppen/Binärfeatures** modelliert.

Grund:
- `Mühlbauer` verwendet keine freien numerischen Bereiche
- sondern konkrete diskrete Wertemengen mit 2 bis 15 Ausprägungen

Beispiele:
- `MemoryLimit`: nur `4GiB` oder `8GiB`
- `Depth`: nur `50` oder `100`
- `BlockSize`: nur `1MiB` oder `256MiB`

Deshalb ist das Modell aktuell:
- näher am realen Mühlbauer-Raum
- einfacher für Sampling/Vollenumeration
- besser mit dem aktuellen `splc2py`-Verständnis vereinbar

Vertiefung:
- `konfigurationen-aus-vorarbeiten.md`

---

## 4. Anpassung an `splc2py`

## 4.1 Warum war eine Anpassung nötig?
Die erste Version des `FeatureModel.xml` war stärker an einer intuitiven Baum-/Gruppenlogik orientiert.

Danach wurde geprüft, wie `splc2py` die XML-Dateien tatsächlich verarbeitet.

Wichtige Quellstellen:
- `SPLC2py-main/splc2py/data/schema_splc.xsd`
- `SPLC2py-main/splc2py/_parsing.py`
- `SPLC2py-main/splc2py/sampling.py`

## 4.2 Wichtige Erkenntnisse
Aus dieser Analyse ergab sich:

- `children` ist im `splc2py`-Schema nicht vorgesehen
- relevant sind vor allem:
  - `name`
  - `parent`
  - `optional`
  - `excludedOptions`
  - `impliedOptions`
  - sowie bei Numerics `minValue`, `maxValue`, `stepFunction`

## 4.3 Konsequenzen für das aktuelle `FeatureModel.xml`
Das `FeatureModel.xml` wurde deshalb angepasst:

- `children` entfernt
- logische Zwischenknoten wie `check`, `matchFinder`, `lcLpProfile` entfernt
- Wahlgruppen stattdessen direkt modelliert über:
  - `optional=False`
  - gegenseitige `excludedOptions`
- optionale Zusatzflags wie `deltaDist64` und `flushTimeout1500` als echte optionale Binärfeatures belassen

## 4.4 Ergebnis
Das aktuelle Modell ist damit:
- näher an der faktischen `splc2py`-Semantik
- weniger GUI-/Baum-orientiert
- stärker auf Sampling/Vollenumeration zugeschnitten

Kanonische Datei:
- `FeatureModel.xml`

---

## 5. Vollenumeration des aktuellen Modells

## 5.1 Ziel
Um zu prüfen, ob das aktuelle `FeatureModel.xml` wie erwartet funktioniert, wurde ein kleines Enumerationsskript erstellt.

Datei:
- `generate_xz_full_configs.py`

## 5.2 Was das Skript macht
Das Skript:
- liest `FeatureModel.xml`
- interpretiert die verpflichtenden Wahlgruppen und optionalen Flags
- erzeugt alle vollständigen Konfigurationen
- schreibt sie als CSV mit:
  - einer Spalte pro Feature
  - `config_id` am Ende

## 5.3 Ergebnis
Aus dem aktuellen Modell wurden erfolgreich alle Konfigurationen enumeriert.

Artefakt:
- `xz-configs-all.csv`

Beobachtetes Ergebnis:
- `Binary feature columns: 40`
- `Generated configurations: 153600`

Diese Zahl passt zum modellierten Raum:

- `check`: `4`
- `matchFinder`: `5`
- `lc/lp`: `15`
- neun zweistufige Entscheidungen:
  - `MemoryLimit`
  - `Nice`
  - `Depth`
  - `Dict`
  - `Multithreading`
  - `BlockSize`
  - `PositionBits`
  - `deltaDist64`
  - `flushTimeout1500`

Also:

- `4 * 5 * 15 * 2^9 = 153600`

## 5.4 Interpretation
Das ist ein gutes Indiz dafür, dass:
- das aktuelle Featuremodell intern konsistent ist
- das Enumerationsskript die Struktur wie beabsichtigt interpretiert

Gleichzeitig zeigt es:
- eine Vollmessung des gesamten Mühlbauer-nahen Raums ist sehr wahrscheinlich zu groß
- für reale Messkampagnen wird eher
  - Sampling
  - oder ein reduzierter Teilraum
  relevant

---

## 6. Sampling-Stand für `xz`

## 6.1 Aktueller Stand
Das Sampling für `xz` ist inzwischen umgesetzt.

Ziel war, den für die eigenen Neumessungen geplanten kombinierten Ansatz aus:
- `Random Sampling`
- und `Distance-Based` bzw. verteilungsbewusstem Sampling

auch für `xz` nutzbar zu machen, ohne den funktionierenden bestehenden PostgreSQL-Pfad anfassen zu müssen.

## 6.2 Ergebnis
Im aktuellen Stand liegt ein erster Satz gesampelter `xz`-Konfigurationen als CSV vor.

Wichtige Artefakte:
- `experimente/xz-configs.csv`
- `experimente/xz-configs.meta.json`
- `Sampling/samplings/configs.csv`

Die zugehörigen Metadaten dokumentieren insbesondere:
- verwendetes `FeatureModel.xml`
- verwendete Seeds
- Sampling-Strategien
- resultierende Konfigurationsanzahl

Beobachteter aktueller Stand:
- `55` Konfigurationen aus dem Random-Zweig
- `55` Konfigurationen aus dem distribution-aware Zweig
- `110` eindeutige Konfigurationen nach Deduplikation

Interpretation:
- der Sampling-Pfad ist nicht mehr nur konzeptionell vorhanden, sondern liefert bereits konkrete `xz`-Konfigurationsmengen
- damit ist die Konfigurationsseite für erste Messläufe aktuell ausreichend vorbereitet

---

## 7. Build- und Machbarkeitsstand der `xz`-Binary

## 7.1 Binary auf der VM
Für `xz` wurde auf der VM inzwischen erfolgreich eine lauffähige Binary gebaut und unter dem Tool-Pfad abgelegt.

Aktuell relevante Binary:
- `/home/ez12kyso/tools/xz-5.8.3/bin/xz`

Wichtige Einordnung:
- verwendet wird aktuell `xz` `5.8.3`
- damit wird für die ersten eigenen Messungen **nicht** exakt die von `Mühlbauer et al.` verwendete Version `5.2.0` gespiegelt
- für die aktuelle Machbarkeitsprüfung ist das aber akzeptabel, solange Version und Pfade sauber dokumentiert bleiben

## 7.2 Smoke-Test auf der VM
Die Binary wurde auf der VM erfolgreich mit einer kleinen Testdatei geprüft.

Beobachtete Eigenschaften:
- Aufruf von `xz --version` erfolgreich
- Kompression einer Testdatei erfolgreich
- Dekompression erfolgreich
- Größenmessung via `stat -c %s` erfolgreich

Damit ist geklärt:
- die Binary ist funktional nutzbar
- der vorgesehene Tool-Pfad unter `~/tools` funktioniert
- `xz` kann grundsätzlich wie geplant in eine eigene Messpipeline eingebunden werden

## 7.3 Smoke-Test auf einem Slurm-Node
Zusätzlich wurde ein kleines Slurm-Smoke-Test-Skript verwendet, um die Binary-Nutzung auf einem Cluster-Node zu prüfen.

Wichtige Ergebnisse:
- die `xz`-Binary war auf dem Slurm-Node ausführbar
- Kompression und Dekompression funktionierten auch dort
- die Größenmessung funktionierte
- auf dem Slurm-Node waren `/bin/time` und `/usr/bin/time` vorhanden

Wichtige methodische Beobachtung:
- die VM selbst hatte **kein** GNU-`time` unter `/bin/time` oder `/usr/bin/time`
- der getestete Slurm-Node dagegen hatte GNU-`time`

Konsequenz:
- für den späteren Runner sollte Zeitmessung robust implementiert werden
- bevorzugt mit GNU-`time`, wenn auf dem Node vorhanden
- aber ohne harte Annahme, dass die VM dieselbe Tool-Verfügbarkeit hat

---

## 8. Metrik-Messung: aktueller Arbeitsstand

## 8.1 Zielmetriken für die ersten `xz`-Messungen
Der aktuelle Arbeitsstand für die ersten eigenen `xz`-Messungen ist:
- Zeit
- Größe
- Energie

## 8.2 Zeitmessung
Aus den Vorarbeiten ergab sich:
- `Mühlbauer et al.` messen bei `xz` primär Laufzeit- und Speichergrößen
- `Lesoil et al.` messen explizit Laufzeit der `xz`-Kompression

Für die eigene Pipeline ist Zeit aktuell die wichtigste Laufzeitmetrik.

Praktische Erkenntnis aus der Machbarkeitsprüfung:
- auf der VM ist nur das Shell-Builtin `time` vorhanden
- auf dem getesteten Slurm-Node ist GNU-`time` vorhanden

Das bedeutet:
- der spätere Runner sollte die Zeitmessung so implementieren, dass sie auf der Zielumgebung robust funktioniert
- eine feste Annahme `/usr/bin/time existiert überall` ist zu vermeiden

## 8.3 Größenmessung
Für die Größe ist aktuell klar:
- die Originalgröße des Inputs soll Teil der Messung sein
- die Größe des erzeugten `.xz`-Outputs soll Teil der Messung sein
- abgeleitete Größen wie `compression_ratio` sollen erst später in der Aggregation berechnet werden

Technisch wurde bereits geprüft:
- `stat -c %s <datei>` funktioniert für Input und Output

## 8.4 Energiemessung
Für Energie ist die aktuelle Leitentscheidung:
- derselbe Wrapper-Ansatz wie bei den bestehenden PostgreSQL-Messungen soll genutzt werden

Damit ist der aktuelle Stand:
- `xz`-Binary und Binärpfad sind geklärt
- Größenmessung ist technisch bestätigt
- Zeitmessung ist grundsätzlich geklärt, muss aber im Runner robust umgesetzt werden
- Energie wird voraussichtlich über den bestehenden Mess-Wrapper eingebunden

---

## 9. Kanonische Dateien in `xz-messungen/`

Für den schnellen Einstieg sind aktuell besonders wichtig:

- `README.md`
  - Hintergrund zu `xz`, Corpora, Workloads, `RQ1`/`RQ2`

- `konfigurationen-aus-vorarbeiten.md`
  - Vergleich von `Mühlbauer` und `Lesoil` hinsichtlich Konfigurationsraum und Messumsetzung

- `FeatureModel.xml`
  - aktuelles kanonisches `xz`-Featuremodell

- `generate_xz_full_configs.py`
  - Enumerationsskript für alle Konfigurationen

- `xz-configs-all.csv`
  - Ergebnis der Vollenumeration des aktuellen Modells

- `options.json`
  - kopierte Referenz aus dem `Mühlbauer`-Artefakt zur schnellen Gegenprüfung

- `experimente/xz-configs.csv`
  - aktuell genutzte gesampelte `xz`-Konfigurationen für erste Messläufe

- `experimente/xz-configs.meta.json`
  - Metadaten zum aktuellen `xz`-Sampling

- `experimente/slurm_smoke_test_xz.sh`
  - kleines Slurm-Skript zur Prüfung von Binary-Nutzung, `time`-Verfügbarkeit und Mini-Kompression auf Cluster-Nodes

---

## 10. Aktueller Gesamtstand in einem Satz

Aktuell ist `xz` als realistischer zweiter Systemkandidat vorbereitet durch:
- eine corpus-basierte Workload-Idee für `RQ1` und `RQ2`,
- ein Mühlbauer-nahes, an `splc2py` angepasstes `FeatureModel.xml`,
- eine erfolgreiche Vollenumeration des daraus resultierenden Konfigurationsraums,
- erste konkrete gesampelte `xz`-Konfigurationen,
- und eine erfolgreich getestete `xz`-Binary auf VM und Slurm-Node.

---

## 11. Next Steps / TODO-Plan

Die frühe Machbarkeitsprüfung ist inzwischen deutlich weiter fortgeschritten:
- das Sampling ist vorhanden
- die `xz`-Binary ist auf VM und Slurm-Node getestet
- die Grundidee der Metrikmessung ist konkretisiert

Die aktuell nächsten Schritte sind daher:

1. `orchestrator.py` für `xz` anpassen
   - Der Orchestrator soll die gesampelten `xz`-Konfigurationen mit den ersten realen `xz`-Workloads kombinieren.
   - Er soll pro Run die benötigten Artefakte unter `results/<run_id>/util-generated/` materialisieren.

2. `runner_script.sh` für `xz` anpassen
   - Das Runner-Skript soll die eigentliche `xz`-Messung ausführen.
   - Es soll mindestens Zeit, Inputgröße, Outputgröße und Energie robust erfassen bzw. persistieren.

3. Workloads / File-Corpora auf die VM bringen
   - Zunächst ohne spezielle `RQ2`-Anpassungen
   - Erstes Ziel ist ein stabil nutzbarer Satz realer `xz`-Inputs für Smoke- und Debug-Runs.

4. Erste `xz`-Benchmark-Tests durchführen
   - Mit realen Corpora
   - Mit dem neuen Orchestrator/Runner-Pfad
   - Fokus zunächst auf technische Stabilität und korrekte Ergebnisartefakte

5. Danach erst weitere Experimentkonkretisierung
   - Wenn der End-to-End-Pfad stabil läuft, können
     - Workload-Auswahl
     - `RQ2`-Leitern
     - und spätere finale Messkampagnen
     fundiert verfeinert werden.
