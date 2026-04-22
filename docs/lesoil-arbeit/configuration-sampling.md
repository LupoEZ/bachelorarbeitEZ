# Configuration Sampling (Paper-Text vs. Artefakt): Was ist für Lesoil et al. ersichtlich?

Ziel: Du möchtest (analog zu `muehlbauer-arbeit/configuration-sampling.md`) nachvollziehen, **was im Lesoil-Artefakt zum Konfigurations-Sampling erkennbar ist** – insbesondere im Sinne des Paper-Ausschnitts:

- Auswahl der Optionen \(C) aus Doku (manuell)
- Random Sampling von \(\#C) Konfigurationen
- Uniformitätsprüfung pro Option via **Kolmogorov–Smirnov**
- optional: „informed configurations“/Presets aus Doku

Wichtig: Das Artefakt ist ein **Referenz-/Replikationsartefakt**. Diese Notiz beschreibt nur, was in `Coding/` sichtbar ist, ohne Ausführung.

---

## 1) Observed: Welche Artefakte belegen Sampling/Checks?

### 1.1 Explizite Uniformitätsprüfung (KS-Test)
Es existiert eine explizite Dokumentation/Notebook:
- `Coding/input_sensitivity/results/others/configs/sampling.md`
- `Coding/input_sensitivity/results/others/configs/sampling.ipynb`

Dort wird (Observed) beschrieben:
- Optionen wurden aus System-Dokumentation **manuell extrahiert**.
- Konfigurationen wurden per **random sampling** erzeugt.
- Uniformität der Optionswerte wird mit einem **one-sample Kolmogorov–Smirnov test** geprüft (Schwelle \(p<0.05\)).

Wichtiges Detail (Observed, methodischer Caveat):
- Die Funktion `check_uniformity(ns)` nutzt `df = data[ns, 0]` und kommentiert, dass Konfigurationen „alle gleich“ seien. Das impliziert: **die Uniformität wird am Konfigurationsset geprüft**, nicht pro Input separat.

### 1.2 Konkrete Konfigurations-Tabellen (die “Samples” selbst)
Für mehrere Systeme sind konkrete Tabellen vorhanden, die wie gesampelte Konfigurationen aussehen, z.B.:
- `Coding/input_sensitivity/replication/containers/poppler/runtime_configs.csv`
- `Coding/input_sensitivity/replication/containers/lingeling/runtime_options.csv`
- `Coding/input_sensitivity/replication/containers/nodejs/nodejs_options.ipynb` (generiert `runtime_options.csv`)
- `Coding/input_sensitivity/replication/containers/nodejs/runtime_configs.csv` (compile-time)
- `Coding/input_sensitivity/replication/containers/nodejs/ctime_configs_v2.csv` (compile-time)

Zusätzlich (User-Note / lokale Provenance):
- Unter `Coding/Lesoil Arbeit/Docker-Code/...` existieren gleichnamige Dateien (`runtime_configs.csv`, `runtime_options.csv`, `*_options.ipynb`, `cmd_lines.txt`), die du als lokalen Extract aus Containern abgelegt hast (Snapshot-Zweck).

---

## 2) Welche Optionen gelten als „C“ (poppler, lingeling, nodejs)?
Aus `sampling.md` (Observed; `inputs_feat`) sind die für die Auswertung verwendeten Optionsets ersichtlich:

- **poppler**: `format`, `j`, `jp2`, `jbig2`, `ccitt`
- **lingeling**: `--boost`, `--carduse`, `--decompose`, `--gluescale`, `--lkhd`, `--memlim`, `--minimize`, `--prbsimple`, `--sweepirr`, `--sweepred`
- **nodejs**: `--jitless`, `--experimental-wasm-modules`, `--experimental-vm-modules`, `--preserve-symlinks-main`, `--no-warnings`, `--node-memory-debug`

Interpretation:
- Das sind sehr wahrscheinlich die „manuell extrahierten“ Performance-relevanten Optionen aus System-Dokumentation (im Sinne deines Paper-Ausschnitts). Der eigentliche Doku-Leseprozess ist im Artefakt nicht enthalten, aber die Resultate (Optionlisten) sind sichtbar.

---

## 3) Wie wurden Konfigurationen erzeugt? (Observed pro System)

### 3.1 poppler
In `Coding/input_sensitivity/replication/containers/poppler/poppler_options.ipynb` ist (Observed) ein `DataFrame` `df` mit **fest kodierten** Konfigurationszeilen sichtbar (kein `np.random` an dieser Stelle), anschließend `runtime_configs.csv`.

Das spricht für:
- ein **kleines, gezielt konstruiertes** Set an Runtime-Konfigurationen (z.B. kombinatorische Abdeckung über `format` und Flags), nicht zwingend reines Random Sampling.

Trotzdem wird poppler im Uniformitäts-Notebook als „Uniform sampling“ (p-val 0.074 für alle Optionen) ausgewiesen – was sich damit vereinbaren lässt (uniforme Verteilungen können auch durch gezielte Konstruktion entstehen).

### 3.2 lingeling
In `Coding/input_sensitivity/replication/containers/lingeling/lingeling_options.ipynb` ist (Observed):
- eine Optionsliste `cols`
- ein Dictionary `dico` mit diskreten Wertebereichen pro Option (z.B. `--carduse` ∈ {1,2,3}, `--lkhd` ∈ {-1,0,1,2,3,4}, …)

Das Notebook zeigt also explizit, **welche Wertebereiche** für Sampling/Enumeration betrachtet wurden. Wie genau daraus das finale Set konstruiert wird (z.B. random draw vs. algorithmische Abdeckung) ist aus dem angeschnittenen Notebook-Teil nicht vollständig beweisbar, aber `runtime_options.csv` existiert als resultierende Tabelle.

### 3.3 nodejs
In `Coding/input_sensitivity/replication/containers/nodejs/nodejs_options.ipynb` ist (Observed):
- Erzeugung eines `DataFrame` via `np.random.randint(0,2, …).reshape(200, len(runtime_options))` + `drop_duplicates()`
- Export als `runtime_options.csv`

Das ist eine direkte, sichtbare Implementierung von **random sampling** (binäre Optionskombinationen).

Parallel existieren für nodejs auch **compile-time** Tabellen (`runtime_configs.csv`, `ctime_configs_v2.csv`) mit vielen Build-Flags (Observed), die vermutlich für andere Messpfade/Properties genutzt wurden (z.B. compile time).

---

## 4) Uniformitätsprüfung via KS-Test: Was genau wird getestet? (Observed + Caveats)
Aus `sampling.md` (Observed) lässt sich rekonstruieren:
- Für jede Option wird `value_counts()` gebildet, normalisiert und zu einer “CDF-Liste” aufaddiert.
- Darauf wird `stats.kstest(..., 'uniform')` angewendet, Schwelle \(0.05\).

Caveats (für deine spätere Analyse wichtig):
- Das ist **nicht** die klassische Anwendung des KS-Tests auf Rohsamples (typisch: Test der Werte selbst gegen eine Verteilung), sondern ein Test auf einer konstruierten CDF-Sequenz. Für die Interpretation „annähernd uniform“ ist das im Artefakt dennoch die dokumentierte Methode.
- Der Test wird auf `data[ns, 0]` angewendet (ein Input), mit der Annahme, dass Konfigurationen über Inputs identisch sind.

Konsequenz für deine Arbeit:
- Du kannst diese Uniformitätsprüfung als **Paper-/Artefakt-Claim** referenzieren, solltest sie aber als “so im Artefakt implementiert” dokumentieren (nicht als statistische Gold-Standard-Validierung).

---

## 5) „Informed configurations / presets“ (Paper-Claim): Ist das sichtbar?
Für `poppler`, `lingeling`, `nodejs` ist in den gelesenen Artefaktteilen **kein** expliziter Mechanismus sichtbar, der “Presets aus Dokumentation” (wie im Paper-Beispiel `x264 presets`) systematisch einbindet.

Was stattdessen sichtbar ist:
- teils **fest definierte** Konfigurationssets (poppler),
- teils random sampling (nodejs),
- teils Wertebereiche + resultierende Tabellen (lingeling).

→ Falls du “informed configs” später vergleichen willst, müsstest du sie separat rekonstruieren/erheben (nicht im Artefakt ersichtlich).

---

## 6) Wie nutze ich diese Infos für deine spätere UQ-Analyse?
Für Unsicherheitsanalysen ist Sampling-Transparenz wichtig, weil Sampling die Datenverteilung und damit Unsicherheiten beeinflusst.

Praktische Checks (ohne Experimente, nur auf vorhandenen Tabellen):
- **Option-Value Coverage**: pro Option Anzahl distinct values und Häufigkeiten.
- **Uniformitäts-Reproduktion**: falls du später die KS-Prüfung nachbauen willst, nutze exakt die im Artefakt dokumentierte Vorgehensweise (nicht “modernisieren”), damit du Results vergleichbar hältst.
- **Stabilität über Inputs**: überprüfe empirisch, ob Konfigurationsspalten und deren Verteilungen über mehrere Inputs gleich sind (nicht nur Input 0).

---

## 7) Open Questions
- Für `lingeling`: Wie genau wird aus den Wertebereichen (`dico`) das finale `runtime_options.csv`/Config-Set konstruiert (Sampling-Policy)?
- Für `poppler`: Warum ist das Config-Set fest kodiert – ist es bewusst ein “balanced design” statt random?
- Für `nodejs`: Wie werden `runtime_options.csv` (runtime flags) und `ctime_configs_v2.csv` (compile-time flags) jeweils in den Messpipelines genutzt (welche Performance-Properties)?
- „Informed configs“: wurden für poppler/lingeling/nodejs tatsächlich Presets berücksichtigt, oder nur für x264 (und ggf. andere)?

## Provenance
- Sampling-Check: `Coding/input_sensitivity/results/others/configs/sampling.md`
- Container-/Config-Tabellen: `Coding/input_sensitivity/replication/containers/**`
- Lokaler Snapshot/Extract: `Coding/Lesoil Arbeit/Docker-Code/**` (User-Note)
- Documentation generated: 2026-01-19
- Notes: Read-only; keine Ausführung; klare Trennung von Observed vs. Interpretation.

