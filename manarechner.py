"""Mana-Rechner v1.2.0: Hypergeometrik fuer Laender und Farbquellen, Deck-Statistik und die Routen
    GET /api/mana und /api/starthand-sim.
DE: 1.2.0: starthand_sim() simuliert Starthaende in Serie (London-Mulligan, Screw, Flood, Schluesselkarte).
DE: Wahrscheinlichkeit fuer Laender und Farbquellen bis Zug k und Starthand-Statistik mit Mulligan; deck_stats()
    (Kurve, Farbsymbole, Laenderzahl) fuer seite_bauen.py, papierseite.py und den Deck-Vergleich.
    1.1.0: statistik.py und routen_mana.py hier zusammengefuehrt.
    GET /api/mana?karten=60&laender=24[&quellen=9][&spielen=1][&zug=8][&mind=1]: Eingaben werden hier geprueft.
    Reine Rechenfunktionen: kein Dateizugriff, kein Netz, kein Log von Eingaben.
EN: Odds for lands and colour sources by turn k (hypergeometric), opening hand with mulligan, deck statistics.
Aufruf / usage: python -I manarechner.py  (Selbsttest)  |  import manarechner; manarechner.alles(60, 24)
"""

import random
import re
from math import comb

VERSION = "1.2.0"
MAX_HAENDE = 5000
MIN_SIM = 20  # kleinere Decks haben nach Hand und 4 Zuegen keine Bibliothek mehr
MULL_MAX = 2  # bis 5 Karten
MAX_ZUG = 12
MAX_KARTEN = 250
HAND = 7
FARBEN = "WUBRG"
BASIC_FARBE = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}
ZAHL = re.compile(r"[0-9]{1,3}")


def pmf(N: int, K: int, n: int, k: int) -> float:
    """P(X = k) beim Ziehen von n aus N Karten mit K Treffern."""
    if k < 0 or k > K or n < k or n - k > N - K:
        return 0.0
    return comb(K, k) * comb(N - K, n - k) / comb(N, n)


def mindestens(N: int, K: int, n: int, k: int) -> float:
    """P(X >= k) mit n gezogenen Karten (n wird auf N begrenzt)."""
    n = min(max(n, 0), N)
    if k <= 0:
        return 1.0
    return min(1.0, max(0.0, 1.0 - sum(pmf(N, K, n, i) for i in range(k))))


p_mindestens = mindestens  # Name aus statistik.py (Tests, seite_bauen)


def gesehen(zug: int, spielen: bool = True, hand: int = HAND) -> int:
    """Karten, die bis (und mit) Zug `zug` gesehen wurden. Auf der Spielseite zieht Zug 1 nicht."""
    return hand + zug - 1 if spielen else hand + zug


def pruefen(N: int, K: int, zug: int = 1) -> None:
    """ValueError bei unsinnigen Zahlen (g_mana faengt das)."""
    for wert in (N, K, zug):
        if type(wert) is not int:
            raise ValueError("Ganzzahlen erwartet")
    if not 1 <= N <= MAX_KARTEN or not 0 <= K <= N or not 1 <= zug <= MAX_ZUG:
        raise ValueError("Zahl ausser Bereich")


def tabelle(N: int, K: int, spielen: bool = True, bis_zug: int = 8, bis_anzahl: int = 6) -> list:
    """Zeilen je Anzahl n = 1..bis_anzahl, Spalten je Zug 1..bis_zug: P(mindestens n Treffer)."""
    pruefen(N, K, bis_zug)
    return [
        [round(mindestens(N, K, gesehen(z, spielen), n), 4) for z in range(1, bis_zug + 1)]
        for n in range(1, bis_anzahl + 1)
    ]


def farbe(N: int, S: int, spielen: bool = True, bis_zug: int = 8, mind: int = 1) -> list:
    """P(mindestens `mind` Quellen einer Farbe) je Zug 1..bis_zug."""
    pruefen(N, S, bis_zug)
    if not 1 <= mind <= 4:
        raise ValueError("mind ausser Bereich")
    return [round(mindestens(N, S, gesehen(z, spielen), mind), 4) for z in range(1, bis_zug + 1)]


def starthand(N: int, L: int, hand: int = HAND, halten_von: int = 2, halten_bis: int = 5) -> dict:
    """Verteilung der Laenderzahl in der Starthand und P(behalten) mit Behalten bei halten_von..halten_bis Laendern."""
    pruefen(N, L)
    if not 1 <= hand <= N:
        raise ValueError("Handgroesse ausser Bereich")
    verteilung = [round(pmf(N, L, hand, k), 4) for k in range(0, hand + 1)]
    behalten = sum(pmf(N, L, hand, k) for k in range(halten_von, halten_bis + 1))
    return {"hand": hand, "verteilung": verteilung, "behalten": round(behalten, 4)}


def mulligan(N: int, L: int, halten_von: int = 2, halten_bis: int = 5, stufen: int = 3) -> dict:
    """Mulligan (London): jede Stufe zieht 7 Karten neu; hier zaehlt nur die Laenderzahl der 7 gezogenen.
    P(Stufe i wird gespielt) = (1-p)^i * p, die letzte Stufe nimmt den Rest. Erwartete Handgroesse = 7 - Stufe."""
    h = starthand(N, L, HAND, halten_von, halten_bis)
    p = h["behalten"]
    stufen = max(1, min(stufen, 6))
    wahr = [(1 - p) ** i * p for i in range(stufen)]
    wahr[-1] += (1 - p) ** stufen
    erwartet = sum(w * (HAND - i) for i, w in enumerate(wahr))
    return {"behalten7": h["behalten"], "stufen": [round(w, 4) for w in wahr], "erwartete_hand": round(erwartet, 3)}


def alles(N: int, L: int, S: int | None = None, spielen: bool = True, bis_zug: int = 8, mind: int = 1) -> dict:
    """Ein Aufruf fuer die Oberflaeche: Laender-Tabelle, optional Farbquellen, Starthand und Mulligan."""
    out = {
        "version": VERSION,
        "gesehen": [gesehen(z, spielen) for z in range(1, bis_zug + 1)],
        "laender": tabelle(N, L, spielen, bis_zug),
        "starthand": starthand(N, L),
        "mulligan": mulligan(N, L),
    }
    if S is not None:
        out["farbe"] = farbe(N, S, spielen, bis_zug, mind)
    return out


def deck_stats(fmt: str, main: dict, side: dict, db: dict) -> dict:
    """{"kurve","pips","basics","laender","p3","p2_7"}; leeres Deck liefert {}.

    p3 = P(mind. 3 Laender bis Zug 3) bei 7 + 2 (Anziehen: n=9) bzw. 7 + 3 (Ziehen: n=10);
    p2_7 = P(mind. 2 Laender in der Starthand aus 7).
    """
    import budget  # noqa: PLC0415 - erst bei Bedarf: haelt den Rechner ohne Projektmodule ladbar

    N = sum(main.values())
    if N <= 0:
        return {}
    kurve, pips, basics, K = [0] * 7, dict.fromkeys(FARBEN, 0), dict.fromkeys(FARBEN, 0), 0
    for name, n in main.items():
        c = db.get(name) or {}
        if "Land" in (c.get("typ") or ""):
            K += n
            if name in BASIC_FARBE:
                basics[BASIC_FARBE[name]] += n
            continue
        kurve[min(budget.manawert(c.get("kosten")), 6)] += n
        for grp in re.findall(r"\([^)]*\)|[WUBRG]", c.get("kosten") or ""):
            for f in set(grp) & set(FARBEN):
                pips[f] += n
    return {
        "kurve": kurve,
        "pips": pips,
        "basics": basics,
        "laender": K,
        "p3": {"play": mindestens(N, K, 9, 3), "draw": mindestens(N, K, 10, 3)},
        "p2_7": mindestens(N, K, 7, 2),
    }


def _unten(hand: list) -> int:
    """Karte fuers Unterlegen: Land bei mehr als 3 Laendern, sonst Nichtland, sonst ueberzaehlige Schluesselkarte."""
    if hand.count(1) > 3:
        return 1
    if 0 in hand:
        return 0
    if hand.count(2) > 1:
        return 2
    return 1 if 1 in hand else 2


def starthand_sim(N: int, L: int, K: int = 0, haende: int = 1000, seed: int | None = None) -> dict:
    """Simuliert `haende` Starthaende (London-Mulligan): N Karten, L Laender, K Kopien einer Schluesselkarte.
    Keep-Regel: 2 bis 5 Laender in den 7 gezogenen Karten = behalten, sonst Mulligan, spaetestens mit 5 Karten behalten.
    Unten ins Deck: Land bei mehr als 3 Laendern, sonst Nichtland. Screw/Flood = Laender bis Zug 4 (<3 / >5).
    Schluessel = P(mind. 1 Kopie bis Zug 3/4). Alle Anteile 0..1, je [Anziehen, Ziehen]. `seed` nur fuer Tests."""
    pruefen(N, L)
    if not MIN_SIM <= N or not 0 <= K <= N - L or not 1 <= haende <= MAX_HAENDE:
        raise ValueError("Zahl ausser Bereich")
    rng = random.Random(seed)  # noqa: S311 - Statistik, keine Kryptografie
    pool = [1] * L + [2] * K + [0] * (N - L - K)  # 1 Land, 2 Schluesselkarte
    keep0 = mulls = 0
    screw, flood, key = [0, 0], [0, 0], [[0, 0], [0, 0]]  # key[zug3/zug4][Anziehen/Ziehen]
    for _ in range(haende):
        for m in range(MULL_MAX + 1):
            rng.shuffle(pool)
            if 2 <= pool[:HAND].count(1) <= 5 or m == MULL_MAX:
                break
        keep0 += m == 0
        mulls += m
        hand = pool[:HAND]
        for _ in range(m):
            hand.remove(_unten(hand))
        folge = hand + pool[HAND:]
        for i in (0, 1):
            spielen = i == 0
            laender4 = folge[: gesehen(4, spielen, HAND - m)].count(1)
            screw[i] += laender4 < 3
            flood[i] += laender4 > 5
            for j, zug in enumerate((3, 4)):
                key[j][i] += 2 in folge[: gesehen(zug, spielen, HAND - m)]
    r = lambda a: [round(x / haende, 4) for x in a]  # noqa: E731
    out = {"haende": haende, "keep": round(keep0 / haende, 4), "mulligans": round(mulls / haende, 3)}
    out |= {"screw": r(screw), "flood": r(flood)}
    if K:
        out["schluessel"] = {"zug3": r(key[0]), "zug4": r(key[1])}
    return out


def g_sim(q):
    """GET /api/starthand-sim?karten=60&laender=24[&schluessel=4][&haende=1000]: nur Zahlen, nichts wird geloggt."""
    N, L, K = _int(q, "karten", 60), _int(q, "laender", None), _int(q, "schluessel", 0)
    h = q.get("haende", "1000")  # vierstellig (bis MAX_HAENDE), ZAHL erlaubt nur drei Stellen
    n = int(h) if isinstance(h, str) and re.fullmatch(r"[0-9]{1,4}", h) else -1
    if L is None or -1 in (N, L, K, n):
        return 400, {"fehler": {"de": "Eingabe ungültig.", "en": "Invalid input."}}
    try:
        return 200, starthand_sim(N, L, K, n)
    except ValueError:
        return 400, {"fehler": {"de": "Zahlen außerhalb des Bereichs.", "en": "Numbers out of range."}}


def _int(q: dict, key: str, standard: int | None) -> int | None:
    wert = q.get(key)
    if wert is None:
        return standard
    return int(wert) if isinstance(wert, str) and ZAHL.fullmatch(wert) else -1


def g_mana(q):
    """GET /api/mana: nur lesen, nichts wird geloggt."""
    N, L, S = _int(q, "karten", 60), _int(q, "laender", None), _int(q, "quellen", None)
    zug, mind = _int(q, "zug", 8), _int(q, "mind", 1)
    spielen = q.get("spielen", "1")
    if spielen not in ("0", "1") or L is None or -1 in (N, L, S, zug, mind) or not 1 <= mind <= 4:
        return 400, {"fehler": {"de": "Eingabe ungültig.", "en": "Invalid input."}}
    try:
        pruefen(N, L, zug)
        if S is not None:
            pruefen(N, S, zug)
        return 200, alles(N, L, S, spielen == "1", zug, mind)
    except ValueError:
        return 400, {"fehler": {"de": "Zahlen außerhalb des Bereichs.", "en": "Numbers out of range."}}


GET = {"/api/mana": g_mana, "/api/starthand-sim": g_sim}
POST: dict = {}


def selbsttest() -> None:
    assert abs(sum(pmf(60, 24, 7, k) for k in range(8)) - 1.0) < 1e-12  # noqa: S101
    assert mindestens(60, 24, 7, 0) == 1.0 and mindestens(60, 0, 7, 1) == 0.0  # noqa: S101
    assert tabelle(60, 24, True, 3)[0][0] < tabelle(60, 24, False, 3)[0][0] + 1e-9  # noqa: S101
    assert g_mana({"karten": "60", "laender": "24"})[0] == 200  # noqa: S101
    for boese in (
        {},
        {"laender": "x"},
        {"laender": "70"},
        {"laender": "24", "zug": "99"},
        {"laender": "24", "spielen": "2"},
    ):
        assert g_mana(boese)[0] == 400, boese  # noqa: S101
    try:
        pruefen(0, 0)
    except ValueError:
        return
    raise AssertionError("pruefen")


if __name__ == "__main__":
    selbsttest()
    print("manarechner ok", VERSION)
