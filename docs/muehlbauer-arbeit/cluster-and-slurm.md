# Messungen auf dem Uni-Cluster (aus `experiment_setup/` abgeleitet) + Slurm-Grundlagen

Diese Notiz soll dir zwei Dinge geben:
1) **Observed**: Was sich aus den im Artefakt enthaltenen Skripten/Dateien tatsächlich ableiten lässt, wie die Messungen „gedacht“ sind.  
2) **Slurm Basics**: Eine kurze, praxisnahe Erklärung, was Slurm-/Batch-Skripte sind und wie man damit Jobs auf einem Cluster startet.

Wichtig: Das Artefakt enthält **nicht alle** Komponenten, die für eine 1:1 Ausführung nötig wären (siehe „Open Questions“). Trotzdem ist der Gesamt-Workflow sehr gut erkennbar.

## Was ist Slurm (und was sind „Slurm-Skripte“)?
**Slurm** ist ein Workload Manager, der auf Clustern die Ressourcenverteilung übernimmt:
- Du gibst an, **was** laufen soll (Programm/Skript), und **welche Ressourcen** du brauchst (Zeit, CPU, RAM, ggf. GPU).
- Slurm plant das auf freie Nodes ein und startet/überwacht die Jobs.

Zentrale Begriffe:
- **Job**: Eine eingereichte Aufgabe (z.B. „Messungen für xz auf Workload enwik8“).
- **Partition**: Eine Queue/Gruppe von Nodes mit bestimmten Eigenschaften (z.B. „cluster5a“, „cluster5b“, …).  
  - Im Artefakt tauchen Partition-Namen wie `cluster5a`, `cluster5b`, `cluster7` auf (Observed).
- **sbatch**: Reicht ein Batch-Skript ein (läuft „offline“ im Cluster). Typisch für große Messkampagnen.
- **srun**: Startet ein Programm „im Slurm-Kontext“ (oft innerhalb eines Jobs).
- **#SBATCH**: Direktiven im Batch-Skript (z.B. `#SBATCH --partition=...`, `#SBATCH --time=...`).
- **Job Array**: Viele ähnliche Jobs (z.B. pro Workload oder pro Konfiguration) als Array; praktisch für große Sweeps.

Warum dein Betreuer „Slurm-Skripte“ meint:
- Für Messungen mit vielen Konfigurationen/Workloads ist es üblich, Jobs **automatisiert** zu submitten (Batch/Arrays), statt alles interaktiv zu starten.
- Man kapselt außerdem Setup/Teardown (Daten kopieren, Environment laden, Logs schreiben), damit Jobs reproduzierbar sind.

## Der Mess-Workflow im Artefakt (Observed)
Der Cluster-Workflow ist im Artefakt als **zweistufige Orchestrierung** erkennbar:

### Stufe 1: Tasklisten generieren (pro System × Workload × Binary)
Pro System gibt es Dateien wie:
- `experiment_setup/<system>/sample.csv` (Konfigurationen; pro Zeile eine Konfiguration)
- `experiment_setup/<system>/options.json` (Mapping Option → CLI-Argument(e))
- `experiment_setup/<system>/generate_experiment.py` (generiert Tasklisten)

Observed Details:
- Für **lrzip**, **xz**, **z3** existiert jeweils ein `generate_experiment.py`.
- Diese Skripte erzeugen unter `experiment_setup/<system>/tasks/` viele `tasks_*.txt` Dateien.
- In den Tasklisten steht pro Zeile **ein konkretes Kommando** (z.B. `./xz-exec ... /tmp/user/workloads/<workload>` oder `./z3-exec ... /tmp/user/workloads/<workload>`).
- Der Pfad `/tmp/user/workloads/<workload>` ist ein wiederkehrendes Muster (Observed in Tasklisten und Generatoren).

Interpretation (Inferred, aber stark gestützt):
- Jede Zeile in einer `tasks_*.txt` ist eine „Unit of Work“ (z.B. „Konfiguration i auf Workload w messen“).
- Ein späterer Wrapper (siehe Stufe 2) wird diese Liste vermutlich abarbeiten (seriell oder parallel).

### Stufe 2: Jobs pro Workload submitten (über `do_*.sh` → `submit.sh`)
Für **xz** und **z3** liegen `do_xz.sh` und `do_z3.sh` im Artefakt. Diese rufen (Observed) einen Wrapper `./submit.sh` auf und übergeben u.a.:
- `--jobname=<...>`
- `--tasklist=<.../tasks_...txt>`
- `--partition=<cluster5a|cluster5b|cluster7>`
- `--repetitions=<1 oder 5>`
- `--profiling=<on/off>`
- `--environment-setup=<..._env_start.sh>` / `--environment-teardown=<..._env_stop.sh>`
- `--repetition-setup=<..._rep_start.sh>` / `--repetition-teardown=<..._rep_stop.sh>`
- `--logging=on`
- `--workload=<workload>`

Wichtige Beobachtung:
- Der Wrapper `submit.sh` selbst ist in diesem Artefakt-Stand **nicht enthalten** (Observed: keine Datei `submit.sh` auffindbar).
- Ebenso sind die referenzierten Pfade `experiments/<system-version>/scripts/...` in diesem Artefakt nicht sichtbar (Observed).

Praktische Konsequenz:
- Das Artefakt zeigt dir sehr gut, **welche Parameter/Schalter** der Cluster-Wrapper erwartet und wie Jobs „geschnitten“ sind (typisch: pro Workload ein Job).
- Die konkrete Slurm-Integration liegt sehr wahrscheinlich in `submit.sh` + den `*_env_*`/`*_rep_*` Skripten, die hier fehlen.

## Was lässt sich daraus für „wie läuft Messen auf dem Uni-Cluster?“ ableiten?
Aus Sicht eines Mess-Runs sieht die Pipeline (konzeptionell) so aus:

- **(1) Vorbereiten**: Pro System zwei Binaries:
  - `*-exec`: Performance-Messung (ohne Coverage-Instrumentation)
  - `*-cov`: Coverage-Messung (mit Instrumentation)
  - Observed Beispiele: `experiment_setup/xz/build_binaries.sh`, `experiment_setup/lrzip/build_binaries.sh`, `experiment_setup/z3/build_binaries.sh`

- **(2) Workloads bereitstellen**:
  - In `README.md` steht: jedes System erwartet ein Verzeichnis `experiment_setup/<app>/workloads/`, ist aber **nicht** mitgeliefert (Lizenz/Quota).
  - Die Generatoren listen `workloads = os.listdir('workloads/')` (Observed).
  - Tasklisten referenzieren `/tmp/user/workloads/<workload>` → deutet auf ein Kopieren/Staging nach `/tmp` pro Job hin (Inferred; sehr plausibel).

- **(3) Tasklisten erzeugen**:
  - `generate_experiment.py` erzeugt `tasks/tasks_<system>-<version>_<binary>_<workload>.txt`.
  - Jede Datei ist eine Liste vieler Kommandos, typischerweise eins pro Konfiguration.

- **(4) Jobs submitten**:
  - `do_*.sh` ruft `submit.sh` auf und reicht pro Workload/Binary einen Job ein.
  - Der Job arbeitet die `--tasklist` ab, wiederholt Messungen `--repetitions`, schreibt Logs, führt Setup/Teardown aus.

## Mini-Glossar: Was bedeuten die typischen Parameter (Observed → Erklärung)
- **`--partition`**: In welche Slurm-Partition der Job soll (Queue/Node-Gruppe).  
- **`--jobname`**: Name des Jobs (hilft beim Monitoring in `squeue`).
- **`--tasklist`**: Datei mit vielen Kommandos; typischerweise wird jede Zeile ausgeführt.
- **`--repetitions`**: Wie oft jede Messung wiederholt wird (z.B. 5 für Performance, 1 für Coverage; bei xz ist das so sichtbar).
- **`--profiling`**: Schalter im Wrapper; im Artefakt ist er bei Performance-Jobs meist `on` und bei Coverage-Jobs `off` (Observed in `do_xz.sh`).
- **`--environment-setup/teardown`**: Skripte, die vor/nach dem gesamten Job laufen (Environment, Pfade, Kopieren nach `/tmp`, etc.).
- **`--repetition-setup/teardown`**: Skripte, die vor/nach jeder Wiederholung laufen (z.B. Cache flush, Output-Reset).
- **`--shared=off`**: Wrapper-Flag; vermutlich „Node exklusiv“/kein Sharing (Inferred).

## Slurm in der Praxis (Einsteiger-Checkliste)
Wenn du selbst neu messen willst, brauchst du auf dem Uni-Cluster typischerweise:
- **Zugang**: SSH + Account + Projekt/Quota.
- **Partition & Limits**: Welche Partition(en) darfst du nutzen? Max. Laufzeit? Max. RAM? CPU pro Job?
- **Laufzeitumgebung**:
  - entweder Module (`module load ...`) / conda / venv
  - oder Container (Singularity/Apptainer; Docker ist auf HPC oft nicht erlaubt)
- **Daten-Staging**:
  - Workloads sind oft groß → pro Job nach `/tmp` kopieren (schneller), am Ende Ergebnisse zurück ins Home/Projektverzeichnis.
- **Logging**:
  - Standard-Output/Error in Dateien (Slurm macht das automatisch, wenn im Batch-Skript gesetzt).

### Minimaler Slurm-„Mental Model“
- `sbatch job.sbatch` → „Starte diesen Job irgendwann, wenn Ressourcen frei sind.“
- `squeue -u <user>` → „Welche Jobs laufen/warten?“
- `scancel <jobid>` → „Stoppe Job.“

## Speziell relevant für dein Mühlbauer-System (lrzip, jump3r)
Für **lrzip** ist der gleiche Cluster-Wrapper-Ansatz sichtbar (Observed in `experiment_setup/lrzip/generate_experiment.py`):
- Tasklisten werden unter `experiment_setup/lrzip/tasks/` erzeugt.
- Der Generator baut Submit-Kommandos, die `./submit.sh ...` nutzen (analog zu xz/z3).

Für **jump3r** ist zusätzlich sichtbar, dass Java-Coverage mit **JaCoCo** gemessen wurde (Observed in `experiment_setup/jump3r/`), und dass pro Konfiguration sehr viele generierte `*.sh` existieren (Cluster-Sweep).

## Open Questions (wichtig für echte Re-Runs)
- **Wo ist `submit.sh`?** Im aktuellen Artefakt-Stand nicht vorhanden, aber zentral für die Slurm-Integration.
- **Wo ist der Ordner `experiments/<system-version>/...`?** In `do_xz.sh`/`do_z3.sh` referenziert, aber im Artefakt nicht sichtbar.
- **Wie genau werden Ergebnisse geschrieben?** Tasklisten zeigen Ausführungskommandos, aber nicht das Ergebnis-Layout (das steckt wahrscheinlich in Wrapper-/Setup-Skripten).
- **Workloads fehlen absichtlich** (Lizenz/Redistribution). Du bräuchtest eine Workload-Sammlung bzw. den Zugang zu den Workload-Dateien.
- In `do_z3.sh` ist ein Parameter-Spacing auffällig (`--shared=off--repetitions=...` ohne Leerzeichen). Ob das im Original so war oder hier ein Artefakt ist, ist unklar.

## Provenance
- Artifact path: `Coding/Mühlbauer Arbeit/artifact_excluding_raw_coverage/icse22_supplementary-main/experiment_setup/`
- Documentation generated: 2026-01-19
- Notes: Read-only Ableitung; Slurm-Erklärung ist allgemein (nicht uni-spezifisch), Artefakt-spezifische Aussagen sind als Observed/Inferred getrennt.


