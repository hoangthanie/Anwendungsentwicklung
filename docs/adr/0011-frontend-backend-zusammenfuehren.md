# ADR 0011: Frontend und Backend zusammenführen – vom Knopf zum Dashboard auf dem Pi

- **Status:** teilweise entschieden, Rest vorgeschlagen (Beschluss im Jour fixe am 05.12.2026)
- **Datum:** 02.12.2026 · **Verantwortlich:** DZ und DB gemeinsam (ausgearbeitet von DZ) · **PSP:** 7.3, 7.4
- **Lesart:** Jede Teilentscheidung hat eine eigene Statuszeile. **Entschieden** heißt: folgt aus einem beschlossenen oder festgelegten ADR, mit Quelle. **Vorschlag** heißt: begründet, aber erst nach Abstimmung zwischen DZ und DB im Jour fixe gültig. **Zu prüfen** sind Annahmen, die erst ein Test auf dem Pi bestätigt. Nach dem Beschluss ändert sich nur die Statuszeile.

## Kontext
Beide Hälften sind fertig, aber noch nicht verbunden:

- **Backend (DZ):** `pipeline()` erzeugt aus Artefakt und CSV ein vollständiges Paket (`dashboard.json`, `daten.db`, Logo, `README.md`); ein Lauf mit qwen3.5:35b-a3b dauert rund eine Minute (ADR 0006, Probelauf 02.12.). Das Modell läuft über Ollama auf dem KI-Arbeitsplatz; die Adresse ist über `OLLAMA_URL` einstellbar.
- **Frontend (DB):** Auf dem Raspberry Pi 3 (1 GB) laufen aus einem Image zwei Container: Runner (Port 8501) und Eingabeformular (Port 8502), je 300 MB Speichergrenze, zusammen rund 350 MB belegt (Test 28.10.).
  - Das Formular speichert das Artefakt in `/srv/dashboards/artefakte/<name>/`. Die dort hochgeladene CSV nutzt es nur für den Spaltenvorschlag und speichert sie nicht.
  - Der Runner zeigt genau ein Dashboard aus `/srv/dashboards/aktuell/` und lädt neu, sobald sich `dashboard.json` oder `daten.db` ändern.
- **Paketformat:** passt schon. `db_pfad` relativ zur `dashboard.json`, Tab „Über dieses Dashboard“ aus `doku`, Upload-Tab aus `spalten`.
- **Offene Lücke:** Dominiks Pi-README führt die Pipeline als „offenen Punkt, mit David abzustimmen“.

## Übersicht

| Nr. | Teilentscheidung | Status |
|---|---|---|
| T1 | Das Sprachmodell läuft nicht auf dem Pi | entschieden |
| T2 | Der Anwender startet die Pipeline per Knopf im Frontend; Knopf und Terminal nutzen denselben Ablauf | entschieden |
| T3 | Ein laufendes Dashboard wird erst ersetzt, wenn das neue Paket vollständig ist | entschieden |
| T4 | Die Pipeline läuft auf dem Pi, das Modell rechnet über Tailscale auf dem KI-Arbeitsplatz; Notweg von Hand | Vorschlag |
| T5 | Einzige Verbindung zwischen Pi und KI-Arbeitsplatz sind die Anfragen an Ollama | Vorschlag |
| T6 | Das Formular speichert die vollständige CSV mit dem Artefakt | Vorschlag |
| T7 | Ein Runner für alle Dashboards, Auswahl im Runner; Nachtrag zu ADR 0003 | Vorschlag |
| T8 | Neu erzeugen nur nach Bestätigung, der alte Stand wird vorher gesichert | Vorschlag |
| T9 | Netz: Der KI-Arbeitsplatz wird nur mit Port 11434 für Dominiks Tailnet freigegeben | Vorschlag |

## Teilentscheidungen

### T1: Das Sprachmodell läuft nicht auf dem Pi
- **Status:** entschieden (ADR 0001, ADR 0006)
- Ein Pi 3 mit 1 GB kann kein Sprachmodell betreiben; das Modell läuft lokal über Ollama auf dem KI-Arbeitsplatz.

### T2: Start per Knopf, ein Ablauf für Knopf und Terminal
- **Status:** entschieden (ADR 0009; Vorgabe DZ: der Endanwender hat kein Terminal)
- Der Knopf „Dashboard erzeugen“ im Formular ruft `pipeline()` auf, genau wie `dashframe-run`. Fortschritt und Fehler (Schritt, Gründe, Hinweis) zeigt das Formular an.

### T3: Nie ein halbes Paket
- **Status:** entschieden (ADR 0009)
- Das Paket entsteht in einem Arbeitsordner und wird erst nach Erfolg an seinen Platz verschoben.

### T4: Wo die Pipeline läuft
- **Status:** Vorschlag (DZ, 02.12.2026); Entscheidung DZ und DB im Jour fixe
- **Vorschlag:** Die Pipeline läuft auf dem Pi im Formular-Container. Für die Modellaufrufe zeigt `OLLAMA_URL` auf den KI-Arbeitsplatz im Tailnet.
- **Notweg:** Ist der KI-Arbeitsplatz nicht erreichbar, geht es von Hand. Artefakt und CSV vom Pi kopieren, auf dem KI-Arbeitsplatz `dashframe-run` starten, das Paket zurück auf den Pi kopieren (über SSH im Tailnet).
- **Begründung:**
  - Kein zusätzlicher Dienst und keine Dateiübertragung.
  - Artefakt, CSV und Paket bleiben auf dem Pi.
  - Der Notweg funktioniert schon heute.

| Alternative | Vorteile | Nachteile |
|---|---|---|
| **A: Pipeline auf dem Pi, Modell über Tailscale** | kein neuer Dienst, keine Dateiübertragung, Daten bleiben auf dem Pi | Ollama muss im Tailnet erreichbar sein (T9); Speicher im Formular-Container zu prüfen |
| B: Pipeline auf dem KI-Arbeitsplatz, Pi schickt Auftrag und holt Paket ab | Pi bleibt schlank | eigener Dienst auf dem KI-Arbeitsplatz, Dateiübertragung in beide Richtungen, eigene Absicherung |
| C: von Hand | geht sofort | kein Knopf, widerspricht T2 |
| D: kleines Modell auf dem Pi | ganz ohne Netz | widerspricht T1 (ADR 0006: kleine Modelle machen zu viele stille Fehler) |

### T5: Kommunikation zwischen Pi und KI-Arbeitsplatz
- **Status:** Vorschlag (folgt aus T4)
- **Die einzige Verbindung:** Die Pipeline auf dem Pi schickt je Modellaufruf eine Anfrage an Ollama (HTTP, Port 11434) und erhält die Antwort, rund zehn Aufrufe je Dashboard.
- **Was übertragen wird:** Ziel und Zielgruppe, Spaltennamen, KPI-Texte und je Spalte einige Beispielwerte. Nicht übertragen wird die vollständige Datei. Die erzeugte Doku sagt das dem Anwender bereits so (ADR 0009, Nachtrag).
- **Was entfällt:** Es wird kein Docker-Image gebaut oder übertragen (ADR 0003). Es gibt kein `rsync` und keine Orchestrierung; den Ablauf steuert allein `pipeline()`.
- **Neues Paket:** Der Runner zeigt es ohne Neustart an, weil er bei geänderten Dateien neu lädt.

### T6: Die vollständige CSV wird mit dem Artefakt gespeichert
- **Status:** Vorschlag (Umsetzung DB)
- **Vorschlag:** Beim Speichern legt das Formular die hochgeladene CSV als `artefakte/<name>/daten.csv` neben `artefakt.yaml` ab. Der Knopf nutzt diese Datei.
- **Alternative:** Beim Drücken des Knopfs erneut nach der Datei fragen. Das ist ein Schritt mehr für den Anwender, und Artefakt und Daten könnten auseinanderlaufen.

### T7: Ein Runner für alle Dashboards
- **Status:** Vorschlag (DZ und DB); ändert ADR 0003, deshalb Beschluss im Jour fixe
- **Vorschlag:** Jedes Dashboard bekommt einen eigenen Ordner `/srv/dashboards/<name>/`. Ein einziger Runner listet die Ordner auf und lässt den Anwender auswählen. Ein Upload schreibt in die Datenbank des gewählten Dashboards. Der Runner bekommt den übergeordneten Ordner `/srv/dashboards` als Volume.
- **Begründung:**
  - **Knopf ohne Docker:** Ein neues Dashboard erscheint sofort in der Auswahl, niemand muss `docker-compose.yml` ändern oder einen Container starten. Sonst würde T2 nicht eingelöst.
  - **Eine Adresse:** Der Anwender muss sich keine Ports merken (Zielgruppe: KMU ohne IT-Team).
  - **Speicher:** Ein Prozess für alle Dashboards. Je Runner-Container fallen rund 175 MB an; auf dem Pi 3 passen kaum mehr als zwei.
  - **Austausch des Ordners:** Er bleibt sichtbar, weil der übergeordnete Ordner eingebunden ist (siehe Zu prüfen).
- **Nachtrag zu ADR 0003:** ein Image, ein Runner, viele Konfigurationen. Bisher stand dort „mehrere Dashboards = mehrere Container“.

| Alternative | Vorteile | Nachteile |
|---|---|---|
| **Ein Runner mit Auswahl** | Knopf ohne Docker, eine Adresse, wenig Speicher | Code im Runner (Auswahl, Upload je Dashboard) |
| Ein Runner-Container je Dashboard, eigener Port | kein neuer Code, entspricht ADR 0003 | jedes neue Dashboard braucht eine Änderung an Docker; Ports für den Anwender; Speicher auf dem Pi 3 |

### T8: Neu erzeugen und hochgeladene Daten
- **Status:** Vorschlag (Umsetzung DZ in `pipeline()`, Bestätigung im Formular DB)
- **Vorschlag:** Gibt es das Dashboard schon, ersetzt die Pipeline es nur nach ausdrücklicher Bestätigung (heute `ueberschreiben`). Vor dem Ersetzen wird der bisherige Ordner nach `<name>.vorher/` verschoben statt gelöscht. Per Upload ergänzte Zeilen gehen so nicht unbemerkt verloren (US-13).
- **Alternative:** `daten.db` behalten und nur Konfiguration und Doku ersetzen. Das funktioniert nur, solange sich die Spalten nicht ändern, und braucht eine Regel für diesen Fall.

### T9: Netz und Absicherung
- **Status:** Vorschlag (DZ und DB)
- **Ausgangslage:** Der Pi ist in Dominiks Tailnet und dem Tailnet von DZ nur geteilt. Geteilte Geräte stehen bei Tailscale unter Quarantäne: Sie nehmen Verbindungen an, bauen aber selbst keine auf. Der Pi kann den KI-Arbeitsplatz deshalb so nicht erreichen.
- **Vorschlag:**
  1. Der Pi bleibt in Dominiks Tailnet.
  2. DZ teilt nur den KI-Arbeitsplatz mit Dominiks Konto. Eine Zugriffsregel im Tailnet von DZ erlaubt darauf nur Port 11434.
  3. Ollama hört auf dem KI-Arbeitsplatz nur auf dessen Tailscale-Adresse, nicht im Heimnetz.
- **Begründung:**
  - Keiner sieht die übrigen Geräte des anderen.
  - Der geteilte KI-Arbeitsplatz steht im fremden Tailnet ebenfalls unter Quarantäne.
  - Wer den Pi übernimmt, erreicht auf dem KI-Arbeitsplatz nur Ollama, keine Dateien und kein Windows.
- **Restrisiko:** Ollama hat keine Anmeldung. Wer Port 11434 erreicht, kann das Modell nutzen sowie Modelle laden oder löschen. Die Freigabe gilt für alle Geräte unter Dominiks Konto, nicht nur für den Pi; geteilte Geräte lassen sich nicht über Tags eingrenzen. Für ein Projekt im Team vertretbar. Ollama aktuell halten.
- **Ende:** Nach der Präsentation wird die Freigabe zurückgezogen und Ollama wieder an `127.0.0.1` gebunden.
- **Beim Kunden:** Dort gehören KI-Arbeitsplatz und Pi in ein Tailnet oder Netz des Kunden; die Freigabe zwischen zwei privaten Tailnets ist eine Lösung nur für das Projekt.

## Zu prüfen (vor oder beim ersten Test auf dem Pi)
1. **Speicher:** Passt ein Pipeline-Lauf im Formular-Container in 300 MB, zusätzlich zu Streamlit (rund 175 MB)? Die Speichergrenze ist auf dem Pi derzeit ohnehin nicht wirksam (Pi-README, cgroup-Einstellung fehlt).
2. **Freigabe:** Erreicht der Pi Ollama (`curl http://<KI-Arbeitsplatz>:11434/api/tags`), und scheitert ein anderer Port von Dominiks Laptop aus?
3. **Austausch des Ordners:** Sieht der Runner ein ersetztes Paket, wenn `/srv/dashboards` als Ganzes eingebunden ist?
4. **Dauer auf dem Pi:** Wie lange dauern Schritt 1 und Schritt 4 auf dem Pi 3, und bleibt die Streamlit-Sitzung während des ganzen Laufs (rund eine Minute) bestehen?
5. **Abhängigkeiten im Image:** Ins Pi-Image kommen zusätzlich `ollama`, `httpx`, `python-dotenv` und `sqlglot`, ohne Test- und Entwicklungswerkzeuge. Bleibt der Build ohne Compiler möglich?

## Aufteilung (Vorschlag)
| Wer | Was |
|---|---|
| DB | Knopf im Formular mit Fortschritt und Fehleranzeige; CSV beim Speichern ablegen (T6); Runner mit Auswahl (T7); `docker-compose.yml` und `Dockerfile` anpassen (Volume `/srv/dashboards`, Backend-Paket im Image) |
| DZ | Backend ohne Entwicklungswerkzeuge installierbar machen; Sicherung `<name>.vorher/` (T8); Freigabe und Ollama-Bindung (T9); Notweg dokumentieren; Nachtrag zu ADR 0003 |
| SJ | End-to-End-Test auf dem Pi und Testprotokoll (8.4) |

## Konsequenzen
- Der Weg vom Formular zum Dashboard braucht keinen zusätzlichen Dienst und keine Dateiübertragung, nur die Freigabe von Ollama im Tailnet.
- Der KI-Arbeitsplatz muss laufen, wenn jemand den Knopf drückt. Sonst meldet die Pipeline das verständlich (ADR 0009), und es bleibt der Notweg.
- ADR 0003 bekommt einen Nachtrag (T7).
- Umgesetzt wird nach dem Beschluss am 05.12.2026, vor dem Code-Freeze am 15.01.2027.
