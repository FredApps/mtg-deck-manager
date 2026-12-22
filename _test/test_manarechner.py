"""Test v1.0.0 des Mana-Rechners (manarechner.py, routen_mana.py): bekannte Werte, Grenzen, Route. Schreibt nichts.
Start: python -I _test\test_manarechner.py
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import manarechner as m  # noqa: E402
import manarechner as routen_mana  # noqa: E402  Backend-Umbau: Route aus routen_mana.py


class Rechner(unittest.TestCase):
    def test_pmf_summe_eins(self):
        self.assertAlmostEqual(sum(m.pmf(60, 24, 7, k) for k in range(8)), 1.0, places=12)

    def test_bekannter_wert(self):
        # 60 Karten, 24 Laender, 7 Karten: P(0 Laender) = C(36,7)/C(60,7) = 8347680 / 386206920 (von Hand gerechnet)
        self.assertAlmostEqual(m.pmf(60, 24, 7, 0), 8347680 / 386206920, places=12)

    def test_mindestens_grenzen(self):
        self.assertEqual(m.mindestens(60, 24, 7, 0), 1.0)
        self.assertEqual(m.mindestens(60, 0, 7, 1), 0.0)
        self.assertAlmostEqual(m.mindestens(10, 10, 5, 5), 1.0)

    def test_gesehen(self):
        self.assertEqual(m.gesehen(1, True), 7)
        self.assertEqual(m.gesehen(1, False), 8)
        self.assertEqual(m.gesehen(4, True), 10)

    def test_tabelle_steigt_mit_zug_und_faellt_mit_anzahl(self):
        t = m.tabelle(60, 24, True, 8, 6)
        self.assertEqual(len(t), 6)
        for zeile in t:
            self.assertEqual(zeile, sorted(zeile))
        for z in range(8):
            spalte = [t[n][z] for n in range(6)]
            self.assertEqual(spalte, sorted(spalte, reverse=True))

    def test_ziehen_hilft(self):
        self.assertGreaterEqual(m.tabelle(60, 24, False, 4)[1][0], m.tabelle(60, 24, True, 4)[1][0])

    def test_starthand_und_mulligan(self):
        s = m.starthand(60, 24)
        self.assertAlmostEqual(sum(s["verteilung"]), 1.0, places=2)
        self.assertGreater(s["behalten"], 0.8)
        g = m.mulligan(60, 24)
        self.assertAlmostEqual(sum(g["stufen"]), 1.0, places=2)
        self.assertTrue(6.5 < g["erwartete_hand"] <= 7)

    def test_pruefen(self):
        for bad in ((0, 0, 1), (60, 61, 1), (60, -1, 1), (60, 24, 0), (60, 24, 13), (251, 24, 1), (60.0, 24, 1)):
            with self.assertRaises(ValueError, msg=str(bad)):
                m.pruefen(*bad)

    def test_farbe(self):
        f = m.farbe(60, 9, True, 6, 1)
        self.assertEqual(f, sorted(f))
        with self.assertRaises(ValueError):
            m.farbe(60, 9, True, 6, 5)


class Route(unittest.TestCase):
    def test_gut(self):
        code, a = routen_mana.g_mana({"karten": "60", "laender": "24", "quellen": "9", "spielen": "0", "zug": "5"})
        self.assertEqual(code, 200)
        self.assertEqual(len(a["laender"][0]), 5)
        self.assertEqual(len(a["farbe"]), 5)

    def test_boese_eingaben(self):
        for q in (
            {},
            {"laender": "x"},
            {"laender": "-1"},
            {"laender": "70"},
            {"laender": "24", "zug": "99"},
            {"laender": "24", "spielen": "2"},
            {"laender": "24", "quellen": "70"},
            {"laender": "24", "mind": "9"},
            {"laender": "24; DROP"},
            {"laender": "1234"},
        ):
            self.assertEqual(routen_mana.g_mana(q)[0], 400, q)

    def test_sim_route(self):
        code, a = routen_mana.g_sim({"karten": "60", "laender": "24", "schluessel": "4", "haende": "200"})
        self.assertEqual((code, a["haende"]), (200, 200))
        # viele Kopien einer Schluesselkarte (z. B. Rat Colony): Unterlegen darf nicht scheitern
        for n, l, k in ((60, 24, 30), (60, 24, 36), (20, 0, 20)):
            m.starthand_sim(n, l, k, 2000, seed=3)
        # so ruft die Oberflaeche auf: vierstellige Haende-Zahl
        self.assertEqual(routen_mana.g_sim({"karten": "60", "laender": "24", "haende": "1000"})[0], 200)
        self.assertIn("schluessel", a)
        for q in (
            {},
            {"laender": "x"},
            {"laender": "24", "haende": "5001"},
            {"laender": "24", "haende": "0"},
            {"laender": "24", "karten": "10"},
            {"laender": "58", "schluessel": "4"},
        ):
            self.assertEqual(routen_mana.g_sim(q)[0], 400, q)
        self.assertIn("/api/starthand-sim", routen_mana.GET)


class Simulation(unittest.TestCase):
    def test_nur_laender_flood(self):
        r = m.starthand_sim(40, 40, haende=300, seed=1)
        self.assertEqual(r["flood"], [1.0, 1.0])
        self.assertEqual(r["screw"], [0.0, 0.0])
        self.assertEqual(r["mulligans"], 2.0)  # 7 Laender: immer Mulligan, mit 5 Karten behalten

    def test_17_von_60_plausibel(self):
        r = m.starthand_sim(60, 17, 4, 2000, seed=7)
        self.assertEqual(r, m.starthand_sim(60, 17, 4, 2000, seed=7))  # fester Seed = gleiche Zahlen
        self.assertTrue(0.5 < r["keep"] < 0.8, r)  # Mittel 2 Laender: 2 bis 5 ist oft knapp
        self.assertTrue(0.05 < r["screw"][0] < 0.35, r)
        self.assertLessEqual(r["screw"][1], r["screw"][0])  # Ziehen sieht eine Karte mehr
        self.assertLess(r["flood"][0], 0.1)
        self.assertLessEqual(r["schluessel"]["zug3"][0], r["schluessel"]["zug4"][0])
        # 4 Kopien, ca. 10 Karten: ~0,40 ohne Mulligan; London-Mulligan waehlt die Hand, daher etwas hoeher
        self.assertTrue(0.35 < r["schluessel"]["zug4"][0] < 0.6, r)

    def test_ohne_schluessel_kein_feld(self):
        self.assertNotIn("schluessel", m.starthand_sim(60, 24, haende=10, seed=1))

    def test_grenzen(self):
        for bad in ((19, 8, 0, 10), (60, 24, 40, 10), (60, 24, 0, 5001), (60, 24, 0, 0)):
            with self.assertRaises(ValueError, msg=str(bad)):
                m.starthand_sim(*bad)

    def test_selbsttests(self):
        m.selbsttest()
        routen_mana.selbsttest()


if __name__ == "__main__":
    unittest.main()
