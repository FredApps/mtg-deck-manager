"""Test meta.abgleich v1.0.1: Werte gegen deckbau (wie `python -I deckbau.py <id>`), Sortierung, Papier mit Fake-Preisen.
Start: python -I _test\test_meta.py
"""

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import deckbau  # noqa: E402
import meta  # noqa: E402
import papiersammlung  # noqa: E402


class Meta(unittest.TestCase):
    def test_arena(self):
        r = meta.abgleich("arena")
        self.assertEqual(len(r["decks"]), len(list((HERE / "decks" / "meta").glob("*.txt"))))
        k = [(d["need"]["m"] + d["need"]["r"], sum(d["need"].values())) for d in r["decks"]]
        self.assertEqual(k, sorted(k))
        for d in r["decks"]:
            self.assertEqual(set(d["need"]), {"c", "u", "r", "m"})
            self.assertTrue(0 <= d["besitz_anteil"] <= 1)
            self.assertIsNone(d["eur"])
            self.assertEqual(
                sum(d["need"].values()),
                sum(m for _, r_, m in d["fehlend"] if r_ in ("common", "uncommon", "rare", "mythic")),
            )

    def test_cli_gleich(self):
        """Eigenes Deck: Werte der CLI (Zeile 'Zu craften') = _eine()."""
        did = next((p.stem for p in sorted((HERE / "decks").glob("*.txt"))), None)  # Decks kommen aus Arena, Namen wechseln
        if did is None:
            self.skipTest("kein Arena-Deck vorhanden")
        out = subprocess.run(  # noqa: S603
            [sys.executable, "-I", "deckbau.py", did], cwd=HERE, capture_output=True, text=True
        ).stdout
        cli = dict(re.findall(r"(\w+) (\d+)", re.search(r"Zu craften: (.*)", out).group(1)))
        d = meta._eine({"id": did, "name": did}, HERE / "decks" / f"{did}.txt", deckbau.collection(), None, set())
        self.assertEqual([str(v) for v in d["need"].values()], [cli[r] for r in deckbau.RAR])

    def test_papier_ohne_arena_sammlung(self):
        """Kein 500 ohne out\\mtga_collection.json im Papier-Modus."""
        alt = deckbau.collection
        try:
            meta._abgl["key"] = None

            def weg():
                raise FileNotFoundError

            deckbau.collection = weg
            self.assertTrue(meta.abgleich("papier")["decks"])
            meta._abgl["key"] = None
            with self.assertRaises(OSError):
                meta.abgleich("arena")
        finally:
            deckbau.collection = alt
            meta._abgl["key"] = None

    def test_papier(self):
        alt = meta._preise
        try:
            meta._abgl["key"] = None
            meta._preise = lambda: {"stand": "2026-12-03", "karten": {"Sacred Foundry": {"eur": 10.0}}}
            r = meta.abgleich("papier")
            eur = [d["eur"] for d in r["decks"]]
            self.assertEqual(eur, sorted(eur))
            self.assertEqual(r["stand"], "2026-12-03")
            meta._preise = lambda: None
            meta._abgl["key"] = None  # Cache haengt an Dateien, nicht an der Testattrappe
            r = meta.abgleich("papier")
            self.assertTrue(all(d["eur"] is None for d in r["decks"]))
        finally:
            meta._preise = alt

    def test_papier_eine_aus_papiersammlung(self):
        """F8: besitz_anteil/fehlend/legal kommen aus Papier-Sammlung + papierdb, nicht aus Arena."""
        (HERE / "_test" / "meta").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=HERE / "_test" / "meta") as tmp:
            p = Path(tmp) / "t.txt"
            p.write_text("# Format: Modern\n4 Bolt\n2 Opt\n20 Mountain\n", encoding="utf-8")
            lg = {"modern": True}
            pdb = {"Bolt": {"selten": "common", "legal": lg}, "Opt": {"selten": "common", "legal": {"modern": False}}}
            preise = {"karten": {"Bolt": {"eur": 1.0}, "Opt": {"eur": 0.5}}}
            besitz = papiersammlung.vorn({"Bolt": 1, "Opt // Zwei": 2})
            d = meta._eine({"id": "t", "name": "t"}, p, {}, preise, set(), besitz, pdb)
            self.assertEqual(d["fehlend"], [["Bolt", "common", 3]])  # Basics frei, Opt vorhanden
            self.assertEqual(d["besitz_anteil"], round(23 / 26, 3))
            self.assertFalse(d["legal"])  # Opt in Modern nicht legal
            self.assertEqual(d["fehlt_eur"], 3.0)
            pdb["Opt"]["legal"] = lg
            self.assertTrue(meta._eine({"id": "t", "name": "t"}, p, {}, preise, set(), besitz, pdb)["legal"])

    def test_papier_unbekannte_karte_und_kand(self):
        """F8: Karte ohne papierdb-Daten ist nicht illegal, Seltenheit kommt dann aus der Arena-DB; Kandidaten fliessen ein."""
        (HERE / "_test" / "meta").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=HERE / "_test" / "meta") as tmp:
            p = Path(tmp) / "t.txt"
            p.write_text("# Format: Standard\n4 A Good Day to Die\n4 Nur Fremd\n20 Mountain\n", encoding="utf-8")
            d = meta._eine({"id": "t", "name": "t"}, p, {}, None, set(), papiersammlung.vorn({}), {})
            self.assertTrue(d["legal"])  # fehlt in pdb: nicht illegal
            self.assertEqual(dict((c, r) for c, r, _ in d["fehlend"]).get("A Good Day to Die"), "common")
        nicht = {"standard": False, "pioneer": False, "modern": False, "commander": False}
        namen = {n for f in (HERE / "decks" / "meta").glob("*.txt") for n in deckbau.parse(str(f))[1]}
        alt = meta.papier_standard, meta.papierdb.lesen
        meta.papier_standard = lambda: {"karten": {n: {"legal": nicht} for n in namen}}
        meta.papierdb.lesen = lambda: {"karten": {}}
        try:
            meta._abgl["key"] = None
            r = meta.abgleich("papier")
            self.assertTrue(r["decks"] and not any(d["legal"] for d in r["decks"]))
        finally:
            meta.papier_standard, meta.papierdb.lesen = alt
            meta._abgl["key"] = None


if __name__ == "__main__":
    unittest.main()
