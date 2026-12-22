"""v1.1.0 Selbsttest verlauf.py im eigenen Basisordner _test\verlauf: python -I _test\test_verlauf.py"""

import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))
import verlauf as v  # noqa: E402

(HIER / "verlauf").mkdir(exist_ok=True)
TMP = tempfile.TemporaryDirectory(dir=HIER / "verlauf")  # raeumt am Ende auf
T = Path(TMP.name)
v.BASIS = T


def ok(c, m):
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        sys.exit(1)


d = T / "a.txt"
ok(v.sichern("a") is False, "ohne Deckdatei nichts")
d.write_text("# Format: Standard\n4 Opt\n4 Bolt\n\nSideboard\n2 Crab\n", encoding="utf-8")
ok(v.sichern("a") is True, "erste Sicherung")
ok(v.sichern("a") is False, "unveraendert: keine zweite")
d.write_text("# Format: Historic\n4 Opt\n2 Bolt\n3 Giant\n\nSideboard\n1 Crab\n1 Wisp\n", encoding="utf-8")
ok(v.sichern("a") is True, "nach Aenderung neue Version (auch in gleicher Sekunde)")
vs = v.liste("a")["versionen"]
ok(len(vs) == 2 and vs[0]["v"] > vs[1]["v"], "Liste neueste zuerst")
ok((vs[1]["karten"], vs[1]["side"]) == (8, 2), "Zaehler der aeltesten Version")
r = v.diff("a", vs[1]["v"], None)
ok(r["plus"] == [[3, "Giant"]] and r["minus"] == [[2, "Bolt"]], "Diff main gegen aktuell")
ok(r["side_plus"] == [[1, "Wisp"]] and r["side_minus"] == [[1, "Crab"]], "Diff Sideboard getrennt")
ok((r["format_alt"], r["format_neu"]) == ("Standard", "Historic"), "Formate aus dem Kopf")
r2 = v.diff("a", vs[1]["v"], vs[0]["v"])
ok(r2["plus"] == r["plus"], "Diff Version gegen Version")
ok(v.diff("a", "20000101-000000", None)["plus"] == [], "unbekannte Version leer")
ok(v.sichern("../x") is False and v.liste("..")["versionen"] == [], "Pfadtrick abgewiesen")
ok(len(list((T / "verlauf" / "a").glob("*.txt"))) == 2, "genau 2 Dateien, nichts geloescht")
# Papier: eigener Ordner decks/papier, Arena bleibt unberuehrt
(T / "papier").mkdir()
pd = T / "papier" / "p.txt"
pd.write_text("# Format: Modern\n4 Opt\n", encoding="utf-8")
ok(v.sichern("p") is False, "Arena-Modus sieht kein Papier-Deck")
ok(v.sichern("p", "papier") is True and v.sichern("p", "papier") is False, "Papier sichern, unveraendert keine zweite")
ok(
    (T / "papier" / "verlauf" / "p").is_dir() and not (T / "verlauf" / "p").exists(),
    "Papier-Verlauf unter papier/verlauf",
)
pd.write_text("# Format: Modern\n4 Opt\n1 Bolt\n", encoding="utf-8")
pv = v.liste("p", "papier")["versionen"]
ok(len(pv) == 1 and v.liste("p")["versionen"] == [], "Liste je Modus")
ok(v.diff("p", pv[0]["v"], None, "papier")["plus"] == [[1, "Bolt"]], "Diff Papier")
ok(v.diff("p", pv[0]["v"], None)["plus"] == [], "Diff Arena sieht Papier nicht")
ok(v.sichern("p", "xyz") is False and v.liste("p", "xyz")["versionen"] == [], "unbekannter Modus leer")
ok(
    v.sichern("../x", "papier") is False and v.diff("..", "20000101-000000", None, "papier")["plus"] == [],
    "Pfadtrick Papier",
)
TMP.cleanup()
print("alle Tests ok")
