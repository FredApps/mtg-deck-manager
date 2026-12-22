"""Test v1.0.0 vorlagen: Quellen, Kopfzeilen, Ableitung, Farb-/Stufen-Abgleich, Sortierung, text(). Fixtures in Temp unter _test.
Start: python -I _test\\test_vorlagen.py
"""

import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import vorlagen  # noqa: E402


def stand(modus, fmt, text):
    """Fake: Farben aus "Farbe-XY" im Text, Besitz = Anzahl Zeilen mit "Hab"."""
    m = re.search(r"Farbe-(\w*)", text)
    hab = text.count("Hab")
    return {"farben": m.group(1) if m else "", "besitz": hab, "fehlt": 4 - hab} | (
        {"fehlt_eur": 1.5} if modus == "papier" else {}
    )


def schreibe(ordner: Path, name: str, kopf: str, farbe: str, hab: int = 0, fmt: str = "Standard"):
    ordner.mkdir(parents=True, exist_ok=True)
    zeilen = f"# Format: {fmt}\n{kopf}Deck\n1 Farbe-{farbe}\n" + "1 Hab\n" * hab + "1 X\n" * (3 - hab)
    (ordner / f"{name}.txt").write_text(zeilen, encoding="utf-8")


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=Path(__file__).resolve().parent))
        self.alt = vorlagen.HERE, vorlagen.editorstand
        vorlagen.HERE, vorlagen.editorstand = (
            self.tmp,
            type("E", (), {"stand": staticmethod(stand)}),
        )
        vorlagen._cache.clear()
        d = self.tmp / "decks"
        schreibe(d, "Standard-Izzet-Tempo", "", "UR", 3)
        schreibe(d, "Standard-Mono-Red-Aggro-Budget", "", "R", 1)
        schreibe(
            d,
            "Standard-Mono-Blue-Control",
            "# Stufe: P5\n# Thema: Counterspells\n",
            "U",
            2,
        )
        schreibe(d, "_tmp-x", "", "R")
        schreibe(d / "alt", "Standard-Rot-Alt-Aggro", "", "R")
        schreibe(d / "verworfen", "Standard-Rot-Weg-Aggro", "", "R")
        schreibe(
            d / "meta",
            "Standard-Meta-Dimir-Tempo",
            "# Meta: Dimir Tempo, Quelle (01.01.2026)\n",
            "UB",
        )
        schreibe(d / "meta", "Standard-Meta-Mono-Rot", "", "R")
        schreibe(d / "historic", "Historic-Izzet-Wizards", "", "UR", fmt="Historic")
        schreibe(d / "historic", "Historic-Izzet-Wizards-Budget", "", "UR", fmt="Historic")
        schreibe(d / "meta", "Standard-Meta-Rot-Aggro-Budget", "", "R")
        schreibe(d / "historic", "Izzet-Tempo-Historic", "# Stufe: 4\n", "UR", fmt="Historic")
        schreibe(
            d / "vorlagen",
            "Commander-B3-Izzet-Spellementals-Tempo",
            "",
            "UR",
            fmt="Commander",
        )
        schreibe(
            d / "vorlagen",
            "Commander-Rot",
            "# Stufe: B2\n# Strategie: aggro\n",
            "R",
            fmt="Commander",
        )

    def tearDown(self):
        vorlagen.HERE, vorlagen.editorstand = self.alt
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ids(self, *a):
        return [e["id"] for e in vorlagen.liste(*a)["vorlagen"]]

    def eintrag(self, vid, *a):
        return next(e for e in vorlagen.liste(*a)["vorlagen"] if e["id"] == vid)


class Quellen(Basis):
    def test_auto_alle_stufen(self):
        ids = self.ids("arena", "Standard", "auto", None)
        self.assertEqual(
            sorted(ids),
            sorted(
                [
                    "eigen:Standard-Izzet-Tempo",
                    "eigen:Standard-Mono-Red-Aggro-Budget",
                    "eigen:Standard-Mono-Blue-Control",
                    "meta:Standard-Meta-Dimir-Tempo",
                    "meta:Standard-Meta-Mono-Rot",
                    "meta:Standard-Meta-Rot-Aggro-Budget",
                ]
            ),
        )
        self.assertFalse([i for i in ids if "alt" in i.lower() or "_tmp" in i or "Weg" in i])

    def test_format_und_fehlender_ordner(self):
        self.assertEqual(len(self.ids("arena", "Historic", "auto", None)), 3)
        shutil.rmtree(self.tmp / "decks" / "vorlagen")
        self.assertEqual(self.ids("arena", "Commander", "auto", None), [])

    def test_standardstufen(self):
        self.assertEqual(
            self.eintrag("eigen:Standard-Izzet-Tempo", "arena", "Standard", "auto", None)["stufe"],
            3,
        )
        self.assertEqual(
            self.eintrag(
                "eigen:Standard-Mono-Red-Aggro-Budget",
                "arena",
                "Standard",
                "auto",
                None,
            )["stufe"],
            2,
        )
        self.assertEqual(
            self.eintrag("meta:Standard-Meta-Mono-Rot", "arena", "Standard", "auto", None)["stufe"],
            4,
        )
        self.assertEqual(
            self.eintrag("archiv:Historic-Izzet-Wizards", "arena", "Historic", "auto", None)["stufe"],
            3,
        )
        for pre, name, fmt in (
            ("archiv", "Historic-Izzet-Wizards-Budget", "Historic"),
            ("meta", "Standard-Meta-Rot-Aggro-Budget", "Standard"),
        ):
            self.assertEqual(self.eintrag(f"{pre}:{name}", "arena", fmt, "auto", None)["stufe"], 2, name)

    def test_kopfzeilen_vorrang(self):
        e = self.eintrag("eigen:Standard-Mono-Blue-Control", "arena", "Standard", "auto", None)
        self.assertEqual(
            (e["stufe"], e["thema"], e["strategie"], e["anzeige"]),
            (5, "Counterspells", "Control", "P5 - Mono-Blue Counterspells - Control"),
        )
        self.assertEqual(
            self.eintrag("archiv:Izzet-Tempo-Historic", "arena", "Historic", "auto", None)["stufe"],
            4,
        )

    def test_ableitung(self):
        e = self.eintrag("meta:Standard-Meta-Dimir-Tempo", "arena", "Standard", "auto", None)
        self.assertEqual(
            (e["strategie"], e["thema"], e["farbname"], e["anzeige"]),
            ("Tempo", "", "Dimir", "P4 - Dimir - Tempo"),
        )
        e = self.eintrag("meta:Standard-Meta-Mono-Rot", "arena", "Standard", "auto", None)
        self.assertEqual((e["strategie"], e["thema"]), ("", ""))  # Strategie nicht ableitbar: leer
        e = self.eintrag("archiv:Izzet-Tempo-Historic", "arena", "Historic", "auto", None)
        self.assertEqual((e["strategie"], e["thema"]), ("Tempo", ""))

    def test_commander(self):
        r = vorlagen.liste("papier", "Commander", "auto", None)
        a = {e["id"]: e for e in r["vorlagen"]}
        self.assertEqual(
            a["vorlage:Commander-B3-Izzet-Spellementals-Tempo"]["anzeige"],
            "B3 - Izzet Spellementals - Tempo",
        )
        self.assertEqual(
            (
                a["vorlage:Commander-Rot"]["stufe"],
                a["vorlage:Commander-Rot"]["strategie"],
            ),
            (2, "Aggro"),
        )
        self.assertEqual(a["vorlage:Commander-Rot"]["fehlt_eur"], 1.5)
        self.assertNotIn("meldung", r)

    def test_eigen_papier_vorrang(self):
        schreibe(self.tmp / "decks" / "papier", "Standard-Izzet-Tempo", "", "UR", 0)
        self.assertEqual(
            self.eintrag("papier:Standard-Izzet-Tempo", "papier", "Standard", "auto", None)["besitz"],
            0,
        )
        self.assertEqual(
            self.ids("papier", "Standard", "auto", None).count("eigen:Standard-Izzet-Tempo"),
            0,
        )
        self.assertEqual(
            self.ids("arena", "Standard", "auto", None).count("papier:Standard-Izzet-Tempo"),
            0,
        )


class Abgleich(Basis):
    def test_farben(self):
        g = vorlagen.liste("arena", "Standard", "R", None)["vorlagen"]
        pas = {e["id"]: e["passt"] for e in g}
        self.assertEqual(pas["eigen:Standard-Mono-Red-Aggro-Budget"], "genau")
        self.assertEqual(pas["eigen:Standard-Izzet-Tempo"], "aehnlich")  # UR gegen R: eine Farbe mehr
        self.assertNotIn("eigen:Standard-Mono-Blue-Control", pas)  # R gegen U: zwei Unterschiede
        self.assertNotIn("meta:Standard-Meta-Dimir-Tempo", pas)
        self.assertEqual(self.ids("arena", "Standard", "RU", None)[0], "eigen:Standard-Izzet-Tempo")
        c = vorlagen.liste("arena", "Standard", "C", None)["vorlagen"]  # farblos: nur Einfarbige sind aehnlich
        self.assertEqual({e["passt"] for e in c}, {"aehnlich"})
        self.assertNotIn("eigen:Standard-Izzet-Tempo", [e["id"] for e in c])

    def test_stufe(self):
        g = {e["id"]: e["passt"] for e in vorlagen.liste("arena", "Standard", "auto", 3)["vorlagen"]}
        self.assertEqual(g["eigen:Standard-Izzet-Tempo"], "genau")
        self.assertEqual(g["meta:Standard-Meta-Mono-Rot"], "aehnlich")
        self.assertEqual(g["eigen:Standard-Mono-Red-Aggro-Budget"], "aehnlich")
        self.assertNotIn("eigen:Standard-Mono-Blue-Control", g)  # P5: Abstand 2

    def test_stufe_commander_ohne_angabe(self):
        schreibe(self.tmp / "decks", "Commander-Izzet-Tempo", "", "UR", fmt="Commander")
        self.assertIn("eigen:Commander-Izzet-Tempo", self.ids("papier", "Commander", "auto", None))
        self.assertNotIn("eigen:Commander-Izzet-Tempo", self.ids("papier", "Commander", "auto", 3))

    def test_sortierung(self):
        passt = [e["passt"] for e in vorlagen.liste("arena", "Standard", "R", 3)["vorlagen"]]
        self.assertEqual(passt, sorted(passt, key=lambda p: p != "genau"))
        a = vorlagen.liste("arena", "Standard", "auto", None)["vorlagen"]
        anteil = [e["besitz"] / e["ziel"] for e in a]
        self.assertEqual(anteil, sorted(anteil, reverse=True))

    def test_meldung(self):
        self.assertIn(
            "Keine passenden",
            vorlagen.liste("arena", "Standard", "G", 1)["meldung"]["de"],
        )
        shutil.rmtree(self.tmp / "decks" / "vorlagen")
        m = vorlagen.liste("papier", "Commander", "auto", None)["meldung"]
        self.assertIn("decks\\vorlagen\\", m["de"])
        self.assertIn("# Stufe: B3", m["en"])


class Text(Basis):
    def test_text(self):
        schreibe(
            self.tmp / "decks" / "vorlagen",
            "Standard-Test",
            "# Kommentar\n# Thema: Foo\n",
            "R",
            1,
        )
        r = vorlagen.text("arena", "vorlage:Standard-Test")
        self.assertNotIn("#", r["text"])
        self.assertTrue(r["text"].startswith("Deck\n1 Farbe-R"))
        self.assertEqual(
            r["name"],
            {
                "farben": "R",
                "thema": "Foo",
                "strategie": "",
                "stufe": 3,
                "budget": False,
            },
        )

    def test_commander_abschnitt_bleibt(self):
        (self.tmp / "decks" / "vorlagen" / "Commander-B2-Rot-Aggro.txt").write_text(
            "# Format: Commander\nCommander\n1 Farbe-R\n\nDeck\n1 Hab\n",
            encoding="utf-8",
        )
        r = vorlagen.text("papier", "vorlage:Commander-B2-Rot-Aggro")
        self.assertEqual(r["text"].splitlines()[0], "Commander")
        self.assertEqual(r["name"]["stufe"], 2)

    def test_ungueltig(self):
        for v in (
            "../x",
            "meta:nix",
            "x",
            "",
            None,
            "eigen:../decks/x",
            "meta:Standard-Meta-Mono-Rot\n",
            "alt:x",
        ):
            with self.assertRaises(ValueError, msg=v):
                vorlagen.text("arena", v)
        with self.assertRaises(ValueError):  # alt/verworfen sind keine Quelle
            vorlagen.text("arena", "eigen:Standard-Rot-Alt-Aggro")


if __name__ == "__main__":
    unittest.main()
