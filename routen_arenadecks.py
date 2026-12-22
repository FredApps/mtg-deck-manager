"""routen_arenadecks 1.0.0: Routen fuer "Decks aus Arena holen" / "Get decks from Arena".
DE: GET /api/arena/decks -> {decks, alte}; POST /api/arena/decks/import {keys: [12 Hex], alte_in_papierkorb: bool}.
    Eingaben streng geprueft (keys nur [0-9a-f]{12}, hoechstens 200), Origin-Pruefung macht app.py.
    Gesperrt wie Speichern/Umbenennen/Loeschen (A.lock; offenes Umbenennen-Journal = 409). Danach deckbau.py je
    geholtem Deck und die Seite neu bauen. Im Log nur Anzahlen und Fehlertypen, nie Decknamen oder IDs.
EN: Routes for fetching decks from the Arena log. Strict input checks, same lock as save/rename/delete.
"""

import logging
import os
import traceback

import arenadecks

VERSION = "1.0.0"
log = logging.getLogger("routen_arenadecks")
MAX_KEYS = 200


def _fehler(code: int, de: str, en: str) -> tuple:
    return code, {"ok": False, "fehler": {"de": de, "en": en}}


def _app():
    import routen  # noqa: PLC0415 - erst zur Laufzeit: routen importiert dieses Modul

    return routen.A


def _gesperrt() -> tuple | None:
    import umbenennen  # noqa: PLC0415

    if umbenennen.offen():
        return _fehler(409, "Altes Umbenennen offen, erst reparieren.", "Previous rename still open, repair first.")
    return None


def _intern(e: Exception) -> tuple:
    """Unerwarteter Fehler: nur Typ und Codezeile ins Log (der Text koennte Logdaten enthalten)."""
    tb = traceback.extract_tb(e.__traceback__)
    ort = f"{os.path.basename(tb[-1].filename)}:{tb[-1].lineno}" if tb else "?"
    log.error("arena decks fehler %s %s", type(e).__name__, ort)
    return _fehler(500, "Unerwarteter Fehler, Details in logs\\app.log.", "Unexpected error, details in logs\\app.log.")


def keys_ok(keys) -> bool:
    return (
        isinstance(keys, list)
        and 0 < len(keys) <= MAX_KEYS
        and all(isinstance(k, str) and arenadecks.KEY_RE.fullmatch(k) for k in keys)
    )


def g_decks(q):
    try:
        decks = arenadecks.liste()
        return 200, {"decks": decks, "alte": arenadecks.alte_anzahl(), "tage": arenadecks.TAGE, "min": arenadecks.MIN_KARTEN}
    except arenadecks.Fehler as e:
        log.info("arena decks liste %s", e.art)
        return 503, {"ok": False, "art": e.art, "fehler": e.meldung()}
    except Exception as e:  # noqa: BLE001
        return _intern(e)


def p_import(d):
    keys, alte = d.get("keys"), d.get("alte_in_papierkorb", False)
    if not keys_ok(keys) or not isinstance(alte, bool):
        return _fehler(400, "Auswahl ungültig.", "Invalid selection.")
    if (g := _gesperrt()) is not None:
        return g
    app = _app()
    if not app.lock.acquire(blocking=False):
        return _fehler(409, "Ein Lauf ist noch nicht fertig.", "A run is still in progress.")
    st = getattr(app, "state", None)
    if isinstance(st, dict):
        st["busy"] = True  # langer Lauf: der Waechter beendet die App nicht
    try:
        r = arenadecks.importieren(keys, alte)
        for g in r["geholt"]:
            app.run([*app.PY, "deckbau.py", g["id"]])  # out\deck_<id>.arena.txt fuer die Seite
        ok, teile = app.bauen("", nur_seite=True) if r["geholt"] or r["verschoben"] else (True, [])
        return 200, {**r, "gebaut": ok, "teile": [list(t) for t in teile]}
    except arenadecks.Fehler as e:
        log.info("arena decks import %s", e.art)
        return 503, {"ok": False, "art": e.art, "fehler": e.meldung()}
    except Exception as e:  # noqa: BLE001
        return _intern(e)
    finally:
        if isinstance(st, dict):
            st["busy"] = False
        app.lock.release()


GET = {"/api/arena/decks": g_decks}
POST = {"/api/arena/decks/import": p_import}


def selbsttest() -> None:
    """Ungueltige Eingaben geben 400, ohne Dateien, ohne Log und ohne Server."""
    for boese in (
        None,
        [],
        "abcdef012345",
        ["ABCDEF012345"],
        ["abcdef01234"],
        ["abcdef0123456"],
        ["../x"],
        [5],
        ["abcdef012345\n"],
        ["abcdef012345"] * 201,
    ):
        assert p_import({"keys": boese})[0] == 400, boese  # noqa: S101
    assert p_import({"keys": ["abcdef012345"], "alte_in_papierkorb": "ja"})[0] == 400  # noqa: S101
