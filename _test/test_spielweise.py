"""test_spielweise 1.0.0: spielweise.py, POST /api/deck/spielweise, Seitenbau, Umbenennen und Papierkorb.
DE: Der Claude-Aufruf ist immer eine Attrappe fuer subprocess.run, die echte CLI startet hier nie.
    Schreibt nur in Temp-Ordner unter _test. Start: python -I _test\\test_spielweise.py
EN: The Claude call is always a fake subprocess.run; the real CLI never runs. Writes only into temp folders under _test.
"""

import http.client
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

HIER = Path(__file__).resolve().parent
Q = HIER.parent
sys.path.insert(0, str(Q))
import app  # noqa: E402
import deckbau  # noqa: E402
import deckloeschen  # noqa: E402
import decknamen  # noqa: E402
import ergebnisse  # noqa: E402
import papierseite  # noqa: E402
import routen  # noqa: E402
import spielweise  # noqa: E402
import umbenennen  # noqa: E402

DID = "U-Opt-Tempo"
DECK = "# Format: Standard\nDeck\n4 Opt (DSK) 1\n4 Shock\n4 Tolarian Terror\n20 Island\n\nSideboard\n2 Negate\n"
KARTEN = {
    "Opt": {"kosten": "{U}", "typ": "Instant", "pt": "", "text": "Scry 1. | Draw a card.", "farbe": "U", "seltenheit": "common"},
    "Shock": {"kosten": "{R}", "typ": "Instant", "pt": "", "text": "Shock deals 2 damage to any target.", "farbe": "R",
              "seltenheit": "common"},
    "Tolarian Terror": {"kosten": "{6}{U}", "typ": "Creature — Serpent", "pt": "5/5",
                        "text": "This spell costs {1} less to cast for each instant and sorcery card in your graveyard. | Ward {2}",
                        "farbe": "U", "seltenheit": "common"},
    "Negate": {"kosten": "{1}{U}", "typ": "Instant", "pt": "", "text": "Counter target noncreature spell.", "farbe": "U",
               "seltenheit": "common"},
    "Island": {"kosten": "", "typ": "Basic Land — Island", "pt": "", "text": "", "farbe": "", "seltenheit": "land"},
}  # fmt: skip
GEHEIM = ("GEHEIMNOTIZ", "GEHEIMERGEBNIS", "GEHEIMSAMMLUNG")
HOST = f"127.0.0.1:{app.PORT}"


def antwort(**anders):
    a = {
        "archetype": {"de": "Tempo mit Zaubern", "en": "Spells tempo"},
        "idea": {"de": "IDEE_DE Billige Zauber füllen den Friedhof.", "en": "IDEA_EN Cheap spells fill the graveyard."},
        "plan": [
            {"t": {"de": "Runde 1 bis 2", "en": "Turns 1 to 2"}, "d": {"de": "Opt spielen.", "en": "Cast Opt."}},
            {"t": {"de": "Mitte", "en": "Midgame"}, "d": {"de": "Shock auf Blocker.", "en": "Shock blockers."}},
            {"t": {"de": "Spät", "en": "Late game"}, "d": {"de": "Terror billig.", "en": "Terror gets cheap."}},
        ],
        "keys": [["Tolarian Terror", {"de": "Großer Abschluss", "en": "Big finisher"}], ["Opt", {"de": "Sucht", "en": "Digs"}]],
        "mull": {"de": "Zwei Länder und Opt.", "en": "Two lands and Opt."},
        "weak": {"de": "Schwach gegen Aggro.", "en": "Weak to aggro."},
        "tips": {"de": ["Mana offen lassen."], "en": ["Keep mana open."]},
    }
    a.update(anders)
    return a


def cli(result, is_error=False, rc=0):
    """Ausgabe wie claude -p --output-format json."""
    return types.SimpleNamespace(
        returncode=rc,
        stdout=json.dumps({"type": "result", "subtype": "success", "is_error": is_error, "result": result}),
        stderr="",
    )


class Attrappe:
    """Ersatz fuer subprocess.run: merkt sich Aufrufe, liefert eine feste Ausgabe oder wirft."""

    def __init__(self, ausgabe=None, fehler=None, warten=None):
        self.ausgabe, self.fehler, self.warten = ausgabe, fehler, warten
        self.aufrufe = []
        self.drin = threading.Event()

    def __call__(self, args, **kw):
        self.aufrufe.append((list(args), kw, sorted(p.name for p in Path(kw["cwd"]).iterdir())))
        self.drin.set()
        if self.warten:
            self.warten.wait(10)
        if self.fehler:
            raise self.fehler
        return self.ausgabe


class Basis(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=HIER))
        for rel, inhalt in (
            (f"decks/{DID}.txt", DECK),
            (f"decks/notizen/{DID}.md", "GEHEIMNOTIZ bitte nie an Claude"),
            ("ergebnisse.json", json.dumps({DID: [["2026-12-01", "S", {"gt": "GEHEIMERGEBNIS"}]]})),
            ("out/mtga_collection.json", json.dumps({"cards": [{"name": "GEHEIMSAMMLUNG"}], "exported": "2026-12-04"})),
            ("out/karten_Standard.json", json.dumps({"format": "Standard", "karten": KARTEN})),
        ):
            p = self.tmp / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(inhalt, encoding="utf-8")
        self.alt = (ergebnisse.HERE, deckbau.HERE, umbenennen.HERE, decknamen.HERE, routen.A)
        ergebnisse.HERE = umbenennen.HERE = decknamen.HERE = self.tmp
        deckbau.HERE = str(self.tmp)
        deckbau._cache.clear()
        deckbau._stand.clear()
        self.gebaut = []
        self.A = types.SimpleNamespace(
            lock=threading.Lock(),
            bauen=lambda q, nur_seite=False: self.gebaut.append((q, nur_seite)) or (True, []),
            log=logging.getLogger("app"),
        )
        routen.A = self.A
        self.zeilen = []
        self.h = logging.Handler()
        self.h.emit = lambda r: self.zeilen.append(r.getMessage())
        logging.getLogger().addHandler(self.h)
        logging.getLogger().setLevel(logging.INFO)

    def tearDown(self):
        logging.getLogger().removeHandler(self.h)
        ergebnisse.HERE, deckbau.HERE, umbenennen.HERE, decknamen.HERE, routen.A = self.alt
        deckbau._cache.clear()
        deckbau._stand.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def datei(self, did=DID, modus="arena"):
        return spielweise.pfad(did, modus)

    def lauf(self, attrappe, body=None, which="C:/x/claude.exe"):
        with mock.patch.object(spielweise.subprocess, "run", attrappe), mock.patch.object(
            spielweise.shutil, "which", lambda *a, **k: which
        ):
            return routen.p_spielweise(body or {"modus": "arena", "deck": DID})


class Prompt(Basis):
    def test_prompt_karten_format_ohne_private_daten(self):
        a = Attrappe(cli(json.dumps(antwort())))
        code, j = self.lauf(a)
        self.assertEqual(code, 200, j)
        args, kw, cwd_inhalt = a.aufrufe[0]
        text = kw["input"]
        for teil in ("Format: Standard", "Deck: ", "4 Opt | {U} | Instant | - | Scry 1. | Draw a card.",
                     "4 Tolarian Terror | {6}{U} | Creature — Serpent | 5/5 |", "Sideboard (2):", "2 Negate |",
                     "Hauptdeck / Main deck (32):"):  # fmt: skip
            self.assertIn(teil, text)
        for g in GEHEIM:
            self.assertNotIn(g, text)
        self.assertNotIn("(DSK)", text)  # Set/Nummer gehen nicht mit
        # CLI: Druckmodus, JSON, keine Werkzeuge, kein Shell-String, leerer eigener Arbeitsordner, echte Umgebung
        self.assertEqual(args[0], "C:/x/claude.exe")
        self.assertEqual(args[1:], spielweise.FLAGS)
        self.assertIn("-p", args)
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertEqual(args[args.index("--output-format") + 1], "json")
        self.assertFalse(kw.get("shell"))
        self.assertEqual(cwd_inhalt, [])
        self.assertNotIn(str(Q).lower(), kw["cwd"].lower())
        self.assertEqual(kw["timeout"], 180)
        self.assertIs(kw["env"], spielweise.UMGEBUNG)
        self.assertFalse(Path(kw["cwd"]).exists())  # Temp-Ordner wieder weg


class Antwort(Basis):
    def test_gueltig_gespeichert(self):
        code, j = self.lauf(Attrappe(cli("Hier ist es:\n```json\n" + json.dumps(antwort()) + "\n```")))
        self.assertEqual(code, 200, j)
        self.assertTrue(j["ok"] and j["stand"] and isinstance(j["dauer_s"], float))
        d = json.loads(self.datei().read_text(encoding="utf-8"))
        self.assertEqual(d["quelle"], "claude")
        self.assertEqual(d["idea"]["en"], "IDEA_EN Cheap spells fill the graveyard.")
        _, main, side, _ = deckbau.parse(str(self.tmp / "decks" / f"{DID}.txt"))
        self.assertEqual(d["liste_hash"], spielweise.liste_hash(main, side))
        self.assertEqual(d["stand"], j["stand"])
        self.assertEqual(j["spielweise"]["plan"], d["plan"])
        self.assertEqual(self.gebaut, [("", True)])  # Seite neu gebaut
        self.assertFalse(self.A.lock.locked())
        self.assertEqual([p.name for p in self.datei().parent.iterdir()], [f"{DID}.json"])  # kein .tmp zurueck

    def test_ungueltig_502_nichts_gespeichert(self):
        for ausgabe in (
            cli("Ich kann das nicht."),  # kein JSON
            cli(json.dumps(antwort(idea=None))),  # Pflichtfeld fehlt
            cli(json.dumps(antwort(plan="Runde 1"))),  # falscher Typ
            cli(json.dumps(antwort(idea={"de": "nur deutsch"}))),  # eine Sprache fehlt
            cli(json.dumps(["kein", "objekt"])),
            cli("Not logged in", is_error=True, rc=1),
            types.SimpleNamespace(returncode=0, stdout="kein json", stderr=""),
        ):
            code, j = self.lauf(Attrappe(ausgabe))
            self.assertEqual(code, 502, ausgabe.stdout[:80])
            self.assertIn("en", j["fehler"])
            self.assertFalse(self.datei().exists())
        self.assertEqual(self.gebaut, [])
        self.assertIn("Not logged in", self.lauf(Attrappe(cli("Not logged in", is_error=True, rc=1)))[1]["fehler"]["en"])

    def test_zu_lang_wird_gekuerzt_listen_gedeckelt(self):
        lang = "Wort " * 400
        plan = [{"t": {"de": "T" * 200, "en": "T"}, "d": {"de": lang, "en": "d"}}] * 9
        a = antwort(idea={"de": lang, "en": "x\x00y\u202ez\x1b"}, plan=plan, tips={"de": ["t"] * 12, "en": [lang]})
        code, j = self.lauf(Attrappe(cli(json.dumps(a))))
        self.assertEqual(code, 200, j)
        d = json.loads(self.datei().read_text(encoding="utf-8"))
        self.assertLessEqual(len(d["idea"]["de"]), 600)
        self.assertTrue(d["idea"]["de"].endswith("…"))
        self.assertEqual(d["idea"]["en"], "x y z")  # Steuerzeichen raus
        self.assertEqual(len(d["plan"]), 5)
        self.assertLessEqual(len(d["plan"][0]["t"]["de"]), 80)
        self.assertLessEqual(len(d["plan"][0]["d"]["de"]), 600)
        self.assertEqual(len(d["tips"]["de"]), 5)
        self.assertLessEqual(len(d["tips"]["en"][0]), 600)
        self.assertEqual(sorted(k for k in d if k not in ("stand", "quelle", "liste_hash", "version")),
                         sorted(spielweise.FELDER))  # fmt: skip

    def test_keys_nur_aus_dem_deck(self):
        keys = [["Black Lotus", {"de": "x", "en": "x"}], ["opt", {"de": "a", "en": "a"}], ["Opt", {"de": "b", "en": "b"}],
                ["Negate", {"de": "c", "en": "c"}]] + [["Shock", {"de": "s", "en": "s"}]]  # fmt: skip
        code, j = self.lauf(Attrappe(cli(json.dumps(antwort(keys=keys, extra="weg")))))
        self.assertEqual(code, 200, j)
        d = json.loads(self.datei().read_text(encoding="utf-8"))
        self.assertEqual([k[0] for k in d["keys"]], ["Opt", "Negate", "Shock"])  # Lotus weg, "opt" -> Opt, doppelt weg
        self.assertNotIn("extra", d)

    def test_claude_fehlt_503(self):
        code, j = self.lauf(Attrappe(cli("{}")), which=None)
        self.assertEqual(code, 503)
        self.assertIn("claude", j["fehler"]["en"])
        self.assertFalse(self.datei().exists())

    def test_zeitlimit_meldung(self):
        code, j = self.lauf(Attrappe(fehler=subprocess.TimeoutExpired(["claude"], 180)))
        self.assertEqual(code, 504)
        self.assertIn("180 s", j["fehler"]["de"])
        self.assertIn("Nothing saved", j["fehler"]["en"])
        self.assertFalse(self.datei().exists())
        self.assertFalse(routen._swlock.locked())

    def test_parallel_409(self):
        los = threading.Event()
        a = Attrappe(cli(json.dumps(antwort())), warten=los)
        erg = {}
        with mock.patch.object(spielweise.subprocess, "run", a), mock.patch.object(
            spielweise.shutil, "which", lambda *x, **k: "claude.exe"
        ):
            t = threading.Thread(target=lambda: erg.update(r=routen.p_spielweise({"modus": "arena", "deck": DID})))
            t.start()
            self.assertTrue(a.drin.wait(10))
            self.assertFalse(self.A.lock.locked())  # waehrend des Claude-Aufrufs kein A.lock
            code, j = routen.p_spielweise({"modus": "arena", "deck": DID})
            self.assertEqual(code, 409)
            self.assertIn("en", j["fehler"])
            los.set()
            t.join(10)
        self.assertEqual(erg["r"][0], 200)
        self.assertEqual(len(a.aufrufe), 1)

    def test_sync_laeuft_409_nichts_gespeichert(self):
        self.A.lock.acquire()
        try:
            with mock.patch.object(routen, "WARTEN", 0.05):
                code, _ = self.lauf(Attrappe(cli(json.dumps(antwort()))))
        finally:
            self.A.lock.release()
        self.assertEqual(code, 409)
        self.assertFalse(self.datei().exists())

    def test_kein_inhalt_im_log(self):
        self.lauf(Attrappe(cli(json.dumps(antwort()))))
        self.lauf(Attrappe(cli("kaputt")))
        self.lauf(Attrappe(fehler=subprocess.TimeoutExpired(["claude"], 180)))
        text = "\n".join(self.zeilen)
        for verboten in ("Opt", "Tolarian", "Negate", "IDEA_EN", "IDEE_DE", "Spells tempo", "Format:", DID, "kaputt"):
            self.assertNotIn(verboten, text)
        routenzeilen = [z for z in self.zeilen if z.startswith("spielweise modus=")]
        self.assertEqual(len(routenzeilen), 3, self.zeilen)
        for z, art in zip(routenzeilen, ("ok", "ungueltig", "zeitlimit"), strict=True):
            self.assertRegex(z, rf"^spielweise modus=arena dauer_s=\d+\.\d ergebnis={art}$")


class Eingaben(Basis):
    def post(self, srv, body):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        data = json.dumps(body).encode()
        c.putrequest("POST", "/api/deck/spielweise", skip_host=True)
        for k, v in {"Host": HOST, "Origin": f"http://{HOST}", "Content-Type": "application/json",
                     "Content-Length": str(len(data))}.items():  # fmt: skip
            c.putheader(k, v)
        c.endheaders(data)
        r = c.getresponse()
        j = json.loads(r.read().decode("utf-8"))
        c.close()
        return r.status, j

    def test_ungueltig_400(self):
        srv = app.Srv(("127.0.0.1", 0), app.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        a = Attrappe(cli(json.dumps(antwort())))
        try:
            with mock.patch.object(spielweise.subprocess, "run", a):
                for bad in (
                    {},
                    {"modus": "xx", "deck": DID},
                    {"modus": "arena", "deck": "../app"},
                    {"modus": "arena", "deck": "Gibt-Es-Nicht"},
                    {"modus": "arena", "deck": 5},
                    {"modus": "arena", "deck": "CON"},
                    {"modus": "papier", "deck": DID},  # nur als Arena-Deck vorhanden
                    {"modus": ["arena"], "deck": DID},
                ):
                    code, j = self.post(srv, bad)
                    self.assertEqual(code, 400, bad)
                    self.assertIn("en", j["fehler"])
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(a.aufrufe, [])
        self.assertEqual(routen.p_spielweise("kein dict")[0], 400)
        for bad in ("../x", "CON", "a b", "", None):
            with self.assertRaises(ValueError):
                spielweise.pfad(bad, "arena")
        with self.assertRaises(ValueError):
            spielweise.pfad("a", "alt")

    def test_leeres_deck_400_ohne_kartendaten_503(self):
        (self.tmp / "decks" / "Leer.txt").write_text("# Format: Standard\n", encoding="utf-8")
        a = Attrappe(cli("{}"))
        self.assertEqual(self.lauf(a, {"modus": "arena", "deck": "Leer"})[0], 400)
        (self.tmp / "out" / "karten_Standard.json").unlink()
        deckbau._cache.clear()
        deckbau._stand.clear()
        self.assertEqual(self.lauf(a)[0], 503)
        self.assertEqual(a.aufrufe, [])


def schreibe(w: Path, rel: str, inhalt: str) -> None:
    p = w / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(inhalt, encoding="utf-8")


def sw_datei(main, side, **anders):
    return json.dumps({**spielweise.pruefen(antwort(), set(main) | set(side)), "stand": "2026-12-04T20:00:00",
                       "quelle": "claude", "liste_hash": spielweise.liste_hash(main, side), **anders})  # fmt: skip


class Seite(unittest.TestCase):
    def test_seite_bauen_uebernimmt_texte_und_veraltet(self):
        T = HIER / "spielweise_tmp"
        T.mkdir(exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=T) as d:
                w = Path(d)
                for f in Q.glob("*.py"):
                    shutil.copy(f, w)
                hand = "Standard-Izzet-Tempo"  # handgeschriebene Texte in DECKS
                for rel, inhalt in (
                    ("spielweise.template.html", "<D>/*DATA*/[]</D><P>/*PAPIER*/[]</P>/*UI*/{}/*INFO*/{}{{VERSION}}"),
                    ("out/mtga_collection.json", json.dumps({"cards": [], "exported": "2026-12-04"})),
                    ("out/karten_Standard.json", json.dumps({"karten": KARTEN})),
                    ("wildcards.json", "{}"),
                    ("decks/namen.json", json.dumps({"arena": {}, "papier": {}})),
                    (f"decks/{DID}.txt", DECK),
                    (f"out/deck_{DID}.arena.txt", "4 Opt"),
                    (f"decks/{hand}.txt", DECK),
                    (f"out/deck_{hand}.arena.txt", "4 Opt"),
                    ("decks/Ohne-Texte.txt", DECK),
                    ("out/deck_Ohne-Texte.arena.txt", "4 Opt"),
                    ("decks/Ohne-Export.txt", DECK),  # frischer Stand: out\ fehlt (git-ignoriert), Bau erzeugt ihn
                ):
                    schreibe(w, rel, inhalt)
                _, main, side, _ = deckbau.parse_lines(DECK.splitlines())
                schreibe(w, f"decks/spielweise/{DID}.json", sw_datei(main, side))
                schreibe(w, f"decks/spielweise/{hand}.json", sw_datei(main, side))

                def bauen():
                    p = subprocess.run(  # noqa: S603
                        [sys.executable, "-I", str(w / "seite_bauen.py")], capture_output=True, text=True, timeout=120
                    )
                    self.assertEqual(p.returncode, 0, p.stderr[-800:])
                    seite = (w / "spielweise.html").read_text(encoding="utf-8")
                    return {x["id"]: x for x in json.loads(re.search(r"<D>(.*)</D>", seite, re.S).group(1))}

                data = bauen()
                x = data[DID]
                self.assertEqual(x["idea"]["en"], "IDEA_EN Cheap spells fill the graveyard.")
                self.assertEqual(x["archetype"]["de"], "Tempo mit Zaubern")  # statt "Eigenes Deck"
                self.assertEqual(x["sw"], {"stand": "2026-12-04T20:00:00", "veraltet": False})
                self.assertFalse(x["eigen"])
                self.assertEqual(len(x["plan"]), 3)
                self.assertEqual(data[hand]["idea"]["en"], "IDEA_EN Cheap spells fill the graveyard.")  # erzeugt gilt
                self.assertNotIn("sw", data["Ohne-Texte"])
                self.assertEqual(data["Ohne-Texte"]["archetype"]["de"], "Eigenes Deck")
                self.assertTrue(data["Ohne-Export"]["code"].startswith("Deck"))  # neo: kein FileNotFoundError mehr
                self.assertTrue((w / "out" / "deck_Ohne-Export.arena.txt").exists())
                # Liste aendern: veraltet; nur Set/Nummer aendern: nicht veraltet
                schreibe(w, f"decks/{DID}.txt", DECK.replace("4 Opt (DSK) 1", "4 Opt (M21) 59"))
                self.assertFalse(bauen()[DID]["sw"]["veraltet"])
                schreibe(w, f"decks/{DID}.txt", DECK.replace("4 Shock", "3 Shock"))
                data = bauen()
                self.assertTrue(data[DID]["sw"]["veraltet"])
                self.assertEqual(data[DID]["idea"]["en"], "IDEA_EN Cheap spells fill the graveyard.")  # Texte bleiben
                schreibe(w, f"decks/spielweise/{DID}.json", "{kaputt")  # kaputte Datei: Seite baut trotzdem
                self.assertNotIn("sw", bauen()[DID])
        finally:
            shutil.rmtree(T, ignore_errors=True)

    def test_papierseite(self):
        T = HIER / "spielweise_tmp"
        T.mkdir(exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=T) as d:
                deck = "# Format: Modern\n4 Opt\n4 Shock\n"
                schreibe(Path(d), "decks/papier/Rot-Burn.txt", deck)
                _, main, side, _ = deckbau.parse_lines(deck.splitlines())
                schreibe(Path(d), "decks/papier/spielweise/Rot-Burn.json", sw_datei(main, side, liste_hash="alt"))
                (x,) = papierseite.decks(basis=d, std={}, rot=set())
        finally:
            shutil.rmtree(T, ignore_errors=True)
        self.assertEqual(x["idea"]["de"], "IDEE_DE Billige Zauber füllen den Friedhof.")
        self.assertEqual(x["sw"], {"stand": "2026-12-04T20:00:00", "veraltet": True})
        self.assertEqual([k[0] for k in x["keys"]], ["Opt"])  # Terror ist nicht im Papier-Deck


class Mitwandern(Basis):
    def test_umbenennen_nimmt_datei_mit(self):
        alt_inhalt = json.dumps({"x": 1})
        schreibe(self.tmp, f"decks/spielweise/{DID}.json", alt_inhalt)
        r = umbenennen.plan([{"modus": "arena", "alt": DID, "neu": "U-Opt-Neu"}])
        self.assertIn(f"decks/spielweise/{DID}.json", {s.get("von") for s in r["schritte"]})
        r = umbenennen.ausfuehren([{"modus": "arena", "alt": DID, "neu": "U-Opt-Neu"}])
        self.assertTrue(r["ok"], r["fehler"])
        self.assertFalse((self.tmp / "decks" / "spielweise" / f"{DID}.json").exists())
        self.assertEqual((self.tmp / "decks/spielweise/U-Opt-Neu.json").read_text(encoding="utf-8"), alt_inhalt)
        # Papier genauso
        schreibe(self.tmp, "decks/papier/Rot.txt", "# Format: Modern\n4 Shock\n")
        schreibe(self.tmp, "decks/papier/spielweise/Rot.json", alt_inhalt)
        self.assertTrue(umbenennen.ausfuehren([{"modus": "papier", "alt": "Rot", "neu": "Rot-Neu"}])["ok"])
        self.assertTrue((self.tmp / "decks/papier/spielweise/Rot-Neu.json").is_file())

    def test_papierkorb_laesst_datei_liegen(self):
        schreibe(self.tmp, f"decks/spielweise/{DID}.json", "{}")
        self.assertTrue(deckloeschen.loeschen("arena", DID)["ok"])
        self.assertTrue((self.tmp / "decks" / "spielweise" / f"{DID}.json").is_file())
        self.assertFalse((self.tmp / "decks" / f"{DID}.txt").exists())
        self.assertTrue(deckloeschen.wiederherstellen("arena", DID)["ok"])
        self.assertTrue((self.tmp / "decks" / f"{DID}.txt").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
