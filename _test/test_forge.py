"""test_forge 1.1.0: Forge-Export und Ausgabe-Parser ohne echten Forge-Lauf. Start: python -I _test\\test_forge.py"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ergebnisse  # noqa: E402
import forge  # noqa: E402

AUSGABE = """Error handling registered!
Card 'X' was not assigned to any set
Upcoming set 'Y'
Match Result: Ai(1)-DM-a: 1 Ai(2)-DMmeta-b: 0
Game Outcome: Turn 7
An unsupported card was requested: "Foo Bar" from "null".
Game Outcome: Turn 10
Match Result: Ai(1)-DM-a: 1 Ai(2)-DMmeta-b: 2
"""


class T(unittest.TestCase):
    def test_dck(self):
        self.assertEqual(
            forge.dck("DM-x", {"Lightning Bolt": 4, "Fire // Ice": 1}, {"Negate": 2}),
            "[metadata]\nName=DM-x\n[Main]\n4 Lightning Bolt\n1 Fire // Ice\n[Sideboard]\n2 Negate\n",
        )
        self.assertNotIn("[Sideboard]", forge.dck("DM-x", {"A": 1}, {}))

    def test_dck_kommandeur(self):
        """Brawl/Commander: side ist der Kommandeur -> [Commander] vor [Main], nie [Sideboard]."""
        self.assertEqual(
            forge.dck("DM-x", {"Opt": 1, "Island": 98}, {"Iron Man, Titan of Innovation": 1}, True),
            "[metadata]\nName=DM-x\n[Commander]\n1 Iron Man, Titan of Innovation\n[Main]\n1 Opt\n98 Island\n",
        )
        with tempfile.TemporaryDirectory(dir=forge.HERE / "_test") as t:
            p = Path(t) / "k.txt"
            p.write_text("# Format: Brawl\nCommander\n1 K\n\nDeck\n2 A\n", encoding="utf-8")
            self.assertEqual(forge._lesen(p), ({"A": 2}, {"K": 1}, "Brawl"))
            p.write_text("# Format: Standard\nDeck\n2 A\n\nSideboard\n1 B\n", encoding="utf-8")
            self.assertEqual(forge._lesen(p), ({"A": 2}, {"B": 1}, "Standard"))

    def test_ordner_und_sim_sperre(self):
        """Brawl/Commander: Ordner brawl bzw. commander; die Meta-Simulation lehnt sie mit 400 ab."""
        with tempfile.TemporaryDirectory(dir=forge.HERE / "_test") as t:
            alt = os.environ.get("MTG_FORGE_DIR")
            os.environ["MTG_FORGE_DIR"] = t
            (Path(t) / "forge.profile.properties").write_text("userDir=user\n", encoding="utf-8")  # nie nach %APPDATA%
            try:
                forge._schreibe_dck("DM-k", {"A": 1}, {"K": 1}, "Brawl")
                forge._schreibe_dck("DM-c", {"A": 1}, {"K": 1}, "Commander")
                forge._schreibe_dck("DM-s", {"A": 1}, {}, "Standard")
                d = Path(t) / "user" / "decks"
                self.assertIn("[Commander]", (d / "brawl" / "DM-k.dck").read_text(encoding="utf-8"))
                self.assertTrue((d / "commander" / "DM-c.dck").is_file())
                self.assertTrue((d / "constructed" / "DM-s.dck").is_file())
                self.assertFalse((d / "constructed" / "DM-k.dck").exists())
                (Path(t) / "decks").mkdir()
                kmd = "# Format: Brawl\nCommander\n1 K\n\nDeck\n2 A\n"
                (Path(t) / "decks" / "k.txt").write_text(kmd, encoding="utf-8")
                alt_here, ergebnisse.HERE = ergebnisse.HERE, Path(t)  # eigener Deckordner statt der echten Decks
                try:
                    self.assertEqual(forge.simulieren("arena", "k", [forge._meta_ids()[0]], 5), 400)
                    (Path(t) / "decks" / "s.txt").write_text("Deck\n60 Island\n", encoding="utf-8")
                    self.assertEqual(forge.simulieren("arena", "s", [forge._meta_ids()[0]], 5), 503)  # nur ohne Forge
                finally:
                    ergebnisse.HERE = alt_here
            finally:
                if alt is None:
                    del os.environ["MTG_FORGE_DIR"]
                else:
                    os.environ["MTG_FORGE_DIR"] = alt

    def test_normale_installation(self):
        """Ohne forge-sim.cmd und ohne Profil: Decks unter APPDATA/Forge, Java aus JAVA_HOME; Profil geht vor."""
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ):
            f, java = Path(t) / "Forge App", Path(t) / "jre" / "bin" / "java.exe"
            f.mkdir()
            java.parent.mkdir(parents=True)
            java.touch()
            os.environ.update(MTG_FORGE_DIR=str(f), APPDATA=str(Path(t) / "Roaming"), JAVA_HOME=str(Path(t) / "jre"))
            self.assertFalse(forge.installiert())
            (f / "forge-gui-desktop-2.0.16-jar-with-dependencies.jar").touch()
            self.assertTrue(forge.installiert())
            cmd = forge._sim_cmd()
            self.assertEqual((cmd[0], cmd[-1]), (str(java), "sim"))
            decks = Path(t) / "Roaming" / "Forge" / "decks"
            self.assertEqual(forge._deckordner("Standard"), decks / "constructed")
            self.assertEqual(forge._deckordner("Brawl"), decks / "brawl")
            profil = f / "forge.profile.properties"
            profil.write_text("# x=y\nuserDir=D:\\\\Forge Daten\\\\\ndecksDir=\n", encoding="utf-8")
            self.assertEqual(forge._deckordner("Commander"), Path(r"D:\Forge Daten\decks\commander"))
            profil.write_bytes("decksDir=D:/Jürgen\n".encode("latin-1"))
            self.assertEqual(forge._deckordner("Brawl"), Path("D:/Jürgen/brawl"))
            profil.write_text("decksDir=E:/d\ndecksConstructedDir=E:/c\n", encoding="utf-8")
            self.assertEqual(forge._deckordner("Standard"), Path("E:/c"))
            self.assertEqual(forge._deckordner("Brawl"), Path("E:/d/brawl"))
            (f / "forge-sim.cmd").touch()
            self.assertEqual(forge._sim_cmd(), [str(f / "forge-sim.cmd")])

    def test_parser(self):
        r = forge.parse_ausgabe(AUSGABE)
        self.assertEqual((r["s"], r["n"], r["zuege"], r["fehlt"]), (1, 2, 8.5, ["Foo Bar"]))
        self.assertIn("fehler", forge.parse_ausgabe("Could not load deck - X, match cannot start"))
        self.assertIn("fehler", forge.parse_ausgabe("nur Rauschen"))

    def test_timeout_beendet_baum(self):
        """Haengt Forge, wird der ganze Prozessbaum per taskkill beendet und ein Fehler gemeldet."""
        import subprocess  # noqa: PLC0415

        aufrufe = []

        class Haengt:
            pid, returncode, n = 4711, None, 0

            def communicate(self, timeout=None):
                self.n += 1
                if self.n == 1:
                    raise subprocess.TimeoutExpired("forge", timeout)
                return b"", b""

        alt_popen, alt_run = forge.subprocess.Popen, forge.subprocess.run
        forge.subprocess.Popen = lambda *a, **k: Haengt()
        forge.subprocess.run = lambda cmd, **k: aufrufe.append(cmd)
        try:
            r = forge._lauf("DM-a", "DMmeta-b", 1)
        finally:
            forge.subprocess.Popen, forge.subprocess.run = alt_popen, alt_run
        self.assertIn("fehler", r)
        self.assertEqual(aufrufe[0][1:], ["/T", "/F", "/PID", "4711"])

    def test_eingabe(self):
        deck = next(p.stem for p in (forge.HERE / "decks").glob("*.txt"))
        gut = [forge._meta_ids()[0]]
        boese = [
            ("arena", "../app", gut, 10),
            ("x", deck, gut, 10),
            ("arena", deck, gut, 0),
            ("arena", deck, gut, 51),
            ("arena", deck, gut, True),
            ("arena", deck, gut, "5"),
            ("arena", deck, [], 5),
            ("arena", deck, ["../x"], 5),
            ("arena", deck, [f"g{i}" for i in range(11)], 5),
            ("arena", deck, "alle", 5),
            ("arena", deck, [1], 5),
        ]
        for a in boese:
            self.assertEqual(forge.simulieren(*a), 400, a)
        self.assertEqual(forge.p_sim({})[0], 400)
        self.assertEqual(forge.p_export({"modus": "arena", "deck": "../app"})[0], 400)
        self.assertEqual(forge.g_status({"deck": "../app"})[0], 400)
        self.assertTrue(ergebnisse.deck_ok(deck))

    def test_nicht_installiert(self):
        alt = os.environ.get("MTG_FORGE_DIR")
        with tempfile.TemporaryDirectory() as t:
            os.environ["MTG_FORGE_DIR"] = t
            try:
                self.assertFalse(forge.installiert())
                deck = next(p.stem for p in (forge.HERE / "decks").glob("*.txt"))
                self.assertEqual(forge.simulieren("arena", deck, None, 5), 503)
                self.assertEqual(forge.p_export({"modus": "arena", "deck": deck})[0], 503)
                self.assertFalse(forge.g_status({"deck": deck})[1]["installiert"])
            finally:
                if alt is None:
                    del os.environ["MTG_FORGE_DIR"]
                else:
                    os.environ["MTG_FORGE_DIR"] = alt


if __name__ == "__main__":
    unittest.main()
