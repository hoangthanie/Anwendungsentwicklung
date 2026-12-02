"""Intent Layer (Prototyp, ADR 0010): Das Modell beschreibt die KPI in einer festen Struktur, der Code baut das SQL.

Warum: In den Messungen 1 und 2 (ADR 0008) waren die verbliebenen stillen Fehler Verständnisfehler, keine
SQL-Fehler: Zähler und Nenner vertauscht, Quartal als Monat oder Woche gerechnet, ein Einzelwert als Verlauf geliefert.
Ein kleines Modell soll deshalb nur noch sagen, WAS gerechnet wird. WIE das in SQL aussieht, legt der Code fest –
einmal richtig geschrieben und für alle KPIs gleich.

Ablauf je KPI:
  1. Extraktion – das Modell liefert JSON nach INTENT_SCHEMA (Ollama erzwingt die Form über "format")
  2. Prüfung    – der Code prüft die Struktur gegen die Daten: Spalten vorhanden, Summe und Durchschnitt nur auf
                  Zahlen, Zeitraum nur mit Datumsspalte, Filterwerte kommen in den Daten vor (sonst nennt die Meldung
                  die vorhandenen Werte), jede Spalte aus der Beschreibung kommt in der Struktur vor, und ein Anteil
                  hat den Teil im Zähler (nicht vertauscht), Prozent nur, wenn die KPI es verlangt. Scheitert sie,
                  bekommt das Modell die Meldung zurück (Reparaturschleife).
  3. Klartext   – eine Vorlage beschreibt die Struktur in einem Satz (später Bestätigungsschritt im Frontend)
  4. SQL        – der Code baut das SQL je Form; Zeiträume beziehen sich auf den jüngsten Wert der Datumsspalte.
                  Danach laufen alle Prüfschichten von Schritt 2 (pruefe_sql) wie gewohnt.
Was nicht in die Struktur passt, geht an Schritt 2 wie heute: wenn das Modell "nicht_berechenbar" angibt (Schritt 2
entscheidet dann selbst, ob die KPI wirklich nicht berechenbar ist) oder wenn nach allen Versuchen keine gültige
Struktur vorliegt.

Das Schema ist am 28.11.2026 vor dem zweiten Testset eingefroren worden (tools/testset_holdout.py, Vorregistrierung)
und wird nicht für einzelne KPIs erweitert. Bewusst nicht darstellbar: ein Nenner über alle Zeilen bei einem Wert je
Gruppe ("Anteil je Gruppe"), weil der Nenner sich immer auf dieselbe Gruppe wie der Zähler bezieht.

Prototyp: Noch nicht in run.py eingebunden. Gemessen wird er mit tools/messung_sql.py --variante intent.
"""

from __future__ import annotations

import copy
import json
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from dashboard_framework.harness.dashboard import extrahiere_json
from dashboard_framework.models.artefakt import Kpi
from dashboard_framework.runner.sicherheit import verbinde_nur_lesend

from pipeline.harness.validators import SqlPruefFehler
from pipeline.schritte import schritt2_query
from pipeline.schritte.schritt1_datenmodell import SpaltenInfo
from pipeline.schritte.schritt2_query import SqlFehler, pruefe_sql

SCHRITT = "intent"
FORMEN = ["einzelwert", "je_gruppe", "verlauf", "rangliste", "nicht_berechenbar"]
FUNKTIONEN = ["summe", "anzahl", "durchschnitt", "minimum", "maximum", "anzahl_verschieden"]
ZEITRAEUME = ["alle", "juengster_monat", "monat_davor", "juengstes_quartal", "quartal_davor", "letzte_n_monate", "n_monate_davor"]
VERGLEICHE = ["=", "!=", ">", ">=", "<", "<="]
ZEITEINHEITEN = ["", "monat", "quartal", "jahr"]
MAX_WERTE = 50  # bis zu so vielen verschiedenen Werten nennt die Prüfung bei einem unbekannten Filterwert alle
# prozent nur, wenn die KPI das verlangt (Name oder Beschreibung, ohne Groß-/Kleinschreibung). Hängt an der Sprache der
# Oberfläche (Deutsch), nicht an einem Datensatz; für eine englische Oberfläche käme "percent" hinzu (ADR 0010).
PROZENT_WOERTER = ("prozent", "%")

_TEIL = {
    "type": "object",
    "properties": {
        "funktion": {"type": "string", "enum": FUNKTIONEN},
        "spalte": {"type": "string"},
        "filter": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "spalte": {"type": "string"},
                    "vergleich": {"type": "string", "enum": VERGLEICHE},
                    "wert": {"type": "string"},
                },
                "required": ["spalte", "vergleich", "wert"],
            },
        },
        "zeitraum": {
            "type": "object",
            "properties": {"art": {"type": "string", "enum": ZEITRAEUME}, "n": {"type": "integer"}},
            "required": ["art", "n"],
        },
    },
    "required": ["funktion", "spalte", "filter", "zeitraum"],
}
_NENNER = {**_TEIL, "properties": {**_TEIL["properties"], "funktion": {"type": "string", "enum": ["keiner", *FUNKTIONEN]}}}
INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "form": {"type": "string", "enum": FORMEN},
        "begruendung": {"type": "string"},
        "zaehler": _TEIL,
        "nenner": _NENNER,
        "prozent": {"type": "boolean"},
        "gruppierung": {
            "type": "object",
            "properties": {"spalte": {"type": "string"}, "zeiteinheit": {"type": "string", "enum": ZEITEINHEITEN}},
            "required": ["spalte", "zeiteinheit"],
        },
        "rangliste": {
            "type": "object",
            "properties": {"anzahl": {"type": "integer"}, "richtung": {"type": "string", "enum": ["absteigend", "aufsteigend"]}},
            "required": ["anzahl", "richtung"],
        },
        "zeitspalte": {"type": "string"},
    },
    "required": ["form", "begruendung", "zaehler", "nenner", "prozent", "gruppierung", "rangliste", "zeitspalte"],
}


class IntentFehler(ValueError):
    """Die Struktur passt nicht zu den Daten. Die Meldung geht an das Modell zurück."""


@dataclass(frozen=True)
class IntentErgebnis:
    sql: str
    weg: str  # "intent": SQL aus der Struktur gebaut; "schritt2": an Schritt 2 wie heute abgegeben
    intent: dict | None = None
    klartext: str = ""


@dataclass(frozen=True)
class _Daten:
    """Was die Prüfung über die Tabelle wissen muss."""

    tabelle: str
    typen: dict[str, str]  # Spalte -> SQLite-Typ
    datumsspalten: list[str]
    db_pfad: str | Path


# --- 1. Prompt ------------------------------------------------------------------------------------------------------


def baue_prompt(
    kpi: Kpi,
    schema: list[SpaltenInfo],
    tabelle: str,
    beschreibungen: dict[str, str] | None = None,
    datumsspalten: list[str] | None = None,
) -> str:
    beschreibungen = beschreibungen or {}
    zeilen = [
        "Du beschreibst eine Kennzahl (KPI) eines Dashboards in einer festen Struktur. Ein Programm baut daraus das SQL;",
        "du schreibst kein SQL.",
        "",
        f"Tabelle: {tabelle}",
        "Spalten (Name, Typ, Bedeutung, Beispielwerte):",
    ]
    for spalte in schema:
        bedeutung = f"; {beschreibungen[spalte.name]}" if beschreibungen.get(spalte.name) else ""
        beispiele = ", ".join(schritt2_query._wert(w) for w in spalte.beispiele) or "keine"
        zeilen.append(f"- {spalte.name} ({spalte.typ}{bedeutung}) – Beispielwerte: {beispiele}")
    if datumsspalten is not None:
        zeilen.append(f"Datumsspalten: {', '.join(datumsspalten) if datumsspalten else 'keine'}")
    zeilen += [
        "",
        f"KPI: {kpi.name}",
        f"Beschreibung: {kpi.beschreibung}",
        "Spaltennamen in Backticks sind die Spalten, auf denen die KPI beruht.",
        "",
        "Felder der Struktur:",
        ("- form: einzelwert = eine einzige Zahl; je_gruppe = ein Wert je Wert einer Spalte; verlauf = ein Wert je"
        " Zeitabschnitt (Monat, Quartal, Jahr); rangliste = die Gruppen mit dem höchsten oder niedrigsten Wert;"
        " nicht_berechenbar = die KPI lässt sich mit diesen Spalten oder in dieser Struktur nicht ausdrücken"
        " (Grund in begruendung, sonst begruendung leer)."),
        "- zaehler: der berechnete Wert.",
        ("  funktion: summe, anzahl (Anzahl der Zeilen, spalte leer), durchschnitt, minimum, maximum,"
        " anzahl_verschieden (Anzahl verschiedener Werte von spalte)."),
        "  spalte: die Spalte, auf die die Funktion wirkt.",
        ("  filter: nur Zeilen, für die alle Bedingungen gelten (spalte, vergleich, wert). wert genau so, wie er in den"
        " Daten steht. Keine Bedingung: leere Liste."),
        ("  zeitraum: nur Zeilen aus diesem Zeitraum. art: alle, juengster_monat, monat_davor, juengstes_quartal,"
        " quartal_davor, letzte_n_monate, n_monate_davor (die n Monate vor den letzten n Monaten). n nur bei den"
        " letzten beiden, sonst 0. Zeiträume beziehen sich auf den jüngsten Wert der Datumsspalte in den Daten, nicht"
        " auf das heutige Datum. Quartale sind Kalenderquartale."),
        ("- nenner: nur wenn die KPI ein Verhältnis oder einen Anteil verlangt: Der Wert ist dann zaehler geteilt durch"
        " nenner. Gleich aufgebaut wie zaehler. Kein Verhältnis: funktion keiner. Bei je_gruppe, verlauf und rangliste"
        " wird der Nenner für jede Gruppe getrennt berechnet, genau wie der Zähler."),
        ("- prozent: true nur, wenn die Beschreibung ausdrücklich einen Prozentwert verlangt (Prozent, %); dann wird der"
        " Wert mal 100 genommen. Sonst false, auch bei einem Verhältnis oder Anteil ohne Prozentangabe."),
        ("- gruppierung: spalte bei je_gruppe und rangliste (die Spalte, nach deren Werten aufgeteilt wird); zeiteinheit"
        " bei verlauf; nicht Benötigtes leer."),
        "- rangliste: anzahl und richtung (absteigend = höchster Wert zuerst); nur bei form rangliste, sonst anzahl 0.",
        "- zeitspalte: die Datumsspalte für zeitraum und verlauf; leer, wenn keine gebraucht wird.",
        "Spaltennamen in der Struktur ohne Backticks oder Anführungszeichen.",
        "",
        ("Gibt es für einen Teil der KPI keine passende Spalte, ersetze sie nicht durch eine andere, sondern wähle"
        " form nicht_berechenbar."),
        "",
        "Antworte nur mit JSON nach dem vorgegebenen Schema.",
    ]
    return "\n".join(zeilen)


# --- 2. Prüfung -----------------------------------------------------------------------------------------------------


def _ist_zahl(typ: str) -> bool:
    return typ.upper() in {"INTEGER", "REAL"}


def _vorhandene_werte(daten: _Daten, spalte: str) -> list:
    with closing(verbinde_nur_lesend(daten.db_pfad)) as verbindung:  # nur lesend wie alle Zugriffe der Pipeline (US-14)
        return [z[0] for z in verbindung.execute(
            f'SELECT DISTINCT "{spalte}" FROM "{daten.tabelle}" ORDER BY 1 LIMIT {MAX_WERTE + 1}'
        )]


def _als_zahl(wert: str) -> float | None:
    try:
        return float(wert.replace(",", "."))
    except ValueError:
        return None


def _spalte_bekannt(spalte: str, daten: _Daten, wofuer: str) -> None:
    if spalte not in daten.typen:
        raise IntentFehler(
            f"{wofuer}: Die Spalte '{spalte}' gibt es nicht. Vorhanden sind: {', '.join(daten.typen)}. "
            "Gibt es keine passende Spalte, wähle form nicht_berechenbar"
        )


def _pruefe_teil(teil: dict, daten: _Daten, wofuer: str, zeitspalte: str) -> None:
    funktion, spalte = teil["funktion"], teil["spalte"].strip()
    if funktion != "anzahl":
        if not spalte:
            raise IntentFehler(f"{wofuer}: Für die Funktion {funktion} fehlt die spalte")
        _spalte_bekannt(spalte, daten, wofuer)
        if funktion in {"summe", "durchschnitt"} and not _ist_zahl(daten.typen[spalte]):
            raise IntentFehler(f"{wofuer}: {funktion} geht nur mit einer Zahlenspalte, '{spalte}' ist {daten.typen[spalte]}")
    for bedingung in teil["filter"]:
        _pruefe_filter(bedingung, daten, wofuer)
    art, n = teil["zeitraum"]["art"], teil["zeitraum"]["n"]
    if art != "alle":
        if not zeitspalte:
            raise IntentFehler(f"{wofuer}: Der Zeitraum {art} braucht eine Datumsspalte, die Tabelle hat keine")
        if art in {"letzte_n_monate", "n_monate_davor"} and n < 1:
            raise IntentFehler(f"{wofuer}: Beim Zeitraum {art} muss n mindestens 1 sein")


def _pruefe_filter(bedingung: dict, daten: _Daten, wofuer: str) -> None:
    spalte, vergleich, wert = bedingung["spalte"].strip(), bedingung["vergleich"], str(bedingung["wert"]).strip()
    _spalte_bekannt(spalte, daten, f"{wofuer}, Filter")
    zahl = _ist_zahl(daten.typen[spalte])
    if not zahl and vergleich not in {"=", "!="}:
        return  # Text- oder Datumsvergleich mit < oder >: Der Wert muss nicht selbst vorkommen
    werte = _vorhandene_werte(daten, spalte)
    liste = ", ".join(str(w) for w in werte) if len(werte) <= MAX_WERTE else "zu viele, um sie zu nennen"
    if zahl and _als_zahl(wert) is None:
        raise IntentFehler(f"{wofuer}, Filter: '{spalte}' ist eine Zahlenspalte, '{wert}' ist keine Zahl. Vorhandene Werte: {liste}")
    if vergleich in {"=", "!="} and (_als_zahl(wert) if zahl else wert) not in werte:
        raise IntentFehler(f"{wofuer}, Filter: Den Wert '{wert}' gibt es in '{spalte}' nicht. Vorhandene Werte: {liste}")


def _name(wert: object) -> object:
    """Spaltenname ohne Backticks, Anführungszeichen und Leerzeichen (Modelle übernehmen die Backticks der Beschreibung)."""
    return wert.strip().strip("`\"'[]").strip() if isinstance(wert, str) else wert


def bereinige(intent: dict) -> dict:
    """Kopie der Struktur mit bereinigten Spaltennamen. Ändert sonst nichts; fehlende Felder meldet die Prüfung."""
    neu = copy.deepcopy(intent)
    for name in ("zaehler", "nenner"):
        teil = neu.get(name)
        if isinstance(teil, dict):
            teil["spalte"] = _name(teil.get("spalte"))
            for bedingung in teil.get("filter") or []:
                if isinstance(bedingung, dict):
                    bedingung["spalte"] = _name(bedingung.get("spalte"))
    if isinstance(neu.get("gruppierung"), dict):
        neu["gruppierung"]["spalte"] = _name(neu["gruppierung"].get("spalte"))
    neu["zeitspalte"] = _name(neu.get("zeitspalte"))
    return neu


def _pruefe_aufbau(intent: dict) -> None:
    """Erlaubte Werte und Typen. Ollama erzwingt das Schema zwar, aber alles, was ins SQL eingesetzt wird, prüft der Code selbst."""
    def erlaubt(wert, werte, feld):
        if wert not in werte:
            raise IntentFehler(f"{feld}: '{wert}' ist nicht erlaubt, erlaubt sind: {', '.join(w or '(leer)' for w in werte)}")

    def ganzzahl(wert, feld):
        if not isinstance(wert, int) or isinstance(wert, bool):
            raise IntentFehler(f"{feld} muss eine ganze Zahl sein")

    erlaubt(intent["form"], FORMEN, "form")
    for name, funktionen in (("zaehler", FUNKTIONEN), ("nenner", ["keiner", *FUNKTIONEN])):
        teil = intent[name]
        erlaubt(teil["funktion"], funktionen, f"{name}.funktion")
        if not isinstance(teil["spalte"], str) or not isinstance(teil["filter"], list):
            raise IntentFehler(f"{name}: spalte muss Text sein, filter eine Liste")
        for bedingung in teil["filter"]:
            erlaubt(bedingung["vergleich"], VERGLEICHE, f"{name}, Filter, vergleich")
            if not isinstance(bedingung["spalte"], str):
                raise IntentFehler(f"{name}, Filter: spalte muss Text sein")
        erlaubt(teil["zeitraum"]["art"], ZEITRAEUME, f"{name}.zeitraum.art")
        ganzzahl(teil["zeitraum"]["n"], f"{name}.zeitraum.n")
    if not isinstance(intent["prozent"], bool):
        raise IntentFehler("prozent muss true oder false sein")
    erlaubt(intent["gruppierung"]["zeiteinheit"], ZEITEINHEITEN, "gruppierung.zeiteinheit")
    if not isinstance(intent["gruppierung"]["spalte"], str) or not isinstance(intent["zeitspalte"], str):
        raise IntentFehler("gruppierung.spalte und zeitspalte müssen Text sein")
    erlaubt(intent["rangliste"]["richtung"], ["absteigend", "aufsteigend"], "rangliste.richtung")
    ganzzahl(intent["rangliste"]["anzahl"], "rangliste.anzahl")


def pruefe_intent(intent: dict, daten: _Daten, anker: list[str] | tuple = (), vorgabe: str | None = None) -> str:
    """Prüft die (bereinigte) Struktur gegen die Daten und gibt die Zeitspalte zurück ("" ohne Zeitbezug).

    anker sind die Spalten aus der KPI-Beschreibung (in Backticks), vorgabe ist Name und Beschreibung der KPI
    (None: nicht prüfen, z. B. in Tests des SQL-Baus). Wirft IntentFehler."""
    _pruefe_aufbau(intent)
    form = intent["form"]
    gruppierung, einheit = intent["gruppierung"]["spalte"].strip(), intent["gruppierung"]["zeiteinheit"]
    nenner = intent["nenner"] if intent["nenner"]["funktion"] != "keiner" else None
    zeitbezug = einheit if form == "verlauf" else ""
    zeitbezug = zeitbezug or any(t["zeitraum"]["art"] != "alle" for t in (intent["zaehler"], nenner) if t)

    zeitspalte = intent["zeitspalte"].strip()
    if zeitbezug:
        if not daten.datumsspalten:
            raise IntentFehler("Die KPI hat einen Zeitbezug, die Tabelle hat aber keine Datumsspalte. Dann ist sie nicht berechenbar")
        if not zeitspalte and len(daten.datumsspalten) == 1:
            zeitspalte = daten.datumsspalten[0]
        if zeitspalte not in daten.datumsspalten:
            raise IntentFehler(
                f"zeitspalte '{zeitspalte}' ist keine Datumsspalte. Datumsspalten: {', '.join(daten.datumsspalten)}"
            )
    else:
        zeitspalte = ""

    if form in {"je_gruppe", "rangliste"}:
        if not gruppierung:
            raise IntentFehler(
                f"Bei form {form} fehlt gruppierung.spalte: die Spalte, nach deren Werten aufgeteilt wird"
                f" (eine von: {', '.join(daten.typen)})"
            )
        _spalte_bekannt(gruppierung, daten, "gruppierung")
    if form == "verlauf" and not einheit:
        raise IntentFehler("Bei form verlauf fehlt gruppierung.zeiteinheit (monat, quartal oder jahr)")
    if form == "rangliste" and intent["rangliste"]["anzahl"] < 1:
        raise IntentFehler("Bei form rangliste muss rangliste.anzahl mindestens 1 sein")
    if intent["prozent"] and not nenner:
        raise IntentFehler("prozent ist true, aber es gibt keinen nenner: Ein Prozentwert braucht Zähler und Nenner")
    if intent["prozent"] and vorgabe is not None and not any(w in vorgabe.lower() for w in PROZENT_WOERTER):
        # Messung Entwicklung 28.11.: 8b und 14b gaben Verhältnisse zweier Zeiträume als Prozent aus (122,8 statt 1,228),
        # auch nach einem ausdrücklichen Hinweis im Prompt. Maßgeblich ist die Vorgabe des Anwenders.
        raise IntentFehler(
            "prozent ist true, aber die KPI verlangt keinen Prozentwert (weder 'Prozent' noch '%' in Name oder"
            " Beschreibung). Setze prozent auf false: Das Ergebnis ist dann das Verhältnis selbst"
        )
    _pruefe_teil(intent["zaehler"], daten, "zaehler", zeitspalte)
    if nenner:
        _pruefe_teil(nenner, daten, "nenner", zeitspalte)
        _pruefe_reihenfolge(intent["zaehler"], nenner)
    _pruefe_anker(intent, anker, zeitspalte)
    return zeitspalte


def _bedingungen_als_menge(teil: dict) -> set[tuple]:
    return {(b["spalte"], b["vergleich"], str(b["wert"]).strip()) for b in teil["filter"]}


def _pruefe_reihenfolge(zaehler: dict, nenner: dict) -> None:
    """Zähler und Nenner vertauscht? Rechnen beide dasselbe über denselben Zeitraum und filtert nur der Nenner stärker,
    ist der Nenner ein Teil des Zählers: Ein Anteil hat den Teil aber im Zähler und das Ganze im Nenner (Messung 2)."""
    gleich = all(zaehler[k] == nenner[k] for k in ("funktion", "spalte", "zeitraum"))
    if gleich and _bedingungen_als_menge(zaehler) < _bedingungen_als_menge(nenner):
        raise IntentFehler(
            "Der Nenner rechnet nur über einen Teil der Zeilen des Zählers (zusätzlicher Filter nur im Nenner). Bei einem"
            " Anteil steht der Teil im Zähler und das Ganze im Nenner: Prüfe, ob Zähler und Nenner vertauscht sind"
        )


def _pruefe_anker(intent: dict, anker: list[str] | tuple, zeitspalte: str) -> None:
    """Jede Spalte aus der Beschreibung (in Backticks) muss in der Struktur vorkommen – wie die Anker-Prüfung in Schritt 2,
    aber mit einer Meldung in den Begriffen der Struktur."""
    teile = [intent["zaehler"]] + ([intent["nenner"]] if intent["nenner"]["funktion"] != "keiner" else [])
    benutzt = {t["spalte"] for t in teile} | {b["spalte"] for t in teile for b in t["filter"]} | {zeitspalte}
    if intent["form"] in {"je_gruppe", "rangliste"}:
        benutzt.add(intent["gruppierung"]["spalte"])
    fehlend = [a for a in anker if a not in benutzt]
    if fehlend:
        raise IntentFehler(
            f"Die Beschreibung nennt {', '.join(fehlend)}, die Struktur verwendet das nirgends. Prüfe, wozu die Spalte"
            " gehört: zur Funktion (spalte), zu einem Filter, zur Aufteilung (form je_gruppe oder rangliste mit"
            " gruppierung.spalte) oder zum Zeitbezug (zeitspalte)"
        )


# --- 3. Klartext ----------------------------------------------------------------------------------------------------

_FUNKTION_TEXT = {
    "summe": "Summe von {s}",
    "anzahl": "Anzahl der Zeilen",
    "durchschnitt": "Durchschnitt von {s}",
    "minimum": "kleinster Wert von {s}",
    "maximum": "größter Wert von {s}",
    "anzahl_verschieden": "Anzahl verschiedener Werte von {s}",
}
_ZEITRAUM_TEXT = {
    "juengster_monat": "im jüngsten Monat",
    "monat_davor": "im Monat davor",
    "juengstes_quartal": "im jüngsten Quartal",
    "quartal_davor": "im Quartal davor",
    "letzte_n_monate": "in den letzten {n} Monaten",
    "n_monate_davor": "in den {n} Monaten davor",
}
_EINHEIT_TEXT = {"monat": "Monat", "quartal": "Quartal", "jahr": "Jahr"}


def _teil_text(teil: dict, zeitspalte: str) -> str:
    text = _FUNKTION_TEXT[teil["funktion"]].format(s=teil["spalte"].strip())
    if teil["filter"]:
        text += ", nur wo " + " und ".join(f"{b['spalte']} {b['vergleich']} {b['wert']}" for b in teil["filter"])
    art = teil["zeitraum"]["art"]
    if art != "alle":
        text += " " + _ZEITRAUM_TEXT[art].format(n=teil["zeitraum"]["n"]) + f" (laut {zeitspalte})"
    return text


def klartext(intent: dict, zeitspalte: str = "") -> str:
    """Ein Satz, der beschreibt, was gerechnet wird – zum Nachlesen im Protokoll und später zur Bestätigung im Frontend."""
    form = intent["form"]
    if form == "nicht_berechenbar":
        return f"Nicht berechenbar: {intent['begruendung'].strip()}"
    wert = _teil_text(intent["zaehler"], zeitspalte)
    if intent["nenner"]["funktion"] != "keiner":
        wert += ", geteilt durch " + _teil_text(intent["nenner"], zeitspalte)
        if intent["prozent"]:
            wert += ", in Prozent"
    gruppe = intent["gruppierung"]["spalte"].strip()
    if form == "einzelwert":
        return f"Eine Zahl: {wert}."
    if form == "je_gruppe":
        return f"Je {gruppe}: {wert}."
    if form == "verlauf":
        return f"Je {_EINHEIT_TEXT[intent['gruppierung']['zeiteinheit']]} laut {zeitspalte}, ältester zuerst: {wert}."
    rang = intent["rangliste"]
    hoch = "höchsten" if rang["richtung"] == "absteigend" else "niedrigsten"
    return f"Die {rang['anzahl']} Werte von {gruppe} mit dem {hoch} Wert für: {wert}."


# --- 4. SQL ---------------------------------------------------------------------------------------------------------


def _literal(wert: str, typ: str) -> str:
    if _ist_zahl(typ):
        zahl = _als_zahl(wert)
        return str(int(zahl)) if zahl is not None and zahl.is_integer() else str(zahl)
    return "'" + wert.replace("'", "''") + "'"


def _quartal(ausdruck: str) -> str:
    """Kalenderquartal als sortierbarer Text, z. B. 2026-Q4 (ohne Ganzzahl-Division, die Schritt 2 sonst meldet)."""
    monat = f"strftime('%m', {ausdruck})"
    return (
        f"strftime('%Y', {ausdruck}) || CASE WHEN {monat} <= '03' THEN '-Q1' WHEN {monat} <= '06' THEN '-Q2'"
        f" WHEN {monat} <= '09' THEN '-Q3' ELSE '-Q4' END"
    )


def _zeitbedingung(zeitraum: dict, zeitspalte: str, tabelle: str) -> str:
    art, n, d = zeitraum["art"], zeitraum["n"], zeitspalte
    juengster = f"(SELECT MAX({d}) FROM {tabelle})"
    monatsanfang = f"date({juengster}, 'start of month', '{{}} months')"
    if art == "juengster_monat":
        return f"strftime('%Y-%m', {d}) = strftime('%Y-%m', {juengster})"
    if art == "monat_davor":
        return f"strftime('%Y-%m', {d}) = strftime('%Y-%m', {monatsanfang.format(-1)})"
    if art == "juengstes_quartal":
        return f"{_quartal(d)} = {_quartal(juengster)}"
    if art == "quartal_davor":
        return f"{_quartal(d)} = {_quartal(monatsanfang.format(-3))}"
    if art == "letzte_n_monate":
        return f"{d} >= {monatsanfang.format(-(n - 1))}"
    # n_monate_davor
    return f"{d} >= {monatsanfang.format(-(2 * n - 1))} AND {d} < {monatsanfang.format(-(n - 1))}"


def _bedingungen(teil: dict, typen: dict[str, str], zeitspalte: str, tabelle: str) -> list[str]:
    teile = [f"{b['spalte'].strip()} {b['vergleich']} {_literal(str(b['wert']).strip(), typen[b['spalte'].strip()])}" for b in teil["filter"]]
    if teil["zeitraum"]["art"] != "alle":
        teile.append(_zeitbedingung(teil["zeitraum"], zeitspalte, tabelle))
    return teile


def _aggregat(teil: dict, bedingung: str = "") -> str:
    """Aggregat des Teils; mit bedingung nur über die passenden Zeilen (CASE), damit Zähler und Nenner in einer Abfrage gehen."""
    funktion, spalte = teil["funktion"], teil["spalte"].strip()
    if funktion == "anzahl":
        return f"COUNT(CASE WHEN {bedingung} THEN 1 END)" if bedingung else "COUNT(*)"
    wert = f"CASE WHEN {bedingung} THEN {spalte} END" if bedingung else spalte
    sql = {"summe": "SUM", "durchschnitt": "AVG", "minimum": "MIN", "maximum": "MAX"}.get(funktion)
    return f"{sql}({wert})" if sql else f"COUNT(DISTINCT {wert})"


def baue_sql(intent: dict, tabelle: str, typen: dict[str, str], zeitspalte: str = "") -> str:
    """SQL zur geprüften Struktur. Ohne Nenner filtert WHERE; mit Nenner filtert jedes Aggregat für sich (CASE)."""
    zaehler = intent["zaehler"]
    nenner = intent["nenner"] if intent["nenner"]["funktion"] != "keiner" else None
    wo = ""
    if nenner:
        z = _aggregat(zaehler, " AND ".join(_bedingungen(zaehler, typen, zeitspalte, tabelle)))
        n = _aggregat(nenner, " AND ".join(_bedingungen(nenner, typen, zeitspalte, tabelle)))
        wert = f"{'100.0' if intent['prozent'] else '1.0'} * {z} / {n}"
    else:
        wert = _aggregat(zaehler)
        bedingungen = _bedingungen(zaehler, typen, zeitspalte, tabelle)
        wo = f" WHERE {' AND '.join(bedingungen)}" if bedingungen else ""

    form = intent["form"]
    if form == "einzelwert":
        return f"SELECT {wert} AS wert FROM {tabelle}{wo}"
    if form == "verlauf":
        einheit = intent["gruppierung"]["zeiteinheit"]
        schluessel = {"monat": f"strftime('%Y-%m', {zeitspalte})", "jahr": f"strftime('%Y', {zeitspalte})"}.get(einheit) or _quartal(zeitspalte)
        return f"SELECT {schluessel} AS zeitraum, {wert} AS wert FROM {tabelle}{wo} GROUP BY zeitraum ORDER BY zeitraum"
    gruppe = intent["gruppierung"]["spalte"].strip()
    sql = f"SELECT {gruppe}, {wert} AS wert FROM {tabelle}{wo} GROUP BY {gruppe}"
    if form == "rangliste":
        richtung = "DESC" if intent["rangliste"]["richtung"] == "absteigend" else "ASC"
        sql += f" ORDER BY wert {richtung} LIMIT {intent['rangliste']['anzahl']}"
    return sql


# --- Ablauf ---------------------------------------------------------------------------------------------------------


def erzeuge_sql(
    kpi: Kpi,
    schema: list[SpaltenInfo],
    tabelle: str,
    llm,
    db_pfad: str | Path,
    max_versuche: int = schritt2_query.STANDARD_MAX_VERSUCHE,
    beschreibungen: dict[str, str] | None = None,
    datumsspalten: list[str] | None = None,
) -> IntentErgebnis:
    """Wie schritt2_query.erzeuge_sql, aber über die Struktur. Liefert das geprüfte SQL und den Weg, oder wirft SqlFehler."""
    bekannt = {s.name for s in schema}
    fehlend = [a for a in kpi.referenzierte_spalten if a not in bekannt]
    if fehlend:  # gleiche Vorprüfung ohne Modell wie Schritt 2
        raise SqlFehler(f"KPI '{kpi.name}': Spalte(n) {', '.join(fehlend)} gibt es in den Daten nicht")

    daten = _Daten(tabelle, {s.name: s.typ for s in schema}, list(datumsspalten or []), db_pfad)
    notiere = getattr(llm, "protokolliere_pruefung", None)
    basis = baue_prompt(kpi, schema, tabelle, beschreibungen, datumsspalten)
    prompt = basis
    gescheitert: set[str] = set()
    for versuch in range(1, max(1, max_versuche) + 1):
        text = llm.antworte(prompt, SCHRITT, INTENT_SCHEMA, versuch=versuch)
        intent, sql, satz = None, "", ""
        try:
            intent = extrahiere_json(text)
            if not isinstance(intent, dict) or any(k not in intent for k in INTENT_SCHEMA["required"]):
                raise IntentFehler("Die Antwort muss ein JSON-Objekt mit allen Feldern der Struktur sein")
            intent = bereinige(intent)
            if intent["form"] == "nicht_berechenbar":
                if notiere:
                    notiere(SCHRITT, versuch, "", fehler="", zusatz={"intent": intent, "klartext": klartext(intent)})
                break  # Schritt 2 entscheidet selbst, ob die KPI wirklich nicht berechenbar ist
            zeitspalte = pruefe_intent(intent, daten, kpi.referenzierte_spalten, f"{kpi.name} {kpi.beschreibung}")
            satz = klartext(intent, zeitspalte)
            sql = baue_sql(intent, tabelle, daten.typen, zeitspalte)
            try:
                pruefe_sql(sql, kpi, schema, tabelle, db_pfad)
            except SqlPruefFehler as fehler:
                raise IntentFehler(f"Das daraus gebaute SQL besteht die Prüfung nicht: {fehler}") from None
            if notiere:
                notiere(SCHRITT, versuch, sql, zusatz={"intent": intent, "klartext": satz})
            return IntentErgebnis(sql, "intent", intent, satz)
        except (IntentFehler, ValueError, KeyError, TypeError, AttributeError) as fehler:
            meldung = str(fehler) if isinstance(fehler, ValueError) else f"Die Struktur ist unvollständig: {fehler}"
            if notiere:
                notiere(SCHRITT, versuch, sql, fehler=meldung, zusatz={"intent": intent, "klartext": satz})
            normal = json.dumps(intent, sort_keys=True, ensure_ascii=False) if intent is not None else text
            hinweis = (
                "Diese Struktur hast du schon in einem früheren Versuch geliefert, sie ist weiterhin ungültig. Ändere sie.\n"
                if normal in gescheitert
                else ""
            )
            gescheitert.add(normal)
            prompt = (
                f"{basis}\n\nDeine letzte Struktur war:\n{normal}\nSie ist ungültig: {meldung}\n{hinweis}"
                "Korrigiere sie und antworte erneut nur mit JSON."
            )
    sql = schritt2_query.erzeuge_sql(
        kpi, schema, tabelle, llm, db_pfad, max_versuche=max_versuche, beschreibungen=beschreibungen, datumsspalten=datumsspalten
    )
    return IntentErgebnis(sql, "schritt2")
