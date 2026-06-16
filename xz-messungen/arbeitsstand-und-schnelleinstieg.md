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

## 6. Kanonische Dateien in `xz-messungen/`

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

---

## 7. Aktueller Gesamtstand in einem Satz

Aktuell ist `xz` als realistischer zweiter Systemkandidat vorbereitet durch:
- eine corpus-basierte Workload-Idee für `RQ1` und `RQ2`,
- ein Mühlbauer-nahes, an `splc2py` angepasstes `FeatureModel.xml`,
- und eine erfolgreiche Vollenumeration des daraus resultierenden Konfigurationsraums.

---

## 8. Next Steps / TODO-Plan

Bevor die finale Workloadauswahl für `xz` festgezogen wird, soll zuerst die grundsätzliche Machbarkeit der Messpipeline geprüft werden.

Die aktuell bevorzugte Reihenfolge ist:

1. `Sampling` für `xz` nutzbar machen
   - Ziel ist derselbe kombinierte Ansatz aus `Distance-Based Sampling` und `Random Sampling`, der bereits für `PostgreSQL` verwendet wird.
   - Der bestehende Sampling-Code für `PostgreSQL` soll dabei nicht verändert werden.
   - Falls direkte Wiederverwendung nicht möglich ist, sollen neue, getrennte Skripte für `xz` angelegt werden.

2. `orchestrator.py` für `xz` aufsetzen
   - Der Orchestrator soll als eigenes `xz`-Artefakt entstehen.
   - Er soll Konfigurationen aus dem `FeatureModel.xml` bzw. aus Sampling-Ergebnissen mit `xz`-Workloads zu ausführbaren Messjobs kombinieren.

3. `runner_script.sh` für `xz` aufsetzen
   - Das Runner-Skript soll ebenfalls als eigenes `xz`-Artefakt entstehen.
   - Es soll die eigentliche `xz`-Messung, Ergebnisablage und möglichst auch die Energie-Messung robust kapseln.

4. Erste Testläufe mit vollen Corpora durchführen
   - Zuerst sollen praktische Smoke- und Debug-Runs mit vollständigen `xz`-Workloads erfolgen.
   - Ziel ist zu prüfen, ob die Messung technisch stabil läuft und sinnvolle Benchmark-Ergebnisse erzeugt.

5. Messbarkeit validieren
   - Es muss geprüft werden, ob:
     - die `xz`-Benchmarks zuverlässig durchlaufen,
     - verwertbare Laufzeit-/Ergebnisdaten entstehen,
     - und die Energie-Messung in der Zielumgebung funktioniert.

6. Erst danach finale Experimente konkretisieren
   - Wenn die Messpipeline stabil funktioniert, können
     - die finale Workloadauswahl für `xz`
     - und das finale Sampling für die eigentlichen Experimente
     fundiert festgelegt werden.

Wichtiger methodischer Zusatz:
- Für diese Machbarkeitsprüfung sollte zusätzlich noch einmal präzise nachvollzogen werden, wie `Mühlbauer et al.` die eigentliche `xz`-Messung operationalisiert haben.
- Die Workload- und Konfigurationsseite ist bereits weitgehend geklärt; offen und kritisch für den nächsten Schritt ist vor allem die konkrete Benchmark-Messprozedur.
