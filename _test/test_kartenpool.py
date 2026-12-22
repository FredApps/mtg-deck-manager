"""test_kartenpool 1.0.0: Test von kartenpool.py mit Fixture-Daten in einem Temp-Ordner, ohne Netz. Start: python -I _test\\test_kartenpool.py"""

import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import deckbau  # noqa: E402
import kartenpool  # noqa: E402
import papiersammlung  # noqa: E402
import preise  # noqa: E402


def arena(n, kosten, typ, farbe, selten, besitz, text=""):
    return {
        "seltenheit": selten,
        "besitz": besitz,
        "kosten": kosten,
        "typ": typ,
        "farbe": farbe,
        "text": text,
        "pt": "",
        "set": "x",
        "nr": "1",
    }


ARENA = {
    "Opt": arena("Opt", "U", "Inst", "U", "common", 4),
    "Shock": arena("Shock", "R", "Inst", "R", "common", 0),
    "Lightning Helix": arena("", "RW", "Inst", "WR", "uncommon", 2),
    "Sol Ring": arena("", "1", "Art", "", "uncommon", 1),
    "Forest": arena("", "", "Land", "", "common", 99),
    "Relentless Rats": arena(
        "",
        "1B",
        "Cre",
        "B",
        "common",
        4,
        "A deck can have any number of cards named Relentless Rats.",
    ),
    "Seven Dwarves": arena(
        "",
        "1R",
        "Cre",
        "R",
        "common",
        1,
        "A deck can have up to seven cards named Seven Dwarves.",
    ),
    "Big Thing": arena("", "6RR", "Cre", "R", "mythic", 0),
    "Huge Thing": arena("", "9", "Art", "", "rare", 1),
}


def sf(name, cmc, mana, tl, col, ident, rar, legal, eur="1.00"):
    lg = {f: ("legal" if f in legal else "not_legal") for f in ("standard", "pioneer", "modern", "commander")}
    return {
        "id": name,
        "name": name,
        "cmc": cmc,
        "mana_cost": mana,
        "type_line": tl,
        "colors": col,
        "color_identity": ident,
        "rarity": rar,
        "legalities": lg,
        "games": ["paper"],
        "prices": {"eur": eur},
    }


def pk(kosten, typ, farbe, ident, selten, legal, mx=4, eur=None, mw=0):
    lg = {f: f in legal for f in ("standard", "pioneer", "modern", "commander")}
    return {
        "kosten": kosten,
        "typ": typ,
        "mw": mw,
        "farbe": farbe,
        "ident": ident,
        "selten": selten,
        "legal": lg,
        "max": mx,
        "eur": eur,
    }


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=HERE)
        r = Path(self.tmp.name)
        (r / "out").mkdir()
        self.alt = (
            deckbau.HERE,
            preise.ROOT,
            papiersammlung.DATEI,
            preise._http,
            kartenpool._jetzt,
        )
        deckbau.HERE, preise.ROOT, papiersammlung.DATEI = str(r), r, r / "sam.json"
        deckbau._cache.clear()
        deckbau._stand.clear()
        (r / "out" / "karten_Standard.json").write_text(
            json.dumps({"format": "Standard", "karten": ARENA}), encoding="utf-8"
        )
        std = {
            "Opt": pk(
                "U",
                "Inst",
                "U",
                "U",
                None,
                "standard pioneer modern commander".split(),
                eur=0.2,
                mw=1,
            )
            | {"selten": "common"},
            "Bolt": pk(
                "R",
                "Inst",
                "R",
                "R",
                "common",
                ["standard", "commander"],
                eur=0.5,
                mw=1,
            ),
            "Plains": pk("", "Land", "", "W", "common", ["standard", "commander"], mx="x"),
        }
        (r / "out" / "papier_standard.json").write_text(json.dumps({"stand": "x", "karten": std}), encoding="utf-8")
        kar = {
            "Counterspell": pk(
                "UU",
                "Inst",
                "U",
                "U",
                "uncommon",
                ["modern", "commander"],
                eur=2.0,
                mw=2,
            ),
            "Wrath": pk("2WW", "Sorc", "W", "W", "rare", ["pioneer"], mw=4),
            "Legend": pk("1UR", "Cre", "UR", "UR", "mythic", ["modern", "commander"], mw=3),
            "Fire // Ice": pk("1R", "Inst", "R", "RU", "uncommon", ["modern"], mw=2),
        }
        (r / "out" / "papier_karten.json").write_text(
            json.dumps({"stand": "x", "karten": kar | {"Fire": kar["Fire // Ice"]}}),
            encoding="utf-8",
        )
        papiersammlung.DATEI.write_text(
            json.dumps({"stand": "x", "karten": {"Opt": 2, "Counterspell": 1}}),
            encoding="utf-8",
        )
        self.http = []
        self.zeit = [1_000_000.0]
        kartenpool._jetzt = lambda: self.zeit[0]

    def tearDown(self):
        (
            deckbau.HERE,
            preise.ROOT,
            papiersammlung.DATEI,
            preise._http,
            kartenpool._jetzt,
        ) = self.alt
        deckbau._cache.clear()
        deckbau._stand.clear()
        self.tmp.cleanup()

    def namen(self, r):
        return [k["name"] for k in r["karten"]]


class Arena(Basis):
    def test_vollstaendig(self):
        r = kartenpool.suchen("arena", "Standard", {}, 1)
        self.assertEqual(r["gesamt"], len(ARENA))
        self.assertEqual(r["quelle"], "arena")
        self.assertFalse(r["unvollstaendig"])

    def test_filter(self):
        s = lambda **f: self.namen(kartenpool.suchen("arena", "Standard", f, 1))  # noqa: E731
        self.assertEqual(s(q="helix"), ["Lightning Helix"])
        self.assertEqual(s(farben="R", modus="genau"), ["Big Thing", "Seven Dwarves", "Shock"])
        self.assertEqual(
            sorted(s(farben="R", modus="enthalten")),
            ["Big Thing", "Lightning Helix", "Seven Dwarves", "Shock"],
        )
        self.assertEqual(s(farben="WR", modus="genau"), ["Lightning Helix"])
        self.assertEqual(s(farben="C"), ["Forest", "Huge Thing", "Sol Ring"])
        self.assertEqual(s(typ="Art"), ["Huge Thing", "Sol Ring"])
        self.assertEqual(s(mw=1), ["Opt", "Shock", "Sol Ring"])
        self.assertEqual(s(mw=0), ["Forest"])
        self.assertEqual(s(mw=7), ["Big Thing", "Huge Thing"])  # 7+ = 8 und 9
        self.assertEqual(s(mw=2), ["Lightning Helix", "Relentless Rats", "Seven Dwarves"])
        self.assertEqual(s(selten="mythic"), ["Big Thing"])
        self.assertEqual(s(besitz=True, typ="Inst"), ["Lightning Helix", "Opt"])
        self.assertEqual(s(q="o", sort="mw")[:2], ["Forest", "Opt"])

    def test_max(self):
        k = {z["name"]: z["max"] for z in kartenpool.suchen("arena", "Standard", {}, 1)["karten"]}
        self.assertEqual(
            (k["Opt"], k["Forest"], k["Relentless Rats"], k["Seven Dwarves"]),
            (4, "x", "x", 7),
        )

    def test_seiten(self):
        big = {f"Karte {i:03d}": arena("", "1", "Inst", "U", "common", 0) for i in range(130)}
        (Path(deckbau.HERE) / "out" / "karten_Standard.json").write_text(json.dumps({"karten": big}), encoding="utf-8")
        deckbau._cache.clear()
        deckbau._stand.clear()
        r1, r3 = (
            kartenpool.suchen("arena", "Standard", {}, 1),
            kartenpool.suchen("arena", "Standard", {}, 3),
        )
        self.assertEqual(
            (len(r1["karten"]), r1["gesamt"], len(r3["karten"]), r3["seite"]),
            (60, 130, 10, 3),
        )

    def test_ungueltig(self):
        self.assertEqual(kartenpool.suchen("arena", "Pioneer", {}, 1)["gesamt"], 0)
        self.assertEqual(kartenpool.suchen("xx", "Standard", {}, 1)["gesamt"], 0)
        self.assertIn("meldung", kartenpool.suchen("arena", "Standard", {"q": "a@b"}, 1))
        self.assertIn("meldung", kartenpool.suchen("arena", "Standard", {"q": "x" * 41}, 1))
        self.assertEqual(
            kartenpool.suchen("arena", "Historic", {}, 1)["gesamt"], 0
        )  # Datei fehlt: Meldung statt Absturz


class PapierLokal(Basis):
    def setUp(self):
        super().setUp()
        preise._http = lambda *a, **k: self.fail("kein Netz ohne online=True")

    def test_standard(self):
        r = kartenpool.suchen("papier", "Standard", {}, 1)
        self.assertEqual(self.namen(r), ["Bolt", "Opt", "Plains"])
        self.assertFalse(r["unvollstaendig"])
        z = {k["name"]: k for k in r["karten"]}
        self.assertEqual(
            (
                z["Opt"]["besitz"],
                z["Opt"]["max"],
                z["Plains"]["max"],
                z["Bolt"]["legal"],
            ),
            (2, 4, "x", True),
        )
        self.assertEqual(z["Opt"]["eur"], 0.2)

    def test_modern_unvollstaendig_und_doppelkarte(self):
        r = kartenpool.suchen("papier", "Modern", {}, 1)
        self.assertTrue(r["unvollstaendig"] and r["meldung"])
        self.assertEqual(
            self.namen(r), ["Counterspell", "Fire // Ice", "Legend", "Opt"]
        )  # Fire und Fire // Ice nur einmal

    def test_commander(self):
        r = kartenpool.suchen("papier", "Commander", {"farben": "UR", "modus": "genau"}, 1)
        self.assertEqual(self.namen(r), ["Legend"])  # Farbfilter ueber ident
        r = kartenpool.suchen("papier", "Commander", {}, 1)
        mx = {k["name"]: k["max"] for k in r["karten"]}
        self.assertEqual((mx["Opt"], mx["Plains"]), (1, "x"))
        self.assertEqual(
            self.namen(kartenpool.suchen("papier", "Commander", {"besitz": True}, 1)),
            ["Counterspell", "Opt"],
        )

    def test_pioneer(self):
        self.assertEqual(
            self.namen(kartenpool.suchen("papier", "Pioneer", {"selten": "rare"}, 1)),
            ["Wrath"],
        )


class Online(Basis):
    def fake(self, seiten=None, fehler=None):
        def http(url, daten=None):
            self.http.append(url)
            if fehler:
                raise fehler
            n = len(self.http)
            return {
                "data": [
                    sf(
                        f"Treffer {n}",
                        2,
                        "{1}{U}",
                        "Creature",
                        ["U"],
                        ["U"],
                        "rare",
                        ["modern"],
                    )
                ],
                "has_more": True,
                "next_page": f"https://api.scryfall.com/cards/search?page={n + 1}",
            }

        preise._http = http

    def test_zwei_seiten_und_cache(self):
        self.fake()
        f = {
            "q": "treffer",
            "farben": "U",
            "modus": "genau",
            "typ": "Cre",
            "mw": 2,
            "selten": "rare",
        }
        r = kartenpool.suchen("papier", "Modern", f, 1, online=True)
        self.assertEqual(
            (len(self.http), r["quelle"], r["gesamt"], r["unvollstaendig"]),
            (2, "scryfall", 2, False),
        )
        q = self.http[0]
        for teil in (
            "legal%3Amodern",
            "game%3Apaper",
            "c%3DU",
            "t%3Acreature",
            "mv%3D2",
            "r%3Arare",
            "%22treffer%22",
            "unique=cards",
        ):
            self.assertIn(teil, q)
        self.assertEqual(r["karten"][0]["mw"], 2)
        r2 = kartenpool.suchen("papier", "Modern", f, 1, online=True)  # Cache
        self.assertEqual((len(self.http), r2["gesamt"]), (2, 2))
        self.assertTrue((Path(preise.ROOT) / "out" / "scryfall_suche.json").exists())
        self.zeit[0] += 8 * 86400  # abgelaufen
        kartenpool.suchen("papier", "Modern", f, 1, online=True)
        self.assertEqual(len(self.http), 4)

    def test_commander_abfrage(self):
        self.fake()
        kartenpool.suchen(
            "papier",
            "Commander",
            {"farben": "WU", "modus": "enthalten"},
            1,
            online=True,
        )
        self.assertIn("id%3E%3DWU", self.http[0])

    def test_cache_grenze(self):
        e = {str(i): {"t": self.zeit[0] + i, "karten": []} for i in range(305)}
        kartenpool._cache_schreiben(e)
        d = kartenpool._cache_lesen()
        self.assertEqual(len(d), 300)
        self.assertNotIn("0", d)

    def test_offline_und_429(self):
        for fehler in (
            OSError("weg"),
            urllib.error.HTTPError("u", 429, "x", {}, io.BytesIO(b"")),
        ):
            self.fake(fehler=fehler)
            r = kartenpool.suchen("papier", "Modern", {"q": "x"}, 1, online=True)
            self.assertEqual((r["gesamt"], "meldung" in r), (0, True))

    def test_404_keine_treffer(self):
        self.fake(fehler=urllib.error.HTTPError("u", 404, "x", {}, io.BytesIO(b"")))
        r = kartenpool.suchen("papier", "Modern", {"q": "zzz"}, 1, online=True)
        self.assertEqual(r["gesamt"], 0)
        self.assertIn("Treffer", r["meldung"]["de"])

    def test_suchtext_und_arena_ohne_netz(self):
        self.fake()
        self.assertIn(
            "meldung",
            kartenpool.suchen("papier", "Modern", {"q": "a;b"}, 1, online=True),
        )
        kartenpool.suchen("arena", "Standard", {}, 1, online=True)  # online gilt nur fuer Papier
        self.assertEqual(self.http, [])

    def test_besitz_online(self):
        self.fake()
        (Path(preise.ROOT) / "sam.json").write_text(
            json.dumps({"stand": "x", "karten": {"Treffer 1": 1}}), encoding="utf-8"
        )
        r = kartenpool.suchen("papier", "Modern", {"besitz": True}, 1, online=True)
        self.assertEqual(self.namen(r), ["Treffer 1"])


if __name__ == "__main__":
    unittest.main()
