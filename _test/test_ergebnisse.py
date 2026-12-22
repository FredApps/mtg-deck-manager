"""v1.2.0 Test ergebnisse.py (modus, Papier-Felder, Siegquote) in einem Wegwerf-Ordner: python -I _test\test_ergebnisse.py"""

import sys
import tempfile
import unittest
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))
import ergebnisse as e  # noqa: E402


class Erg(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (HIER / "ergebnisse").mkdir(exist_ok=True)
        cls.tmp = tempfile.TemporaryDirectory(dir=HIER / "ergebnisse")
        t = Path(cls.tmp.name)
        (t / "decks" / "papier").mkdir(parents=True)
        (t / "decks" / "a.txt").write_text("4 Opt\n", encoding="utf-8")
        (t / "decks" / "papier" / "p.txt").write_text("4 Opt\n", encoding="utf-8")
        e.HERE, e.DATEI, e.PAPIER = t, t / "ea.json", t / "ep.json"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_deck_ok_je_modus(self):
        self.assertTrue(e.deck_ok("a") and e.deck_ok("p", "papier"))
        self.assertFalse(e.deck_ok("p") or e.deck_ok("a", "papier") or e.deck_ok("a", "xyz"))
        self.assertFalse(e.deck_ok("../a", "papier") or e.deck_ok(None, "papier"))

    def test_arena_unveraendert(self):
        r = e.match_eintragen({"deck": "a", "erg": "S", "gt": "ignoriert", "ev": "a@b"})
        self.assertEqual(r[-1][:2][1], "S")
        self.assertEqual(len(r[-1]), 2)  # Arena: kein Papier-Feld, keine Pruefung
        self.assertTrue(e.DATEI.exists() and not e.PAPIER.exists())
        r = e.match_eintragen({"deck": "a", "erg": "N", "gegner": "?"})
        self.assertEqual(r[-1][2], {"g": "?", "q": "hand"})
        self.assertEqual(len(e.match_eintragen({"deck": "a", "erg": "weg"})), 1)

    def test_papier_felder(self):
        r = e.match_eintragen({"deck": "p", "erg": "S", "modus": "papier", "sp": "2-1", "gt": "Rot Aggro", "ev": "FNM"})
        self.assertEqual(r[-1][2], {"q": "hand", "sp": "2-1", "gt": "Rot Aggro", "ev": "FNM"})
        self.assertTrue(e.PAPIER.exists())
        self.assertNotIn("p", e.lesen())  # Arena-Datei bleibt getrennt
        r = e.match_eintragen({"deck": "p", "erg": "N", "modus": "papier"})
        self.assertEqual(len(r[-1]), 2)  # ohne Felder kein 3. Element
        self.assertEqual(len(e.match_eintragen({"deck": "p", "erg": "weg", "modus": "papier"})), 1)

    def test_papier_ungueltig(self):
        basis = {"deck": "p", "erg": "S", "modus": "papier"}
        for extra in (
            {"ev": "a@b.de"},
            {"gt": "x@y"},
            {"ev": "12345"},
            {"gt": "Tel 0123456789"},
            {"ev": "x" * 41},
            {"gt": 5},
            {"sp": "2:1"},
            {"sp": "123-1"},
            {"sp": 3},
        ):
            self.assertIsNone(e.match_eintragen({**basis, **extra}), extra)
        for b in ({"modus": "xyz"}, {"deck": "a"}, {"deck": "../p"}, {"erg": "X"}):
            self.assertIsNone(e.match_eintragen({**basis, **b}), b)

    def test_weg_meldet_geloescht(self):
        (e.HERE / "decks" / "w.txt").write_text("4 Opt\n", encoding="utf-8")
        with e.LOCK:
            e.schreiben_roh({"w": [["2026-12-01", "S", {"q": "log", "m": "0123456789abcdef"}]]})
        liste, weg = e.match_aendern({"deck": "w", "erg": "weg"})
        self.assertFalse(weg)  # nur Log-Eintrag: nichts geloescht
        self.assertEqual(len(liste), 1)
        liste, weg = e.match_aendern({"deck": "w", "erg": "S"})
        self.assertFalse(weg)
        liste, weg = e.match_aendern({"deck": "w", "erg": "weg"})
        self.assertTrue(weg)
        self.assertEqual(len(liste), 1)
        self.assertIsNone(e.match_aendern({"deck": "../w", "erg": "weg"}))

    def test_ziffern_trenner(self):
        """A4: Komma und Unterstrich zaehlen als Trenner einer Telefonnummer."""
        for s in (
            "0151,2345,678",
            "0151_2345_678",
            "0151 2345 678",
            "0151#2345#678",
            "0151'2345'678",
            "0151&2345&678",
            "0151)2345(678",
        ):
            self.assertFalse(e.frei_ok(s), s)
        self.assertTrue(e.frei_ok("Rot, Deck 1"))

    def test_offen_kaputt_wirft(self):
        """A19: kaputte ergebnisse_offen.json wird nicht als leer gelesen."""
        alt = e.OFFEN
        e.OFFEN = e.HERE / "kaputt_offen.json"
        try:
            self.assertEqual(e.offen_lesen_roh(), {})  # fehlt = leer
            e.OFFEN.write_text("{kaputt", encoding="utf-8")
            with self.assertRaises(ValueError):
                e.offen_lesen_roh()
        finally:
            e.OFFEN = alt

    def test_siegquote(self):
        e.match_eintragen({"deck": "p", "erg": "S", "modus": "papier", "gt": "Rot"})
        e.match_eintragen({"deck": "p", "erg": "N", "modus": "papier", "gt": "Rot"})
        e.match_eintragen({"deck": "p", "erg": "S", "modus": "papier", "gegner": "?"})
        q = e.siegquote("p", "papier")
        je = {x["g"]: x for x in q["je_gegner"]}
        self.assertEqual(je["t:Rot"]["n"], 2)
        self.assertEqual(je["t:Rot"]["name"], "Rot")
        self.assertEqual(je["?"]["s"], 1)
        self.assertEqual(q["gesamt"][1], len(e.lesen("papier")["p"]))
        self.assertEqual(e.siegquote("p")["gesamt"], [0, 0])  # Arena-Modus leer

    def test_weg_loescht_nur_handeintraege(self):
        e.schreiben_roh(
            {
                "a": [
                    ["2026-12-01", "S", {"q": "log", "m": "x"}],
                    ["2026-12-01", "N"],
                    ["2026-12-02", "S", {"q": "log", "m": "y"}],
                ]
            }
        )
        r = e.match_eintragen({"deck": "a", "erg": "weg"})
        self.assertEqual([x[2]["m"] for x in r if len(x) > 2], ["x", "y"])  # der Handeintrag in der Mitte ging weg
        self.assertEqual(len(r), 2)
        r = e.match_eintragen({"deck": "a", "erg": "weg"})  # nur noch Log-Eintraege: nichts loeschen
        self.assertEqual(len(r), 2)
        e.schreiben_roh({})

    def test_aendern_und_loeschen_mitten_in_der_liste(self):
        (Path(e.HERE) / "decks" / "b.txt").write_text("4 Opt\n", encoding="utf-8")
        e.schreiben_roh(
            {
                "a": [
                    ["2026-12-01", "S"],
                    ["2026-12-02", "N", {"q": "log", "m": "x"}],
                    ["2026-12-03", "N"],
                    ["2026-12-04", "S"],
                ],
                "b": [["2026-12-02", "S"], ["2026-12-05", "N"]],
            }
        )
        # falscher Datumsschluessel oder Log-Eintrag: abgelehnt, nichts geschrieben
        for idx, datum in ((2, "2026-12-04"), (1, "2026-12-02"), (9, "2026-12-03"), (True, "2026-12-01")):
            self.assertIsNone(e.match_aendern({"deck": "a", "erg": "weg", "idx": idx, "datum": datum}))
            self.assertIsNone(e.match_aendern({"deck": "a", "erg": "aendern", "idx": idx, "datum": datum, "neu": "S"}))
        # bisheriges Ergebnis passt nicht (Nachbar am selben Tag): abgelehnt
        self.assertIsNone(e.match_aendern({"deck": "a", "erg": "weg", "idx": 2, "datum": "2026-12-03", "alt": "S"}))
        self.assertEqual(len(e.lesen()["a"]), 4)
        self.assertIsNone(e.match_aendern({"deck": "a", "erg": "aendern", "idx": 2, "datum": "2026-12-03", "neu": "X"}))
        # Ergebnis aendern, Position bleibt
        r, _ = e.match_aendern({"deck": "a", "erg": "aendern", "idx": 2, "datum": "2026-12-03", "neu": "S"})
        self.assertEqual([x[1] for x in r], ["S", "N", "S", "S"])
        # anderem Deck zuordnen: chronologisch einsortiert
        r, _ = e.match_aendern(
            {"deck": "a", "erg": "aendern", "idx": 2, "datum": "2026-12-03", "neu": "N", "ziel": "b"}
        )
        self.assertEqual(len(r), 3)
        self.assertEqual([x[0] for x in e.lesen()["b"]], ["2026-12-02", "2026-12-03", "2026-12-05"])
        self.assertIsNone(
            e.match_aendern(
                {"deck": "a", "erg": "aendern", "idx": 0, "datum": "2026-12-01", "neu": "S", "ziel": "../x"}
            )
        )
        # gezielt loeschen mitten in der Liste
        r, weg = e.match_aendern({"deck": "a", "erg": "weg", "idx": 0, "datum": "2026-12-01"})
        self.assertTrue(weg)
        self.assertEqual([x[0] for x in r], ["2026-12-02", "2026-12-04"])
        e.schreiben_roh({})

    def test_selbsttest(self):
        e.selbsttest()


if __name__ == "__main__":
    unittest.main()
