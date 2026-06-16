# XZ-Konfigurationen in Vorarbeiten

## Ziel dieser Notiz
Diese Notiz gibt eine kompakte, aber code-nahe Übersicht darüber,

- wie `Mühlbauer et al.` Konfigurationen fuer `xz` definiert haben und
- wie `Lesoil et al.` Konfigurationen fuer `xz` definiert haben

und wie diese Konfigurationen jeweils in konkrete Messlaeufe umgesetzt wurden.

Der Fokus liegt bewusst auf dem **Konfigurationsraum** und auf der **Operationalisierung in Messskripten**. Die Workload-/Input-Seite wird nur dort erwaehnt, wo sie fuer das Verstaendnis der Konfigurationsausfuehrung notwendig ist.

---

## 1. Mühlbauer et al.: XZ-Konfigurationen

## 1.1 Grundidee
Im Artefakt von `Mühlbauer et al.` wird `xz` als konfigurierbares Softwaresystem mit einem relativ grossen, explizit modellierten Optionenraum behandelt.

Die Konfigurationsdefinition besteht dort aus drei Bausteinen:

1. `options.json`
   - definiert, wie einzelne Features in konkrete CLI-Fragmente uebersetzt werden
2. `sample.csv`
   - enthaelt die gesampelten Konfigurationen als diskrete Featurebelegungen
3. `generate_experiment.py`
   - baut aus `sample.csv` und `options.json` die konkreten `xz`-Aufrufe

Damit ist der Konfigurationsraum dort **explizit feature-basiert** modelliert.

## 1.2 Welche Konfigurationsoptionen modelliert werden
Die Datei `experiment_setup/xz/options.json` zeigt, welche `xz`-Optionen in die Messkampagne aufgenommen wurden.

Die wichtigsten Optionsgruppen sind:

- Checksum-/Integritaetsoptionen:
  - `crc32`
  - `crc64`
  - `sha256`
  - `none`

- Match-Finder / LZMA-Filterparameter:
  - `hc3`
  - `hc4`
  - `bt2`
  - `bt3`
  - `bt4`

- `lc/lp`-Kombinationen:
  - z. B. `Lc0Lp0`, `Lc1Lp2`, `Lc4Lp0`

- Speicher- und Suchparameter:
  - `MemoryLimit`
  - `Nice`
  - `Depth`
  - `Dict`
  - `PositionBits`

- Weitere Optionen:
  - `Dist` fuer Delta-Filter
  - `Multithreading`
  - `BlockSize`
  - `FlushTimeout`

Wichtig:
- Die Optionen sind dort nicht als freie Texte, sondern als **diskrete Feature-Schalter** modelliert.
- Eine Konfiguration ist damit eine konkrete Kombination diskreter Optionen bzw. Parameterstufen.

## 1.3 Wie die Optionen technisch abgebildet werden
`options.json` mappt jeden Featurewert direkt auf den zugehoerigen CLI-Text.

Beispiele:
- `crc32 -> --check=crc32`
- `none -> --check=none`
- `Dist -> --delta=dist=64`
- `Multithreading -> --threads=1` oder `--threads=2`
- `BlockSize -> --block-size=1MiB` oder `--block-size=256MiB`

Das bedeutet:
- Die Konfigurationsdefinition ist nicht nur logisch, sondern direkt **ausfuehrungsnah**.
- Ein spaeteres Messskript muss keine komplexe semantische Uebersetzung mehr machen.

## 1.4 Wie die konkreten Konfigurationen repraesentiert werden
In `dashboard/resources/xz/sample.csv` liegt die Menge der gesampelten Konfigurationen.

Dort gilt:
- jede Zeile entspricht einer `config_id`
- die Spalten repraesentieren die Features
- die Werte sind diskret kodiert, meist als `0/1`

Das ist wichtig fuer die spaetere Analyse:
- `config_id` ist der stabile Schluessel
- die tatsaechliche Kommandozeile wird spaeter aus dieser Zeile abgeleitet

## 1.5 Wie aus Konfigurationen Messkommandos werden
Die Datei `experiment_setup/xz/generate_experiment.py` implementiert die Uebersetzung von:

- gesampelter Featurebelegung
- plus Workload-Datei

zu einem konkreten `xz`-Aufruf.

Das Skript macht im Kern:

1. lese alle Workloads aus `workloads/`
2. lese alle gesampelten Konfigurationen aus `sample.csv`
3. baue fuer jede `config_id × workload`-Kombination einen Aufruf
4. schreibe die resultierenden Kommandos in `tasks/tasks_xz-...txt`

Wichtige technische Eigenschaft:
- die LZMA-Teiloptionen werden gesammelt und zu einem gemeinsamen `--lzma2=...`-Block zusammengebaut
- andere Optionen wie `--check`, `--memlimit`, `--threads`, `--block-size` werden danach angehaengt

## 1.6 Wie die Umsetzung in Messlaeufen aussieht
Die generierten Task-Dateien enthalten reine Shell-Kommandos der Form:

- `./xz-exec -kf ... /tmp/user/workloads/<workload>`

Das Artefakt trennt dabei:
- Performance-Binaer: `xz-exec`
- Coverage-Binaer: `xz-cov`

Zusatzlich erzeugt `generate_experiment.py` Submit-Kommandos fuer Slurm:
- Coverage-Runs mit `1` Wiederholung
- Performance-Runs mit `5` Wiederholungen

Das Gesamtmuster ist also:

1. Konfigurationsraum als diskreter Feature-Raum
2. Sampling auf diesem Raum
3. Uebersetzung jeder `config_id` in eine CLI
4. Ausfuehrung ueber Tasklisten und Cluster-Submit

## 1.7 Charakter des Mühlbauer-Konfigurationsansatzes
Der Ansatz von `Mühlbauer et al.` ist:

- **breit**
  - viele Optionen und Parameterstufen
- **explizit**
  - jede Option ist als Feature modelliert
- **reproduzierbar**
  - die Ableitung von `config_id` zu CLI ist eindeutig
- **messkampagnenorientiert**
  - Konfigurationen sind direkt fuer grosse Cross-Product-Experimente gedacht

Kurz gesagt:
- `Mühlbauer` modelliert `xz` als klassischen konfigurierbaren Software-Konfigurationsraum mit vielen Featureinteraktionen.

---

## 2. Lesoil et al.: XZ-Konfigurationen

## 2.1 Grundidee
Im `Lesoil`-Setup wird `xz` deutlich kompakter modelliert als bei `Mühlbauer`.

Die zentrale Idee dort ist:
- pro Inputdatei werden mehrere `xz`-Konfigurationen ausgefuehrt
- jede Konfiguration wird durch ein kleines generiertes Shell-Skript repraesentiert
- die Resultate werden pro Input als CSV gespeichert

Der Konfigurationsraum ist also ebenfalls explizit, aber **kleiner und einfacher** als bei `Mühlbauer`.

## 2.2 Welche Konfigurationsoptionen modelliert werden
Das Notebook `Benchmarks/xz/xz_options.ipynb` zeigt die betrachteten Konfigurationsdimensionen.

Verwendet werden vier Achsen:

- `--memory`
  - Werte: `50%`, `75%`, `100%`

- `--format`
  - Werte: `xz`, `lzma`

- Kompressionslevel
  - sichtbar als Presets wie `-3`, `-6`, `-9`

- `--threads`
  - Werte: `1`, `16`, `32`

Im Ergebnis entspricht eine Konfiguration also einer Kombination aus:

- Speicherlimit
- Ausgabeformat
- Kompressionslevel
- Threadanzahl

In den Ergebnis-CSV erscheint die vierte Achse als `depth`, obwohl technisch das Preset-Level gemeint ist.

## 2.3 Wie die Konfigurationen erzeugt werden
Im Notebook `xz_options.ipynb` wird eine Menge von Konfigurationen generiert und anschliessend in Shell-Skripte geschrieben.

Dabei ist wichtig:
- der Raum ist klein und diskret
- nicht jede denkbare Kombination muss zwingend verwendet werden
- im kopierten Ordner sind am Ende `30` Skripte unter `scripts/` vorhanden

Das heisst:
- `Lesoil` arbeitet praktisch mit einer festen endlichen Menge von Konfigurationen
- jede davon bekommt eine `configurationID`

## 2.4 Wie eine Konfiguration technisch repraesentiert wird
Im Unterschied zu `Mühlbauer` gibt es hier keine separate `options.json`.

Stattdessen wird jede Konfiguration direkt als Shell-Skript materialisiert, z. B.:

- `scripts/0.sh`
- `scripts/10.sh`

Diese Skripte enthalten direkt den vollstaendigen `xz`-Aufruf.

Beispielhaft sieht eine Konfiguration so aus:

- `--memory 75%`
- `--format xz`
- `-3`
- `--threads 16`

oder:

- `--memory 100%`
- `--format xz`
- `-9`
- `--threads 1`

Damit ist die Repraesentation:
- sehr einfach
- direkt ausfuehrbar
- aber weniger allgemein und weniger feature-modellartig als bei `Mühlbauer`

## 2.5 Wie die Umsetzung in Messlaeufen aussieht
Das Skript `launchMeasures.sh` laeuft fuer jeden Input in `listInputs.csv` ueber alle Skripte in `scripts/`.

Das heisst:

1. waehle einen Input
2. fuehre jede `configurationID` genau einmal auf diesem Input aus
3. schreibe die Resultate in `output/<input>.csv`

Jedes Konfigurationsskript macht im Kern:

1. rufe `./xz/src/xz/xz ... -k <input>` auf
2. miss die Laufzeit ueber die Shell `time`
3. lies die Groesse der erzeugten `.xz`- oder `.lzma`-Datei aus
4. loesche die erzeugte Output-Datei wieder
5. gib eine CSV-Zeile aus

Die Header-Struktur in `launchMeasures.sh` ist:

- `configurationID`
- `memory`
- `format`
- `level`
- `depth`
- `size`
- `realtime`

In den veroeffentlichten Daten wird daraus:

- `configurationID`
- `memory`
- `format`
- `level`
- `depth`
- `size`
- `time`

## 2.6 Charakter des Lesoil-Konfigurationsansatzes
Der Ansatz von `Lesoil et al.` ist:

- **kleiner**
  - nur wenige Konfigurationsachsen
- **direkt**
  - jede Konfiguration als Shell-Skript
- **input-zentriert**
  - pro Input wird ein kompletter Satz von Konfigurationen ausgefuehrt
- **datenanalyseorientiert**
  - das Ziel ist ein Datensatz "eine CSV pro Input"

Kurz gesagt:
- `Lesoil` modelliert `xz` nicht als grossen SPL-artigen Feature-Raum, sondern als ueberschaubaren Satz diskreter Runtime-Konfigurationen.

---

## 3. Vergleich Mühlbauer vs. Lesoil

## 3.1 Umfang des Konfigurationsraums
### Mühlbauer
- grosser, expliziter Feature-Raum
- viele Parameter und Interaktionen
- Sampling ueber den Raum

### Lesoil
- kleiner, kompakter Satz von Runtime-Konfigurationen
- Fokus auf wenige gut kontrollierbare CLI-Achsen

## 3.2 Repraesentation der Konfigurationen
### Mühlbauer
- Feature-Mapping in `options.json`
- Konfigurationszeilen in `sample.csv`
- Uebersetzung per Python-Skript

### Lesoil
- Konfigurationen direkt als Shell-Skripte
- `configurationID` pro Skript

## 3.3 Uebersetzung in Messbefehle
### Mühlbauer
- algorithmische Uebersetzung von Featurebelegungen zu Kommandos
- automatische Tasklisten fuer grosse Messkampagnen

### Lesoil
- Konfigurationsskripte sind selbst schon die finalen Kommandos
- `launchMeasures.sh` iteriert nur noch ueber Inputs und Skripte

## 3.4 Perspektive auf `xz`
### Mühlbauer
- `xz` als stark konfigurierbares System mit grossem Optionenraum

### Lesoil
- `xz` als System mit wenigen, aber relevanten Runtime-Einstellungen, die gegen viele Inputs verglichen werden

---

## 4. Implikationen fuer eigene XZ-Messungen

## 4.1 Was von Mühlbauer lehrreich ist
Wenn spaeter ein eigener `xz`-Orchestrator gebaut wird, ist `Mühlbauer` vor allem interessant fuer:

- systematische Modellierung eines groesseren Konfigurationsraums
- klare Trennung von:
  - Konfigurationsdefinition
  - Sampling
  - Kommando-Generierung
  - Ausfuehrung

Das ist besonders relevant, wenn:
- viele `config_id × workload_id`-Kombinationen gemessen werden sollen

## 4.2 Was von Lesoil lehrreich ist
`Lesoil` ist besonders interessant, wenn ein pragmatischer Einstieg gesucht wird:

- kleiner, gut verstehbarer Konfigurationsraum
- leicht nachvollziehbare CLI-Skripte
- direkte Datensatzstruktur pro Input

Das ist besonders relevant, wenn:
- zunaechst ein einfacher Pilot fuer `xz` aufgebaut werden soll
- Workload-/Input-Fragen wichtiger sind als ein sehr grosser Konfigurationsraum

## 4.3 Vorlaeufige Arbeitsintuition
Falls fuer die Bachelorarbeit spaeter eigene `xz`-Messungen umgesetzt werden, koennte eine sinnvolle Richtung sein:

- beim Workload-/Input-Design eher von `Lesoil` lernen
- bei Orchestrierung und systematischer Run-Generierung eher von `Mühlbauer` lernen

Das heisst konkret:
- Inputs/Corpora und "eine CSV pro Workload"-Denken aus der Input-Sensitivitaetslinie
- strukturierte `run_id`-/Tasklisten-/Orchestrator-Logik aus dem Mühlbauer-Artefakt

---

## 5. Kurzfazit
`Mühlbauer et al.` und `Lesoil et al.` betrachten beide `xz` als konfigurierbares System, tun dies aber auf sehr unterschiedliche Weise.

### Mühlbauer
- grosser, feature-artiger Konfigurationsraum
- Konfigurationen werden ueber Mapping + Sampling + Python-Generierung umgesetzt
- stark auf reproduzierbare Grossmesskampagnen ausgerichtet

### Lesoil
- kleiner Satz diskreter Runtime-Konfigurationen
- jede Konfiguration ist direkt als Shell-Skript materialisiert
- stark input-zentriert und datenanalyseorientiert

Beide Perspektiven sind fuer eigene `xz`-Messungen nuetzlich, aber fuer unterschiedliche Ebenen des Designs.
