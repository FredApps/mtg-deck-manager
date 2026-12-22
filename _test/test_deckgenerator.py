"""Test v1.1.0 deckgenerator: 60 Karten, 4er-Grenze, Farben, Stufe, Determinismus, Eingabepruefung, Vorlage-zuerst, Route. Nur Fixture-Daten, nichts auf Platte.
Start: python -I _test\\test_deckgenerator.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app  # noqa: E402,F401
import deckgenerator as dg  # noqa: E402
import routen_deck as rd  # noqa: E402

FARBEN = "WUBRG"
LAND = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}


def pool() -> dict:
    """Je Farbe 40 Karten (Kreaturen, Zauber) in allen Seltenheiten, zwei Duallands je Paar, Basisländer, farblose Karten."""
    k = {}
    for ci, c in enumerate(FARBEN):
        for i in range(40):
            mw = 1 + i % 7
            kre = i % 2 == 0
            k[f"{c}-Karte-{i}"] = {
                "seltenheit": ("common", "uncommon", "rare", "mythic")[i % 4],
                "set": "tst", "nr": str(ci * 100 + i),
                "besitz": (i % 5) if ci < 3 else 0,  # W, U, B: teilweise Besitz; R, G: keiner
                "kosten": str(max(0, mw - 1)) + c if mw > 1 else c,
                "typ": "Cre" if kre else "Inst",
                "pt": f"{mw}/{mw + 1}" if kre else "",
                "text": "Flying. Draw a card." if i % 3 == 0 else "Destroy target creature." if not kre else "",
                "farbe": c, "sets": ["TST"],
            }
    for i in range(10):
        k[f"Farblos-{i}"] = {"seltenheit": "common", "set": "tst", "nr": f"9{i}", "besitz": 4, "kosten": str(2 + i % 3),
                             "typ": "Art/Cre", "pt": "2/2", "text": "", "farbe": "", "sets": ["TST"]}
    for a in range(5):
        for b in range(a + 1, 5):
            ca, cb = FARBEN[a], FARBEN[b]
            for j in range(2):
                k[f"Dual-{ca}{cb}-{j}"] = {"seltenheit": "rare" if j else "common", "set": "tst", "nr": f"7{a}{b}{j}",
                                           "besitz": 4 if j == 0 and a < 3 else 0, "kosten": "", "typ": "Land", "pt": "",
                                           "text": f"{{T}}: Add {{{ca}}} or {{{cb}}}.", "farbe": "", "sets": ["TST"]}
    for c, n in LAND.items():
        k[n] = {"seltenheit": "land", "set": "tst", "nr": "1", "besitz": 59, "kosten": "", "typ": "Land", "pt": "",
                "text": "", "farbe": "", "sets": ["TST"]}
    return k


def zaehle(text: str) -> dict:
    out = {}
    for z in text.splitlines():
        if z[:1].isdigit():
            n, rest = z.split(" ", 1)
            out[rest.split(" (")[0]] = out.get(rest.split(" (")[0], 0) + int(n)
    return out


class Generator(unittest.TestCase):
    def setUp(self):
        self.k = pool()

    def test_60_karten_max4_farben(self):
        for fmt, farben, stufe, strat in [("Standard", "UR", 3, "Tempo"), ("Historic", "W", 1, "Aggro"), ("Standard", "WUB", 5, "Control"),
                                          ("Standard", "auto", 4, "Ramp"), ("Standard", "GR", 2, ""), ("Alchemy", "BG", 3, "Combo")]:
            r = dg.deck(self.k, fmt, farben, stufe, strat)
            z = zaehle(r["text"])
            self.assertEqual(sum(z.values()), 60, (farben, stufe, strat))
            erlaubt = set(r["farben"])
            for n, c in z.items():
                if n not in LAND.values():
                    self.assertLessEqual(c, 4, n)
                    self.assertTrue(set(self.k[n]["farbe"]) <= erlaubt, n)
                    if n.startswith("Dual-"):
                        self.assertTrue(set(n[5:7]) <= erlaubt, n)
            lands = sum(c for n, c in z.items() if "Land" in self.k[n]["typ"])
            self.assertEqual(lands, dg.STRAT[r["strategie"]][0], (farben, strat))
            for n in z:
                self.assertTrue(n in LAND.values() or n in self.k)
            self.assertTrue(r["text"].startswith(f"# Format: {fmt}\n# Stufe: P{stufe}\n# Strategie: {r['strategie']}\n"))

    def test_basislaender_nach_farbe(self):
        r = dg.deck(self.k, "Standard", "W", 4, "Aggro")
        z = zaehle(r["text"])
        self.assertEqual({n for n in z if n in LAND.values()}, {"Plains"})

    def test_p1_nur_besitz_und_commons(self):
        for stufe in (1, 2):
            r = dg.deck(self.k, "Standard", "UB", stufe, "Midrange")
            for n, c in zaehle(r["text"]).items():
                if n in LAND.values():
                    continue
                k = self.k[n]
                if k["seltenheit"] in ("rare", "mythic"):
                    self.assertGreaterEqual(k["besitz"], c, n)
            self.assertEqual(r["fehlt"]["rare"] + r["fehlt"]["mythic"], 0)

    def test_p3_hoechstens_wenige_fehlende_rares(self):
        r = dg.deck(self.k, "Standard", "RG", 3, "Midrange", "egal")  # kein Besitz in R, G
        self.assertLessEqual(r["fehlt"]["rare"] + r["fehlt"]["mythic"], dg.MAX_FEHL_RARE_P3)

    def test_p5_weist_fehlende_aus(self):
        r = dg.deck(self.k, "Standard", "RG", 5, "Midrange", "egal")
        self.assertGreater(sum(r["fehlt"].values()), 0)
        self.assertEqual(sum(r["fehlt"].values()), sum(e["n"] for e in r["fehlt_karten"]))

    def test_deterministisch(self):
        a = dg.deck(self.k, "Standard", "UR", 3, "Tempo")
        b = dg.deck(pool(), "Standard", "UR", 3, "Tempo")
        self.assertEqual(a, b)

    def test_auto_nimmt_besitz_farben(self):
        self.assertEqual(dg.beste_farben(self.k), "WU")  # R, G ohne Besitz; Gleichstand W/U/B -> Reihenfolge
        self.assertEqual(dg.deck(self.k, "Standard", "auto", 3)["farben"], "WU")

    def test_auswahl_besitz_nie_mehr_als_besitz(self):
        for stufe in (1, 3, 5):
            r = dg.deck(self.k, "Standard", "WUB", stufe, "Midrange", "besitz")
            for n, c in zaehle(r["text"]).items():
                if n not in LAND.values():
                    self.assertGreater(self.k[n]["besitz"], 0, n)
                    self.assertLessEqual(c, self.k[n]["besitz"], n)
            self.assertEqual(sum(r["fehlt"].values()), 0)

    def test_auswahl_wildcards_ueberschreitet_nicht(self):
        wild = {"common": 3, "uncommon": 2, "rare": 1, "mythic": 0}
        for farben in ("RG", "WUB"):
            r = dg.deck(self.k, "Standard", farben, 5, "Midrange", "wildcards", wild)
            self.assertEqual(r["wildcards"], "ok")
            for k, v in r["fehlt"].items():
                self.assertLessEqual(v, wild[k], k)
        # Besitz zuerst: ohne jede Wildcard gleich "besitz"
        null = dict.fromkeys(dg.SELT, 0)
        a = dg.deck(self.k, "Standard", "WUB", 5, "Aggro", "wildcards", null)
        b = dg.deck(self.k, "Standard", "WUB", 5, "Aggro", "besitz")
        self.assertEqual(a["text"], b["text"])

    def test_auswahl_wildcards_ohne_zahlen_wie_besitz(self):
        a = dg.deck(self.k, "Standard", "WUB", 4, "Tempo", "wildcards", None)
        self.assertEqual(a["wildcards"], "keine")
        self.assertEqual(a["text"], dg.deck(self.k, "Standard", "WUB", 4, "Tempo", "besitz")["text"])
        self.assertEqual(sum(a["fehlt"].values()), 0)

    def test_auswahl_egal_ohne_grenze(self):
        r = dg.deck(self.k, "Standard", "RG", 5, "Midrange", "egal")
        self.assertGreater(sum(r["fehlt"].values()), 30)  # R, G ohne Besitz

    def test_auswahl_pruefung(self):
        for bad in ("alles", "BESITZ", 3, ["egal"], {}):
            with self.assertRaises(ValueError, msg=str(bad)):
                dg.deck(self.k, "Standard", "UR", 3, "", bad)
        for ok in (None, "", "besitz", "wildcards", "egal"):
            dg.deck(self.k, "Standard", "UR", 3, "", ok)

    def test_wildcards_datei(self):
        import json, tempfile
        alt = dg.deckbau.HERE
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as d:
            dg.deckbau.HERE = d
            try:
                self.assertIsNone(dg.wildcards())  # fehlt
                (Path(d) / "wildcards.json").write_text(json.dumps({"common": 5, "uncommon": 4, "rare": 3, "mythic": 2, "stand": "x"}))
                self.assertEqual(dg.wildcards(), {"common": 5, "uncommon": 4, "rare": 3, "mythic": 2})
                (Path(d) / "wildcards.json").write_text('{"common": "x"}')
                self.assertIsNone(dg.wildcards())
                (Path(d) / "wildcards.json").write_text("[1]")
                self.assertIsNone(dg.wildcards())
            finally:
                dg.deckbau.HERE = alt

    def test_name_und_strategie_standard(self):
        r = dg.deck(self.k, "Standard", "UR", 3, "")
        self.assertEqual(r["anzeige"], "P3 - Izzet - Midrange")
        self.assertEqual(r["name"], {"farben": "UR", "thema": "", "strategie": "Midrange", "stufe": 3, "budget": False})
        self.assertIn("kein Meta-Deck", r["hinweis"]["de"])

    def test_kleiner_pool_fuellt_mit_basislaendern(self):
        klein = {n: v for n, v in self.k.items() if n.startswith("W-Karte-0") or n in LAND.values()}
        r = dg.deck(klein, "Standard", "W", 5, "Aggro")
        self.assertEqual(sum(zaehle(r["text"]).values()), 60)
        self.assertTrue(r["warnungen"])

    def test_eingabepruefung(self):
        for args in [("Nix", "UR", 3, ""), ("Standard", "XX", 3, ""), ("Standard", "UU", 3, ""), ("Standard", "", 3, ""), ("Standard", "C", 3, ""),
                     ("Standard", "UR", 0, ""), ("Standard", "UR", 6, ""), ("Standard", "UR", "3", ""), ("Standard", "UR", True, ""),
                     ("Standard", "UR", 3, "Foo"), ("Standard", None, 3, ""), (None, "UR", 3, ""), ("Commander", "UR", 3, ""),
                     ("../x", "UR", 3, ""), ("Standard", "UR", 3, 5)]:
            with self.assertRaises(ValueError, msg=str(args)):
                dg.deck(self.k, *args)
        with self.assertRaises(ValueError):
            dg.deck({}, "Standard", "UR", 3, "")


class Fake:
    """vorlagen-Ersatz."""

    def __init__(self, liste):
        self.l, self.gefragt, self.karte = liste, [], "W-Karte-4"  # Besitz 4, common

    def liste(self, modus, fmt, farben, stufe):
        self.gefragt.append((modus, fmt, farben, stufe))
        return {"vorlagen": self.l}

    def text(self, modus, vid):
        return {"text": f"Deck\n4 {self.karte}", "name": {"farben": "UR", "thema": "", "strategie": "Tempo", "stufe": 3, "budget": False}}


def eintrag(i, passt="genau", strat="Tempo"):
    return {"id": f"eigen:{i}", "quelle": "eigen", "anzeige": f"P3 - {i}", "passt": passt, "strategie": strat}


class VorlageZuerst(unittest.TestCase):
    def setUp(self):
        self.alt = dg.vorlagen, dg.deckbau.kartendb
        dg.deckbau.kartendb = lambda fmt: {"karten": pool()}
        self.wild = dg.wildcards
        dg.wildcards = lambda: {"common": 1, "uncommon": 1, "rare": 0, "mythic": 0}

    def tearDown(self):
        dg.vorlagen, dg.deckbau.kartendb = self.alt
        del dg.wildcards  # zurueck auf die Modulfunktion
        dg.wildcards = self.wild

    def test_vorlage_gewinnt_erste_genau(self):
        dg.vorlagen = Fake([eintrag("a", "aehnlich"), eintrag("b"), eintrag("c")])
        r = dg.erzeugen("arena", "Standard", "UR", 3)
        self.assertEqual((r["quelle"], r["vorlage"]["id"], r["text"]), ("vorlage", "eigen:b", "Deck\n4 W-Karte-4"))
        self.assertEqual(dg.vorlagen.gefragt, [("arena", "Standard", "UR", 3)])

    def test_ohne_vorlage_generiert(self):
        for liste in ([], [eintrag("a", "aehnlich")]):
            dg.vorlagen = Fake(liste)
            r = dg.erzeugen("arena", "Standard", "UR", 3, "Tempo")
            self.assertEqual(r["quelle"], "generiert")
            self.assertEqual(sum(zaehle(r["text"]).values()), 60)

    def test_gewaehlte_strategie_filtert_vorlagen(self):
        dg.vorlagen = Fake([eintrag("a", strat="Control")])
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3, "Tempo")["quelle"], "generiert")
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3, "Control")["quelle"], "vorlage")
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3)["quelle"], "vorlage")  # ohne Wahl: jede Strategie

    def test_vorlage_gegen_auswahl_gilt_nicht(self):
        fb = Fake([eintrag("a")])
        dg.vorlagen = fb
        fb.karte = "R-Karte-1"  # uncommon, Besitz 0: 4 Kopien fehlen, Wildcards: 1 uncommon
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3, "", "besitz")["quelle"], "generiert")
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3, "", "wildcards")["quelle"], "generiert")
        r = dg.erzeugen("arena", "Standard", "UR", 3, "", "egal")
        self.assertEqual((r["quelle"], r["fehlt"]["uncommon"]), ("vorlage", 4))
        dg.wildcards = lambda: {"common": 0, "uncommon": 4, "rare": 0, "mythic": 0}
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3, "", "wildcards")["quelle"], "vorlage")
        dg.wildcards = lambda: None  # keine Zahlen: wie "besitz"
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3, "", "wildcards")["quelle"], "generiert")
        fb.karte = "Unbekannt"  # nicht im Pool: nicht pruefbar
        self.assertEqual(dg.erzeugen("arena", "Standard", "UR", 3, "", "besitz")["quelle"], "generiert")

    def test_zweite_vorlage_wenn_erste_verstoesst(self):
        class Zwei(Fake):
            def text(self, modus, vid):
                return super().text(modus, vid) | {"text": "Deck\n4 " + ("R-Karte-1" if vid == "eigen:a" else "W-Karte-4")}

        dg.vorlagen = Zwei([eintrag("a"), eintrag("b")])
        r = dg.erzeugen("arena", "Standard", "UR", 3, "", "besitz")
        self.assertEqual(r["vorlage"]["id"], "eigen:b")

    def test_papier_und_unsinn_abgelehnt(self):
        dg.vorlagen = Fake([])
        for args in [("papier", "Standard", "UR", 3), ("arena", "Standard", "UR", 9), ("arena", "Nix", "UR", 3)]:
            with self.assertRaises(ValueError):
                dg.erzeugen(*args)

    def test_pool_fehlt(self):
        dg.vorlagen = Fake([])
        dg.deckbau.kartendb = lambda fmt: None
        with self.assertRaises(ValueError) as c:
            dg.erzeugen("arena", "Standard", "UR", 3)
        self.assertEqual(c.exception.args[0], "pool")


class Route(unittest.TestCase):
    def setUp(self):
        self.alt = dg.vorlagen, dg.deckbau.kartendb
        dg.vorlagen = Fake([])
        dg.deckbau.kartendb = lambda fmt: {"karten": pool()}

    def tearDown(self):
        dg.vorlagen, dg.deckbau.kartendb = self.alt

    def test_ok(self):
        c, j = rd.p_erzeugen({"modus": "arena", "format": "Standard", "farben": "UR", "stufe": 3, "strategie": "Tempo"})
        self.assertEqual((c, j["quelle"]), (200, "generiert"))
        self.assertEqual(j["auswahl"], "wildcards")  # Standard
        c, j = rd.p_erzeugen({"modus": "arena", "format": "Standard", "farben": "UR", "stufe": 3, "auswahl": "egal"})
        self.assertEqual((c, j["auswahl"]), (200, "egal"))

    def test_boese(self):
        for b in ({"auswahl": "alles"}, {"auswahl": 1}, {"format": "Nix"}, {"farben": "C"}, {"stufe": "3"}, {"stufe": 9}, {"modus": "papier"}, {"strategie": "x;y"}, {"strategie": "Foo"}):
            self.assertEqual(rd.p_erzeugen({"modus": "arena", "format": "Standard", "farben": "UR", "stufe": 3} | b)[0], 400, b)

    def test_route_eingetragen_und_selbsttest(self):
        self.assertIs(rd.POST["/api/deck/erzeugen"], rd.p_erzeugen)
        rd.selbsttest()


if __name__ == "__main__":
    unittest.main()
