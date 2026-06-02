---
title: "Implementierungsnotizen – Extend Samples"
scope: "Baseline-aware Erweiterung bestehender PostgreSQL-Samples"
status: "draft"
created: 2026-06-02
---

# Extend Samples

## Ziel
Dieses Verzeichnis ergänzt den bestehenden Sampling-Generator um einen separaten Offline-Schritt zum **Weitersamplen**.

Der neue Schritt:
- liest eine bestehende `configs.csv` als Baseline,
- liest zusätzlich die bestehende `Sampling/sampling-config.json`,
- erzeugt **nur neue** Konfigurationen,
- versucht dabei eine ungefähr hälftige Aufteilung zwischen `random` und `distribution-aware` beizubehalten.

## Implementierte Strategie

### Input
- Baseline-CSV im Format von `configs.csv`
- bestehende `sampling-config.json`
- gewünschte Erweiterungsgröße `n`

### Seed-Regeln
- Random startet mit `random_seed + 1`
- Distribution-aware startet mit `distance_seed + 1`
- in jeder weiteren Runde wird der jeweilige Seed erneut um `1` erhöht

### Random
- erzeugt pro Runde neue Random-Kandidaten
- filtert alles heraus, was bereits in der Baseline oder schon in der aktuellen Erweiterung enthalten ist
- sammelt so lange, bis das Ziel erreicht ist oder eine Abbruchbedingung greift

### Distribution-aware
- erzeugt pro Runde neue `distribution-aware`-Kandidaten
- erhöht pro Runde die angeforderte Sample-Größe progressiv
- filtert alles heraus, was bereits in der Baseline oder schon in der aktuellen Erweiterung enthalten ist
- sammelt so lange, bis das Ziel erreicht ist oder eine Abbruchbedingung greift

## Abbruchbedingungen
- maximal `10` Runden pro Strategie
- Abbruch nach `3` Runden ohne Fortschritt

Wichtig:
- Das Skript bricht bei Nichterreichen des Zielwerts **nicht** mit Fehler ab.
- Stattdessen exportiert es alle bis dahin gefundenen neuen Konfigurationen.
- Die tatsächlich ausgelöste Abbruchbedingung wird in der Meta-Datei dokumentiert.

## Output
- `extended-configs.csv`: nur die neu gefundenen Konfigurationen
- `extended-configs.meta.json`: Seeds, Runden, Counts und Stop-Gründe

## Abgrenzung
- Die bestehende Sampling-Logik unter `generator-code/` bleibt unverändert.
- Das neue Skript ist bewusst ein Wrapper, der die vorhandenen Komponenten wiederverwendet.
