"""Zweites, unabhängiges Testset (Holdout) für Schritt 2 – mit Vorregistrierung der Auswertung.

Warum: Die Prüfschichten aus ADR 0008 wurden auf dem ersten Testset (tools/testset_sql.py) gefunden und dort auch
nachgemessen. Ob sie und ein späterer Intent Layer allgemein helfen oder nur zu diesen 15 KPIs passen, zeigt erst ein
Testset, an dem nichts angepasst wurde.

VORREGISTRIERUNG (festgelegt am 28.11.2026, bevor ein Modell dieses Testset gesehen hat und bevor Code für den Intent
Layer existiert; die Git-Historie belegt die Reihenfolge)

1. Regeln
   - KPI-Texte, Referenzen, Daten und Schwierigkeitsgrade werden nach dem ersten Messlauf nicht mehr geändert.
   - Auch Prompt, Prüfschichten und Intent Layer werden nicht anhand der Ergebnisse auf diesem Testset angepasst.
     Entwickelt und verbessert wird ausschließlich mit dem ersten Testset.
   - Jede Variante läuft genau einmal (temperature 0, reproduzierbar). Alle Ergebnisse werden vollständig berichtet
     (ADR 0010), auch ungünstige.
2. Varianten: Schritt 2 wie heute mit qwen3:8b, qwen3:14b, qwen3.5:35b-a3b; Intent Layer mit denselben drei Modellen.
3. Hauptkennzahl: stille Fehler (Ergebnis "falsch": geprüftes SQL mit falschem Ergebnis). Daneben richtig, Abbruch,
   fälschlich abgelehnt, Tokens, Dauer.
4. Entscheidungsregel: Der Intent Layer gilt als Gewinn, wenn er auf diesem Testset die stillen Fehler gegenüber
   Schritt 2 wie heute mit demselben Modell mindestens halbiert und dabei höchstens eine KPI mehr abbricht oder
   fälschlich ablehnt.
5. Eingefrorenes Intent-Schema (so beschrieben am 28.11.2026; wird nicht für einzelne KPIs dieses Testsets erweitert):
   - form: einzelwert, je_gruppe, verlauf, rangliste, nicht_berechenbar (mit Begründung)
   - zaehler: Funktion (summe, anzahl, durchschnitt, minimum, maximum, anzahl_verschieden), Spalte, Filter
     (Spalte, Vergleich, Wert), Zeitraum (alle, jüngster Monat, Monat davor, jüngstes Quartal, Quartal davor,
     letzte n Monate, die n Monate davor)
   - nenner: optional, gleich aufgebaut, bezieht sich auf dieselbe Gruppe wie der Zähler; dazu prozent ja/nein
   - gruppierung: eine Spalte oder eine Zeiteinheit (Monat, Quartal, Jahr); rangliste: Anzahl und Richtung
   Was nicht hineinpasst, geht an Schritt 2 wie heute. Absehbar betrifft das hier "Anteil je Kanal": Der Nenner
   bezieht sich auf alle Tickets, nicht auf die Gruppe. Das ist beabsichtigt und wird so berichtet.
6. Bekannte Einschränkung: KPI-Texte und Intent Layer stammen vom selben Entwickler. Gegenmaßnahmen: Die Texte sind
   in Anwendersprache und bewusst anders formuliert als im ersten Testset ("im Schnitt", "pro", "letzter Monat",
   "Verhältnis", "die größte zuerst"), sie wurden vor dem Intent-Code geschrieben, und der Datensatz "tickets" ist neu
   (u. a. eine Ja/Nein-Spalte, die im ersten Testset fehlt).

7. Abweichungen vom Plan vom 28.11.2026, entschieden vor jeder Messung und nur aus Gründen der Messbarkeit:
   - Als Fall außerhalb des Schemas war "durchschnittlicher Monatsumsatz" geplant. Er ist in den Sales-Testdaten aber
     doch darstellbar (ein Datum je Monat), deshalb übernimmt "Anteil je Kanal" diese Rolle.
   - Der Zeitraumvergleich im Sales-Datensatz nutzt vier statt zwei Monate: Bei zwei Monaten liegt das richtige
     Ergebnis (1,005) so nah an 1, dass ein falsch gebautes SQL nicht auffiele.
   - Die Beschreibung der Spalte "geloest" nennt bewusst keine Werte ("ja/nein"). Die Beispielwerte im Prompt zeigen,
     was gespeichert ist (0/1); ein Hinweis auf "ja" hätte Schritt 2 wie heute eine Falle gestellt, die der Intent
     Layer mit seinem Wertabgleich umgeht – also einen Vorteil für die eigene Lösung.

Referenzen gelten nur für die Testdaten aus tools/testdaten.py (Sales: Januar–Dezember 2026, Tickets: Januar–September
2026). Tests stellen sicher, dass jede Referenz alle Prüfschichten besteht und dass typische Fehler auffallen würden:
Bei Zeitraumvergleichen liegt das richtige Ergebnis weit genug von 1, vom Kehrwert und von Nachbar-Zeiträumen entfernt.
"""

from __future__ import annotations

from testset_sql import Fall

HOLDOUT: list[Fall] = [
    Fall(
        "tickets", "Tickets je Kanal", "Wie viele Tickets sind pro `kanal` eingegangen?",
        "SELECT kanal, COUNT(*) FROM tickets GROUP BY kanal",
    ),
    Fall(
        "tickets", "Bearbeitungszeit je Kategorie",
        "Wie lange hat die Bearbeitung (`bearbeitungszeit_h`) im Schnitt gedauert, aufgeteilt nach `kategorie`?",
        "SELECT kategorie, AVG(bearbeitungszeit_h) FROM tickets GROUP BY kategorie",
    ),
    Fall(
        "tickets", "Lösungsquote", "Welcher Anteil aller Tickets wurde gelöst (`geloest`)? Bitte in Prozent.",
        "SELECT 100.0 * SUM(geloest) / COUNT(*) FROM tickets",
        schwierigkeit="mittel",
    ),
    Fall(
        "tickets", "Kategorien mit den meisten offenen Tickets",
        "Welche drei `kategorie`-Werte haben die meisten Tickets, die noch nicht gelöst sind (`geloest`)? "
        "Die größte zuerst.",
        "SELECT kategorie, COUNT(*) AS n FROM tickets WHERE geloest = 0 GROUP BY kategorie ORDER BY n DESC LIMIT 3",
        reihenfolge=True,
        schwierigkeit="mittel",
    ),
    Fall(
        "tickets", "Anteil je Kanal", "Wie viel Prozent aller Tickets kommen über den jeweiligen `kanal`?",
        "SELECT kanal, 100.0 * COUNT(*) / (SELECT COUNT(*) FROM tickets) FROM tickets GROUP BY kanal",
        schwierigkeit="mittel",
    ),
    Fall(
        "tickets", "Ticketaufkommen ggü. Vormonat",
        "Wie viele Tickets kamen im letzten Monat (`eingang`) im Vergleich zum vorletzten Monat? "
        "Bitte als Verhältnis, also eine einzige Zahl.",
        "SELECT 1.0 * SUM(strftime('%Y-%m', eingang) = '2026-09') / SUM(strftime('%Y-%m', eingang) = '2026-08')"
        " FROM tickets",
        schwierigkeit="schwer",
    ),
    Fall(
        "sales", "Umsatz der letzten vier Monate",
        "Wie verhält sich der `umsatz` der letzten vier Monate (`datum`) zum Umsatz der vier Monate davor? "
        "Eine Zahl.",
        "SELECT SUM(CASE WHEN strftime('%m', datum) >= '09' THEN umsatz END)"
        " / SUM(CASE WHEN strftime('%m', datum) BETWEEN '05' AND '08' THEN umsatz END) FROM absatz",
        schwierigkeit="schwer",
    ),
    Fall(
        "aktivitaet", "Reisekosten je Person", "Wie hoch waren die Reisekosten pro `person`?",
        None,  # keine Spalte für Kosten: begründet ablehnen
        schwierigkeit="mittel",
    ),
]
