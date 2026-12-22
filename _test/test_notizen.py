"""Test v1.0.0 notizen: lesen == schreiben, Grenzen, ID-Pruefung, Papier getrennt, kein Text im Log. Schreibt nur in einen Temp-Ordner unter _test.
Start: python -I _test\\test_notizen.py
"""

import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ergebnisse  # noqa: E402
import notizen  # noqa: E402


class Notizen(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=Path(__file__).resolve().parent))
        self.alt = ergebnisse.HERE
        ergebnisse.HERE = self.tmp

    def tearDown(self):
        ergebnisse.HERE = self.alt
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_lesen_gleich_schreiben(self):
        self.assertEqual(notizen.lesen("Izzet-Tempo", "arena"), {"text": "", "stand": ""})
        t = "Zeile 1\n\tEingerückt äöü\nZeile 3"
        r = notizen.schreiben("Izzet-Tempo", "arena", t)
        self.assertTrue(r["ok"] and r["stand"])
        self.assertEqual(notizen.lesen("Izzet-Tempo", "arena")["text"], t)
        self.assertEqual(notizen.schreiben("Izzet-Tempo", "arena", "")["ok"], True)
        self.assertEqual(notizen.lesen("Izzet-Tempo", "arena")["text"], "")

    def test_crlf_zu_lf(self):
        notizen.schreiben("a", "arena", "x\r\ny\rz")
        self.assertEqual(notizen.pfad("a", "arena").read_bytes(), b"x\ny\nz")

    def test_ablage_getrennt(self):
        notizen.schreiben("a", "papier", "p")
        self.assertEqual(notizen.pfad("a", "papier"), self.tmp / "decks" / "papier" / "notizen" / "a.md")
        self.assertEqual(notizen.pfad("a", "arena"), self.tmp / "decks" / "notizen" / "a.md")
        self.assertEqual(notizen.lesen("a", "arena")["text"], "")

    def test_grenzen(self):
        self.assertTrue(notizen.schreiben("a", "arena", "x" * 8000)["ok"])
        for bad in ("x" * 8001, "a\x00b", "a\x1bb", "a\x7fb", "a\x0bb"):
            with self.assertRaises(ValueError, msg=repr(bad[:5])):
                notizen.schreiben("a", "arena", bad)
        with self.assertRaises(ValueError):
            notizen.schreiben("a", "arena", None)
        self.assertEqual(notizen.lesen("a", "arena")["text"], "x" * 8000)  # nichts ueberschrieben

    def test_id_streng(self):
        for bad in (
            "../x",
            "..",
            "a/b",
            "a\\b",
            "",
            "CON",
            "nul",
            "Com1",
            "LPT9",
            "x" * 61,
            ".x",
            "a.b",
            "a b",
            None,
            5,
        ):
            with self.assertRaises(ValueError, msg=repr(bad)):
                notizen.pfad(bad, "arena")
        with self.assertRaises(ValueError):
            notizen.pfad("a", "alt")
        self.assertFalse((self.tmp / "decks").exists())  # Fehler legen nichts an

    def test_log_ohne_text(self):
        with self.assertLogs("notizen", "INFO") as lg:
            notizen.schreiben("a", "arena", "GEHEIMTEXT")
        self.assertIn("id=a laenge=10", lg.output[0])
        self.assertNotIn("GEHEIMTEXT", "".join(lg.output))

    def test_gleichzeitige_schreiber(self):
        fehler = []

        def lauf():
            try:
                for _ in range(25):
                    notizen.schreiben("a", "arena", "y" * 2000)
            except OSError as e:
                fehler.append(type(e).__name__)

        faeden = [threading.Thread(target=lauf) for _ in range(6)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        self.assertEqual(fehler, [])
        self.assertEqual(notizen.lesen("a", "arena")["text"], "y" * 2000)

    def test_kein_tmp_zurueck(self):
        notizen.schreiben("a", "arena", "x")
        self.assertEqual([p.name for p in notizen.pfad("a", "arena").parent.iterdir()], ["a.md"])


if __name__ == "__main__":
    unittest.main()
