"""Tests für den Intent Layer (src/pipeline/intent.py, ADR 0010).

Wichtigster Test: Für jede darstellbare KPI des Entwicklungs-Testsets liefert eine von Hand geschriebene Struktur ein
SQL, das alle Prüfschichten von Schritt 2 besteht und dasselbe Ergebnis wie die Referenz hat. Damit ist belegt, dass
der SQL-Bau stimmt; gemessen wird später nur noch, ob die Modelle die Struktur richtig füllen.
Alle übrigen Tests arbeiten mit einer kleinen eigenen Tabelle, nicht mit den Daten des zweiten Testsets.
"""

import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest
from dashboard_framework.models.artefakt import Kpi

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import messung_sql
import testdaten
from testset_sql import TESTSET

from pipeline import intent as il
from pipeline.harness.validators import fuehre_aus
from pipeline.schritte import schritt1_datenmodell
from pipeline.schritte.schritt1_datenmodell import lese_schema
from pipeline.schritte.schritt2_query import SqlFehler


def teil(funktion="anzahl", spalte="", filter=(), zeitraum="alle", n=0):
    return {"funktion": funktion, "spalte": spalte, "filter": [dict(zip(("spalte", "vergleich", "wert"), f, strict=True)) for f in filter],
            "zeitraum": {"art": zeitraum, "n": n}}


def struktur(form, zaehler, nenner=None, prozent=False, gruppe="", einheit="", rang=(0, "absteigend"), zeitspalte="", grund=""):
    return {
        "form": form, "begruendung": grund, "zaehler": zaehler, "nenner": nenner or teil("keiner"), "prozent": prozent,
        "gruppierung": {"spalte": gruppe, "zeiteinheit": einheit},
        "rangliste": {"anzahl": rang[0], "richtung": rang[1]}, "zeitspalte": zeitspalte,
    }


class FakeLLM:
    """Antwortet je Schritt mit den vorbereiteten Antworten der Reihe nach und merkt sich jeden Aufruf."""

    modell, fallback_modell = "fake", None

    def __init__(self, intent=(), query=()):
        self.antworten = {"intent": list(intent), "query": list(query)}
        self.aufrufe: list[dict] = []
        self.pruefungen: list[dict] = []

    def antworte(self, prompt, schritt, json_schema=None, versuch=1, modell=None):
        self.aufrufe.append({"prompt": prompt, "schritt": schritt, "json_schema": json_schema, "versuch": versuch})
        antwort = self.antworten[schritt].pop(0)
        return antwort if isinstance(antwort, str) else json.dumps(antwort)

    def protokolliere_pruefung(self, schritt, versuch, sql, fehler="", modell=None, zusatz=None):
        self.pruefungen.append({"schritt": schritt, "versuch": versuch, "sql": sql, "fehler": fehler, **(zusatz or {})})


# --- Kleine eigene Tabelle ------------------------------------------------------------------------------------------
# Monatssummen von betrag: Nov 2026 = 30, Dez = 70, Jan 2027 = 110, Feb = 150 (Zeiträume über den Jahreswechsel)

ZEILEN = [
    ("2026-11-10", "A", 10.0, 1, 1), ("2026-11-20", "B", 20.0, 2, 0), ("2026-12-05", "A", 30.0, 3, 1),
    ("2026-12-15", "B", 40.0, 4, 1), ("2027-01-10", "A", 50.0, 5, 0), ("2027-01-20", "B", 60.0, 6, 1),
    ("2027-02-01", "A", 70.0, 7, 1), ("2027-02-10", "B", 80.0, 8, 0),
]
TYPEN = {"datum": "TEXT", "team": "TEXT", "betrag": "REAL", "stueck": "INTEGER", "erledigt": "INTEGER"}


@pytest.fixture
def db(tmp_path):
    pfad = tmp_path / "vorgaenge.db"
    with sqlite3.connect(pfad) as verbindung:
        verbindung.execute("CREATE TABLE vorgaenge (datum TEXT, team TEXT, betrag REAL, stueck INTEGER, erledigt INTEGER)")
        verbindung.executemany("INSERT INTO vorgaenge VALUES (?, ?, ?, ?, ?)", ZEILEN)
    return pfad


@pytest.fixture
def schema(db):
    return lese_schema(db, "vorgaenge")


def daten(db, datumsspalten=("datum",)):
    return il._Daten("vorgaenge", TYPEN, list(datumsspalten), db)


def ergebnis(intent, db, datumsspalten=("datum",)):
    zeitspalte = il.pruefe_intent(intent, daten(db, datumsspalten))
    return fuehre_aus(il.baue_sql(intent, "vorgaenge", TYPEN, zeitspalte), db)[1]


def kpi(beschreibung="Summe von `betrag`"):
    return Kpi(name="Test", beschreibung=beschreibung)


# --- SQL-Bau --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("zaehler", "nenner", "erwartet"),
    [
        (teil("summe", "betrag", zeitraum="juengster_monat"), None, 150),
        (teil("summe", "betrag", zeitraum="monat_davor"), None, 110),
        (teil("summe", "betrag", zeitraum="juengstes_quartal"), None, 260),  # Jan + Feb 2027
        (teil("summe", "betrag", zeitraum="quartal_davor"), None, 100),  # Q4 2026 über den Jahreswechsel
        (teil("summe", "betrag", zeitraum="letzte_n_monate", n=3), None, 330),
        (teil("summe", "betrag", zeitraum="n_monate_davor", n=2), None, 100),
        (teil("summe", "betrag", zeitraum="juengster_monat"), teil("summe", "betrag", zeitraum="monat_davor"), 150 / 110),
        (teil("anzahl", filter=[("erledigt", "=", "1")]), teil("anzahl"), 5 / 8),
        (teil("anzahl_verschieden", "team", zeitraum="juengster_monat"), None, 2),
        (teil("maximum", "stueck", filter=[("team", "=", "A")]), None, 7),
    ],
)
def test_zeitraeume_und_verhaeltnisse_einzelwert(db, zaehler, nenner, erwartet):
    assert ergebnis(struktur("einzelwert", zaehler, nenner), db)[0][0] == pytest.approx(erwartet)


def test_prozent_mal_100(db):
    intent = struktur("einzelwert", teil("anzahl", filter=[("erledigt", "=", "1")]), teil("anzahl"), prozent=True)
    assert ergebnis(intent, db)[0][0] == pytest.approx(62.5)


def test_je_gruppe_mit_filter_nur_im_zaehler_per_where(db):
    intent = struktur("je_gruppe", teil("summe", "betrag", filter=[("erledigt", "=", "1")]), gruppe="team")
    assert dict(ergebnis(intent, db)) == {"A": 110, "B": 100}


def test_je_gruppe_mit_nenner_rechnet_je_gruppe(db):
    intent = struktur("je_gruppe", teil("summe", "betrag"), teil("summe", "stueck"), gruppe="team")
    assert dict(ergebnis(intent, db)) == {"A": pytest.approx(160 / 16), "B": pytest.approx(200 / 20)}


@pytest.mark.parametrize(
    ("einheit", "erwartet"),
    [
        ("monat", [("2026-11", 30), ("2026-12", 70), ("2027-01", 110), ("2027-02", 150)]),
        ("quartal", [("2026-Q4", 100), ("2027-Q1", 260)]),
        ("jahr", [("2026", 100), ("2027", 260)]),
    ],
)
def test_verlauf_aufsteigend(db, einheit, erwartet):
    assert ergebnis(struktur("verlauf", teil("summe", "betrag"), einheit=einheit), db) == erwartet


def test_rangliste_mit_richtung_und_anzahl(db):
    absteigend = struktur("rangliste", teil("summe", "stueck"), gruppe="team", rang=(1, "absteigend"))
    aufsteigend = struktur("rangliste", teil("summe", "stueck"), gruppe="team", rang=(1, "aufsteigend"))
    assert ergebnis(absteigend, db) == [("B", 20)] and ergebnis(aufsteigend, db) == [("A", 16)]


def test_textwerte_werden_sicher_eingesetzt(db):
    sql = il.baue_sql(struktur("einzelwert", teil(filter=[("team", "=", "O'Brien")])), "vorgaenge", TYPEN)
    assert "'O''Brien'" in sql and fuehre_aus(sql, db)[1] == [(0,)]


# --- Prüfung gegen die Daten ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("intent", "meldung"),
    [
        (struktur("einzelwert", teil("summe", "kosten")), "Die Spalte 'kosten' gibt es nicht. Vorhanden sind: datum, team"),
        (struktur("einzelwert", teil("summe", "team")), "summe geht nur mit einer Zahlenspalte, 'team' ist TEXT"),
        (struktur("einzelwert", teil("summe")), "fehlt die spalte"),
        (struktur("einzelwert", teil(filter=[("team", "=", "C")])), "Den Wert 'C' gibt es in 'team' nicht. Vorhandene Werte: A, B"),
        (struktur("einzelwert", teil(filter=[("erledigt", "=", "ja")])), "'ja' ist keine Zahl. Vorhandene Werte: 0, 1"),
        (struktur("einzelwert", teil("summe", "betrag")), None),
        (struktur("einzelwert", teil("anzahl"), prozent=True), "Ein Prozentwert braucht Zähler und Nenner"),
        (struktur("je_gruppe", teil()), "fehlt gruppierung.spalte"),
        (struktur("verlauf", teil()), "fehlt gruppierung.zeiteinheit"),
        (struktur("rangliste", teil(), gruppe="team"), "rangliste.anzahl mindestens 1"),
        (struktur("einzelwert", teil(zeitraum="letzte_n_monate")), "n mindestens 1"),
        (struktur("einzelwert", teil(filter=[("team", "= 'A' OR 1=1 --", "A")])), "ist nicht erlaubt"),
        (struktur("rangliste", teil(), gruppe="team", rang=("3; DROP", "absteigend")), "muss eine ganze Zahl sein"),
        (struktur("einzelwert", teil(), zeitspalte="team") | {"form": "zeitreihe"}, "form: 'zeitreihe' ist nicht erlaubt"),
    ],
)
def test_pruefung_meldet_was_nicht_passt(db, intent, meldung):
    if meldung is None:
        il.pruefe_intent(intent, daten(db))
        return
    with pytest.raises(il.IntentFehler, match=re.escape(meldung)):
        il.pruefe_intent(intent, daten(db))


def test_zeitraum_ohne_datumsspalte(db):
    with pytest.raises(il.IntentFehler, match="keine Datumsspalte"):
        il.pruefe_intent(struktur("einzelwert", teil(zeitraum="juengster_monat")), daten(db, datumsspalten=()))


def test_zeitspalte_muss_bei_mehreren_datumsspalten_passen(db):
    intent = struktur("einzelwert", teil(zeitraum="juengster_monat"))
    with pytest.raises(il.IntentFehler, match="zeitspalte '' ist keine Datumsspalte. Datumsspalten: datum, faellig"):
        il.pruefe_intent(intent, daten(db, datumsspalten=("datum", "faellig")))
    assert il.pruefe_intent(intent, daten(db)) == "datum"  # nur eine Datumsspalte: wird ohne Angabe genommen


def test_anteil_je_gruppe_ist_nicht_darstellbar(db, schema):
    """Grenze des Schemas: Der Nenner bezieht sich auf dieselbe Gruppe, also ist "Anteil je Gruppe" immer 100 %.
    Die Selbstdivisions-Prüfung aus Schritt 2 lehnt das gebaute SQL ab; nach allen Versuchen übernimmt Schritt 2."""
    falsch = struktur("je_gruppe", teil("anzahl"), teil("anzahl"), prozent=True, gruppe="team")
    llm = FakeLLM(intent=[falsch] * 3, query=[{"sql": "SELECT team, 100.0 * COUNT(*) / (SELECT COUNT(*) FROM vorgaenge) FROM vorgaenge GROUP BY team", "ablehnung": ""}])

    ergebnis = il.erzeuge_sql(kpi("Anteil je `team` an allen Einträgen, in Prozent"), schema, "vorgaenge", llm, db, datumsspalten=["datum"])

    intent_pruefungen = [p for p in llm.pruefungen if p["schritt"] == "intent"]
    assert ergebnis.weg == "schritt2" and len(intent_pruefungen) == 3
    # Das gebaute SQL durchläuft die Prüfschichten von Schritt 2: hier meldet die Selbstdivisions-Prüfung den Fehler
    assert all("gebaute SQL besteht die Prüfung nicht: Das SQL teilt einen Ausdruck durch sich selbst" in p["fehler"] for p in intent_pruefungen)
    assert dict(fuehre_aus(ergebnis.sql, db)[1]) == {"A": 50, "B": 50}


# --- Klartext -------------------------------------------------------------------------------------------------------


def test_klartext_beschreibt_die_struktur():
    vergleich = struktur("einzelwert", teil("summe", "betrag", zeitraum="juengster_monat"), teil("summe", "betrag", zeitraum="monat_davor"))
    assert il.klartext(vergleich, "datum") == (
        "Eine Zahl: Summe von betrag im jüngsten Monat (laut datum), geteilt durch Summe von betrag im Monat davor (laut datum)."
    )
    rang = struktur("rangliste", teil(filter=[("erledigt", "=", "0")]), gruppe="team", rang=(3, "absteigend"))
    assert il.klartext(rang) == "Die 3 Werte von team mit dem höchsten Wert für: Anzahl der Zeilen, nur wo erledigt = 0."
    assert il.klartext(struktur("verlauf", teil("summe", "betrag"), einheit="quartal"), "datum") == (
        "Je Quartal laut datum, ältester zuerst: Summe von betrag."
    )
    assert il.klartext(struktur("nicht_berechenbar", teil(), grund="Keine Spalte für Kosten")) == "Nicht berechenbar: Keine Spalte für Kosten"


# --- Ablauf: Reparaturschleife und Übergabe an Schritt 2 ------------------------------------------------------------


def test_gueltige_struktur_liefert_geprueftes_sql(db, schema):
    llm = FakeLLM(intent=[struktur("je_gruppe", teil("summe", "betrag"), gruppe="team")])

    ergebnis = il.erzeuge_sql(kpi("Summe von `betrag` je `team`"), schema, "vorgaenge", llm, db, datumsspalten=["datum"])

    assert ergebnis.weg == "intent" and ergebnis.klartext == "Je team: Summe von betrag."
    assert [a["schritt"] for a in llm.aufrufe] == ["intent"] and llm.aufrufe[0]["json_schema"] is il.INTENT_SCHEMA
    assert llm.pruefungen[0]["intent"]["form"] == "je_gruppe" and llm.pruefungen[0]["klartext"] == ergebnis.klartext


def test_reparaturschleife_meldet_fehler_und_vorhandene_werte(db, schema):
    falsch = struktur("einzelwert", teil(filter=[("team", "=", "Team A")]))
    richtig = struktur("einzelwert", teil(filter=[("team", "=", "A")]))
    llm = FakeLLM(intent=[falsch, richtig])

    ergebnis = il.erzeuge_sql(kpi("Anzahl der Einträge von `team` A"), schema, "vorgaenge", llm, db, datumsspalten=["datum"])

    assert ergebnis.weg == "intent" and fuehre_aus(ergebnis.sql, db)[1] == [(4,)]
    zweiter = llm.aufrufe[1]["prompt"]
    assert "Den Wert 'Team A' gibt es in 'team' nicht. Vorhandene Werte: A, B" in zweiter and '"Team A"' in zweiter


def test_wiederholte_struktur_wird_ausdruecklich_gemeldet(db, schema):
    falsch = struktur("einzelwert", teil("summe", "kosten"))
    llm = FakeLLM(intent=[falsch, falsch, falsch], query=[{"sql": "SELECT SUM(betrag) FROM vorgaenge", "ablehnung": ""}])

    il.erzeuge_sql(kpi(), schema, "vorgaenge", llm, db, datumsspalten=["datum"])

    assert "schon in einem früheren Versuch" not in llm.aufrufe[1]["prompt"]
    assert "schon in einem früheren Versuch" in llm.aufrufe[2]["prompt"]


def test_nach_allen_versuchen_uebernimmt_schritt2(db, schema):
    llm = FakeLLM(intent=["kein JSON", {"form": "einzelwert"}, struktur("einzelwert", teil("summe", "team"))],
                  query=[{"sql": "SELECT SUM(betrag) FROM vorgaenge", "ablehnung": ""}])

    ergebnis = il.erzeuge_sql(kpi(), schema, "vorgaenge", llm, db, datumsspalten=["datum"])

    assert ergebnis == il.IntentErgebnis("SELECT SUM(betrag) FROM vorgaenge", "schritt2")
    assert [a["schritt"] for a in llm.aufrufe] == ["intent", "intent", "intent", "query"]
    assert [bool(p["fehler"]) for p in llm.pruefungen] == [True, True, True, False]  # 3x Struktur abgelehnt, dann Schritt 2


def test_spalte_aus_der_beschreibung_muss_in_der_struktur_vorkommen(db, schema):
    """Wie die Anker-Prüfung in Schritt 2, aber in den Begriffen der Struktur (Messung Entwicklung 28.11.: 8b machte aus
    "je `produktkategorie`" einen Einzelwert und verstand die Meldung über das SQL nicht)."""
    ohne_aufteilung = struktur("einzelwert", teil("summe", "betrag"))
    mit_aufteilung = struktur("je_gruppe", teil("summe", "betrag"), gruppe="team")
    llm = FakeLLM(intent=[ohne_aufteilung, mit_aufteilung])

    ergebnis = il.erzeuge_sql(kpi("Summe von `betrag` je `team`"), schema, "vorgaenge", llm, db, datumsspalten=["datum"])

    assert ergebnis.weg == "intent"
    assert llm.pruefungen[0]["fehler"].startswith("Die Beschreibung nennt team, die Struktur verwendet das nirgends")
    assert "gruppierung.spalte" in llm.pruefungen[0]["fehler"]


def test_zeitspalte_aus_der_beschreibung_zaehlt_als_verwendet(db):
    """Die Zeitspalte wird auch ohne Angabe genommen, wenn es nur eine gibt; dann ist sie verwendet."""
    intent = struktur("verlauf", teil("summe", "betrag"), einheit="monat")
    assert il.pruefe_intent(intent, daten(db), anker=["betrag", "datum"]) == "datum"


@pytest.mark.parametrize(
    ("zaehler", "nenner", "vertauscht"),
    [
        (teil("summe", "betrag"), teil("summe", "betrag", filter=[("team", "=", "A")]), True),  # Ganzes / Teil
        (teil("summe", "betrag", filter=[("team", "=", "A")]), teil("summe", "betrag"), False),  # Teil / Ganzes
        (teil("summe", "betrag", zeitraum="juengster_monat"), teil("summe", "betrag", zeitraum="monat_davor"), False),
        (teil("summe", "betrag"), teil("summe", "stueck", filter=[("team", "=", "A")]), False),  # andere Größe
        (teil(filter=[("team", "=", "A")]), teil(filter=[("team", "=", "A"), ("erledigt", "=", "1")]), True),
    ],
)
def test_vertauschter_zaehler_und_nenner_bei_einem_anteil(db, zaehler, nenner, vertauscht):
    intent = struktur("einzelwert", zaehler, nenner, prozent=True)
    if vertauscht:
        with pytest.raises(il.IntentFehler, match="Prüfe, ob Zähler und Nenner vertauscht sind"):
            il.pruefe_intent(intent, daten(db))
    else:
        il.pruefe_intent(intent, daten(db))


@pytest.mark.parametrize(
    ("vorgabe", "erlaubt"),
    [
        ("Anteil erledigt: Anteil der Einträge mit `erledigt`, in Prozent.", True),
        ("Quote: Wie viel % der Einträge sind `erledigt`?", True),
        ("Erledigt-PROZENT: Anteil der Einträge mit `erledigt`.", True),
        ("Vergleich: Summe von `betrag` im jüngsten Monat geteilt durch den Monat davor. Eine Zahl.", False),
    ],
)
def test_prozent_nur_wenn_die_kpi_es_verlangt(db, vorgabe, erlaubt):
    """Messung Entwicklung 28.11.: 8b und 14b gaben Verhältnisse als Prozent aus, auch nach einem Hinweis im Prompt."""
    intent = struktur("einzelwert", teil("summe", "betrag", zeitraum="juengster_monat"), teil("summe", "betrag", zeitraum="monat_davor"), prozent=True)
    if erlaubt:
        il.pruefe_intent(intent, daten(db), vorgabe=vorgabe)
    else:
        with pytest.raises(il.IntentFehler, match="Setze prozent auf false"):
            il.pruefe_intent(intent, daten(db), vorgabe=vorgabe)
    il.pruefe_intent(intent | {"prozent": False}, daten(db), vorgabe=vorgabe)  # ohne Prozent immer erlaubt


def test_prozent_fehler_landet_in_der_reparaturschleife(db, schema):
    mit = struktur("einzelwert", teil("summe", "betrag", zeitraum="juengster_monat"), teil("summe", "betrag", zeitraum="monat_davor"), prozent=True)
    llm = FakeLLM(intent=[mit, mit | {"prozent": False}])

    ergebnis = il.erzeuge_sql(
        kpi("Summe von `betrag` im jüngsten Monat geteilt durch die im Monat davor"), schema, "vorgaenge", llm, db, datumsspalten=["datum"]
    )

    assert fuehre_aus(ergebnis.sql, db)[1][0][0] == pytest.approx(150 / 110)
    assert "Setze prozent auf false" in llm.aufrufe[1]["prompt"]


def test_spaltennamen_mit_backticks_werden_bereinigt(db, schema):
    """Messung Entwicklung 28.11.: 14b schrieb Spaltennamen mit Backticks wie in der Beschreibung (`zeitpunkt`)."""
    mit_backticks = struktur("verlauf", teil("summe", "`betrag`", filter=[('"team"', "=", "A")]), einheit="monat", zeitspalte="`datum`")
    llm = FakeLLM(intent=[mit_backticks])

    ergebnis = il.erzeuge_sql(kpi("Summe von `betrag` je Monat aus `datum`"), schema, "vorgaenge", llm, db, datumsspalten=["datum"])

    assert ergebnis.weg == "intent" and "`" not in ergebnis.sql
    assert fuehre_aus(ergebnis.sql, db)[1] == [("2026-11", 10), ("2026-12", 30), ("2027-01", 50), ("2027-02", 70)]
    assert mit_backticks["zeitspalte"] == "`datum`"  # das Original bleibt unverändert


def test_nicht_berechenbar_geht_an_schritt2_der_entscheidet(db, schema):
    llm = FakeLLM(intent=[struktur("nicht_berechenbar", teil(), grund="Keine Spalte für Kosten")],
                  query=[{"sql": "", "ablehnung": "Es gibt keine Spalte für Kosten"}])

    with pytest.raises(SqlFehler, match="nicht berechenbar"):
        il.erzeuge_sql(kpi("Kosten je `team`"), schema, "vorgaenge", llm, db, datumsspalten=["datum"])
    assert [a["schritt"] for a in llm.aufrufe] == ["intent", "query"]


def test_fehlende_spalte_aus_der_beschreibung_ohne_modellaufruf(db, schema):
    llm = FakeLLM()
    with pytest.raises(SqlFehler, match="kosten gibt es in den Daten nicht"):
        il.erzeuge_sql(kpi("Summe von `kosten`"), schema, "vorgaenge", llm, db)
    assert llm.aufrufe == []


def test_prompt_erklaert_felder_ohne_sql_zu_verlangen(schema):
    prompt = il.baue_prompt(kpi(), schema, "vorgaenge", {"betrag": "dezimal, Betrag in Euro"}, ["datum"])
    assert "du schreibst kein SQL" in prompt and "KPI: Test" in prompt and "Datumsspalten: datum" in prompt
    assert "Sonst false, auch bei einem Verhältnis oder Anteil ohne Prozentangabe" in prompt
    assert "ohne Backticks" in prompt
    assert "- betrag (REAL; dezimal, Betrag in Euro) – Beispielwerte:" in prompt


# --- Entwicklungs-Testset: von Hand gefüllte Strukturen ergeben die Referenz ----------------------------------------

HAND_ENTWICKLUNG = {
    "Umsatz nach Region": struktur("je_gruppe", teil("summe", "umsatz"), gruppe="region"),
    "Umsatzverlauf": struktur("verlauf", teil("summe", "umsatz"), einheit="monat"),
    "Top-Produkte": struktur("rangliste", teil("summe", "menge"), gruppe="produktkategorie", rang=(5, "absteigend")),
    "Durchschnittspreis je Produkt": struktur("je_gruppe", teil("summe", "umsatz"), teil("summe", "menge"), gruppe="produktkategorie"),
    "Umsatz im jüngsten Monat": struktur("einzelwert", teil("summe", "umsatz", zeitraum="juengster_monat")),
    "Anteil Region Nord": struktur("einzelwert", teil("summe", "umsatz", filter=[("region", "=", "Nord")]), teil("summe", "umsatz"), prozent=True),
    "Zielerreichung ggü. Vorperiode": struktur(
        "einzelwert", teil("summe", "umsatz", zeitraum="juengster_monat"), teil("summe", "umsatz", zeitraum="monat_davor")
    ),
    "Quartalsvergleich": struktur(
        "einzelwert", teil("summe", "umsatz", zeitraum="juengstes_quartal"), teil("summe", "umsatz", zeitraum="quartal_davor")
    ),
    "Kundenzufriedenheit": struktur("nicht_berechenbar", teil(), grund="Keine Spalte für Zufriedenheit"),
    "Aktivitäten je Person": struktur("je_gruppe", teil("anzahl"), gruppe="person"),
    "Dauer im Zeitverlauf": struktur("verlauf", teil("summe", "dauer_min"), einheit="monat"),
    "Häufigste Aktionen": struktur("rangliste", teil("anzahl"), gruppe="aktion", rang=(5, "absteigend")),
    "Durchschnittliche Dauer je Aktion": struktur("je_gruppe", teil("durchschnitt", "dauer_min"), gruppe="aktion"),
    "Anteil Meetings an der Arbeitszeit": struktur(
        "einzelwert", teil("summe", "dauer_min", filter=[("aktion", "=", "Meeting")]), teil("summe", "dauer_min"), prozent=True
    ),
    "Aktivität ggü. Vormonat": struktur("einzelwert", teil(zeitraum="juengster_monat"), teil(zeitraum="monat_davor")),
}


class HandLLM(FakeLLM):
    """Füllt die Struktur je KPI von Hand (HAND_ENTWICKLUNG); Schritt 2 lehnt nicht berechenbare KPIs ab."""

    def __init__(self, hand):
        super().__init__()
        self.hand = hand

    def antworte(self, prompt, schritt, json_schema=None, versuch=1, modell=None):
        self.aufrufe.append({"schritt": schritt})
        if schritt == "query":
            return json.dumps({"sql": "", "ablehnung": "Dafür gibt es keine Spalte"})
        return json.dumps(self.hand[re.search(r"^KPI: (.+)$", prompt, re.MULTILINE).group(1)])


def test_hand_strukturen_des_entwicklungs_testsets_ergeben_die_referenz(tmp_path):
    assert set(HAND_ENTWICKLUNG) == {f.name for f in TESTSET}
    pfade = testdaten.schreibe_alle(tmp_path)
    for datensatz in ("sales", "aktivitaet"):
        faelle = [f for f in TESTSET if f.datensatz == datensatz]
        artefakt = messung_sql._artefakt(datensatz, faelle)
        db = tmp_path / f"{datensatz}.db"
        schema = schritt1_datenmodell.ausfuehren(artefakt, pfade[datensatz], db, ueberschreiben=True)
        datumsspalten = [s.name for s in artefakt.spalten if s.typ == "datum"]
        for fall, k in zip(faelle, artefakt.kpis, strict=True):
            llm = HandLLM(HAND_ENTWICKLUNG)
            if fall.referenz is None:
                with pytest.raises(SqlFehler, match="nicht berechenbar"):
                    il.erzeuge_sql(k, schema, artefakt.tabelle, llm, db, datumsspalten=datumsspalten)
                continue
            ergebnis = il.erzeuge_sql(k, schema, artefakt.tabelle, llm, db, datumsspalten=datumsspalten)
            assert ergebnis.weg == "intent", fall.name
            assert messung_sql.vergleiche(fuehre_aus(ergebnis.sql, db)[1], fuehre_aus(fall.referenz, db)[1], fall.reihenfolge), fall.name


def test_messwerkzeug_variante_intent(tmp_path):
    """Das Messwerkzeug misst über den Intent Layer und weist aus, wann Schritt 2 übernommen hat."""
    ergebnisse = messung_sql.messe(
        HandLLM(HAND_ENTWICKLUNG), TESTSET, tmp_path, protokoll=tmp_path / "p.jsonl", ausgabe=lambda t: None, variante="intent"
    )

    assert {e["kpi"]: e["ergebnis"] for e in ergebnisse} == {f.name: "richtig" for f in TESTSET}
    wege = {e["kpi"]: e["weg"] for e in ergebnisse}
    assert wege.pop("Kundenzufriedenheit") == "schritt2" and set(wege.values()) == {"intent"}
    zielerreichung = next(e for e in ergebnisse if e["kpi"] == "Zielerreichung ggü. Vorperiode")
    assert zielerreichung["klartext"].startswith("Eine Zahl: Summe von umsatz im jüngsten Monat (laut datum), geteilt durch")


# --- Zweites Testset: Darstellbarkeit (nur der SQL-Bau, kein Modell) -------------------------------------------------
# Belegt nur, dass das eingefrorene Schema diese KPIs ausdrücken kann und der Code daraus das richtige SQL baut.
# Ob ein Modell die Struktur richtig füllt, zeigt erst die Messung. "Anteil je Kanal" ist absichtlich nicht darstellbar.

HAND_HOLDOUT = {
    "Tickets je Kanal": struktur("je_gruppe", teil("anzahl"), gruppe="kanal"),
    "Bearbeitungszeit je Kategorie": struktur("je_gruppe", teil("durchschnitt", "bearbeitungszeit_h"), gruppe="kategorie"),
    "Lösungsquote": struktur("einzelwert", teil(filter=[("geloest", "=", "1")]), teil("anzahl"), prozent=True),
    "Kategorien mit den meisten offenen Tickets": struktur(
        "rangliste", teil(filter=[("geloest", "=", "0")]), gruppe="kategorie", rang=(3, "absteigend")
    ),
    "Ticketaufkommen ggü. Vormonat": struktur("einzelwert", teil(zeitraum="juengster_monat"), teil(zeitraum="monat_davor")),
    "Umsatz der letzten vier Monate": struktur(
        "einzelwert", teil("summe", "umsatz", zeitraum="letzte_n_monate", n=4), teil("summe", "umsatz", zeitraum="n_monate_davor", n=4)
    ),
    "Reisekosten je Person": struktur("nicht_berechenbar", teil(), grund="Keine Spalte für Kosten"),
}


def test_hand_strukturen_des_zweiten_testsets_ergeben_die_referenz(tmp_path):
    from testset_holdout import HOLDOUT

    assert {f.name for f in HOLDOUT} - set(HAND_HOLDOUT) == {"Anteil je Kanal"}
    pfade = testdaten.schreibe_alle(tmp_path)
    for datensatz in dict.fromkeys(f.datensatz for f in HOLDOUT):
        faelle = [f for f in HOLDOUT if f.datensatz == datensatz]
        artefakt = messung_sql._artefakt(datensatz, faelle)
        db = tmp_path / f"{datensatz}.db"
        schema = schritt1_datenmodell.ausfuehren(artefakt, pfade[datensatz], db, ueberschreiben=True)
        datumsspalten = [s.name for s in artefakt.spalten if s.typ == "datum"]
        for fall, k in zip(faelle, artefakt.kpis, strict=True):
            if fall.name not in HAND_HOLDOUT:
                continue
            llm = HandLLM(HAND_HOLDOUT)
            if fall.referenz is None:
                with pytest.raises(SqlFehler, match="nicht berechenbar"):
                    il.erzeuge_sql(k, schema, artefakt.tabelle, llm, db, datumsspalten=datumsspalten)
                continue
            ergebnis = il.erzeuge_sql(k, schema, artefakt.tabelle, llm, db, datumsspalten=datumsspalten)
            assert ergebnis.weg == "intent", fall.name
            assert messung_sql.vergleiche(fuehre_aus(ergebnis.sql, db)[1], fuehre_aus(fall.referenz, db)[1], fall.reihenfolge), fall.name
