"""Test v1.0.0 des Deck-Vergleichs (deckvergleich.py, routen_deckvergleich.py): Unterschiede, Kennzahlen, Route. Schreibt nichts.
Start: python -I _test\test_deckvergleich.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import deckvergleich as dv  # noqa: E402
import deckvergleich as rd  # noqa: E402  Backend-Umbau: Route aus routen_deckvergleich.py

KARTEN = {
    "Wald": {"typ": "Basic Land", "kosten": ""},
    "Elf": {"typ": "Creature", "kosten": "G"},
    "Riese": {"typ": "Creature", "kosten": "3GG"},
    "Blitz": {"typ": "Instant", "kosten": "R"},
}
A = ("Standard", {"Wald": 24, "Elf": 4, "Riese": 4, "Blitz": 2}, {"Elf": 1})
B = ("Standard", {"Wald": 22, "Elf": 4, "Blitz": 4}, {})


class Vergleich(unittest.TestCase):
    def test_unterschiede(self):
        r = dv.vergleiche(A, B)
        self.assertEqual(r["nur_a"], [["Riese", 4]])
        self.assertEqual(r["nur_b"], [])
        self.assertEqual(r["beide"], [["Blitz", 2, 4], ["Elf", 4, 4], ["Wald", 24, 22]])
        self.assertEqual(r["gleich_viele"], 1)
        self.assertEqual(r["geteilt"], 2 + 4 + 22)

    def test_symmetrie(self):
        r1, r2 = dv.vergleiche(A, B), dv.vergleiche(B, A)
        self.assertEqual(r1["nur_a"], r2["nur_b"])
        self.assertEqual(r1["geteilt"], r2["geteilt"])

    def test_gleiche_decks(self):
        r = dv.vergleiche(A, A)
        self.assertEqual((r["nur_a"], r["nur_b"]), ([], []))
        self.assertEqual(r["gleich_viele"], len(A[1]))

    def test_leere_decks(self):
        r = dv.vergleiche(("Standard", {}, {}), ("Standard", {}, {}), KARTEN)
        self.assertEqual(r["beide"], [])
        self.assertEqual(r["a"], {"karten": 0, "side": 0})

    def test_kennzahlen_mit_kartendaten(self):
        r = dv.vergleiche(A, B, KARTEN)
        a = r["a"]
        self.assertEqual(a["karten"], 34)
        self.assertEqual(a["laender"], 24)
        self.assertEqual(a["kurve"][1], 4 + 2)  # Elf (1) und Blitz (1)
        self.assertEqual(a["kurve"][5], 4)  # Riese: 3GG = 5
        self.assertEqual(a["manawert_summe"], 6 * 1 + 4 * 5)
        self.assertAlmostEqual(a["manawert_schnitt"], 26 / 10, places=2)
        self.assertEqual(r["b"]["kurve"][1], 8)

    def test_gemischte_formate_eigene_kartendaten(self):
        hist = ("Historic", B[1], B[2])
        r = dv.vergleiche(A, hist, KARTEN, KARTEN)
        self.assertEqual((r["a"]["laender"], r["b"]["laender"]), (24, 22))
        r = dv.vergleiche(A, hist, KARTEN, None)  # B ohne Daten: nur A hat Kennzahlen
        self.assertIn("laender", r["a"])
        self.assertNotIn("laender", r["b"])

    def test_ohne_kartendaten_nur_anzahlen(self):
        r = dv.vergleiche(A, B, None)
        self.assertEqual(r["a"], {"karten": 34, "side": 1})

    def test_liste_begrenzt(self):
        gross = ("Standard", {f"K{i:03d}": 1 for i in range(300)}, {})
        r = dv.vergleiche(gross, ("Standard", {}, {}))
        self.assertEqual(len(r["nur_a"]), dv.MAX_LISTE)

    def test_route_lehnt_boeses_ab(self):
        for q in ({}, {"a": "../app", "b": "x"}, {"modus": "x", "a": "a", "b": "b"}, {"a": "Nicht-Da", "b": "Nicht-Da"},
                  {"a": "a b", "b": "c"}, {"modus": "papier", "a": "../x", "b": "y"}):
            self.assertEqual(rd.g_deckvergleich(q)[0], 400, q)

    def test_selbsttests(self):
        dv.selbsttest()
        rd.selbsttest()


if __name__ == "__main__":
    unittest.main()
