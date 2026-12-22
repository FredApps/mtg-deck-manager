"""Test v1.1.0 routen_deck (1.1.0: Schema ohne Format, -2 bei belegter ID): Validierung, Fehlerformat, Fakes fuer kartenpool/editorstand/decknamen/umbenennen, Notizen, Lock. Schreibt nur in Temp unter _test.
Start: python -I _test\\test_routen_deck.py
"""

import shutil
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app  # noqa: E402
import decknamen as dn_echt  # noqa: E402 - eindeutig() fuer den Fake (Schema ohne Format)
import ergebnisse  # noqa: E402
import routen  # noqa: E402
import routen_deck as rd  # noqa: E402


def fake(name, **fn):
    m = types.ModuleType(name)
    m.__dict__.update(fn)
    return m


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=Path(__file__).resolve().parent))
        (self.tmp / "decks" / "papier").mkdir(parents=True)
        for d in ("decks", "decks/papier"):
            (self.tmp / d / "Izzet-Tempo.txt").write_text("4 Opt\n", encoding="utf-8")
        self.alt = ergebnisse.HERE
        ergebnisse.HERE = self.tmp
        self.mods = {}

    def tearDown(self):
        ergebnisse.HERE = self.alt
        for n in self.mods:
            sys.modules.pop(n, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def setze(self, **module):
        for n, m in module.items():
            self.mods[n] = m
            sys.modules[n] = m


class Validierung(Basis):
    def test_selbsttest(self):
        rd.selbsttest()

    def test_tabellen_in_routen(self):
        for p in rd.GET:
            self.assertIs(routen.GET[p], rd.GET[p])
        for p in rd.POST:
            self.assertIs(routen.POST[p], rd.POST[p])
        self.assertEqual(len(rd.GET) + len(rd.POST), 10)

    def test_fehlerformat(self):
        code, b = rd.g_notiz({"deck": "../x"})
        self.assertEqual(code, 400)
        self.assertEqual(set(b["fehler"]), {"de", "en"})

    def test_suche_boese(self):
        base = {"modus": "arena", "fmt": "Standard"}
        for extra in (
            {"q": "a@b"},
            {"q": "x" * 41},
            {"farben": "WW"},
            {"mw": "9"},
            {"selten": "x"},
            {"seite": "-1"},
            {"seite": "1001"},
            {"online": "1"},
            {"fm": "x"},
        ):
            self.assertEqual(rd.g_suche({**base, **extra})[0], 400, extra)
        self.assertEqual(rd.g_suche({"modus": "papier", "fmt": "Alchemy"})[0], 400)

    def test_modul_fehlt_503(self):
        # kein Fake: echtes Modul kann noch fehlen; erzwinge Fehlen
        sys.modules["kartenpool"] = None  # ImportError beim Import
        self.mods["kartenpool"] = None
        self.assertEqual(rd.g_suche({"modus": "arena", "fmt": "Standard"})[0], 503)

    def test_deckname_stand_boese(self):
        self.assertEqual(rd.p_stand({"modus": "x", "format": "Standard", "text": ""})[0], 400)
        self.assertEqual(rd.p_stand({"modus": "arena", "format": "Standard", "text": "x" * 20001})[0], 400)
        for extra in (
            {"thema": "a@b"},
            {"thema": "x" * 31},
            {"thema": "Tel 0151 2345678"},
            {"thema": "ok", "farben": "WWU"},
            {"thema": "ok", "alt": "../x"},
            {"thema": 5},
            {"thema": "ok", "budget": "ja"},
            {"strategie": 5},
            {"strategie": "Tempo<b>"},
            {"stufe": 0},
            {"stufe": 6},
            {"stufe": "3"},
            {"stufe": True},
        ):
            d = {"modus": "arena", "format": "Standard", "strategie": "Tempo", **extra}
            self.assertEqual(rd.p_deckname(d)[0], 400, extra)

    def test_deckname_echt(self):
        """Mit dem echten decknamen: Beispiele, Stufe nach Format, unbekannte Strategie = ok False (200)."""
        d = {"modus": "papier", "format": "Commander", "farben": "UR", "thema": "Spellementals", "strategie": "Tempo"}
        code, r = rd.p_deckname({**d, "stufe": 4})
        self.assertEqual(
            (code, r["name"], r["id"], r["ok"]),
            (200, "B4 - Izzet Spellementals - Tempo", "B4-Izzet-Spellementals-Tempo", True),  # Schema ohne Format
        )
        a = {"modus": "arena", "format": "Standard", "farben": "U", "thema": "Counterspells", "strategie": "Control"}
        r = rd.p_deckname(a)[1]
        self.assertEqual(
            (r["name"], r["id"], r["frei"]),
            ("Mono-Blue Counterspells - Control", "Mono-Blue-Counterspells-Control", True),  # Schema ohne Format
        )
        # gleiches Deck in einem anderen Format: Izzet-Tempo liegt schon da -> -2, Name mit (2)
        r = rd.p_deckname({**a, "farben": "UR", "thema": "", "strategie": "Tempo", "format": "Historic"})[1]
        self.assertEqual((r["id"], r["name"], r["frei"]), ("Izzet-Tempo-2", "Izzet - Tempo (2)", True))
        self.assertEqual(rd.p_deckname({**a, "stufe": 3})[1]["name"], "P3 - Mono-Blue Counterspells - Control")
        code, r = rd.p_deckname({**a, "strategie": "Fun"})
        self.assertEqual((code, r["ok"]), (200, False))
        z = rd.p_deckname({**a, "alt": "Izzet-Tempo"})[1]["zerlegt"]
        self.assertEqual((z["farbname"], z["strategie"], z["thema"], z["stufe"]), ("Izzet", "Tempo", "", None))


class MitFakes(Basis):
    def test_suche_reicht_filter_durch(self):
        auf = {}

        def suchen(modus, fmt, f, seite, online=False):
            auf.update(modus=modus, fmt=fmt, f=f, seite=seite, online=online)
            return {"karten": [], "gesamt": 0, "seite": seite, "quelle": "fake", "unvollstaendig": False}

        self.setze(kartenpool=fake("kartenpool", suchen=suchen))
        code, r = rd.g_suche(
            {
                "modus": "arena",
                "fmt": "Standard",
                "q": "bolt",
                "farben": "RW",
                "fm": "genau",
                "mw": "7",
                "selten": "rare",
                "besitz": "1",
                "sort": "mw",
                "seite": "2",
            }
        )
        self.assertEqual((code, r["gesamt"]), (200, 0))
        self.assertEqual(
            auf["f"],
            {
                "q": "bolt",
                "farben": "WR",
                "modus": "genau",
                "typ": "",
                "mw": 7,
                "selten": "rare",
                "besitz": True,
                "sort": "mw",
            },
        )
        self.assertEqual((auf["seite"], auf["online"]), (2, False))

    def test_online_lock_409(self):
        gehalten = threading.Event()
        los = threading.Event()

        def suchen(modus, fmt, f, seite, online=False):
            gehalten.set()
            los.wait(5)
            return {"karten": [], "gesamt": 0, "seite": 1, "quelle": "online", "unvollstaendig": False}

        self.setze(kartenpool=fake("kartenpool", suchen=suchen))
        q = {"modus": "papier", "fmt": "Modern", "online": "1"}
        t = threading.Thread(target=rd.g_suche, args=(q,))
        t.start()
        self.assertTrue(gehalten.wait(5))
        code, b = rd.g_suche(q)
        los.set()
        t.join()
        self.assertEqual(code, 409)
        self.assertIn("de", b["fehler"])
        self.assertEqual(rd.g_suche(q)[0], 200)  # Lock wieder frei

    def test_stand(self):
        self.setze(editorstand=fake("editorstand", stand=lambda m, f, t: {"main": 60, "text": t}))
        self.assertEqual(
            rd.p_stand({"modus": "papier", "format": "Modern", "text": "4 Opt"}), (200, {"main": 60, "text": "4 Opt"})
        )

    def test_deckname_kollision_und_alt(self):
        auf = []

        def bauen(fmt, farben, thema, strategie, budget, stufe=None):
            auf.append((fmt, farben, thema, strategie, budget, stufe))
            return {
                "name": f"{farben} {thema} - {strategie}",
                "id": "Izzet-Tempo" if thema == "Tempo" else "Neu-" + thema,
                "ok": True,
                "fehler": [],
            }

        self.setze(
            decknamen=fake(
                "decknamen",
                bauen=bauen,
                farbname=lambda f: "Izzet",
                zerlegen=lambda a: {"format": "Standard", "thema": "Tempo"},
                eindeutig=dn_echt.eindeutig,
                anzeige=lambda i: "Anzeige " + i,
            ),
            editorstand=fake("editorstand", stand=lambda m, f, t: {"farben": "UR"}),
        )
        d = {"modus": "arena", "format": "Standard", "thema": "Tempo", "strategie": "Tempo", "text": "4 Opt"}
        r = rd.p_deckname(d)[1]
        # Schema ohne Format: Kollision (gleiches Deck in zwei Formaten) haengt -2 an, statt frei False
        self.assertEqual((r["farben"], r["frei"], r["farbname"]), ("UR", True, "Izzet"))
        self.assertEqual((r["id"], r["name"]), ("Izzet-Tempo-2", "Anzeige Izzet-Tempo-2"))
        (self.tmp / "decks" / "Izzet-Tempo-2.txt").write_text("4 Opt\n", encoding="utf-8")
        self.assertEqual(rd.p_deckname(d)[1]["id"], "Izzet-Tempo-3")
        r = rd.p_deckname({**d, "alt": "Izzet-Tempo-2"})[1]  # eigene ID zaehlt nicht als belegt: Deck behaelt -2
        self.assertEqual((r["id"], r["frei"]), ("Izzet-Tempo-2", True))
        self.assertTrue(rd.p_deckname({**d, "alt": "Izzet-Tempo"})[1]["frei"])  # eigene ID zaehlt nicht
        self.assertEqual(rd.p_deckname({**d, "alt": "Izzet-Tempo"})[1]["zerlegt"]["thema"], "Tempo")
        self.assertTrue(rd.p_deckname({**d, "thema": "Neu", "farben": "R", "stufe": 2, "budget": True})[1]["frei"])
        self.assertEqual(auf[-1], ("Standard", "R", "Neu", "Tempo", True, 2))

    def test_notiz_roundtrip_und_grenzen(self):
        d = {"deck": "Izzet-Tempo", "modus": "papier"}
        self.assertEqual(rd.g_notiz(d)[1], {"text": "", "stand": ""})
        self.assertEqual(rd.p_notiz({**d, "text": "Hallo\nWelt"})[0], 200)
        self.assertEqual(rd.g_notiz(d)[1]["text"], "Hallo\nWelt")
        self.assertEqual(rd.g_notiz({**d, "modus": "arena"})[1]["text"], "")
        for bad in ("x" * 8001, "a\x00b"):
            code, b = rd.p_notiz({**d, "text": bad})
            self.assertEqual(code, 400)
            self.assertEqual(set(b["fehler"]), {"de", "en"})
        self.assertEqual(rd.p_notiz({**d, "deck": "Nix"})[0], 400)
        self.assertEqual(rd.g_notiz(d)[1]["text"], "Hallo\nWelt")

    def test_umbenennen_nur_mit_trocken_false(self):
        calls = []
        um = fake(
            "umbenennen",
            plan=lambda p: calls.append("plan") or {"schritte": ["s"], "fehler": []},
            ausfuehren=lambda p: (
                calls.append("aus")
                or {"ok": True, "umbenannt": {"Izzet-Tempo": "Neu"}, "sicherung": "z.zip", "fehler": []}
            ),
            offen=lambda: True,
        )
        self.setze(umbenennen=um)
        paar = [{"modus": "papier", "alt": "Izzet-Tempo", "neu": "Neu-Name"}]
        for body in ({"paare": paar}, {"paare": paar, "trocken": True}):
            code, r = rd.p_umbenennen(body)
            self.assertEqual((code, r["schritte"]), (200, ["s"]))
        self.assertEqual(calls, ["plan", "plan"])  # nie ausgefuehrt
        self.assertEqual(rd.p_umbenennen({"paare": paar, "trocken": 0})[0], 400)
        self.assertEqual(rd.p_umbenennen({"paare": paar, "trocken": None})[0], 400)
        self.assertTrue(rd.umbenennen_offen())
        self.assertTrue(routen.g_status({})[1]["umbenennen_offen"])

    def test_umbenennen_ausfuehren(self):
        log = []
        um = fake(
            "umbenennen",
            plan=lambda p: {"schritte": [], "fehler": []},
            ausfuehren=lambda p: {"ok": True, "umbenannt": {"Izzet-Tempo": "Neu"}, "sicherung": "z.zip", "fehler": []},
            offen=lambda: False,
        )
        self.setze(umbenennen=um)
        a = app
        alt = (a.run, a.bauen)
        a.run = lambda cmd, timeout=600: log.append(cmd[-2:]) or (0, "")
        a.bauen = lambda q, nur_seite=False: (True, [("Seite", True, "ok")])
        try:
            code, r = rd.p_umbenennen(
                {
                    "paare": [
                        {"modus": "arena", "alt": "Izzet-Tempo", "neu": "Neu-Name"},
                        {"modus": "papier", "alt": "Izzet-Tempo", "neu": "P-Neu"},
                    ],
                    "trocken": False,
                }
            )
        finally:
            a.run, a.bauen = alt
        self.assertEqual((code, r["ok"], r["sicherung"]), (200, True, "z.zip"))
        self.assertEqual(log, [["deckbau.py", "Neu-Name"]])  # nur Arena
        self.assertFalse(a.lock.locked())

    def test_umbenennen_kollision_409_ohne_ausfuehren(self):
        calls = []
        um = fake(
            "umbenennen",
            plan=lambda p: {"schritte": [], "fehler": [{"de": "x", "en": "x"}]},
            ausfuehren=lambda p: calls.append(1),
        )
        self.setze(umbenennen=um)
        code, r = rd.p_umbenennen({"paare": [{"modus": "arena", "alt": "Izzet-Tempo", "neu": "Neu"}], "trocken": False})
        self.assertEqual((code, r["ok"], calls), (409, False, []))
        self.assertFalse(app.lock.locked() or ergebnisse.LOCK.locked())

    def test_umbenennen_lock_belegt_409(self):
        self.setze(
            umbenennen=fake(
                "umbenennen", plan=lambda p: {"schritte": [], "fehler": []}, ausfuehren=lambda p: self.fail("lief")
            )
        )
        with app.lock:
            code, _ = rd.p_umbenennen(
                {"paare": [{"modus": "arena", "alt": "Izzet-Tempo", "neu": "Neu"}], "trocken": False}
            )
        self.assertEqual(code, 409)

    def test_umbenennen_fehler_500_und_locks_frei(self):
        self.setze(
            umbenennen=fake(
                "umbenennen",
                plan=lambda p: {"schritte": [], "fehler": []},
                ausfuehren=lambda p: {"ok": False, "fehler": "x"},
            )
        )
        code, r = rd.p_umbenennen({"paare": [{"modus": "arena", "alt": "Izzet-Tempo", "neu": "Neu"}], "trocken": False})
        self.assertEqual((code, r["ok"]), (500, False))
        self.assertFalse(app.lock.locked() or ergebnisse.LOCK.locked())

    def test_paare_validierung(self):
        self.setze(umbenennen=fake("umbenennen", plan=lambda p: {"schritte": [], "fehler": []}))
        ok = {"modus": "arena", "alt": "Izzet-Tempo", "neu": "Neu"}
        for bad in (
            {**ok, "neu": "../x"},
            {**ok, "neu": "a b"},
            {**ok, "neu": "Izzet-Tempo"},
            {**ok, "neu": "NUL"},
            {**ok, "neu": "x" * 61},
            {**ok, "neu": "Ü"},
            {**ok, "modus": "x"},
            {**ok, "alt": "Nix"},
            "str",
        ):
            self.assertEqual(rd.p_umbenennen({"paare": [bad]})[0], 400, bad)
        self.assertEqual(rd.p_umbenennen({"paare": [ok] * 51})[0], 400)
        self.assertEqual(rd.p_umbenennen({"paare": [ok]})[0], 200)

    def test_vorlagen_route(self):
        auf = []

        def liste(modus, fmt, farben, stufe):
            auf.append((modus, fmt, farben, stufe))
            return {"vorlagen": []}

        def text(modus, vid):
            if vid != "meta:Standard-Meta-Mono-Rot":
                raise ValueError("id")
            return {"text": "Deck\n4 Opt", "name": {"farben": "R"}}

        self.setze(vorlagen=fake("vorlagen", liste=liste, text=text))
        self.assertEqual(rd.g_vorlagen({"modus": "papier", "fmt": "Modern"}), (200, {"vorlagen": []}))
        rd.g_vorlagen({"modus": "arena", "fmt": "Standard", "farben": "RU", "stufe": "4"})
        self.assertEqual(auf, [("papier", "Modern", "auto", None), ("arena", "Standard", "RU", 4)])
        for q in (
            {"modus": "x", "fmt": "Standard"},
            {"modus": "arena", "fmt": "Modern"},
            {"modus": "arena", "fmt": "Standard", "farben": "WW"},
            {"modus": "arena", "fmt": "Standard", "farben": "X"},
            {"modus": "arena", "fmt": "Standard", "stufe": "0"},
            {"modus": "arena", "fmt": "Standard", "stufe": "1;"},
        ):
            self.assertEqual(rd.g_vorlagen(q)[0], 400, q)
        self.assertEqual(rd.g_vorlage({"id": "meta:Standard-Meta-Mono-Rot"})[0], 200)
        for vid in ("meta:Nix", "../x", "meta:../x", "", "eigen:a b"):
            code, b = rd.g_vorlage({"modus": "arena", "id": vid})
            self.assertEqual((code, set(b["fehler"])), (400, {"de", "en"}), vid)
        self.assertEqual(rd.g_vorlage({"modus": "x", "id": "meta:Standard-Meta-Mono-Rot"})[0], 400)

    def test_vorlagen_fehlt_503(self):
        sys.modules["vorlagen"] = None
        self.mods["vorlagen"] = None
        self.assertEqual(rd.g_vorlagen({"modus": "arena", "fmt": "Standard"})[0], 503)
        self.assertEqual(rd.g_vorlage({"modus": "arena", "id": "meta:a"})[0], 503)

    def test_log_ohne_inhalt(self):
        self.setze(
            umbenennen=fake(
                "umbenennen",
                plan=lambda p: {"schritte": [], "fehler": []},
                ausfuehren=lambda p: {"ok": False, "fehler": "GEHEIM"},
            )
        )
        with self.assertLogs("routen_deck", "INFO") as lg:
            rd.p_umbenennen({"paare": [{"modus": "arena", "alt": "Izzet-Tempo", "neu": "Neu"}], "trocken": False})
        self.assertNotIn("GEHEIM", "".join(lg.output))


if __name__ == "__main__":
    unittest.main()
