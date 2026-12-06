# ADR 0010: Intent Layer für Schritt 2 – Prototyp gemessen, vorerst nicht in die Pipeline

- **Status:** angenommen (Jour fixe 05.12.2026): Der Intent Layer bleibt als Prototyp im Repository und wird für die Präsentation nicht eingebunden
- **Datum:** 29.11.2026 · **Vorgeschlagen von:** DZ · **PSP:** 8.3 (DZ)

## Kontext
Nach den Prüfschichten aus ADR 0008 waren die verbliebenen stillen Fehler (geprüftes SQL, falsches Ergebnis) keine SQL-Fehler, sondern Verständnisfehler: Zähler und Nenner vertauscht, Quartal als Monat oder Woche gerechnet, ein Einzelwert als Verlauf geliefert (ADR 0008, Nachtrag Messung 2). Solche Fehler kann eine Prüfung am SQL kaum erkennen, weil das SQL gültig ist und ein plausibles Ergebnis liefert.

Idee des Intent Layers: Das Modell schreibt kein SQL mehr, sondern beschreibt die KPI in einer festen Struktur (was wird gerechnet, worüber, in welchem Zeitraum, wie aufgeteilt). Der Code prüft die Struktur gegen die Daten und baut daraus das SQL. Die Struktur ist für Menschen lesbar (Klartext) und damit später im Frontend bestätigbar.

Rahmen aus dem Mittelweg vom 27.11.2026: Prototyp nur im Backend, ohne Mehraufwand fürs Frontend; Einbau in die Pipeline nur bei klar gemessenem Nutzen; Timebox bis zum Jour fixe am 05.12.2026.

## Betrachtete Alternativen
| Alternative | Vorteile | Nachteile |
|---|---|---|
| A: nur Schritt 2 mit Prüfschichten (Stand ADR 0008) | vorhanden, gemessen | Verständnisfehler bleiben unentdeckt |
| B: LLM-as-a-judge (zweites Modell prüft das SQL) | kein neues Format | prüft mit denselben Schwächen, kostet einen Aufruf je KPI, nicht deterministisch |
| **C: Intent Layer (Struktur vom Modell, SQL vom Code)** | Verständnis wird prüfbar und lesbar; SQL-Bau einmal richtig für alle KPIs | Schema begrenzt, was ausdrückbar ist; mehr Aufrufe bei Reparaturen |
| D: größeres Modell (MoE, qwen3.5:35b-a3b) | gemessen gut (ADR 0008) | braucht ≥ 32 GB RAM beim Kunden; Modellwahl ist eigene Entscheidung im Jour fixe |

C und D schließen sich nicht aus; gemessen wurde C mit drei Modellen.

## Umsetzung des Prototyps
Code in `backend/src/pipeline/intent.py`, nicht in `run.py` eingebunden. Ablauf je KPI:
1. **Extraktion:** Das Modell liefert JSON nach einem festen Schema (Ollama erzwingt die Form über `format`). Felder: `form` (einzelwert, je_gruppe, verlauf, rangliste, nicht_berechenbar), `zaehler` und optional `nenner` (Funktion, Spalte, Filter, Zeitraum), `prozent`, `gruppierung`, `rangliste`, `zeitspalte`.
2. **Prüfung gegen die Daten:** Spalten vorhanden; Summe und Durchschnitt nur auf Zahlen; Zeitraum nur mit Datumsspalte; Filterwerte kommen in den Daten vor (sonst nennt die Meldung die vorhandenen Werte); jede Spalte aus der Beschreibung (Backticks) kommt in der Struktur vor; ein Anteil hat den Teil im Zähler (nicht vertauscht); Prozent nur, wenn die KPI es verlangt. Alles, was ins SQL eingesetzt wird, prüft der Code streng selbst. Bei einem Fehler geht die Meldung an das Modell zurück, höchstens 3 Versuche.
3. **Klartext:** Eine Vorlage beschreibt die Struktur in einem Satz, z. B. „Eine Zahl: Summe von umsatz im jüngsten Monat (laut datum), geteilt durch Summe von umsatz im Monat davor (laut datum).“
4. **SQL:** Der Code baut das SQL je Form. Zeiträume beziehen sich auf den jüngsten Wert der Datumsspalte, Quartale sind Kalenderquartale. Danach laufen alle Prüfschichten von Schritt 2.
5. **Übergabe:** Wählt das Modell `nicht_berechenbar` oder liegt nach 3 Versuchen keine gültige Struktur vor, übernimmt Schritt 2 wie heute.

Bewusst nicht ausdrückbar: ein Nenner über alle Zeilen bei einem Wert je Gruppe („Anteil je Gruppe“), weil sich der Nenner immer auf dieselbe Gruppe wie der Zähler bezieht. Solche KPIs gehen an Schritt 2.

Die Prüfungen sind auf keinen Datensatz zugeschnitten: Sie arbeiten nur mit dem Artefakt (Spalten, Typen, Datumsspalten), dem KPI-Text und den Werten in der Datenbank. Einzige Sprachabhängigkeit sind die Suchwörter für Prozent (`PROZENT_WOERTER`: „prozent“, „%“), die für eine englische Oberfläche ergänzt werden müssten.

## Methodik: Vorregistrierung und zweites Testset
Damit der Prototyp nicht nur auf die 15 KPIs passt, an denen er entwickelt wurde, gab es ein zweites, unabhängiges Testset (Holdout, `backend/tools/testset_holdout.py`): 8 KPIs, davon 6 auf dem neuen Datensatz Support-Tickets (mit einer Ja/Nein-Spalte), eine außerhalb des Schemas („Anteil je Kanal“) und eine nicht berechenbare („Reisekosten je Person“).

Reihenfolge laut den Commits auf dem Branch `feature/intent-prototyp`:
1. 28.11., 22:07 – Commit „Zweites Testset (Holdout) mit Vorregistrierung“: KPIs, Referenzen, Daten, eingefrorenes Schema, Varianten, Hauptkennzahl und Entscheidungsregel, bevor ein Modell das Testset sah und bevor Code für den Intent Layer existierte.
2. 28.11.–29.11. – Entwicklung des Intent Layers ausschließlich mit dem ersten Testset (drei Iterationen, siehe Belege).
3. 29.11., 00:41:12 – Commit „Intent Layer (Prototyp) und Messvariante intent – eingefroren vor dem Holdout“.
4. 29.11., ab 00:41:27 – sechs Holdout-Läufe, jeder genau einmal, ohne Neustart.

Hinweis: Die Commits wurden erst nach den Messungen auf GitHub übertragen (29.11., nach 01:13). Die Reihenfolge belegen deshalb die Zeitstempel der lokalen Commits, nicht der Zeitpunkt des Pushs. Diese Zeitstempel setzt der eigene Rechner; sie sind also kein unabhängiger Beleg (siehe Grenzen).

Entscheidungsregel (vorab festgelegt): Der Intent Layer gilt als Gewinn, wenn er auf dem Holdout die stillen Fehler gegenüber Schritt 2 wie heute mit demselben Modell mindestens halbiert und dabei höchstens eine KPI mehr abbricht oder fälschlich ablehnt.

## Belege

### Entwicklung auf dem ersten Testset (15 KPIs, richtig / falsch, Tokens rein)
| Modell | Schritt 2 (Messung 2, ADR 0008) | Intent, Iteration 1 | Iteration 2 | Iteration 3 (eingefroren) |
|---|---|---|---|---|
| qwen3:8b | 11 / 4 · 19.155 | 12 / 3 · 26.079 | 11 / 4 · 20.102 | **14 / 1** · 23.817 |
| qwen3:14b | 14 / 1 · 20.147 | 13 / 2 · 31.038 | 13 / 2 · 17.689 | **15 / 0** · 20.193 |
| qwen3.5:35b-a3b | 14 / 1 · 11.600 | 15 / 0 · 13.177 | 15 / 0 · 13.987 | **15 / 0** · 13.987 |

Kein Abbruch, keine fälschliche Ablehnung in allen Läufen. Änderungen je Iteration, jeweils aus dem Protokoll des ersten Testsets abgeleitet:
- nach Iteration 1: Spaltennamen ohne Backticks (14b übernahm sie aus der Beschreibung und scheiterte dreimal an derselben Meldung); Prüfung „Spalte aus der Beschreibung fehlt in der Struktur“ mit einer Meldung in den Begriffen der Struktur (8b verstand die Meldung über das SQL nicht); Prüfung auf vertauschten Zähler und Nenner; genauere Meldungen; Prompt-Hinweis zu Prozent.
- nach Iteration 2: Der Prompt-Hinweis wirkte nicht (8b und 14b gaben Verhältnisse weiter als Prozent aus, 122,8 statt 1,228). Deshalb Prüfung „Prozent nur, wenn die KPI es verlangt“. Nachgespielt an den protokollierten Strukturen: alle 8 falschen Prozent-Strukturen abgelehnt, keine richtige.
- Verbliebener Fehler: 8b ergänzt bei „Häufigste Aktionen“ ungefragt einen Nenner (verschiedene Werte geteilt durch Zeilen). Ohne Kenntnis der Absicht ist das nicht prüfbar.

### Holdout (8 KPIs, je ein Lauf)
| Modell | Schritt 2 wie heute: richtig / falsch / Abbruch | Intent Layer: richtig / falsch / Abbruch | Tokens rein (Schritt 2 → Intent) |
|---|---|---|---|
| qwen3:8b | 4 / 3 / 1 | 5 / 3 / 0 | 10.445 → 17.719 |
| qwen3:14b | 6 / 2 / 0 | 7 / 1 / 0 | 9.041 → 15.321 |
| qwen3.5:35b-a3b | 7 / 0 / 1 | **8 / 0 / 0** | 10.393 → 10.836 |

Keine fälschliche Ablehnung in allen sechs Läufen.

Auswertung nach der Regel, je Modell:
- **qwen3:8b: kein Gewinn.** Stille Fehler 3 → 3.
- **qwen3:14b: Gewinn.** Stille Fehler 2 → 1, kein zusätzlicher Abbruch.
- **qwen3.5:35b-a3b: nach der Regel nicht entscheidbar.** Schritt 2 hatte schon 0 stille Fehler; formal ist die Regel erfüllt, aussagekräftig ist das nicht. Der Unterschied liegt bei den Abbrüchen (1 → 0) und damit 7 → 8 richtig.
- Über alle drei Modelle: stille Fehler 5 → 4, also nicht halbiert. Ein Gesamturteil „Gewinn“ lässt sich daraus nicht ableiten.

Lücke der Vorregistrierung: Sie legte weder fest, was bei 0 stillen Fehlern gilt, noch wie die Ergebnisse der drei Modelle zu einem Gesamturteil zusammengefasst werden. Diese Lücke wird hier offen benannt und nicht nachträglich ausgelegt.

### Befunde aus dem Protokoll des Holdouts
1. **Reisekosten:** Alle drei Modelle erkannten im Intent Layer richtig „nicht berechenbar“. Wie vorgesehen entschied danach Schritt 2 neu und rechnete bei 8b und 14b einen Ersatz (`SUM(dauer_min)` bzw. `SUM(dauer_min) * 0.5`). Damit stammen 2 der 4 stillen Fehler des Intent Layers aus Schritt 2. Im ersten Testset war das nicht sichtbar, weil Schritt 2 dort (Kundenzufriedenheit) immer richtig ablehnte.
2. **Anteil je Kanal:** Alle drei Modelle zwangen die KPI in die Struktur; die Selbstdivisions-Prüfung lehnte dreimal ab, danach rechnete Schritt 2 richtig. Die Übergabe funktioniert, kostet aber 4 Aufrufe.
3. **Umsatz der letzten vier Monate:** Schritt 2 brach mit 8b und 35b ab; im Intent Layer lösten 8b (nach einer Korrektur durch die Prozent-Prüfung) und 35b die KPI selbst, bei 14b übernahm Schritt 2, ebenfalls richtig.
4. **Ticketaufkommen ggü. Vormonat:** Schritt 2 rechnete mit 8b vertauscht und mit 14b einen falschen Zeitraum. Im Intent Layer waren 14b und 35b beim ersten Versuch richtig.
5. **Prozent-Prüfung:** griff auf dem Holdout viermal (je zweimal bei 8b und 14b) und wirkt damit auch auf neuen KPIs.
6. **qwen3:8b** ergänzt ungefragt einen Nenner („Durchschnitt geteilt durch Anzahl“), wie schon im ersten Testset. Das ist ein Muster des Modells, keine Prüfung kann es ohne Kenntnis der Absicht erkennen.
7. **Tokens:** Bei 8b und 14b kostet der Intent Layer auf dem Holdout rund 70 % mehr, vor allem durch Übergaben an Schritt 2. Bei 35b ist der Unterschied gering.

## Entscheidung (angenommen im Jour fixe 05.12.2026)
Der Intent Layer bleibt **Prototyp im Backend und wird vor dem Code-Freeze am 15.01.2027 nicht in `run.py` eingebunden.**

Begründung:
- Ein klar gemessener Nutzen nach der vorab festgelegten Regel liegt nur für qwen3:14b vor, für qwen3:8b nicht, für qwen3.5:35b-a3b ist er nach der Regel nicht entscheidbar. Das erfüllt die Bedingung des Mittelwegs („Einbau nur bei klar gemessenem Nutzen“) nicht.
- Für das jetzt vorgeschlagene Hauptmodell qwen3.5:35b-a3b (ADR 0006, Nachtrag 29.11.2026) hat Schritt 2 wie heute auf dem Holdout schon 0 stille Fehler; der Intent Layer verbessert dort nur die Abbrüche (1 → 0).
- Sein größter Vorteil, der lesbare Klartext, entfaltet sich erst mit einem Bestätigungsschritt im Frontend. Der würde Mehraufwand für das Frontend bedeuten, den der Mittelweg ausschließt.
- Die Timebox endet am Jour fixe; danach haben PSP 7.3 und 7.4 Vorrang.

Beschluss im Jour fixe am 05.12.2026: Das Team hat qwen3.5:35b-a3b als Hauptmodell gewählt (ADR 0006). Damit bringt der Intent Layer für die Präsentation keinen Mehrwert, weil das Modell auch ohne ihn alle Messungen und den Probelauf bestanden hat. Er bleibt als Prototyp im Repository; der Ausblick unten gilt weiter.

## Konsequenzen
- Code in `backend/src/pipeline/intent.py`, Tests in `backend/tests/test_intent.py`; Messung über `python tools/messung_sql.py --variante intent` (Spalten `weg` und `klartext` in der CSV).
- Die Pipeline bleibt unverändert; Schritt 2 mit den Prüfschichten aus ADR 0008 bleibt der Weg zum SQL.
- Das Holdout ist verbraucht: Jede weitere Änderung am Intent Layer braucht für einen unabhängigen Beleg ein neues Testset.

## Ausblick (nach Projektende)
- **Bestätigungsschritt im Frontend:** Der Anwender sieht je KPI den Klartext („Eine Zahl: Summe von umsatz im jüngsten Monat, geteilt durch …“) und bestätigt oder korrigiert ihn, bevor das Dashboard gebaut wird. Damit würden auch Fehler sichtbar, die keine Prüfung erkennt (z. B. der ungefragte Nenner von 8b).
- **Ablehnung des Intent Layers gelten lassen:** Wählt das Modell begründet `nicht_berechenbar`, sollte das gelten, statt dass Schritt 2 neu entscheidet (Befund 1). Diese Änderung ist aus dem Holdout abgeleitet und deshalb erst an einem dritten, neuen Testset zu belegen.
- Weitere Pipelines (z. B. Angebotserstellung) können dasselbe Muster nutzen: Struktur vom Modell, Prüfung und Ergebnis vom Code.

## Grenzen der Aussage
- Kleine Stichprobe: 15 + 8 KPIs, je Variante ein Lauf (temperature 0, reproduzierbar, aber ohne Streuung über Formulierungen).
- Testsets, Referenzen und Intent Layer stammen vom selben Entwickler. Gegenmaßnahmen: Vorregistrierung vor dem Intent-Code, neuer Datensatz, Formulierungen in Anwendersprache und bewusst anders als im ersten Testset, Entwicklung nur am ersten Testset. Die verbleibende Unschärfe: Der Entwickler kannte beim Bau des Intent Layers die Holdout-KPIs. Abweichungen vom ursprünglichen Plan stehen in der Vorregistrierung (Punkt 7 im Modulkopf von `backend/tools/testset_holdout.py`).
- Die Prozent-Prüfung hängt an deutschen Suchwörtern.
- Die Reihenfolge von Vorregistrierung, Einfrieren und Messung ist nur durch die lokalen Commit-Zeitstempel belegt, weil die Commits erst nach den Messungen gepusht wurden. Für künftige Vorregistrierungen: vor der ersten Messung pushen, dann trägt GitHub einen unabhängigen Zeitpunkt.
