# Slurm + VM Workflow (Tesla) — Copy, Submit, Check, Retrieve

Diese Seite dokumentiert den aktuellen praktischen Workflow für:

- Copy von lokalen Dateien auf die VM/Cluster-Home (per `scp`)
- Slurm-Commands (Submit, Status, Accounting, Cancel)
- Aktuellen File-Tree auf der VM (Stand: 2026-03-23)
- Typische Workflows: Submit → Logs ansehen → Results prüfen → ggf. zurückkopieren

## Begriffe (kurz)

- **Tesla**: VM-Cluster-Umgebung (Login/Working Host, Home-Verzeichnis).
- **Compute-Node**: Node, auf dem der Slurm-Job tatsächlich läuft.
- **Home**: Wir verwenden in Commands standardmäßig `/home/ez12kyso` (Alias zu `/u/ez12kyso`).

Ausführungsumgebung:

- **Lokal (Windows)**: PowerShell (hier laufen alle `scp ...` Transfers zwischen Windows ↔ Tesla)
- **Auf Tesla**: Bash (hier laufen Slurm-Commands wie `sbatch`, `squeue`, `sacct`, `tail`)

Merke: `scp` läuft immer auf der Maschine, auf der du den Befehl eintippst.

## 0) Setup (fix für dein Handout)

- VM Host: `tesla.informatik.uni-leipzig.de`
- User: `ez12kyso`
- Remote-Basis: `/home/ez12kyso`

## Lokal (Windows): Wo landen Download-Ordner?

Alle Pfade wie `./downloaded_logs/` oder `./downloaded_results/` sind **relativ zu deinem aktuellen PowerShell-Verzeichnis** (siehe `Get-Location`).

Wenn du stattdessen direkt in deinen Repo-Ordner unter [VM-Data](VM-Data) schreiben willst, nutze z.B.:

```powershell
mkdir .\VM-Data\logs
mkdir .\VM-Data\results
```

## 1) Datei-Transfer: Lokal → Tesla (nur `scp`)

### 1.1 Einzelne Datei kopieren (z.B. Jobscript)

- Lokal → Tesla:

```powershell
scp .\testrun_job.sh ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/testrun/testrun_job.sh
```

### 1.2 Mehrere Dateien / ganzer Ordner kopieren

- Ganzen Ordner rekursiv kopieren:

```powershell
scp -r .\testrun\ ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/testrun/
```

- Nur bestimmte Dateien kopieren (Beispiel: OLTPBench Assets):

```powershell
scp .\oltpbench-1.0-jar-with-dependencies.jar `
  .\tpcc_minimal_postgres.xml `
  .\log4j.properties `
  ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/testrun/
```

- Plugin-Registry nach `config/`:

```powershell
scp .\config\plugin.xml ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/testrun/config/plugin.xml
```

### 1.3 Von Tesla zurück auf lokal (Results/Logs)

- Kompletten Results-Run zurückkopieren:

```powershell
scp -r ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/results/testrun/tpcc_config-1_rep-1/ .\VM-Data\results\
```

- Nur die OLTPBench Output-Dateien:

```powershell
scp ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/results/testrun/tpcc_config-1_rep-1/results/* .\VM-Data\results\
```

- Logs (Out/Err) für einen Job:

```powershell
scp ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/logs/testrun_<JOBID>.out .\VM-Data\logs\
scp ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/logs/testrun_<JOBID>.err .\VM-Data\logs\
```

## 2) Slurm-Commands (Submit, Check, Cancel)

Alle Commands in diesem Abschnitt laufen auf Tesla (Bash).

### 2.1 Job submitten

- Submit über Tesla (aus beliebigem Directory, wenn im Script absolute `#SBATCH --output/--error` gesetzt sind):

```bash
sbatch /home/ez12kyso/testrun/testrun_job.sh
```

### 2.2 Job-Queue prüfen (läuft noch / pending)

```bash
squeue -u ez12kyso
```

- Nur ein Job:

```bash
squeue -j <JOBID>
```

### 2.3 Accounting / Exitcodes / Laufzeit

```bash
sacct -j <JOBID> --format=JobID,State,ExitCode,Elapsed,NodeList
```

Interpretation `ExitCode`:

- `0:0` = Erfolg
- `1:0` = Fehler (typisch: Script beendet sich mit `exit 1`)

### 2.4 Job abbrechen

```bash
scancel <JOBID>
```

### 2.5 Live-Logs ansehen

- Stdout/Err live “tailen”:

```bash
tail -f /home/ez12kyso/logs/testrun_<JOBID>.out
```

```bash
tail -f /home/ez12kyso/logs/testrun_<JOBID>.err
```

## 3) Aktueller File-Tree (VM/Cluster-Home)

Stand (2026-03-23), Basis: `/home/ez12kyso`.

```text
/home/ez12kyso/
  tools/
    postgresql-15/
      bin/                # initdb, pg_ctl, psql, createdb, ...

  testrun/
    testrun_job.sh
    oltpbench-1.0-jar-with-dependencies.jar
    tpcc_minimal_postgres.xml
    log4j.properties
    jdk-11.0.30+7/
      bin/java
    config/
      plugin.xml

  logs/
    testrun_<JOBID>.out
    testrun_<JOBID>.err

  results/
    testrun/
      tpcc_config-<CONFIG_ID>_rep-<REP>/
        pg.log
        results/
          tpcc_config-<CONFIG_ID>_rep-<REP>.csv
          tpcc_config-<CONFIG_ID>_rep-<REP>.res
```

## 4) Standard-Workflow (testrun)

### 4.1 Update → Submit

1) Lokal ändern (z.B. `testrun_job.sh`, `tpcc_minimal_postgres.xml`).
2) Auf Tesla kopieren (per `scp`).
3) Job submitten:

```bash
sbatch /home/ez12kyso/testrun/testrun_job.sh
```

4) `JOBID` merken (wird von `sbatch` ausgegeben).

### 4.2 Während der Job läuft

- Status prüfen:

```bash
squeue -j <JOBID>
```

- Live-Logs:

```bash
tail -f /home/ez12kyso/logs/testrun_<JOBID>.out
```

```bash
tail -f /home/ez12kyso/logs/testrun_<JOBID>.err
```

### 4.3 Nach Job-Ende: Result-Check

1) Accounting/Exitcode:

```bash
sacct -j <JOBID> --format=JobID,State,ExitCode,Elapsed,NodeList
```

2) Out/Err prüfen:

```bash
tail -n 80 /home/ez12kyso/logs/testrun_<JOBID>.out
```

```bash
tail -n 80 /home/ez12kyso/logs/testrun_<JOBID>.err
```

3) Results-Ordner prüfen:

```bash
ls -lah /home/ez12kyso/results/testrun/
ls -lah /home/ez12kyso/results/testrun/tpcc_config-1_rep-1/
ls -lah /home/ez12kyso/results/testrun/tpcc_config-1_rep-1/results/
```

### 4.4 Results zurück auf lokal kopieren (optional)

Dieser Schritt läuft auf deinem Windows-PC (PowerShell).

```powershell
scp -r ez12kyso@tesla.informatik.uni-leipzig.de:/home/ez12kyso/results/testrun/tpcc_config-1_rep-1/ .\VM-Data\results\
```

## 5) Debugging-Hinweise (typisch)

### 5.1 „Warum sehe ich nicht sofort alle Zeilen in `.out`?“

- `cat` zeigt nur, was zum Zeitpunkt des Lesens schon im File ist.
- Während ein Job läuft, kann Output noch gepuffert sein (z.B. durch Java/STDOUT oder Filesystem/Slurm).
- Für Live-Beobachtung: `tail -f ...` verwenden.

### 5.2 Typische „First checks“ bei Fehlern

- Exitcode + State:

```bash
sacct -j <JOBID> --format=JobID,State,ExitCode,Elapsed
```

- Kurzdiagnose:

```bash
head -n 40 /home/ez12kyso/logs/testrun_<JOBID>.err
```

- PostgreSQL Log:

```bash
tail -n 80 /home/ez12kyso/results/testrun/tpcc_config-1_rep-1/pg.log
```

## 6) Extra Notizen

### Zeitvergleich Dateien-Kopie komplett vs Nur-Config-Files

- Nur Config-Files
  - Log4j.properties
  - workload.xml
  - plugin.xml
```
{
    "script_variant": "without_full_copy",
    "copy_duration_sec": 0,
    "benchmark_duration_sec": 58,
    "total_duration_sec": 60,
    "java_rc": 0,
    "pgstop_rc": 0
}
```

- Komplette Kopie:
  - \+ OLTPBench jar
  - \+ JDK
  - \+ PostgreSQL-Binaries
```
{
    "script_variant": "with_full_copy",
    "copy_duration_sec": 11,
    "benchmark_duration_sec": 57,
    "total_duration_sec": 69,
    "java_rc": 0,
    "pgstop_rc": 0
}
```

