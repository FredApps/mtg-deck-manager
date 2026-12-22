"""v1.0.0 Selbsttest papierseite.py in eigenem Basisordner _test/papierseite.
python -I _test/test_papierseite.py          Pruefung
python -I _test/test_papierseite.py --json   gibt die Fake-Papier-Decks als JSON aus (fuer klick17.cjs)
"""

import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))
import papierseite as ps  # noqa: E402

(HIER / "papierseite").mkdir(exist_ok=True)
TMP = tempfile.TemporaryDirectory(dir=HIER / "papierseite")  # raeumt am Ende auf
T = Path(TMP.name)
(T / "decks" / "papier").mkdir(parents=True)
(T / "out").mkdir()

KARTEN = {
    "Opt": {
        "kosten": "U",
        "typ": "Inst",
        "text": "Scry 1.",
        "farbe": "U",
        "ident": "U",
        "selten": "common",
        "set": "dom",
        "legal": {"standard": True, "pioneer": True, "modern": True, "commander": True},
    },
    "Shock": {
        "kosten": "R",
        "typ": "Inst",
        "farbe": "R",
        "ident": "R",
        "selten": "common",
        "set": "m21",
        "legal": {"standard": False, "pioneer": True, "modern": True, "commander": True},
    },
    "Atraxa": {
        "kosten": "GWUB",
        "typ": "Cre",
        "pt": "4/4",
        "farbe": "WUBG",
        "ident": "WUBG",
        "kmd": True,
        "legal": {"standard": False, "pioneer": False, "modern": False, "commander": True},
    },
    "Sol Ring": {
        "kosten": "1",
        "typ": "Art",
        "farbe": "",
        "ident": "",
        "legal": {"standard": False, "pioneer": False, "modern": False, "commander": True},
    },
}
(T / "out" / "papier_karten.json").write_text(json.dumps({"stand": "2026-12-03", "karten": KARTEN}), encoding="utf-8")
(T / "ergebnisse_papier.json").write_text(
    json.dumps({"Mein-Deck": [["2026-12-03", "S", {"q": "hand", "sp": "2-1"}]]}), encoding="utf-8"
)
(T / "decks" / "papier" / "Mein-Deck.txt").write_text(
    "# Format: Standard\n4 Opt\n20 Island\n4 Unbekannt Karte\n\nSideboard\n2 Shock\n", encoding="utf-8"
)
(T / "decks" / "papier" / "Kommandeur.txt").write_text(
    "# Format: Commander\nCommander\n1 Atraxa\n\nDeck\n1 Sol Ring\n30 Forest\n", encoding="utf-8"
)
(T / "decks" / "papier" / "verlauf").mkdir()  # Unterordner wird nie gelesen


def ok(c, m):
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        sys.exit(1)


a = ps.decks(T)
if "--json" in sys.argv:
    print(json.dumps(a, ensure_ascii=False))
    sys.exit(0)
ok([d["id"] for d in a] == ["Kommandeur", "Mein-Deck"], "beide Decks, sortiert, Unterordner ignoriert")
k, m = a
ok(k["modus"] == "papier" and k["cmd"] is True and k["fmt"] == "Commander", "Commander-Deck erkannt")
ok(
    k["nmain"] == 2 and [c[1] for c in k["cards"][k["nmain"] :]] == ["Atraxa"],
    "Kommandeur steht hinter den Main-Karten",
)
ok(k["ident"] == "WUBG" and k["pips"] == ["W", "U", "B", "G"], f"Identitaet {k['ident']}")
ok("C" in k["legal"] and "S" not in k["legal"], f"Legalitaet Commander {k['legal']}")
ok(m["cmd"] is False and m["legal"] == "" and m["unbekannt"] == 1, "unbekannte Karte: nicht legal, gezaehlt")
ok(m["bilanz"] == [["2026-12-03", "S"]], "Bilanz aus ergebnisse_papier.json")
ok(
    m["cards"][0] == [4, "Opt", {"kosten": "U", "typ": "Inst", "pt": "", "text": "Scry 1."}, "common"],
    "Kartenzeile wie bei Arena",
)
# ohne Kartendaten: Karten trotzdem listen
(T / "out" / "papier_karten.json").unlink()
b = ps.decks(T)
ok(
    len(b) == 2 and len(b[1]["cards"]) == 4 and b[1]["stats"] == {} and b[1]["legal"] == "",
    "robust ohne papier_karten.json",
)
ok(ps.decks(T / "gibt-es-nicht") == [], "ohne Ordner leer")
c = ps.decks(T, std={"Opt": {"sets": ["DOM"]}, "Shock": {"sets": ["DOM", "M21"]}}, rot={"DOM"})
ok(
    c[1]["rotiert"] == ["Opt"] and c[0]["rotiert"] == [],
    "rotiert aus Arena-Standard-DB (nur Standard, alle Drucke rotiert)",
)
ok(ps.decks(T, std={}, rot={"DOM"})[1]["rotiert"] == [], "ohne Arena-Daten rotiert nichts")
# Farben ersatzweise aus der Arena-DB, Legalitaet unbekannt statt leer
e = ps.decks(T, std={"Opt": {"farbe": "U"}, "Shock": {"farbe": "R"}}, rot=set())[1]
ok(e["pips"] == ["U", "R"] and e["unbekannt"] == 3, f"Farben aus Arena-DB {e['pips']}")
ok(
    e["legal_hinweis"]["de"].startswith("unbekannt, 3") and e["legal_hinweis"]["en"].startswith("unknown, 3"),
    "Hinweis DE/EN",
)
print("papierseite: alles OK")
