# Risiken – Kurzfassung

Vollständige Analyse: `Risikoanalyse_Massnahmen.docx` (AP 1.2.3, SJ) in der Projektablage (Team-Ordner), Version 0.2 vom 05.12.2026. Review wöchentlich im Jour fixe.

| ID | Top-Risiko (Risikozahl ≥ 15) | RZ | Verantw. | Wichtigste Maßnahme im Repo |
|---|---|---|---|---|
| R01 | Fachlich falsche SQL-Queries trotz gültiger Syntax | 20 | DZ | Prüfschichten in `harness/validators.py`, Testorakel mit erwarteten KPI-Werten |
| R19 | Terminverzug durch unterschätzte Aufwände | 16 | MP | Issues mit Meilensteinen, wöchentliche PSP-Pflege |
| R06 | Generizitätsnachweis scheitert | 15 | DZ | CI-Job `generizitaet`, zweites Artefakt `artefakte/aktivitaet` |
| R18 | Unvollständige KI-Kennzeichnung | 15 | MP | PR-Checkbox + `docs/prompt-verzeichnis.md` |
| R28 | Live-Demo scheitert in der Präsentation | 15 | SJ | eingefrorener Release-Tag, Fallback-Video, lokaler Container |

Weitere im Repo umgesetzte Maßnahmen: Nur-Lese-SQL + read-only DB (R14), gitleaks (R17), Vertrags-Tests (R07),
DB-Backup im Deploy-Skript (R11).

## Neu seit 05.12.2026 (aus ADR 0011)

| ID | Risiko | W × A = RZ | Verantw. | Wichtigste Maßnahme |
|---|---|---|---|---|
| R30 | Arbeitsspeicher des Raspberry Pi 3 (1 GB) reicht nicht für Pipeline-Lauf und Dashboards | 3 × 4 = 12 | DB (Test SJ) | Testfall TC-01 zuerst, cgroup-Speichergrenze aktivieren, nur Laufzeit-Abhängigkeiten im Image; Notweg von Hand (ADR 0011, T4) |
| R29 | Ollama ohne Anmeldung im Tailnet freigegeben | 2 × 4 = 8 | DZ | nur Port 11434, Ollama nur an die Tailscale-Adresse gebunden, Testfall TC-02, Freigabe nach der Präsentation zurückziehen (ADR 0011, T9) |

Testfälle TC-01 bis TC-07: `docs/testprotokoll-pi.md` (AP 8.4).
