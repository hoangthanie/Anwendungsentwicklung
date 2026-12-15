# Testprotokoll: End-to-End-Test auf dem Raspberry Pi

**AP 8.4 – Integrations- & E2E-Test auf dem Pi** · verantwortlich: Stephanie Jayhooni (SJ) · Mitwirkende: DB, DZ
Stand: 05.12.2026 · Status: Testfälle vorbereitet, Durchführung nach Umsetzung von ADR 0011

Grundlage: [ADR 0011](adr/0011-frontend-backend-zusammenfuehren.md) (Abschnitt „Zu prüfen“), [ADR 1008](adr/1008-frontend-komplett-auf-dem-pi.md) und [ADR 1009](adr/1009-docker-einrichtung-und-netzwerkzugriff-pi.md) (Pi-Betrieb), Testkonzept Abschnitt 3 und 8 (US-09, US-11, US-13), Risiken R29 und R30 (`docs/risiken.md`).
Abnahmekriterium laut PSP: **Referenzfall läuft fehlerfrei.**

## Reihenfolge

TC-01 (Speicher) zuerst: Fällt er durch, ist der Weg „Pipeline auf dem Pi“ (ADR 0011, T4) nicht tragfähig, und die übrigen Tests laufen über den Notweg (TC-07).

## Testumgebung (vor dem Test ausfüllen)

| Angabe | Wert |
|---|---|
| Raspberry Pi (Modell, Arbeitsspeicher, OS) | Raspberry Pi 3, 1 GB, … |
| Image / Commit auf `main` | … |
| KI-Arbeitsplatz (GPU, Arbeitsspeicher) | … |
| Modell (`MODELL` in `.env`) | qwen3.5:35b-a3b (laut ADR 0006, nach Beschluss) |
| Artefakte / Daten | Sales und Aktivitätsmonitor, Demo-Daten |
| Durchgeführt von / Datum | … |

## Testfälle aus ADR 0011 („Zu prüfen“)

### TC-01 Speicher im Formular-Container (Risiko R30)
- **Ziel:** Ein Pipeline-Lauf passt zusätzlich zu Streamlit (rund 175 MB) in den Formular-Container (Grenze 300 MB), ohne den Pi zu überlasten.
- **Vorbedingung:** Runner und Formular laufen; prüfen, ob die cgroup-Speichergrenze wirksam ist (`docker stats` zeigt ein Limit).
- **Schritte:** 1. Auf dem Pi `docker stats` in einem zweiten Fenster starten. 2. Im Formular „Dashboard erzeugen“ für Sales drücken. 3. Höchsten Speicherwert des Formular-Containers und `free -m` notieren. 4. Systemprotokoll auf „Out of memory“ prüfen (`dmesg | grep -i oom`).
- **Erwartet:** Lauf endet erfolgreich; Formular-Container bleibt unter 300 MB; kein OOM-Eintrag; Runner bleibt erreichbar.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · gemessen: … MB · Bemerkung: …

### TC-02 Freigabe von Ollama im Tailnet (Risiko R29)
- **Ziel:** Der Pi erreicht Ollama auf dem KI-Arbeitsplatz, andere Ports sind gesperrt.
- **Schritte:** 1. Auf dem Pi: `curl http://<KI-Arbeitsplatz>:11434/api/tags`. 2. Von Dominiks Laptop: einen anderen Port des KI-Arbeitsplatzes testen (z. B. `curl http://<KI-Arbeitsplatz>:8501` oder Port 445). 3. Im Heimnetz von DZ (ohne Tailscale) Port 11434 testen.
- **Erwartet:** 1. liefert die Modellliste. 2. und 3. scheitern (keine Verbindung).
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: … (keine Adressen ins Repo schreiben)

### TC-03 Austausch des Ordners wird im Runner sichtbar
- **Ziel:** Der Runner zeigt ein ersetztes Paket ohne Neustart, wenn `/srv/dashboards` als Ganzes eingebunden ist (ADR 0011, T3/T7).
- **Schritte:** 1. Dashboard im Browser öffnen. 2. Dasselbe Dashboard mit Bestätigung neu erzeugen (geänderte KPI-Formulierung). 3. Browser neu laden.
- **Erwartet:** Neue Fassung wird angezeigt; während des Laufs bleibt die alte Fassung sichtbar, nie ein halbes Paket; alte Fassung liegt unter `<name>.vorher/` (T8).
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: …

### TC-04 Dauer auf dem Pi und Streamlit-Sitzung
- **Ziel:** Schritt 1 und Schritt 4 laufen auf dem Pi 3 in akzeptabler Zeit, und die Sitzung im Formular bleibt während des ganzen Laufs bestehen.
- **Schritte:** 1. Lauf starten, Zeit je Schritt aus der Fortschrittsanzeige bzw. `runs/metrics.jsonl` notieren. 2. Browser-Tab während des Laufs geöffnet lassen.
- **Erwartet:** Gesamtlauf in der Größenordnung von wenigen Minuten (Vergleich: rund eine Minute auf dem KI-Arbeitsplatz); Fortschritt sichtbar; am Ende Erfolgsmeldung oder verständlicher Fehler, keine abgebrochene Sitzung.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Dauer Schritt 1: … s · Schritt 2: … s · Schritt 3: … s · Schritt 4: … s · gesamt: … s

### TC-05 Abhängigkeiten im Pi-Image
- **Ziel:** Das Image mit `ollama`, `httpx`, `python-dotenv` und `sqlglot` baut auf dem Pi ohne Compiler und enthält keine Test- und Entwicklungswerkzeuge.
- **Schritte:** 1. Image auf dem Pi bauen (bzw. Build-Log prüfen). 2. Im Container `pip list` ausführen.
- **Erwartet:** Build ohne Fehler und ohne Compiler-Schritt; `pytest` und `ruff` sind nicht installiert.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Image-Größe: … · Bemerkung: …

## Ergänzende Testfälle (Referenzfall, Notweg, Pi-Betrieb aus ADR 1008/1009)

### TC-06 Referenzfall Ende zu Ende (Abnahmekriterium 8.4, US-09, US-11)
- **Schritte:** Formular ausfüllen → CSV hochladen → speichern → „Dashboard erzeugen“ → Dashboard im Runner öffnen → Tab „Über dieses Dashboard“ prüfen.
- **Erwartet:** Alle KPIs zeigen die Referenzwerte (z. B. „Zielerreichung ggü. Vorperiode“ = 1,2281); Doku nennt den Rechner, auf dem das Modell lief, und was übertragen wurde.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: …

### TC-07 KI-Arbeitsplatz nicht erreichbar und Notweg (ADR 0011, T4)
- **Schritte:** 1. Ollama auf dem KI-Arbeitsplatz beenden und im Formular „Dashboard erzeugen“ drücken. 2. Notweg: Artefakt und CSV vom Pi kopieren, auf dem KI-Arbeitsplatz `dashframe-run` starten, Paket per SSH zurück auf den Pi.
- **Erwartet:** 1. verständliche Meldung mit Hinweis, kein halbes Paket, laufendes Dashboard unverändert. 2. Dashboard erscheint im Runner.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: …

### TC-08 Neustart des Pi (US-11.1)
- **Ziel:** Nach einem Neustart des Pi sind Dashboard und Eingabeformular in höchstens 2 Minuten wieder erreichbar, ohne Handarbeit (ADR 1009: Container mit Neustart `unless-stopped`).
- **Schritte:** 1. Dashboard und Formular im Browser öffnen. 2. Pi neu starten (`sudo reboot`) und Zeit messen. 3. Im Browser neu laden, bis beide Seiten wieder antworten. 4. Prüfen, dass das zuletzt angezeigte Dashboard und die gespeicherten Artefakte noch da sind.
- **Erwartet:** Beide Oberflächen in höchstens 2 Minuten erreichbar; Dashboard, Daten und Artefakte unverändert.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · gemessen: … s · Bemerkung: …

### TC-09 Erreichbarkeit im Tailnet (US-11.2)
- **Ziel:** Dashboard (Port 8501) und Eingabeformular (Port 8502) sind von einem anderen Gerät im Tailnet erreichbar, auch außerhalb des Heimnetzes.
- **Schritte:** 1. Von einem Laptop oder Handy mit Tailscale, aber **nicht** im selben LAN (z. B. mobiles Netz), Dashboard und Formular über den Tailscale-Namen des Pi öffnen. 2. Von einem Gerät **ohne** Tailscale und außerhalb des LAN dieselben Adressen versuchen.
- **Erwartet:** 1. Beide Seiten laden. 2. Keine Verbindung.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: … (keine Adressen ins Repo schreiben)

## Zusammenfassung

| Testfall | Ergebnis | Folgeaufgabe (Issue) |
|---|---|---|
| TC-01 Speicher | | |
| TC-02 Freigabe | | |
| TC-03 Austausch des Ordners | | |
| TC-04 Dauer | | |
| TC-05 Abhängigkeiten | | |
| TC-06 Referenzfall | | |
| TC-07 Notweg | | |
| TC-08 Neustart (US-11.1) | | |
| TC-09 Tailnet (US-11.2) | | |

**Gesamturteil:** ☐ Abnahmekriterium erfüllt ☐ nicht erfüllt – Gründe: …
# Testprotokoll: End-to-End-Test auf dem Raspberry Pi

**AP 8.4 – Integrations- & E2E-Test auf dem Pi** · verantwortlich: Stephanie Jayhooni (SJ) · Mitwirkende: DB, DZ
Stand: 05.12.2026 · Status: Testfälle vorbereitet, Durchführung nach Umsetzung von ADR 0011

Grundlage: [ADR 0011](adr/0011-frontend-backend-zusammenfuehren.md) (Abschnitt „Zu prüfen“), Testkonzept Abschnitt 3 und 8 (US-09, US-11, US-13), Risiken R29 und R30 (`docs/risiken.md`).
Abnahmekriterium laut PSP: **Referenzfall läuft fehlerfrei.**

## Reihenfolge

TC-01 (Speicher) zuerst: Fällt er durch, ist der Weg „Pipeline auf dem Pi“ (ADR 0011, T4) nicht tragfähig, und die übrigen Tests laufen über den Notweg (TC-07).

## Testumgebung (vor dem Test ausfüllen)

| Angabe | Wert |
|---|---|
| Raspberry Pi (Modell, Arbeitsspeicher, OS) | Raspberry Pi 3, 1 GB, … |
| Image / Commit auf `main` | … |
| KI-Arbeitsplatz (GPU, Arbeitsspeicher) | … |
| Modell (`MODELL` in `.env`) | qwen3.5:35b-a3b (laut ADR 0006, nach Beschluss) |
| Artefakte / Daten | Sales und Aktivitätsmonitor, Demo-Daten |
| Durchgeführt von / Datum | … |

## Testfälle aus ADR 0011 („Zu prüfen“)

### TC-01 Speicher im Formular-Container (Risiko R30)
- **Ziel:** Ein Pipeline-Lauf passt zusätzlich zu Streamlit (rund 175 MB) in den Formular-Container (Grenze 300 MB), ohne den Pi zu überlasten.
- **Vorbedingung:** Runner und Formular laufen; prüfen, ob die cgroup-Speichergrenze wirksam ist (`docker stats` zeigt ein Limit).
- **Schritte:** 1. Auf dem Pi `docker stats` in einem zweiten Fenster starten. 2. Im Formular „Dashboard erzeugen“ für Sales drücken. 3. Höchsten Speicherwert des Formular-Containers und `free -m` notieren. 4. Systemprotokoll auf „Out of memory“ prüfen (`dmesg | grep -i oom`).
- **Erwartet:** Lauf endet erfolgreich; Formular-Container bleibt unter 300 MB; kein OOM-Eintrag; Runner bleibt erreichbar.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · gemessen: … MB · Bemerkung: …

### TC-02 Freigabe von Ollama im Tailnet (Risiko R29)
- **Ziel:** Der Pi erreicht Ollama auf dem KI-Arbeitsplatz, andere Ports sind gesperrt.
- **Schritte:** 1. Auf dem Pi: `curl http://<KI-Arbeitsplatz>:11434/api/tags`. 2. Von Dominiks Laptop: einen anderen Port des KI-Arbeitsplatzes testen (z. B. `curl http://<KI-Arbeitsplatz>:8501` oder Port 445). 3. Im Heimnetz von DZ (ohne Tailscale) Port 11434 testen.
- **Erwartet:** 1. liefert die Modellliste. 2. und 3. scheitern (keine Verbindung).
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: … (keine Adressen ins Repo schreiben)

### TC-03 Austausch des Ordners wird im Runner sichtbar
- **Ziel:** Der Runner zeigt ein ersetztes Paket ohne Neustart, wenn `/srv/dashboards` als Ganzes eingebunden ist (ADR 0011, T3/T7).
- **Schritte:** 1. Dashboard im Browser öffnen. 2. Dasselbe Dashboard mit Bestätigung neu erzeugen (geänderte KPI-Formulierung). 3. Browser neu laden.
- **Erwartet:** Neue Fassung wird angezeigt; während des Laufs bleibt die alte Fassung sichtbar, nie ein halbes Paket; alte Fassung liegt unter `<name>.vorher/` (T8).
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: …

### TC-04 Dauer auf dem Pi und Streamlit-Sitzung
- **Ziel:** Schritt 1 und Schritt 4 laufen auf dem Pi 3 in akzeptabler Zeit, und die Sitzung im Formular bleibt während des ganzen Laufs bestehen.
- **Schritte:** 1. Lauf starten, Zeit je Schritt aus der Fortschrittsanzeige bzw. `runs/metrics.jsonl` notieren. 2. Browser-Tab während des Laufs geöffnet lassen.
- **Erwartet:** Gesamtlauf in der Größenordnung von wenigen Minuten (Vergleich: rund eine Minute auf dem KI-Arbeitsplatz); Fortschritt sichtbar; am Ende Erfolgsmeldung oder verständlicher Fehler, keine abgebrochene Sitzung.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Dauer Schritt 1: … s · Schritt 2: … s · Schritt 3: … s · Schritt 4: … s · gesamt: … s

### TC-05 Abhängigkeiten im Pi-Image
- **Ziel:** Das Image mit `ollama`, `httpx`, `python-dotenv` und `sqlglot` baut auf dem Pi ohne Compiler und enthält keine Test- und Entwicklungswerkzeuge.
- **Schritte:** 1. Image auf dem Pi bauen (bzw. Build-Log prüfen). 2. Im Container `pip list` ausführen.
- **Erwartet:** Build ohne Fehler und ohne Compiler-Schritt; `pytest` und `ruff` sind nicht installiert.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Image-Größe: … · Bemerkung: …

## Ergänzende Testfälle

### TC-06 Referenzfall Ende zu Ende (Abnahmekriterium 8.4, US-09, US-11)
- **Schritte:** Formular ausfüllen → CSV hochladen → speichern → „Dashboard erzeugen“ → Dashboard im Runner öffnen → Tab „Über dieses Dashboard“ prüfen.
- **Erwartet:** Alle KPIs zeigen die Referenzwerte (z. B. „Zielerreichung ggü. Vorperiode“ = 1,2281); Doku nennt den Rechner, auf dem das Modell lief, und was übertragen wurde.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: …

### TC-07 KI-Arbeitsplatz nicht erreichbar und Notweg (ADR 0011, T4)
- **Schritte:** 1. Ollama auf dem KI-Arbeitsplatz beenden und im Formular „Dashboard erzeugen“ drücken. 2. Notweg: Artefakt und CSV vom Pi kopieren, auf dem KI-Arbeitsplatz `dashframe-run` starten, Paket per SSH zurück auf den Pi.
- **Erwartet:** 1. verständliche Meldung mit Hinweis, kein halbes Paket, laufendes Dashboard unverändert. 2. Dashboard erscheint im Runner.
- **Ergebnis:** ☐ bestanden ☐ nicht bestanden · Bemerkung: …

## Zusammenfassung

| Testfall | Ergebnis | Folgeaufgabe (Issue) |
|---|---|---|
| TC-01 Speicher | | |
| TC-02 Freigabe | | |
| TC-03 Austausch des Ordners | | |
| TC-04 Dauer | | |
| TC-05 Abhängigkeiten | | |
| TC-06 Referenzfall | | |
| TC-07 Notweg | | |

**Gesamturteil:** ☐ Abnahmekriterium erfüllt ☐ nicht erfüllt – Gründe: …
