"""Test v1.1.0: umbenennen.py auf Fixtures (Temp-Ordner unter _test/umbenennen), plus matches-Lock, seite_bauen-Alias, papierseite.
Byte-Gleichheit (Hash), Absturz nach jedem Schritt mit Rollback, Reparieren, Kollision, Tausch, Kette, assets.js-Muster.
1.1.0: Schema ohne Format: Vorschau mit -2, Migrationsliste, Migration zieht alles mit, seite_bauen findet die Texte.
Start: python -I _test/test_umbenennen.py   (echte Daten werden nie angefasst)
"""

import hashlib
import http.client
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

T = Path(__file__).resolve().parent / "umbenennen"
Q = T.parent.parent
sys.path.insert(0, str(Q))
import app  # noqa: E402
import decknamen  # noqa: E402
import ergebnisse  # noqa: E402
import matches  # noqa: E402
import papierseite  # noqa: E402
import routen  # noqa: E402
import umbenennen as u  # noqa: E402

ROT, BLAU, PAP = "Standard-Rot-Brenner", "Standard-Blau-Gegenzauber", "Modern-Rot-Burn"
NEU_ROT = "Standard-Mono-Red-Brenner"
FOO = "Standard-P3-Mono-Red-Burn-Aggro"
NOTIZ = "GEHEIMNOTIZ bitte nie ins Log"
ASSETS = f"""window.ASSETS = {{
  decks: {{
    "{ROT}": "decks/{ROT}.jpg",
    "{BLAU}": "decks/{BLAU}.png",
  }},
  deckStandard: "decks/standard.jpg",
  decksPapier: {{
    "{PAP}": "decks/papierbild.jpg",
  }},
}};
"""


def schreibe(w: Path, rel: str, inhalt) -> None:
    p = w / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(inhalt, bytes):
        p.write_bytes(inhalt)
    else:
        p.write_text(inhalt, encoding="utf-8")


def fixture(w: Path) -> None:
    rot = "# Format: Standard\nDeck\n20 Mountain\n4 Shock\n"
    blau = "# Format: Standard\nDeck\n20 Island\n4 Opt\n"
    for rel, inhalt in (
        (f"decks/{ROT}.txt", rot),
        (f"decks/verlauf/{ROT}/20261201-100000.txt", rot + "4 Alt\n"),
        (f"decks/notizen/{ROT}.md", NOTIZ),
        (f"out/deck_{ROT}.arena.txt", "4 Shock (FDN) 1"),
        (f"assets/decks/{ROT}.jpg", b"\xff\xd8JPG-ROT"),
        (f"decks/{BLAU}.txt", blau),
        (f"out/deck_{BLAU}.arena.txt", "4 Opt"),
        (f"assets/decks/{BLAU}.png", b"\x89PNG-BLAU"),
        (f"decks/alt/{ROT}.txt", "Archiv bleibt"),
        ("out/deck_Historic-Archiv.arena.txt", "Archiv"),
        (f"decks/papier/{PAP}.txt", "# Format: Modern\n4 Shock\n"),
        (f"decks/papier/verlauf/{PAP}/20261201-100000.txt", "# Format: Modern\n3 Shock\n"),
        (f"decks/papier/notizen/{PAP}.md", NOTIZ),
        ("assets/assets.js", ASSETS.encode("utf-8")),
        ("assets/decks/papierbild.jpg", b"PAPIERBILD"),
    ):
        schreibe(w, rel, inhalt)
    erg = {ROT: [["2026-12-01", "S"], ["2026-12-02", "N", {"g": "?", "q": "hand"}]], BLAU: [["2026-12-01", "S"]]}
    erg["Standard-Alt-Weg"] = [["2026-11-01", "N"]]
    schreibe(w, "ergebnisse.json", json.dumps(erg, ensure_ascii=False, indent=1))
    off = {"offen": [{"m": "a" * 16, "deck_vorschlag": ROT}, {"m": "b" * 16, "deck_vorschlag": None}], "gesehen": []}
    schreibe(w, "ergebnisse_offen.json", json.dumps(off, indent=1))
    schreibe(w, "ergebnisse_papier.json", json.dumps({PAP: [["2026-12-01", "S", {"q": "hand", "gt": "Rot"}]]}))


def baum(w: Path) -> dict:
    """Alle Dateien (Hash) und Ordner ausser der Sicherung."""
    out = {}
    for p in w.rglob("*"):
        rel = p.relative_to(w).as_posix()
        if not rel.startswith("out/sicherung"):
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "ordner"
    return out


def lies(w: Path, rel: str):
    return json.loads((w / rel).read_text(encoding="utf-8"))


class Sammler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.zeilen = []

    def emit(self, record):
        self.zeilen.append(record.getMessage())


class Basis(unittest.TestCase):
    def setUp(self):
        T.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.w = Path(self.tmp.name)
        fixture(self.w)
        self.alt = (u.HERE, decknamen.HERE, u._schritt)
        u.HERE = decknamen.HERE = self.w
        self.sammler = Sammler()
        logging.getLogger().addHandler(self.sammler)
        logging.getLogger().setLevel(logging.INFO)

    def tearDown(self):
        logging.getLogger().removeHandler(self.sammler)
        u.HERE, decknamen.HERE, u._schritt = self.alt
        self.tmp.cleanup()


def paar(alt, neu, modus="arena"):
    return {"modus": modus, "alt": alt, "neu": neu}


class Umbenennen(Basis):
    def test_trockenlauf_listet_alles_und_aendert_nichts(self):
        vorher = baum(self.w)
        r = u.plan([paar(ROT, NEU_ROT)])
        self.assertEqual(r["fehler"], [])
        von = {s["von"] for s in r["schritte"] if s["art"] in ("datei", "ordner")}
        self.assertEqual(
            von,
            {
                f"decks/{ROT}.txt",
                f"decks/verlauf/{ROT}",
                f"decks/notizen/{ROT}.md",
                f"out/deck_{ROT}.arena.txt",
                f"assets/decks/{ROT}.jpg",
            },
        )
        was = {s["was"] for s in r["schritte"] if s["art"] == "schluessel"}
        self.assertEqual(
            was,
            {
                f"ergebnisse.json: {ROT}",
                "ergebnisse_offen.json: deck_vorschlag",
                f"decks/namen.json: arena.{ROT}",
                f"assets/assets.js: arena.{ROT}",
            },
        )
        self.assertEqual(baum(self.w), vorher)
        self.assertEqual(u.plan([paar(ROT, ROT)]), {"schritte": [], "fehler": []})  # unveraendert = nichts zu tun

    def test_ausfuehren_byte_gleich(self):
        vorher = baum(self.w)
        n_vorher = {k: len(v) for k, v in lies(self.w, "ergebnisse.json").items()}
        r = u.ausfuehren([paar(ROT, NEU_ROT)])
        self.assertTrue(r["ok"], r["fehler"])
        self.assertEqual(r["umbenannt"], {ROT: NEU_ROT})
        nachher = baum(self.w)
        for alt_rel, neu_rel in (
            (f"decks/{ROT}.txt", f"decks/{NEU_ROT}.txt"),
            (f"decks/verlauf/{ROT}/20261201-100000.txt", f"decks/verlauf/{NEU_ROT}/20261201-100000.txt"),
            (f"decks/notizen/{ROT}.md", f"decks/notizen/{NEU_ROT}.md"),
            (f"out/deck_{ROT}.arena.txt", f"out/deck_{NEU_ROT}.arena.txt"),
            (f"assets/decks/{ROT}.jpg", f"assets/decks/{NEU_ROT}.jpg"),
        ):
            self.assertEqual(nachher[neu_rel], vorher[alt_rel], neu_rel)
            self.assertNotIn(alt_rel, nachher)
        for rel in (f"decks/alt/{ROT}.txt", f"decks/{BLAU}.txt", f"decks/papier/{PAP}.txt", "ergebnisse_papier.json"):
            self.assertEqual(nachher[rel], vorher[rel], rel)  # Archiv, andere Decks, Papier unberuehrt
        erg = lies(self.w, "ergebnisse.json")
        n_vorher[NEU_ROT] = n_vorher.pop(ROT)
        self.assertEqual({k: len(v) for k, v in erg.items()}, n_vorher)
        self.assertEqual(list(erg)[0], NEU_ROT)  # Reihenfolge bleibt
        self.assertEqual(lies(self.w, "ergebnisse_offen.json")["offen"][0]["deck_vorschlag"], NEU_ROT)
        self.assertEqual(lies(self.w, "decks/namen.json"), {"arena": {ROT: NEU_ROT}, "papier": {}})
        js = (self.w / "assets/assets.js").read_text(encoding="utf-8")
        self.assertIn(f'    "{NEU_ROT}": "decks/{NEU_ROT}.jpg",\n', js)
        self.assertEqual(js.replace(NEU_ROT, ROT), ASSETS)  # sonst nichts an assets.js geaendert
        z = zipfile.ZipFile(self.w / r["sicherung"])
        self.assertIn(f"decks/{ROT}.txt", z.namelist())
        self.assertIn("ergebnisse.json", z.namelist())
        self.assertFalse(u.offen())
        self.assertTrue(list((self.w / "out/sicherung").glob("*.ok.journal.json")))
        # zweiter Schritt der Kette: Alias wird fortgeschrieben, nicht verdoppelt
        self.assertTrue(u.ausfuehren([paar(NEU_ROT, "Standard-Mono-Red-Burn")])["ok"])
        self.assertEqual(lies(self.w, "decks/namen.json")["arena"], {ROT: "Standard-Mono-Red-Burn"})
        text = "\n".join(self.sammler.zeilen)
        self.assertNotIn("GEHEIMNOTIZ", text)
        self.assertTrue(all(re.fullmatch(r"umbenennen [a-z =0-9]+", z) for z in self.sammler.zeilen), text)

    def test_papier_unabhaengig(self):
        vorher = baum(self.w)
        r = u.ausfuehren([paar(PAP, "Modern-Mono-Red-Burn", "papier")])
        self.assertTrue(r["ok"], r["fehler"])
        nachher = baum(self.w)
        self.assertEqual(nachher["decks/papier/Modern-Mono-Red-Burn.txt"], vorher[f"decks/papier/{PAP}.txt"])
        self.assertIn("decks/papier/notizen/Modern-Mono-Red-Burn.md", nachher)
        self.assertIn("Modern-Mono-Red-Burn", lies(self.w, "ergebnisse_papier.json"))
        js = (self.w / "assets/assets.js").read_text(encoding="utf-8")
        self.assertIn('"Modern-Mono-Red-Burn": "decks/papierbild.jpg",', js)  # Bild bleibt
        self.assertEqual(nachher["ergebnisse.json"], vorher["ergebnisse.json"])
        self.assertEqual(lies(self.w, "decks/namen.json"), {"arena": {}, "papier": {PAP: "Modern-Mono-Red-Burn"}})

    def test_tausch(self):
        vorher = baum(self.w)
        r = u.ausfuehren([paar(ROT, BLAU), paar(BLAU, ROT)])
        self.assertTrue(r["ok"], r["fehler"])
        nachher = baum(self.w)
        self.assertEqual(nachher[f"decks/{ROT}.txt"], vorher[f"decks/{BLAU}.txt"])
        self.assertEqual(nachher[f"decks/{BLAU}.txt"], vorher[f"decks/{ROT}.txt"])
        self.assertEqual(nachher[f"assets/decks/{BLAU}.jpg"], vorher[f"assets/decks/{ROT}.jpg"])
        self.assertEqual(
            nachher[f"decks/verlauf/{BLAU}/20261201-100000.txt"], vorher[f"decks/verlauf/{ROT}/20261201-100000.txt"]
        )
        erg = lies(self.w, "ergebnisse.json")
        self.assertEqual((len(erg[BLAU]), len(erg[ROT])), (2, 1))
        self.assertEqual(lies(self.w, "decks/namen.json")["arena"], {ROT: BLAU, BLAU: ROT})
        js = (self.w / "assets/assets.js").read_text(encoding="utf-8")
        self.assertIn(f'"{BLAU}": "decks/{BLAU}.jpg",', js)
        self.assertIn(f'"{ROT}": "decks/{ROT}.png",', js)
        self.assertFalse([p for p in self.w.rglob("~u-*")])

    def test_kollision_ohne_aenderung(self):
        vorher = baum(self.w)
        for ziel in (BLAU, "Historic-Archiv", "Standard-Alt-Weg"):  # Deck, nur out-Datei, nur Ergebnis-Schluessel
            r = u.ausfuehren([paar(ROT, ziel)])
            self.assertFalse(r["ok"], ziel)
            self.assertEqual({f["art"] for f in r["fehler"]}, {"kollision"}, ziel)
        self.assertEqual(baum(self.w), vorher)
        self.assertFalse((self.w / "out/sicherung").exists())

    def test_ungueltig_ohne_aenderung(self):
        vorher = baum(self.w)
        faelle = {
            "liste": [[], "x", [paar(ROT, f"Standard-X-{i}") for i in range(51)]],
            "ungueltig": [
                [paar(ROT, "../app")],
                [paar(ROT, "CON")],
                [paar(ROT, "a b")],
                [paar(ROT, NEU_ROT, "xyz")],
                ["x"],
            ],
            "fehlt": [[paar("Gibts-Nicht", NEU_ROT)], [paar(ROT.lower(), NEU_ROT)], [paar(ROT, NEU_ROT, "papier")]],
            "doppelt": [[paar(ROT, NEU_ROT), paar(BLAU, NEU_ROT)], [paar(ROT, NEU_ROT), paar(ROT, "Standard-Y")]],
        }
        for art, liste in faelle.items():
            for paare in liste:
                r = u.ausfuehren(paare)
                self.assertFalse(r["ok"], (art, paare))
                self.assertIn(art, {f["art"] for f in r["fehler"]}, (art, paare))
                self.assertTrue(all("de" in f and "en" in f for f in r["fehler"]))
                self.assertIn("fehler", u.plan(paare))
        self.assertEqual(baum(self.w), vorher)

    def test_assets_muster_kaputt(self):
        for kaputt in (
            ASSETS.replace(f'"decks/{ROT}.jpg"', '"decks/anders.jpg"'),
            ASSETS.replace(f'"{ROT}": "decks', f'"{ROT}":"decks'),
            ASSETS.replace('"decks/papierbild.jpg"', f'"decks/{ROT}.jpg"'),  # Bild auch vom Papier-Deck genutzt
        ):
            schreibe(self.w, "assets/assets.js", kaputt.encode("utf-8"))
            vorher = baum(self.w)
            r = u.plan([paar(ROT, NEU_ROT)])
            self.assertEqual([f["art"] for f in r["fehler"]], ["muster"])
            self.assertFalse(u.ausfuehren([paar(ROT, NEU_ROT)])["ok"])
            self.assertEqual(baum(self.w), vorher)

    def test_kaputtes_json(self):
        schreibe(self.w, "ergebnisse_offen.json", "{kaputt")
        vorher = baum(self.w)
        self.assertIn("kaputt", {f["art"] for f in u.ausfuehren([paar(ROT, NEU_ROT)])["fehler"]})
        self.assertEqual(baum(self.w), vorher)

    def _schritte(self, paare) -> int:
        zaehl, echt = [0], u._schritt
        u._schritt = lambda op, neu: (zaehl.__setitem__(0, zaehl[0] + 1), echt(op, neu))[1]
        with tempfile.TemporaryDirectory(dir=T) as d:
            fixture(Path(d))
            u.HERE = decknamen.HERE = Path(d)
            self.assertTrue(u.ausfuehren(paare)["ok"])
        u.HERE = decknamen.HERE = self.w
        u._schritt = echt
        return zaehl[0]

    def _absturz(self, paare, fehler_typ) -> None:
        n = self._schritte(paare)
        self.assertGreater(n, 10)
        echt = u._schritt
        for k in range(1, n + 1):
            with self.subTest(schritt=k), tempfile.TemporaryDirectory(dir=T) as d:
                w = Path(d)
                fixture(w)
                u.HERE = decknamen.HERE = w
                vorher = baum(w)
                zaehl = [0]

                def kaputt(op, neu, k=k, zaehl=zaehl):
                    echt(op, neu)
                    zaehl[0] += 1
                    if zaehl[0] == k:
                        raise fehler_typ("absturz")

                u._schritt = kaputt
                try:
                    r = u.ausfuehren(paare)
                except KeyboardInterrupt:  # harter Abbruch: Journal bleibt, dann --reparieren
                    self.assertTrue(u.offen())
                    u._schritt = echt
                    self.assertTrue(u.reparieren()["ok"])
                    self.assertTrue(list((w / "out/sicherung").glob("*.repariert.journal.json")))
                else:
                    self.assertFalse(r["ok"])
                    self.assertEqual(r["fehler"][0]["art"], "abbruch")
                    self.assertTrue((w / r["sicherung"]).is_file())
                finally:
                    u._schritt = echt
                self.assertFalse(u.offen())
                self.assertEqual(baum(w), vorher)
        u.HERE = decknamen.HERE = self.w

    def test_absturz_nach_jedem_schritt(self):
        self._absturz([paar(ROT, NEU_ROT), paar(PAP, "Modern-Mono-Red-Burn", "papier")], RuntimeError)

    def test_absturz_tausch(self):
        self._absturz([paar(ROT, BLAU), paar(BLAU, ROT)], OSError)

    def test_harter_abbruch_und_reparieren(self):
        self._absturz([paar(ROT, NEU_ROT)], KeyboardInterrupt)

    def test_offenes_journal_blockiert(self):
        schreibe(self.w, u.JOURNAL, "{}")
        self.assertIn("offen", {f["art"] for f in u.plan([paar(ROT, NEU_ROT)])["fehler"]})
        self.assertEqual(u.reparieren()["ok"], False)  # kaputtes Journal: bleibt liegen
        self.assertTrue(u.offen())

    def _abbruch_nach_erstem_schritt(self) -> None:
        echt = u._schritt

        def kaputt(op, neu):
            echt(op, neu)
            raise KeyboardInterrupt

        u._schritt = kaputt
        with self.assertRaises(KeyboardInterrupt):
            u.ausfuehren([paar(ROT, NEU_ROT)])
        u._schritt = echt

    def test_neues_deck_unter_altem_namen_kein_scheinerfolg(self):
        vorher = baum(self.w)
        self._abbruch_nach_erstem_schritt()  # decks/ROT.txt liegt jetzt als ~u-0 da
        schreibe(self.w, f"decks/{ROT}.txt", "neu angelegt")
        for _ in range(2):
            self.assertFalse(u.reparieren()["ok"])
            self.assertTrue(u.offen())
        self.assertEqual((self.w / f"decks/{ROT}.txt").read_text(encoding="utf-8"), "neu angelegt")
        (self.w / f"decks/{ROT}.txt").rename(self.w / "beiseite.txt")
        self.assertTrue(u.reparieren()["ok"])
        (self.w / "beiseite.txt").unlink()
        self.assertEqual(baum(self.w), vorher)

    def test_ziel_taucht_auf_rollback_klappt(self):
        echt = u._schritt

        def ziel_belegt(op, neu):
            if op["op"] == "mv" and "~u-" in op["von"]:
                schreibe(self.w, op["nach"], "fremd")
            echt(op, neu)

        u._schritt = ziel_belegt
        r = u.ausfuehren([paar(ROT, NEU_ROT)])
        self.assertEqual([f["art"] for f in r["fehler"]], ["abbruch"])
        self.assertFalse(u.offen())
        self.assertTrue((self.w / f"decks/{ROT}.txt").is_file())

    def test_start_repariert_vor_dem_ersten_request(self):
        vorher = baum(self.w)
        self._abbruch_nach_erstem_schritt()
        gebaut, beim_dienen = [], []

        class Srv:
            def __init__(self, *a):
                pass

            def serve_forever(self):
                beim_dienen.append(u.offen())

        with mock.patch.multiple(app, Srv=Srv, waechter=lambda s: None, bauen=lambda *a, **k: gebaut.append(k)):
            argv = mock.patch.object(sys, "argv", ["app.py", "--ohne-fenster"])
            with mock.patch.object(app.logpos, "waechter", lambda: None), argv:
                app.main()
        self.assertEqual(beim_dienen, [False])
        self.assertEqual(gebaut, [{"nur_seite": True}])
        self.assertEqual(baum(self.w), vorher)

    def test_offenes_journal_sperrt_schreiben(self):
        schreibe(self.w, u.JOURNAL, "{}")
        for pfad in routen.SCHREIBT:
            self.assertIn(pfad, routen.POST)
            code, body = routen.gesperrt(pfad)({})
            self.assertEqual((code, set(body["fehler"])), (409, {"de", "en"}), pfad)
        self.assertIsNone(routen.gesperrt("/api/analyse"))
        srv = app.Srv(("127.0.0.1", 0), app.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
            kopf = {"Host": f"127.0.0.1:{app.PORT}", "Origin": f"http://127.0.0.1:{app.PORT}"}
            c.request("POST", "/api/match", json.dumps({"deck": ROT, "erg": "S"}), kopf)
            self.assertEqual(c.getresponse().status, 409)
            c.close()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_log_waechter_wartet_bei_journal(self):
        schreibe(self.w, u.JOURNAL, "{}")
        schreibe(self.w, "Player.log", "x")
        gelesen = []
        with (
            mock.patch("mtga_export.ARENA_LOG_DIR", str(self.w)),
            mock.patch.object(matches, "einlesen_lokal", lambda: gelesen.append(1) or {}),
            mock.patch.object(app.logpos.time, "sleep", side_effect=KeyboardInterrupt),
        ):
            with self.assertRaises(KeyboardInterrupt):
                app.logpos.waechter()
        self.assertEqual(gelesen, [])

    def test_vorschau_liest_nur(self):
        karten = {"Shock": {"farbe": "R", "typ": "Inst"}, "Opt": {"farbe": "U", "typ": "Inst"}}
        schreibe(self.w, "out/karten_Standard.json", json.dumps({"karten": karten}))
        schreibe(self.w, "decks/Standard-Rot-Aggro.txt", "# Format: Standard\n4 Shock\n4 Mountain\n")
        schreibe(self.w, "decks/Standard-Mono-Rot-Aggro.txt", "# Format: Standard\n4 Shock\n")
        schreibe(self.w, "decks/Standard-Rot-Zwei.txt", "# Format: Standard\n4 Shock\n")
        vorher = baum(self.w)
        v = {x["alt"]: x for x in u.vorschau("arena")}
        self.assertEqual(baum(self.w), vorher)
        self.assertEqual(set(v), {ROT, BLAU, "Standard-Rot-Aggro", "Standard-Mono-Rot-Aggro", "Standard-Rot-Zwei"})
        r = v[ROT]  # aus der festen Tabelle
        self.assertEqual(
            (r["neu"], r["name"], r["thema"], r["strategie"]),
            ("Mono-Red-Burn-Aggro", "Mono-Red Burn - Aggro", "Burn", "Aggro"),  # Schema ohne Format
        )
        self.assertFalse(r["kollision"])
        self.assertIn(f"decks/verlauf/{ROT}/", r["betroffen"])
        self.assertIn(f"ergebnisse.json: {ROT}", r["betroffen"])
        self.assertEqual(v[BLAU]["neu"], "Mono-Blue-Counterspells-Control")  # Schema ohne Format
        # Schema ohne Format: gleiches Ziel zweimal -> der zweite Vorschlag bekommt -2 statt Kollision
        a, b = v["Standard-Mono-Rot-Aggro"], v["Standard-Rot-Aggro"]
        self.assertEqual((a["neu"], a["kollision"]), ("Mono-Red-Aggro", False))
        self.assertEqual((b["neu"], b["name"], b["kollision"]), ("Mono-Red-Aggro-2", "Mono-Red - Aggro (2)", False))
        self.assertEqual((v["Standard-Rot-Zwei"]["ok"], v["Standard-Rot-Zwei"]["strategie"]), (False, ""))
        self.assertEqual(u.vorschau("xyz"), [])
        self.assertEqual(a["unsicher"], 0)
        schreibe(self.w, "decks/Standard-Rot-Teil.txt", "# Format: Standard\n4 Shock\n2 Fremdkarte\n")
        self.assertEqual({x["alt"]: x for x in u.vorschau("arena")}["Standard-Rot-Teil"]["unsicher"], 1)  # teilweise Daten
        (self.w / "decks" / "Standard-Rot-Teil.txt").unlink()
        schreibe(self.w, "decks/Mono-Red-Burn-Aggro.txt", "# Format: Standard\n4 Shock\n")  # Ziel belegt
        r = {x["alt"]: x for x in u.vorschau("arena")}[ROT]  # Schema ohne Format: -2 statt Kollision
        self.assertEqual((r["neu"], r["kollision"]), ("Mono-Red-Burn-Aggro-2", False))


class Migration(Basis):
    """Schema ohne Format: migration() nimmt nur das Format vorn aus den IDs; ausfuehren() zieht alles mit."""

    def setUp(self):
        super().setUp()
        for did, fmt in (("Explorer-Player_DrewB", "Explorer"), ("Standard-Player_DrewB", "Standard"), ("Izzet-Tempo", "Standard")):
            schreibe(self.w, f"decks/{did}.txt", f"# Format: {fmt}\nDeck\n4 Opt\n")

    def test_liste_liest_nur(self):
        vorher = baum(self.w)
        m = u.migration("arena")
        self.assertEqual(baum(self.w), vorher)
        self.assertEqual(
            {p["alt"]: p["neu"] for p in m["paare"]},
            {
                BLAU: "Blau-Gegenzauber",
                ROT: "Rot-Brenner",
                "Standard-Player_DrewB": "Player_DrewB",  # Standard zuerst
                "Explorer-Player_DrewB": "Player_DrewB-2",  # gleiches Ziel: -2
            },
        )
        self.assertEqual(m["bleibt"], ["Izzet-Tempo"])  # schon ohne Format
        self.assertEqual(len(m["stapel"]), 1)
        self.assertEqual(m["plaene"][0]["fehler"], [])
        self.assertTrue(all(decknamen.ist_fremd(p["neu"]) for p in m["paare"] if "Player" in p["alt"]))
        p = u.migration("papier")
        self.assertEqual([(x["modus"], x["alt"], x["neu"]) for x in p["paare"]], [("papier", PAP, "Rot-Burn")])
        self.assertEqual(u.migration("xyz")["paare"], [])
        text = u.migration_text(m)
        self.assertIn(f"  {ROT}  ->  Rot-Brenner", text)
        self.assertIn("0 Fehler / errors", text)

    def test_belegt_bekommt_nummer(self):
        schreibe(self.w, "decks/Rot-Brenner.txt", "# Format: Historic\nDeck\n4 Shock\n")  # bleibt: Ziel belegt
        erg = lies(self.w, "ergebnisse.json")
        erg["Blau-Gegenzauber"] = [["2026-11-01", "S"]]  # alter Ergebnis-Schluessel ohne Deck
        schreibe(self.w, "ergebnisse.json", json.dumps(erg))
        schreibe(self.w, "decks/notizen/Player_DrewB.md", "alt")  # verwaiste Notiz
        m = {p["alt"]: p["neu"] for p in u.migration("arena")["paare"]}
        self.assertEqual(m[ROT], "Rot-Brenner-2")
        self.assertEqual(m[BLAU], "Blau-Gegenzauber-2")
        self.assertEqual((m["Standard-Player_DrewB"], m["Explorer-Player_DrewB"]), ("Player_DrewB-2", "Player_DrewB-3"))
        self.assertEqual(u.migration("arena")["plaene"][0]["fehler"], [])

    def test_ausfuehren_nimmt_alles_mit(self):
        """Ergebnisse, Notizen, Verlauf, Bild (assets/decks/<id>.jpg), assets.js, offene Ergebnisse, Alias."""
        vorher = baum(self.w)
        m = u.migration("arena")
        r = u.ausfuehren(m["paare"])
        self.assertTrue(r["ok"], r["fehler"])
        neu = "Rot-Brenner"
        nachher = baum(self.w)
        for alt_rel, neu_rel in (
            (f"decks/{ROT}.txt", f"decks/{neu}.txt"),
            (f"decks/verlauf/{ROT}/20261201-100000.txt", f"decks/verlauf/{neu}/20261201-100000.txt"),
            (f"decks/notizen/{ROT}.md", f"decks/notizen/{neu}.md"),
            (f"out/deck_{ROT}.arena.txt", f"out/deck_{neu}.arena.txt"),
            (f"assets/decks/{ROT}.jpg", f"assets/decks/{neu}.jpg"),
            (f"assets/decks/{BLAU}.png", "assets/decks/Blau-Gegenzauber.png"),
            ("decks/Explorer-Player_DrewB.txt", "decks/Player_DrewB-2.txt"),
        ):
            self.assertEqual(nachher[neu_rel], vorher[alt_rel], neu_rel)
            self.assertNotIn(alt_rel, nachher)
        erg = lies(self.w, "ergebnisse.json")
        self.assertEqual((len(erg[neu]), len(erg["Blau-Gegenzauber"])), (2, 1))
        self.assertNotIn(ROT, erg)
        self.assertEqual(lies(self.w, "ergebnisse_offen.json")["offen"][0]["deck_vorschlag"], neu)
        self.assertEqual(lies(self.w, "decks/namen.json")["arena"][ROT], neu)
        js = (self.w / "assets/assets.js").read_text(encoding="utf-8")
        self.assertIn(f'    "{neu}": "decks/{neu}.jpg",\n', js)
        self.assertIn('    "Blau-Gegenzauber": "decks/Blau-Gegenzauber.png",\n', js)
        self.assertEqual(u.migration("arena")["paare"], [])  # zweiter Lauf: nichts mehr zu tun
        p = u.ausfuehren(u.migration("papier")["paare"])
        self.assertTrue(p["ok"], p["fehler"])
        self.assertIn("Rot-Burn", lies(self.w, "ergebnisse_papier.json"))
        self.assertTrue((self.w / "decks/papier/notizen/Rot-Burn.md").is_file())
        self.assertTrue((self.w / "decks/papier/verlauf/Rot-Burn").is_dir())
        self.assertIn('"Rot-Burn": "decks/papierbild.jpg",', (self.w / "assets/assets.js").read_text(encoding="utf-8"))
        self.assertNotIn("GEHEIMNOTIZ", "\n".join(self.sammler.zeilen))

    def test_seite_bauen_findet_texte_nach_migration(self):
        """Feste Texte (DECKS in seite_bauen, EXTRA in decks_neu) haengen an alten IDs: Alias aus der Migration findet sie."""
        alt1, alt2 = "Standard-Izzet-Tempo", "Standard-Mono-Blue-Counterspells-Control"  # DECKS bzw. EXTRA
        karten = {"Opt": {"farbe": "U", "typ": "Inst", "seltenheit": "common"}}
        with tempfile.TemporaryDirectory(dir=T) as d:
            w = Path(d)
            for f in Q.glob("*.py"):
                shutil.copy(f, w)
            for rel, inhalt in (
                ("spielweise.template.html", "<D>/*DATA*/[]</D><P>/*PAPIER*/[]</P>/*UI*/{}/*INFO*/{}{{VERSION}}"),
                ("out/mtga_collection.json", json.dumps({"cards": [], "exported": "2026-12-03"})),
                ("out/karten_Standard.json", json.dumps({"karten": karten})),
                ("wildcards.json", "{}"),
                ("ergebnisse.json", json.dumps({alt1: [["2026-12-01", "S"]], alt2: [["2026-12-01", "N"]]})),
                ("decks/namen.json", json.dumps({"arena": {}, "papier": {}})),
            ):
                schreibe(w, rel, inhalt)
            for did in (alt1, alt2):
                schreibe(w, f"decks/{did}.txt", "# Format: Standard\nDeck\n4 Opt\n20 Island\n")
                schreibe(w, f"out/deck_{did}.arena.txt", "4 Opt")
            u.HERE = decknamen.HERE = w
            r = u.ausfuehren(u.migration("arena")["paare"])
            u.HERE = decknamen.HERE = self.w
            self.assertTrue(r["ok"], r["fehler"])
            self.assertEqual(r["umbenannt"], {alt1: "Izzet-Tempo", alt2: "Mono-Blue-Counterspells-Control"})
            p = subprocess.run(  # noqa: S603
                [sys.executable, "-I", str(w / "seite_bauen.py")], capture_output=True, text=True, timeout=120
            )
            self.assertEqual(p.returncode, 0, p.stderr[-500:])
            seite = (w / "spielweise.html").read_text(encoding="utf-8")
        data = {x["id"]: x for x in json.loads(re.search(r"<D>(.*)</D>", seite, re.S).group(1))}
        self.assertEqual(set(data), {"Izzet-Tempo", "Mono-Blue-Counterspells-Control"})
        for neu, alt, n in (("Izzet-Tempo", alt1, 3), ("Mono-Blue-Counterspells-Control", alt2, 2)):
            t = data[neu]
            self.assertEqual((t["orig"], t["bracket"]["n"], len(t["bilanz"])), (alt, n, 1), neu)
            self.assertTrue(t["idea"]["de"] and t["plan"], neu)  # Spielweise-Texte gefunden
            self.assertNotIn("Standard", t["name"]["de"])  # Anzeige ohne Format
        self.assertEqual(data["Mono-Blue-Counterspells-Control"]["name"]["en"], "Mono-Blue Counterspells - Control")


class MatchesLock(unittest.TestCase):
    def test_decks_im_lock(self):
        """Wettlauf: matches liest Decks und Meta-Listen nur innerhalb von ergebnisse.LOCK."""
        T.mkdir(exist_ok=True)
        gesehen = []
        alt = (matches._decks, matches._meta_karten, ergebnisse.DATEI, ergebnisse.OFFEN)
        with tempfile.TemporaryDirectory(dir=T) as d:
            ergebnisse.DATEI, ergebnisse.OFFEN = Path(d) / "e.json", Path(d) / "o.json"
            matches._decks = lambda: gesehen.append(ergebnisse.LOCK.locked()) or {}
            matches._meta_karten = lambda: gesehen.append(ergebnisse.LOCK.locked()) or {}
            try:
                matches._verarbeiten([])
            finally:
                matches._decks, matches._meta_karten, ergebnisse.DATEI, ergebnisse.OFFEN = alt
        self.assertEqual(gesehen, [True, True])


class Seite(unittest.TestCase):
    def test_papierseite_geaendert_und_name(self):
        T.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=T) as d:
            schreibe(Path(d), f"decks/papier/{PAP}.txt", "# Format: Modern\n4 Shock\n")
            schreibe(Path(d), "decks/papier/Commander-B4-Izzet-Spellementals-Tempo.txt", "# Format: Commander\n")
            c, x = papierseite.decks(basis=d, std={}, rot=set())  # nach Dateiname: Commander vor Modern
        self.assertRegex(c["geaendert"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        self.assertEqual(c["name"]["en"], "B4 - Izzet Spellementals - Tempo")
        self.assertEqual(x["name"]["de"], "Modern Rot Burn")  # alte ID ohne Strategie: wie bisher

    def test_seite_bauen_alias(self):
        """seite_bauen in einer Kopie: Alias Standard-Izzet-Tempo -> neue ID (ab 1.9.1 steht die Ausgangs-ID in DECKS), Texte und Bracket bleiben."""
        T.mkdir(exist_ok=True)
        alt = "Standard-Izzet-Tempo"
        neu = "Standard-Izzet-Tempo-Neu"
        with tempfile.TemporaryDirectory(dir=T) as d:
            w = Path(d)
            for f in Q.glob("*.py"):
                shutil.copy(f, w)
            karten = {"Opt": {"farbe": "U", "typ": "Inst", "seltenheit": "common"}}
            for rel, inhalt in (
                ("spielweise.template.html", "<D>/*DATA*/[]</D><P>/*PAPIER*/[]</P>/*UI*/{}/*INFO*/{}{{VERSION}}"),
                (f"decks/{neu}.txt", "# Format: Standard\nDeck\n4 Opt\n20 Island\n"),
                (f"out/deck_{neu}.arena.txt", "4 Opt"),
                (f"decks/{FOO}.txt", "# Format: Standard\nDeck\n4 Opt\n"),
                (f"out/deck_{FOO}.arena.txt", "4 Opt"),
                ("decks/namen.json", json.dumps({"arena": {alt: neu}, "papier": {}})),
                ("out/mtga_collection.json", json.dumps({"cards": [], "exported": "2026-12-03"})),
                ("out/karten_Standard.json", json.dumps({"karten": karten})),
                ("wildcards.json", "{}"),
            ):
                schreibe(w, rel, inhalt)
            r = subprocess.run(  # noqa: S603
                [sys.executable, "-I", str(w / "seite_bauen.py")], capture_output=True, text=True, timeout=120
            )
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            seite = (w / "spielweise.html").read_text(encoding="utf-8")
        data = {x["id"]: x for x in json.loads(re.search(r"<D>(.*)</D>", seite, re.S).group(1))}
        self.assertEqual(set(data), {neu, FOO})
        t = data[neu]
        self.assertEqual((t["orig"], t["bracket"]["n"]), (alt, 3))
        self.assertTrue(t["idea"]["de"])  # Spielweise-Texte bleiben
        self.assertRegex(t["geaendert"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        self.assertEqual(data[FOO]["name"]["de"], "P3 - Mono-Red Burn - Aggro")


if __name__ == "__main__":
    unittest.main()
