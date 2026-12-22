"""v1.0.0 Selbsttest statistik.py: python -I _test\test_statistik.py"""

import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import manarechner as s  # noqa: E402  Backend-Umbau: Statistik aus statistik.py


def ok(c, m):
    print(("OK   " if c else "FAIL ") + m)
    if not c:
        sys.exit(1)


def dp(N, K, n):
    """Unabhaengig: Karte fuer Karte ziehen, Zustand = Anzahl Laender -> exakte Bruchwerte."""
    z = {0: Fraction(1)}
    for i in range(n):
        neu = {}
        for k, p in z.items():
            land, rest = K - k, N - i
            if land:
                neu[k + 1] = neu.get(k + 1, 0) + p * Fraction(land, rest)
            if rest - land:
                neu[k] = neu.get(k, 0) + p * Fraction(rest - land, rest)
        z = neu
    return z


ok(abs(sum(s.pmf(60, 24, 9, k) for k in range(10)) - 1) < 1e-12, "Summe pmf = 1")
z = dp(60, 24, 9)
ok(
    abs(s.p_mindestens(60, 24, 9, 3) - float(sum(p for k, p in z.items() if k >= 3))) < 1e-12,
    "N=60 K=24 n=9 P(X>=3) gegen DP",
)
ok(abs(s.pmf(60, 24, 9, 4) - float(z[4])) < 1e-12, "pmf(4) gegen DP")

db = {
    "Bolt": {"typ": "Inst", "kosten": "R"},
    "Giant": {"typ": "Cre", "kosten": "4RR"},
    "Hyb": {"typ": "Cre", "kosten": "2(W/U)"},
    "Wald": {"typ": "Land", "kosten": ""},
    "Forest": {"typ": "Land", "kosten": ""},
    "Dual": {"typ": "Basic Land", "kosten": ""},
}
main = {"Bolt": 20, "Giant": 4, "Hyb": 4, "Forest": 20, "Dual": 12}
r = s.deck_stats("Standard", main, {"Bolt": 3}, db)
ok(r["laender"] == 32 and sum(r["kurve"]) == 28, "Kurve summiert auf Nichtlaender")
ok(r["kurve"][1] == 20 and r["kurve"][6] == 4 and r["kurve"][3] == 4, "Kurve-Faecher (1/3/6+)")
ok(r["pips"]["R"] == 28 and r["pips"]["W"] == 4 and r["pips"]["U"] == 4, "Pips inkl. Hybrid")
ok(r["basics"]["G"] == 20, "Basics")
ok(abs(r["p3"]["play"] - float(sum(p for k, p in dp(60, 32, 9).items() if k >= 3))) < 1e-12, "p3 play im Deck")
ok(r["p3"]["draw"] > r["p3"]["play"], "Ziehen >= Anziehen")
ok(s.deck_stats("Standard", {}, {}, db) == {}, "leeres Deck")
print("alle Tests ok")
