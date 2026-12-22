"""Deck-Vergleich v1.1.0: Unterschiede, Kurve und Kosten zweier Decks (nur lesen), Route GET /api/deckvergleich.
DE: vergleiche() ist reine Rechnung auf geparsten Decks; laden() liest eine Deckdatei aus decks\\ bzw. decks\\papier.
    GET /api/deckvergleich?modus=arena|papier&a=<deck>&b=<deck>. Deck-IDs werden gegen den Deckordner geprueft (kein
    Pfad moeglich). 1.1.0: Route aus routen_deckvergleich.py hier, Kennzahlen aus manarechner.deck_stats.
EN: Differences, mana curve and mana cost of two decks. Read-only; nothing is logged.
Aufruf / usage: python -I deckvergleich.py  (Selbsttest)  |  import deckvergleich; deckvergleich.vergleiche(a, b)
"""

import ergebnisse
import manarechner

VERSION = "1.1.0"
MAX_LISTE = 150
MODI = ("arena", "papier")
_GLEICH = object()  # karten_b nicht angegeben


def _stats(fmt: str, main: dict, side: dict, karten: dict | None) -> dict:
    """Karten, Laender, Kurve und Manawert ohne Laender; ohne Kartendaten nur die Anzahl."""
    out = {"karten": sum(main.values()), "side": sum(side.values())}
    if not karten:
        return out
    st = manarechner.deck_stats(fmt, main, side, karten)
    if not st:
        return out
    nicht_land = sum(st["kurve"])
    summe = sum(i * n for i, n in enumerate(st["kurve"]))  # Stufe 6 steht fuer 6 und mehr
    out.update(
        {
            "laender": st["laender"],
            "kurve": st["kurve"],
            "pips": st["pips"],
            "manawert_summe": summe,
            "manawert_schnitt": round(summe / nicht_land, 2) if nicht_land else 0.0,
        }
    )
    return out


def vergleiche(a: tuple, b: tuple, karten: dict | None = None, karten_b=_GLEICH) -> dict:
    """a, b = (format, main{name:n}, side{name:n}) -> nur_a, nur_b, beide (mit Anzahl), Kennzahlen je Deck.
    karten gilt fuer A; karten_b fuer B (None = keine Daten), ohne Angabe ebenfalls karten (gleiches Format)."""
    if karten_b is _GLEICH:
        karten_b = karten
    fa, ma, sa = a[0], a[1], a[2]
    fb, mb, sb = b[0], b[1], b[2]
    nur_a = [[n, ma[n]] for n in sorted(ma) if n not in mb]
    nur_b = [[n, mb[n]] for n in sorted(mb) if n not in ma]
    beide = [[n, ma[n], mb[n]] for n in sorted(ma) if n in mb]
    gleich = sum(1 for x in beide if x[1] == x[2])
    geteilt = sum(min(x[1], x[2]) for x in beide)
    return {
        "version": VERSION,
        "nur_a": nur_a[:MAX_LISTE],
        "nur_b": nur_b[:MAX_LISTE],
        "beide": beide[:MAX_LISTE],
        "geteilt": geteilt,  # Karten, die in beiden Decks liegen (Summe der kleineren Anzahlen)
        "gleich_viele": gleich,
        "a": _stats(fa, ma, sa, karten),
        "b": _stats(fb, mb, sb, karten_b),
    }


def laden(modus: str, did: str) -> tuple:
    """(format, main, side) aus der Deckdatei; did muss vorher mit ergebnisse.deck_ok geprueft sein."""
    import deckbau  # noqa: PLC0415 - erst bei Bedarf

    fmt, main, side, _ = deckbau.parse(str(ergebnisse._ordner(modus) / f"{did}.txt"))
    return fmt, main, side


def g_deckvergleich(q):
    modus = q.get("modus", "arena")
    a, b = q.get("a"), q.get("b")
    if modus not in MODI or not ergebnisse.deck_ok(a, modus) or not ergebnisse.deck_ok(b, modus):
        return 400, {"fehler": {"de": "Deck oder Modus ungültig.", "en": "Invalid deck or mode."}}
    try:
        da, db_ = laden(modus, a), laden(modus, b)
        ka = kb = None
        if modus == "arena":
            import deckbau  # noqa: PLC0415

            ka = (deckbau.kartendb(da[0]) or {}).get("karten")
            kb = ka if db_[0] == da[0] else (deckbau.kartendb(db_[0]) or {}).get("karten")
        r = vergleiche(da, db_, ka, kb)
        r["format_a"], r["format_b"] = da[0], db_[0]
        return 200, r
    except (OSError, ValueError):
        return 503, {"fehler": {"de": "Deck nicht lesbar.", "en": "Deck not readable."}}


GET = {"/api/deckvergleich": g_deckvergleich}
POST: dict = {}


def selbsttest() -> None:
    r = vergleiche(("Standard", {"A": 4, "B": 2}, {}), ("Standard", {"B": 3, "C": 1}, {}))
    assert r["nur_a"] == [["A", 4]] and r["nur_b"] == [["C", 1]] and r["beide"] == [["B", 2, 3]]  # noqa: S101
    assert r["geteilt"] == 2 and r["gleich_viele"] == 0  # noqa: S101
    for boese in (
        {},
        {"a": "../app", "b": "x"},
        {"modus": "x", "a": "a", "b": "b"},
        {"a": "Nicht-Da", "b": "Nicht-Da"},
    ):
        assert g_deckvergleich(boese)[0] == 400, boese  # noqa: S101


if __name__ == "__main__":
    selbsttest()
    print("deckvergleich ok", VERSION)
