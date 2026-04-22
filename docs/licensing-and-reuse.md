# Lizenzen & Wiederverwendung (Code vs. Daten) – Leitfaden für diese Bachelorarbeit

> Hinweis: Das ist eine **praktische Orientierung** aus Sicht „wie mache ich es korrekt und nachvollziehbar“. Es ist **keine Rechtsberatung**. Wenn du veröffentlichst (Repo/Anhang) oder unsicher bist, kläre Details mit Betreuer/Team.

## Allgemeines: Was „Lizenzen“ in diesem Kontext bedeuten

### Software-Lizenzen vs. Daten-/Artefakt-Lizenzen
- **Software-Lizenzen** (z.B. MIT, Apache-2.0, GPL):
  - Regeln, wie **Code** genutzt, verändert und weiterverteilt werden darf.
  - Oft mit Pflichten wie „Lizenztext beilegen“, „Copyright-Hinweise erhalten“, bei Copyleft-Lizenzen ggf. „Weitergabe unter gleicher Lizenz“.
- **Daten-/Artefakt-Lizenzen** (häufig **Creative Commons**, z.B. CC BY, CC BY-SA):
  - Regeln, wie **Daten, Messungen, Abbildungen, Dokumentation** (und manchmal auch „Artefakt als Gesamtpaket“) genutzt und weiterverbreitet werden dürfen.
  - Fokus auf **Attribution** (Namensnennung) und ggf. **ShareAlike** (Weitergabe unter gleichen Bedingungen).

Wichtig: In wissenschaftlichen Artefakten ist es üblich, dass:
- das Artefakt (Daten + Dashboard) unter CC lizenziert ist,
- die getesteten Subjekt-Systeme eigene Open-Source-Lizenzen behalten,
- und Workloads/Inputs evtl. **gar nicht** redistribuiert werden dürfen (dann werden sie im Artefakt nicht mitgeliefert, nur die Quellen).

### Zwei Nutzungsarten: „Zitieren/Benutzen“ vs. „Kopieren/Redistribuieren“
- **Benutzen ohne Weiterverbreitung**:
  - Du lädst Daten lokal, analysierst, erzeugst Plots/Tabellen, beschreibst Ergebnisse in der Thesis.
  - Lizenzpflichten sind hier meist primär **korrekte Attribution/Zitation**.
- **Kopieren/Weiterverbreiten (Redistribution)**:
  - Du nimmst CSVs/Code/Abbildungen in **dein Repo**, deine Artefakt-Appendix, oder veröffentlichst sie in einem Anhang.
  - Dann gelten zusätzliche Pflichten: **Lizenztext/Hinweise beilegen**, **keine restriktiveren Bedingungen** draufsetzen, ggf. **ShareAlike** beachten.

### „ShareAlike“ (SA) in der Praxis (für Daten/CC)
Bei einer **SA**-Lizenz (z.B. CC BY-SA) ist entscheidend:
- **Teilen (Share)**: Wenn du das Material 1:1 weitergibst, musst du die Bedingungen (v.a. Attribution) erfüllen.
- **Adaptieren (Adapted Material)**: Wenn du Material **bearbeitest** (z.B. Daten bereinigst, Spalten umbenennst, Subset/Join als „neues Dataset“ veröffentlichst), dann musst du das abgeleitete Material **unter kompatiblen SA-Bedingungen** weitergeben.

Typischer Fall im Repo:
- Du kannst Daten unter CC BY-SA in einem Unterordner mit eigener Lizenz weitergeben, während dein eigener Code unter einer anderen Lizenz steht – solange du **klar trennst** und keine „zusätzlichen Restriktionen“ auf die CC BY-SA Daten legst.

### Was du praktisch immer tun solltest (Best Practices)
- **Attribution-Block** neben dem Datensatz (README/LIZENZ-Datei im Datenordner).
- **Link zur Lizenz** (z.B. Creative Commons Seite) und ggf. Kopie/Hinweis.
- **Quelle/Provenance** (Paper-Zitation + Artefakt-Pfad/Version/Datum).
- **Änderungen dokumentieren** (wenn du transformierst/filtern/mergen musst).

---

## Konkreter Fall: Mühlbauer Arbeit / ICSE-Artefakt

### Welche Lizenz ist im Artefakt angegeben?
In `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/LICENCSE.md` steht (Observed):
- Das Artefakt (experimentelle Daten, Observations, interaktives Dashboard) ist unter **Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)** verfügbar.
- Außerdem der Hinweis, dass die Studie durch Ausführen von Open-Source-Anwendungen entstanden ist und dass die jeweiligen Systeme/Workloads referenziert werden.

### Was bedeutet CC BY-SA 4.0 für dich?
Vereinfacht:
- **Du darfst**: kopieren, weitergeben, nutzen, auch kommerziell.
- **Du musst**:
  - **Attribution** geben (angemessene Namensnennung + Quelle),
  - **Lizenz nennen** (CC BY-SA 4.0) + Link,
  - **Änderungen angeben** (falls du etwas modifizierst),
  - **keine zusätzlichen Restriktionen** auf das Material legen,
  - bei **Adaptionen**: die adaptierten Teile wieder **unter CC BY-SA** (oder kompatibel) lizenzieren.

### Was heißt das, wenn du Messdaten 1:1 kopierst und in deinem Repo eincheckst?
Wenn du z.B. `dashboard/resources/lrzip/measurements.csv` oder `.../jump3r/measurements.csv` **unverändert** in dein Repo kopierst:
- Das ist **Redistribution** → du musst die **CC BY-SA 4.0 Bedingungen** erfüllen.
- Praktisch heißt das:
  - Lege die Daten in einen klaren Ordner, z.B. `data/external/icse23-workload-impact/` (oder ähnlich).
  - Lege dort eine kleine `README.md` oder `LICENSE.txt`-Notiz ab mit:
    - Paper-Zitat + Autoren/Quelle
    - Hinweis „Licensed under CC BY-SA 4.0“
    - Link zur Lizenz
    - Hinweis „unmodified copy“ und ggf. Datum des Imports
  - Stelle sicher, dass dein Repo-Lizenztext **nicht** behauptet, dass *alle* Inhalte unter deiner eigenen Lizenz stehen (Trennung ist wichtig).

### Was heißt das, wenn du die Daten veränderst (Filter, Merge, neue Spalten)?
Wenn du z.B.:
- nur bestimmte Workloads/Konfigurationen veröffentlichst (Subset),
- Daten bereinigst (Dedup, Missing Handling),
- oder ein kombiniertes Dataset erzeugst (Join/Feature Engineering),
dann ist das i.d.R. eine **Adaption** (Adapted Material).

Konsequenz:
- Wenn du dieses **abgeleitete Dataset veröffentlichst**, solltest du es ebenfalls unter **CC BY-SA 4.0** (oder kompatibel) bereitstellen und die Änderungen dokumentieren.

### Wichtiger Sonderfall: Workloads/Inputs
Im Artefakt-README steht (Observed), dass nicht alle Workload-Dateien redistribuiert werden dürfen und deshalb nicht enthalten sind.

Konsequenz:
- Auch wenn das Artefakt unter CC BY-SA steht, heißt das **nicht automatisch**, dass du jede genutzte Workload-Datei weitergeben darfst.
- Für deine eigene Replikation ist es oft korrekt, im Repo nur:
  - die **Messdaten** (CSV) zu enthalten und
  - die **Provenance/Quellenliste** (`data/workload_sources.csv`) zu zitieren,
  - aber nicht die Workload-Dateien selbst zu redistribuieren, sofern deren Lizenzen unklar sind.

---

## Praktische „Rezepte“ für deine Bachelorarbeit

### Rezept A: Du nutzt die Daten, veröffentlichst sie aber nicht mit
Empfohlen, wenn Lizenzlage/Repo-Größe/Redistribution unklar ist.
- In der Thesis:
  - Paper zitieren (klassische wissenschaftliche Zitation).
  - Data availability: „Measurements taken from the supplementary material of … (CC BY-SA 4.0)“ + Verweis auf Artefakt/DOI/Repo.
- In deinem Repo:
  - optional nur Skripte/Notebook + Download-Anleitung + Hash/Version (keine Datenkopie).

### Rezept B: Du nimmst die Mess-CSVs 1:1 in dein Repo auf
Machbar, wenn du es für Replikation willst (so wie du es beschrieben hast).
- Lege einen klaren Ordner für „Third-party data“ an.
- Lege dort eine Attribution-Datei ab (siehe Vorlage unten).
- Achte darauf, dass deine Repo-Lizenz die Drittinhalte nicht „überschreibt“.

### Rezept C: Du veröffentlichst ein abgeleitetes Dataset
Wenn du z.B. eine „processed“ Tabelle bereitstellen willst:
- Dokumentiere Transformationen.
- Lizenz für das abgeleitete Dataset: **CC BY-SA 4.0** (oder kompatibel) ist die sichere Default-Entscheidung bei BY-SA Ausgangsmaterial.

---

## Textvorlagen (Copy-Paste)

### 1) `README`-Block neben importierten Messdaten (1:1 Kopie)
Beispiel:
- **Source**: Supplementary material to “Analyzing the Impact of Workloads on Modeling the Performance of Configurable Software Systems” (ICSE 2023).
- **License**: Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0).
- **Upstream path**: `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/dashboard/resources/<system>/...`
- **Modifications**: None (unmodified copy).
- **Imported on**: YYYY-MM-DD.

### 2) Thesis-Formulierung (Data/Artifacts)
Beispiel:
„Wir verwenden die öffentlich verfügbaren Messdaten aus dem Supplementary Material zu *‘Analyzing the Impact of Workloads on Modeling the Performance of Configurable Software Systems’* (lizenzierter Datensatz unter CC BY-SA 4.0).“

---

## Open Questions (bei Unsicherheit klären)
- Wird dein Repo öffentlich veröffentlicht (GitHub) oder nur intern abgegeben? (ändert nicht die Lizenzpflichten, aber das Risiko/Exposure)
- Müssen Workloads/Inputs redistribuiert werden, oder reicht Provenance + Messdaten?
- Soll das Team/Betreuer eine „Preferred citation“/Artefakt-URL vorgeben?

## Provenance
- Documentation generated: 2026-01-19
- Concrete reference: `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/LICENCSE.md`

---

## Konkreter Fall: Lesoil et al. / `input_sensitivity` (+ lokaler Snapshot `Lesoil Arbeit/`)

### Welche Lizenz ist im Repository `input_sensitivity/` angegeben?
In `Coding/input_sensitivity/LICENSE` steht (Observed):
- **MIT License**
- Copyright (c) 2023 Luc Lesoil

Praktische Konsequenz (vereinfacht):
- **Du darfst**: den Code/Notebooks/Repo-Inhalt grundsätzlich kopieren, verändern und weitergeben.
- **Du musst**:
  - Copyright- und Lizenztext (MIT) **beilegen**,
  - keine Garantie erwarten (Disclaimer).

Wichtiger Hinweis:
- Die MIT-Lizenz ist eine **Software-Lizenz**. Ob *alle* im Repo enthaltenen Messdaten/Abbildungen ebenfalls unter denselben Bedingungen stehen, ist im Repo nur über diese Datei ableitbar. Für “sicheres Publizieren” ist es trotzdem sinnvoll, Daten als „Third-party data“ zu behandeln und Attribution + Lizenzhinweis sauber daneben zu dokumentieren (siehe Rezepte).

### Subjekt-Systeme und Third-party Code innerhalb des lokalen Snapshots
User-Note: `Coding/Lesoil Arbeit/` wurde lokal erstellt, u.a. durch Extrahieren von Dateien aus heruntergeladenen Docker-Containern (damit Inputs/Skripte/Outputs sichtbar sind). Dadurch enthält dieser Ordner:
- Teile von Subjekt-Systemen (z.B. Node.js, poppler, lingeling),
- sowie sehr viele OS-/Dependency-Komponenten aus Container-Dateisystemen (`usr/`, `etc/`, `var/`), jeweils mit eigenen Lizenzen.

Beispiele für sichtbare Upstream-Lizenzen (Observed):
- **lingeling**: `Coding/Lesoil Arbeit/Docker-Code/lingeling/lingeling/COPYING` → **MIT License**
- **poppler**: `Coding/Lesoil Arbeit/Docker-Code/poppler/poppler/COPYING` → **GNU GPL v2**; zusätzlich `COPYING3` → **GNU GPL v3** (im Tree vorhanden; genaue Zuordnung zu Teilkomponenten im Projekt wird hier nicht aufgeschlüsselt)
- **Node.js**: `Coding/Lesoil Arbeit/Docker-Code/nodeJS/node-15.14.0/LICENSE` → Node.js License (MIT-artig) + Liste vieler third-party Komponenten mit eigenen Lizenzen

Konsequenz:
- Wenn du nur **Messdaten** benutzt und **nicht redistribuierst**: primär Attribution/Zitation.
- Wenn du **Code/Container-Extracts** oder komplette Source Trees redistribuierst (Repo/Anhang): du übernimmst ggf. **Copyleft-Pflichten** (z.B. GPL bei poppler) und musst third-party Lizenztexte korrekt beilegen.

### Praktische Empfehlung für deine Bachelorarbeit (Lesoil-Kontext)
Für ein sauberes, risikoarmes Setup ist meist sinnvoll:
- **Repo/Abgabe möglichst ohne Container-Dateisystem-Extracts** (`Lesoil Arbeit/Docker-Code/**/usr/**`, etc.).
- Stattdessen:
  - Mess-CSVs (falls du sie wirklich mit abgeben willst) in einem klaren `data/external/...` Ordner,
  - plus `README`/Attribution-Block (Quelle, Lizenz, Importdatum, Modifikationen).
- Für “wie kam es zustande?”: Dokumentiere die Replikationsanleitung (DockerHub-Images, Notebook-Entry-Points) statt komplette Container-Snapshots zu veröffentlichen.

### Rezept D: Du nutzt Lesoil-Daten lokal, aber veröffentlichst nur Links + Provenance
Empfohlen, wenn du später auf GitHub veröffentlichst.
- In deinem Repo:
  - keine Mess-CSVs/Inputs aus `input_sensitivity/data/` oder `Lesoil Arbeit/Measurement Daten/`
  - stattdessen Download-/Reproduktionsanleitung + Hash/Version/Importdatum
- In der Thesis:
  - Paper zitieren
  - Lizenz nennen: MIT (Repo) + Hinweis auf Subjekt-System-Lizenzen (z.B. poppler GPL)

### Open Questions (Lessoil-spezifisch)
- Wenn du `Lesoil Arbeit/` (lokaler Snapshot) weitergeben willst: welche Teile davon sind “dein Material” (z.B. selbst extrahierte Outputs/CSVs) vs. third-party (Container-FS, Upstream Source Trees)?
- Soll die Abgabe öffentlich sein (GitHub) oder nur intern? (ändert nicht die Lizenzpflichten, aber die praktische Risikobewertung)

## Provenance (Lesoil-Teil)
- `Coding/input_sensitivity/LICENSE` (MIT)
- `Coding/Lesoil Arbeit/Docker-Code/lingeling/lingeling/COPYING` (MIT)
- `Coding/Lesoil Arbeit/Docker-Code/poppler/poppler/COPYING` (GPL v2) und `COPYING3` (GPL v3)
- `Coding/Lesoil Arbeit/Docker-Code/nodeJS/node-15.14.0/LICENSE` (Node.js + third-party notices)

