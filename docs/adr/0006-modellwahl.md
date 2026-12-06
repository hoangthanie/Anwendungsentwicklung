# ADR 0006: Modellwahl: ohne Denkmodus – Hauptmodell qwen3.5:35b-a3b statt qwen3:8b

- **Status:** angenommen (Jour fixe 05.12.2026) in der Fassung des Nachtrags vom 29.11.2026: Hauptmodell qwen3.5:35b-a3b für alle Schritte, ohne Denkmodus, kein Fallback-Modell
- **Datum:** 08.11.2026, revidiert 29.11.2026 · **Vorgeschlagen von:** DZ · **PSP:** 5.1 (DZ)
- **Revision:** Die Entscheidung vom 08.11. für qwen3:8b wird durch den Nachtrag vom 29.11.2026 (unten) ersetzt. Der ursprüngliche Text bleibt stehen, damit nachvollziehbar ist, warum zuerst anders entschieden wurde. Der Denkmodus bleibt aus.

## Kontext
ADR 0001 legt lokale Inferenz mit Qwen3 über Ollama fest, das konkrete Modell war offen (bisher qwen3:14b). Auf der RTX 4070 Super (12 GB) laufen mehrere Kandidaten. Qwen3-Modelle haben einen Denkmodus, in dem sie vor der Antwort Zwischenschritte ausgeben. Gesucht ist das Modell, das die Pipeline-Aufgaben zuverlässig löst und dabei am wenigsten Tokens und Zeit braucht.

## Betrachtete Alternativen
Gemessen: drei Aufgaben im Stil von Schritt 2 (Gesamtumsatz, Umsatz je Region, nicht beantwortbare Frage) auf synthetischen Verkaufsdaten, je ein Lauf, direkt über die Ollama-API mit JSON-Schema.

| Modell | Denkmodus | Richtig | Ausgabe-Tokens Ø | Laufzeit Ø |
|---|---|---|---|---|
| **qwen3:8b** | **aus** | **3 / 3** | **27** | **0,4 s** |
| qwen3.5:9b | aus | 2 / 3 | 24 | 0,5 s |
| qwen3:14b | aus | 3 / 3 | 29 | 0,9 s |
| qwen2.5-coder:14b | – | 3 / 3 | 35 | 1,0 s |
| qwen3:8b | an | 3 / 3 | 239 | 3,0 s |
| qwen3:14b | an | 3 / 3 | 185 | 5,4 s |
| qwen3.5:9b | an | 3 / 3 | 493 | 8,2 s |

Eingabe bei allen rund 190 Tokens. Laufzeit ohne einmaliges Laden des Modells.

## Entscheidung
Wir wählen **qwen3:8b ohne Denkmodus**, weil es
- alle Aufgaben richtig löst, wie die größeren Modelle,
- am schnellsten ist (gut doppelt so schnell wie qwen3:14b, rund 8-mal so schnell wie mit Denkmodus),
- unter den fehlerfreien Modellen die wenigsten Ausgabe-Tokens erzeugt,
- weniger Grafikspeicher belegt (rund 5 statt rund 9 GB) und so mehr Platz für längere Eingaben lässt.

Der Denkmodus brachte bei keinem Modell einen Genauigkeitsgewinn, kostete aber 6- bis 20-mal so viele Ausgabe-Tokens.

## Konsequenzen
- Die Harness (ADR 0004) sendet `think: false` und setzt eine Ausgabegrenze (`num_predict`). qwen3:8b mit Denkmodus geriet in einem früheren Versuch in eine Endlosschleife.
- Das Modell ist eine Einstellung (`MODELL` in `backend/.env`), kein Code. `backend/.env.example` steht jetzt auf `qwen3:8b`, ein Wechsel braucht keine Codeänderung.
- **Fallback, Bestätigung im Jour fixe offen:** qwen3:14b ohne Denkmodus springt ein, wenn die Antwort von qwen3:8b abgeschnitten oder kein gültiges JSON ist (höchstens ein Fallback-Aufruf). Umgesetzt in `llm.py` über `FALLBACK_MODELL` in `backend/.env`; ein leerer Wert schaltet ihn ab. In der Messung ebenfalls 3 / 3, rund doppelt so langsam.
- Grenze der Messung: Die Aufgaben sind bewusst einfach, einen Qualitätsunterschied zwischen 8b und 14b zeigen sie nicht. Scheitert qwen3:8b an schwierigeren KPIs, messen wir mit dem vorhandenen Skript neu.

## Belege
- Begleitdokument `docs/docs_melanie/Modellwahl_und_Harness.docx`, Abschnitte 1 und 2
- Messskript `backend/tools/messung_modellwahl.py` (Messung vom 08.11.2026, PR #3; Kontext 12.288, Ausgabegrenze 4.096, RTX 4070 Super)

## Nachtrag 29.11.2026: Revision – Hauptmodell qwen3.5:35b-a3b

### Warum die Entscheidung vom 08.11. damals richtig war und jetzt nicht mehr
Am 08.11. lösten alle Kandidaten die drei einfachen Aufgaben fehlerfrei. Bei gleicher Qualität waren Geschwindigkeit, Ausgabe-Tokens und Grafikspeicher die richtigen Kriterien, und dort lag qwen3:8b vorn. Die Grenze stand schon im ADR: Die Aufgaben zeigen keinen Qualitätsunterschied; scheitert qwen3:8b an schwierigeren KPIs, wird neu gemessen.

Genau das ist eingetreten. Seit dem 24.11. wurde Schritt 2 mit schwierigeren KPIs gemessen (Zeitraumvergleiche, Anteile, Ranglisten, nicht berechenbare KPIs): Probeläufe 7–10 und Messungen 1 und 2 (ADR 0008), ein zweites, unabhängiges Testset (Holdout) und der Intent Layer (ADR 0010). Dabei hat sich gezeigt, dass sich die Modelle in der Qualität deutlich unterscheiden. Damit ändert sich die Reihenfolge der Kriterien:

1. **Stille Fehler zuerst.** Ein stiller Fehler ist ein SQL, das alle Prüfungen besteht und trotzdem falsch rechnet. Er landet als falsche Zahl im Dashboard, und der Anwender bemerkt ihn nicht. Das wiegt schwerer als jede Sekunde Laufzeit.
2. **Laufzeit und Tokens danach.** Die Pipeline läuft einmal zur Build-Time, nicht bei jedem Aufruf des Dashboards (ADR 0002). Ob ein Lauf eine oder zwei Minuten dauert, ist für den Anwender unerheblich.
3. **Hardware als Randbedingung,** nicht als Ziel: Das Modell muss auf einem bezahlbaren Arbeitsplatzrechner laufen, nicht auf der kleinstmöglichen Grafikkarte.

### Belege: Schritt 2 über alle Messungen (richtig / falsch / Abbruch)
| Messung | qwen3:8b | qwen3:14b | qwen3.5:35b-a3b |
|---|---|---|---|
| Messung 1, erstes Testset, 15 KPIs (ADR 0008) | 10 / 5 / 0 | 9 / 4 / 2 | 14 / 1 / 0 |
| Messung 2, erstes Testset (ADR 0008) | 11 / 4 / 0 | 14 / 1 / 0 | 14 / 1 / 0 |
| Holdout, 8 KPIs, Schritt 2 (ADR 0010) | 4 / 3 / 1 | 6 / 2 / 0 | 7 / 0 / 1 |
| Intent Layer, erstes Testset, eingefroren (ADR 0010) | 14 / 1 / 0 | 15 / 0 / 0 | 15 / 0 / 0 |
| Intent Layer, Holdout (ADR 0010) | 5 / 3 / 0 | 7 / 1 / 0 | 8 / 0 / 0 |
| **stille Fehler, Summe** | **16** | **8** | **2** |

Keine fälschliche Ablehnung bei allen drei Modellen. Weitere Befunde:
- **Tokens:** qwen3.5:35b-a3b braucht auf dem ersten Testset in jeder Messung die wenigsten Eingabe-Tokens (Messung 2: 11.600 gegenüber 19.155 bei 8b und 20.147 bei 14b), weil es kaum Reparaturversuche braucht.
- **Laufzeit:** Holdout mit Schritt 2: 8b 22 s, 14b 32 s, 35b 43 s für 8 KPIs; mit dem Intent Layer auf dem ersten Testset war 35b schneller als 14b (81 s gegenüber 109 s). Für einen einmaligen Lauf zur Build-Time ist das unerheblich.
- **Technische Fehler:** In allen 461 protokollierten Modellaufrufen der Messungen (alle Modelle) gab es keine abgeschnittene Antwort und kein ungültiges JSON.
- **Zielwerte aus dem Testkonzept** (0 stille Fehler bei einfachen und mittleren KPIs, mindestens 12 von 15 richtig, nicht berechenbare KPI immer abgelehnt): nur qwen3.5:35b-a3b erfüllt sie.
- **Eskalation** an ein größeres Modell fängt stille Fehler nicht ab, weil sie nur greift, wenn alle Versuche an den Prüfungen scheitern (ADR 0008, Messung 1 und 2). Die Qualität bestimmt deshalb das Hauptmodell, nicht das Fallback-Modell.

### Kleine Modelle und sauberes Engineering
Der ursprüngliche Ansatz war: ein kleines Modell, dafür gute Prompts, Prüfungen und Reparaturschleifen. Die Messungen zeigen, wie weit das trägt:
- **Es trägt weit.** Die Prüfschichten (ADR 0008) haben die stillen Fehler auf dem ersten Testset von 12 auf 7 gesenkt. Der Intent Layer (ADR 0010) hat qwen3:14b auf dem ersten Testset auf 15 von 15 gebracht und auf dem Holdout die stillen Fehler halbiert.
- **Es trägt nicht beliebig weit.** qwen3:8b behält in jeder Variante 3 bis 5 stille Fehler. Es sind Verständnisfehler (Zähler und Nenner vertauscht, ungefragter Nenner oder Filter, Ersatzgröße statt Ablehnung), die keine Prüfung ohne Wissen über die Absicht erkennt.
- **Ein stärkeres Modell macht weniger solche Fehler.** qwen3.5:35b-a3b war auf dem Holdout mit und ohne Intent Layer fehlerfrei.

Engineering gleicht also einen Teil der Modellgröße aus, aber nicht ganz. Die Konsequenz ist nicht „größer ist besser“, sondern: das kleinste Modell, das die Aufgabe verlässlich löst. Für Schritt 2 ist das nach den Messungen nicht qwen3:8b.

### Warum qwen3.5:35b-a3b auf der vorhandenen Hardware läuft
qwen3.5:35b-a3b ist ein Mixture-of-Experts-Modell: Von rund 35 Mrd. Parametern rechnen je Token nur rund 3 Mrd. mit. Es braucht rund 24 GB Speicher; was nicht in die 12 GB der Grafikkarte passt, legt Ollama in den Arbeitsspeicher (CPU-Offloading). Deshalb ist es trotz der Größe schnell genug (siehe Laufzeit oben). Voraussetzung beim Kunden: mindestens 32 GB Arbeitsspeicher und eine Grafikkarte mit 12 GB, also ein üblicher KI-fähiger Arbeitsplatzrechner, kein Rechenzentrum.

### Abwägung: Kosten gegen Unabhängigkeit
Gute KI gibt es nicht zum Nulltarif; hier zeigt sich das konkret als besser ausgestatteter Rechner mit mindestens 32 GB Arbeitsspeicher. Dem steht gegenüber, dass Daten und Modell beim Kunden bleiben und keine Abhängigkeit von einem Cloud-Anbieter entsteht (ADR 0001). Für Kunden ohne passenden Rechner sieht das Geschäftsmodell ein vorbereitetes Gerät zum Leasing oder Kauf vor; in Unternehmen werden solche Arbeitsplatzrechner ohnehin oft geleast. Einschätzung: Gemessen an dem, was die Automatisierung an Arbeitszeit einspart, amortisiert sich die Investition voraussichtlich schnell.

### Betrachtete Alternativen
| Alternative | Vorteile | Nachteile |
|---|---|---|
| A: qwen3:8b bleibt (Stand 08.11.) | schnell, 5 GB Grafikspeicher | 16 stille Fehler über alle Messungen, auch mit Intent Layer 3 auf dem Holdout |
| B: qwen3:14b | passt ganz in 12 GB Grafikspeicher; mit Intent Layer stark (15 / 0 auf dem ersten Testset) | mit Schritt 2 wie heute 2 stille Fehler auf dem Holdout; der Intent Layer ist nicht in der Pipeline (ADR 0010) |
| **C: qwen3.5:35b-a3b für alle Schritte** | 2 stille Fehler über alle Messungen, 0 auf dem Holdout; wenigste Tokens; ein Modell für alles | mindestens 32 GB Arbeitsspeicher beim Kunden |
| D: gemischt (35b für Schritt 2, 8b für Darstellung und Doku) | spart bei Schritt 3 und 4 je ein paar Sekunden | Schritt 3 und 4 wurden nie über Modelle verglichen, also eine ungemessene Entscheidung; spart keine Hardware, weil 35b ohnehin laufen muss; zwei Modelle, Modellwechsel in Ollama, Einstellung je Schritt (Code in `run.py`), doppelter Testaufwand |
| E: Ternary Bonsai 2.5 27B (PrismML, erschienen 24.11.2026) | Modell der 27B-Klasse in rund 6 GB; würde ganz in 12 GB Grafikspeicher passen, 32 GB Arbeitsspeicher wären nicht nötig | lässt sich nicht über Ollama ansteuern, nur über eine eigene llama.cpp-Version von PrismML; dafür bräuchte die Harness einen zweiten Weg zum Modell und das Projekt eine dauerhafte Abhängigkeit von dieser Version. Für dieses Projekt deshalb nicht weiter verfolgt und nicht gemessen; für eine Weiterentwicklung interessant, sobald Ollama solche Modelle laden kann |

### Entscheidung (angenommen im Jour fixe 05.12.2026)
1. **Hauptmodell `qwen3.5:35b-a3b` für alle Pipeline-Schritte**, ohne Denkmodus. Nur eine Einstellung (`MODELL`), kein Code.
2. **Kein Fallback-Modell** (`FALLBACK_MODELL` leer): Die Eskalation fängt stille Fehler nicht ab, und technische Fehler (abgeschnitten, ungültiges JSON) kamen in keiner Messung vor. Ein schwächeres Modell hinter einem stärkeren bringt keinen Nutzen.
3. **Kleines Profil** für Rechner mit 12 GB Grafikspeicher und weniger als 32 GB Arbeitsspeicher: `qwen3:14b`. Mit Schritt 2 wie heute solide (Messung 2: 14 von 15), am besten mit dem Intent Layer; dessen Einbau ist nach dem Projekt vorgesehen (ADR 0010, Ausblick).
4. **qwen3:8b nicht mehr für Schritt 2.**

### Konsequenzen
- Umgesetzt nach dem Beschluss: `backend/.env.example` steht auf `MODELL=qwen3.5:35b-a3b` mit leerem `FALLBACK_MODELL`, `backend/README.md` nennt `ollama pull qwen3.5:35b-a3b`. Begründung des Teams für den Verzicht auf ein Fallback-Modell: qwen3.5:35b-a3b hat alle Messungen und den Probelauf auch ohne Fallback und ohne Intent Layer bestanden.
- Offen: Die Zielwerte aus dem Testkonzept (`docs/testkonzept.md`, Abschnitt 7) sollten zusammen mit der Modellwahl beschlossen werden; das ist im Jour fixe am 05.12. nicht geschehen. qwen3.5:35b-a3b erfüllt sie (Messung 2: 14 von 15 richtig, der eine stille Fehler bei einer schweren KPI, Kundenzufriedenheit abgelehnt).
- Mindestausstattung des Pipeline-Rechners (12 GB Grafikspeicher, 32 GB Arbeitsspeicher) ins Begleitdokument und ins Angebot aufnehmen.
- Die ganze Pipeline mit qwen3.5:35b-a3b ist für beide Beispiel-Dashboards erprobt (Probelauf 02.12.2026, unten).

### Probelauf 02.12.2026: ganze Pipeline mit qwen3.5:35b-a3b
Beide Beispiel-Dashboards mit den Artefakten aus `frontend/artefakte/` und den Demo-Daten, Befehl `dashframe-run`, alle vier Schritte:

| Dashboard | KPIs | richtig im ersten Versuch | Reparaturen / Fallback | Tokens rein (alle Schritte) |
|---|---|---|---|---|
| Sales | 4 | 4 | keine | 4.281 |
| Aktivitätsmonitor | 3 | 3 | keine | 3.091 |

- Alle Ergebnisse von Hand gegen die Daten geprüft. „Zielerreichung ggü. Vorperiode“ liefert 1,2281, den Referenzwert. Mit genau dieser Formulierung („im aktuellen Monat geteilt durch die im Vormonat“) war qwen3:8b in den Probeläufen 7–10 gescheitert (ADR 0008); qwen3.5:35b-a3b löst sie im ersten Versuch.
- Schritt 3 (Darstellung) und Schritt 4 (Doku) liefen ohne Fehler, jeweils mit einem Aufruf; die Diagrammarten passen (Balken, Linie, Tabelle, einzelne Zahl).
- Dauer: der erste Aufruf 20,6 s (Modell wird geladen), danach 1,4 bis 8,4 s je Aufruf.
- Dabei gefundene und behobene Fehler: Die Doku nannte das Fallback-Modell fest „größeres Modell“, was bei qwen3.5:35b-a3b als Hauptmodell nicht stimmt (jetzt neutral „ein zweites Modell“); der Hinweis „Ansehen“ von `dashframe-run` war unter PowerShell nicht ausführbar (jetzt je nach Betriebssystem).

### Grenzen
- Kleine Stichprobe: 15 + 8 KPIs, je Variante ein Lauf (temperature 0, reproduzierbar).
- Testsets und Referenzen sind selbst gebaut (Einschränkungen siehe ADR 0010).
- Gemessen wurde vor allem Schritt 2. Für Schritt 3 und 4 gibt es keinen Modellvergleich.
- Gemessen auf einem Rechner (RTX 4070 Super mit 12 GB, 64 GB Arbeitsspeicher). Mit genau 32 GB Arbeitsspeicher ist das Modell nicht gemessen.
