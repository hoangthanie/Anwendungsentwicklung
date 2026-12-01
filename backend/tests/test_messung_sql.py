"""Tests für das Messwerkzeug (tools/messung_sql.py) und sein Testset.

Wichtigster Test: Jede Referenz-Abfrage besteht alle Prüfschichten aus Schritt 2. Damit ist belegt, dass die
Prüfungen richtige Antworten nicht fälschlich ablehnen, und dass das Testset zu den Testdaten passt.
"""

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import messung_sql
import testdaten
from testset_holdout import HOLDOUT
from testset_sql import TESTSET

from pipeline.harness.validators import fuehre_aus


class ReferenzLLM:
    """Antwortet je KPI mit der Referenz-Abfrage aus dem Testset, bei nicht berechenbaren KPIs mit einer Ablehnung."""

    modell, fallback_modell, lauf = "referenz", None, "test"

    def antworte(self, prompt, schritt, json_schema=None, versuch=1, modell=None):
        name = re.search(r"^KPI: (.+)$", prompt, re.MULTILINE).group(1)
        fall = next(f for f in TESTSET + HOLDOUT if f.name == name)
        if fall.referenz is None:
            return json.dumps({"sql": "", "ablehnung": "Dafür gibt es keine Spalte"})
        return json.dumps({"sql": fall.referenz, "ablehnung": ""})


def test_referenzen_bestehen_alle_pruefschichten_und_gelten_als_richtig(tmp_path):
    ergebnisse = messung_sql.messe(ReferenzLLM(), TESTSET, tmp_path, protokoll=tmp_path / "p.jsonl", ausgabe=lambda t: None)

    assert {e["kpi"]: e["ergebnis"] for e in ergebnisse} == {f.name: "richtig" for f in TESTSET}


def test_testdaten_passen_zu_den_erwarteten_werten(tmp_path):
    messung_sql.messe(ReferenzLLM(), TESTSET, tmp_path, protokoll=tmp_path / "p.jsonl", ausgabe=lambda t: None)
    ziel = next(f for f in TESTSET if f.name == "Zielerreichung ggü. Vorperiode")
    rangliste = next(f for f in TESTSET if f.name == "Häufigste Aktionen")

    assert fuehre_aus(ziel.referenz, tmp_path / "sales.db")[1][0][0] == pytest.approx(1.2281, abs=1e-4)  # wie Probelauf 12
    anzahlen = [n for _, n in fuehre_aus(rangliste.referenz, tmp_path / "aktivitaet.db")[1]]
    assert len(set(anzahlen)) == len(anzahlen)  # keine Gleichstände, die Rangliste ist eindeutig


def test_testdaten_sind_reproduzierbar():
    assert testdaten.sales_zeilen() == testdaten.sales_zeilen()
    assert len(testdaten.sales_zeilen()) == 192 and len(testdaten.aktivitaet_zeilen()) == 495
    assert testdaten.tickets_zeilen() == testdaten.tickets_zeilen() and len(testdaten.tickets_zeilen()) == 301


@pytest.mark.parametrize(
    ("ist", "soll", "reihenfolge", "gleich"),
    [
        ([("Nord", 10.0), ("Süd", 5.0)], [("Süd", 5.0), ("Nord", 10.0)], False, True),  # Reihenfolge egal
        ([("Nord", 10.0), ("Süd", 5.0)], [("Süd", 5.0), ("Nord", 10.0)], True, False),  # Reihenfolge zählt
        ([(1.23,)], [(1.2281,)], False, True),  # auf zwei Stellen gerundet
        ([(11.19,)], [(1.2281,)], False, False),  # Probelauf 8
        ([(100863.0, 1.23)], [(1.2281,)], False, False),  # zusätzliche Spalte
        ([], [(1.0,)], False, False),
    ],
)
def test_vergleich(ist, soll, reihenfolge, gleich):
    assert messung_sql.vergleiche(ist, soll, reihenfolge) is gleich


def test_zusammenfassung_zaehlt_je_schwierigkeit():
    ergebnisse = [
        {"ergebnis": "richtig", "schwierigkeit": "einfach", "tokens_in": 800, "tokens_out": 40, "dauer_s": 1.0},
        {"ergebnis": "falsch", "schwierigkeit": "schwer", "tokens_in": 900, "tokens_out": 90, "dauer_s": 2.0},
    ]

    text = messung_sql.zusammenfassung(ergebnisse)

    assert text.startswith("1 von 2 richtig (einfach 1/1, schwer 0/1); falsch 1")
    assert "Tokens 1.700 rein / 130 raus" in text



# --- Zweites, unabhängiges Testset (Holdout) ---------------------------------------------------------------------


def test_holdout_referenzen_bestehen_alle_pruefschichten(tmp_path):
    ergebnisse = messung_sql.messe(ReferenzLLM(), HOLDOUT, tmp_path, protokoll=tmp_path / "p.jsonl", ausgabe=lambda t: None)

    assert {e["kpi"]: e["ergebnis"] for e in ergebnisse} == {f.name: "richtig" for f in HOLDOUT}


def test_holdout_ist_vom_ersten_testset_getrennt():
    assert not {f.name for f in HOLDOUT} & {f.name for f in TESTSET}
    assert not {f.beschreibung for f in HOLDOUT} & {f.beschreibung for f in TESTSET}
    assert len(HOLDOUT) == 8 and sum(f.referenz is None for f in HOLDOUT) == 1


def test_holdout_daten_passen_zu_den_erwarteten_werten(tmp_path):
    messung_sql.messe(ReferenzLLM(), HOLDOUT, tmp_path, protokoll=tmp_path / "p.jsonl", ausgabe=lambda t: None)
    faelle = {f.name: f for f in HOLDOUT}
    db = tmp_path / "tickets.db"

    offen = [n for _, n in fuehre_aus(faelle["Kategorien mit den meisten offenen Tickets"].referenz, db)[1]]
    alle_offen = [n for _, n in fuehre_aus("SELECT kategorie, COUNT(*) FROM tickets WHERE geloest = 0 GROUP BY kategorie", db)[1]]
    assert offen == sorted(offen, reverse=True) and len(set(alle_offen)) == len(alle_offen)  # Rangliste eindeutig
    verhaeltnis = fuehre_aus(faelle["Ticketaufkommen ggü. Vormonat"].referenz, db)[1][0][0]
    assert verhaeltnis == pytest.approx(28 / 31)
    for falsch in (1, 31 / 28):  # gleich oder vertauscht: als falsch erkennbar
        assert not messung_sql.vergleiche([(falsch,)], [(verhaeltnis,)])
    anteile = [w for _, w in fuehre_aus(faelle["Anteil je Kanal"].referenz, db)[1]]
    assert sum(anteile) == pytest.approx(100)

    sales = tmp_path / "sales.db"
    vier = fuehre_aus(faelle["Umsatz der letzten vier Monate"].referenz, sales)[1][0][0]

    def fenster(n):  # Umsatz der letzten n Monate geteilt durch die n Monate davor
        monate = [w for _, w in fuehre_aus("SELECT strftime('%m', datum) AS m, SUM(umsatz) FROM absatz GROUP BY m ORDER BY m", sales)[1]]
        return sum(monate[12 - n:]) / sum(monate[12 - 2 * n:12 - n])

    assert vier == pytest.approx(fenster(4))
    for falsch in (1, 1 / vier, fenster(3), fenster(6)):  # gleich, Kehrwert, Quartal, Halbjahr: alle als falsch erkennbar
        assert not messung_sql.vergleiche([(falsch,)], [(vier,)])


def test_artefakt_fuer_messmaterial_liegt_im_backend():
    assert messung_sql.artefakt_pfad("tickets").parts[-4:] == ("tools", "testset", "tickets", "artefakt.yaml")
    assert messung_sql.artefakt_pfad("sales").parts[-4:] == ("frontend", "artefakte", "sales", "artefakt.yaml")



def test_aeltere_csv_bekommt_die_neuen_spalten_ohne_datenverlust(tmp_path):
    ziel = tmp_path / "messung.csv"
    ziel.write_text("zeit;lauf;modell;kpi;ergebnis\n2026-11-28T10:00:00;l1;qwen3:8b;Umsatz nach Region;richtig\n", encoding="utf-8")
    neu = dict.fromkeys(messung_sql.SPALTEN_CSV, "") | {"kpi": "Lösungsquote", "variante": "intent", "weg": "intent"}

    messung_sql.speichere([neu], ziel)

    import csv
    with ziel.open(encoding="utf-8", newline="") as datei:
        zeilen = list(csv.DictReader(datei, delimiter=";"))
    assert list(zeilen[0]) == messung_sql.SPALTEN_CSV
    assert (zeilen[0]["kpi"], zeilen[0]["ergebnis"], zeilen[0]["variante"]) == ("Umsatz nach Region", "richtig", "")
    assert (zeilen[1]["kpi"], zeilen[1]["variante"], zeilen[1]["weg"]) == ("Lösungsquote", "intent", "intent")


def test_variante_und_testset_stehen_in_jeder_zeile(tmp_path):
    ergebnisse = messung_sql.messe(
        ReferenzLLM(), TESTSET[:2], tmp_path, protokoll=tmp_path / "p.jsonl", ausgabe=lambda t: None, testset="entwicklung"
    )
    assert {(e["testset"], e["variante"], e["weg"], e["klartext"]) for e in ergebnisse} == {("entwicklung", "schritt2", "schritt2", "")}
