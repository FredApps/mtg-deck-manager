"""deckgenerator 1.1.0: Deck erzeugen: erst passende Vorlage, sonst eine generierte Rohfassung aus dem Kartenpool.
DE: erzeugen(modus, fmt, farben, stufe, strategie) -> Vorlage (beste der Sortierung von vorlagen.liste, Passung "genau")
    oder generiertes Deck. Generator: nur Arena, nur stdlib, deterministisch (gleiche Eingabe = gleiches Deck).
    Heuristik (je Karte, alles Zahlen in score()):
      Kreatur: (Staerke+Widerstand) / (2*Manawert+1) * 3, andere Karten 1.0
      + bis 3 Schluesselwoerter der Strategie (je 1.0) + Entfernung/Zaubersperre/Karten ziehen (1.0, nur Nichtkreaturen)
      + Besitz: min(Besitz,4)/4 * (P1/P2: 2.0, P3: 3.0, P4/P5: 1.0); P4/P5 zusaetzlich +0.3 fuer Rare/Mythic.
    Aufbau: Laender nach Strategie, Rest nach Kurve und Kreaturenanteil der Strategie, je Karte hoechstens 4 Kopien
    (3 ab Manawert 4, 2 ab 6), Duallands der Farben (nur Besitz bis P3), Basisland-Rest nach Farbsymbolen.
    Stufe: P1/P2 Rare/Mythic nur mit Besitz; P3 bevorzugt Besitz, hoechstens 4 fehlende Rare/Mythic-Kopien; P4/P5 alles.
    Wahl "auswahl" (zusaetzlich zur Stufe): "besitz" = nie mehr Kopien als Besitz; "wildcards" (Standard) = Besitz zuerst, Fehlendes nur
    solange wildcards.json je Seltenheit reicht (ohne Zahlen wie "besitz", Antwort meldet wildcards="keine"); "egal" = alles, Fehlendes wird ausgewiesen.
    Eine Vorlage, die gegen die Wahl verstoesst, gilt nicht als passend (dann wird generiert).
    Das ist eine Rohfassung, kein Meta-Deck. Eingaben werden streng geprueft; im Log nur Format, Stufe, Quelle.
EN: Build a deck: best matching template first, otherwise a generated raw draft from the card pool. Deterministic.
    Test: python -I _test\\test_deckgenerator.py
"""

import itertools
import json
import logging
import os
import re

import budget
import deckbau
import decknamen
import vorlagen

VERSION = "1.1.0"
log = logging.getLogger("deckgenerator")
FORMATE = ("Standard", "Alchemy", "Explorer", "Historic", "Timeless")  # wie app.FORMATE (Arena)
WUBRG = "WUBRG"
BASIS = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}
# Kurve: Anteile der Nichtland-Karten bei Manawert 1, 2, 3, 4, 5, 6+
STRAT = {
    "Aggro": (22, 0.70, (0.22, 0.34, 0.24, 0.13, 0.05, 0.02)),
    "Tempo": (24, 0.55, (0.12, 0.32, 0.28, 0.16, 0.08, 0.04)),
    "Midrange": (24, 0.55, (0.08, 0.22, 0.28, 0.22, 0.12, 0.08)),
    "Control": (25, 0.30, (0.06, 0.20, 0.20, 0.20, 0.16, 0.18)),
    "Combo": (24, 0.35, (0.12, 0.28, 0.26, 0.18, 0.10, 0.06)),
    "Ramp": (26, 0.50, (0.10, 0.22, 0.16, 0.18, 0.16, 0.18)),
}
WOERTER = {
    "Aggro": ("haste", "menace", "trample", "first strike", "double strike", "prowess", "whenever ~ attacks"),
    "Tempo": ("flash", "flying", "return target", "counter target", "tap target", "prowess", "scry"),
    "Midrange": ("enters", "destroy target", "exile target", "lifelink", "deathtouch", "vigilance", "draw a card"),
    "Control": ("counter target", "destroy target", "exile target", "destroy all", "draw", "flash", "scry"),
    "Combo": ("search your library", "untap", "copy", "sacrifice", "graveyard", "whenever you cast", "draw"),
    "Ramp": ("add {", "basic land", "land onto the battlefield", "landfall", "trample", "reach", "search your library"),
}
NUTZEN = ("destroy target", "exile target", "damage to any target", "counter target", "draw a card", "draw two")
BESITZ_GEWICHT = {1: 2.0, 2: 2.0, 3: 3.0, 4: 1.0, 5: 1.0}
MAX_FEHL_RARE_P3 = 4  # fehlende Rare/Mythic-Kopien in P3
MAX_DUALS = 8
SELT = ("common", "uncommon", "rare", "mythic")
AUSWAHL = ("besitz", "wildcards", "egal")
FEHLER = {
    "format": ("Format nicht erlaubt.", "Format not allowed."),
    "farben": ("Farben ungültig (nur W, U, B, R, G oder auto).", "Invalid colours (only W, U, B, R, G or auto)."),
    "stufe": ("Stufe muss 1 bis 5 sein.", "Level must be 1 to 5."),
    "strategie": ("Strategie unbekannt.", "Unknown strategy."),
    "auswahl": ("Auswahl unbekannt.", "Unknown choice."),
    "pool": (
        "Kartendaten fehlen (kartendb.py ausführen).",
        "Card data missing (run kartendb.py).",
    ),
}
HINWEIS = {
    "vorlage": (
        "Vorhandene Vorlage übernommen. Nichts gespeichert.",
        "Used an existing template. Nothing saved.",
    ),
    "generiert": (
        "Generierte Rohfassung aus deinem Kartenpool, kein Meta-Deck. Prüfen und anpassen. Nichts gespeichert.",
        "Generated raw draft from your card pool, not a meta deck. Check and adjust. Nothing saved.",
    ),
}


def fehler(schluessel: str) -> ValueError:
    return ValueError(schluessel)


def wildcards() -> dict | None:
    """Wildcard-Zahlen je Seltenheit aus wildcards.json (nur lesen) oder None, wenn Datei fehlt oder ungueltig ist."""
    try:
        with open(os.path.join(deckbau.HERE, "wildcards.json"), encoding="utf-8") as f:
            w = json.load(f)
        if all(type(w.get(k)) is int and w[k] >= 0 for k in SELT):
            return {k: w[k] for k in SELT}
    except (OSError, ValueError, AttributeError):
        pass
    return None


def pruefen_auswahl(auswahl) -> str:
    if auswahl in (None, ""):
        return "wildcards"
    if auswahl not in AUSWAHL:
        raise fehler("auswahl")
    return auswahl


def pruefen(fmt, farben, stufe, strategie="") -> tuple:
    """-> (fmt, farben "auto" oder WUBRG-Reihenfolge, stufe, strategie); ValueError(Schluessel) bei Unsinn."""
    if not isinstance(fmt, str) or fmt not in FORMATE:
        raise fehler("format")
    if farben != "auto":
        if not isinstance(farben, str) or not farben or len(set(farben)) != len(farben) or any(c not in WUBRG for c in farben):
            raise fehler("farben")
        farben = "".join(c for c in WUBRG if c in farben)
    if type(stufe) is not int or not 1 <= stufe <= 5:
        raise fehler("stufe")
    if strategie in (None, ""):
        strategie = "Midrange"
    strat = next((s for s in STRAT if isinstance(strategie, str) and s.lower() == strategie.lower()), "")
    if not strat:
        raise fehler("strategie")
    return fmt, farben, stufe, strat


def _mw(k: dict) -> int:
    return budget.manawert(k.get("kosten"))


def _pt(k: dict) -> int:
    teile = (k.get("pt") or "").split("/")
    return sum(int(t) if t.lstrip("-").isdigit() else 2 for t in teile[:2])  # "*" zaehlt 2


def _ist_land(k: dict) -> bool:
    return "Land" in (k.get("typ") or "")


def _farben_ok(k: dict, erlaubt: str) -> bool:
    return set(k.get("farbe") or "") <= set(erlaubt)


def score(k: dict, strat: str, stufe: int) -> float:
    """Einfache, erklaerte Wertung (siehe Modulkopf)."""
    text = (k.get("text") or "").lower()
    kre = "Cre" in (k.get("typ") or "")
    s = _pt(k) / (2 * _mw(k) + 1) * 3 if kre else 1.0
    s += min(3, sum(w in text for w in WOERTER[strat]))
    if not kre:
        s += any(w in text for w in NUTZEN)
    s += min(k.get("besitz", 0), 4) / 4 * BESITZ_GEWICHT[stufe]
    if stufe >= 4 and k.get("seltenheit") in ("rare", "mythic"):
        s += 0.3
    return round(s, 4)


def beste_farben(karten: dict) -> str:
    """Farbpaar mit den meisten besessenen spielbaren Nichtland-Karten (Kopien bis 4); Gleichstand: WUBRG-Reihenfolge."""
    bestes, wert = "WU", -1
    for paar in itertools.combinations(WUBRG, 2):
        p = "".join(paar)
        w = sum(
            min(k.get("besitz", 0), 4)
            for k in karten.values()
            if k.get("farbe") and not _ist_land(k) and _farben_ok(k, p)
        )
        if w > wert:
            bestes, wert = p, w
    return bestes


def _verteilen(gewichte: list, summe: int) -> list:
    """Groesster Rest: ganze Zahlen im Verhaeltnis der Gewichte, Summe genau summe."""
    g = sum(gewichte) or 1
    ideal = [w / g * summe for w in gewichte]
    out = [int(x) for x in ideal]
    for i in sorted(range(len(ideal)), key=lambda i: (-(ideal[i] - out[i]), i))[: summe - sum(out)]:
        out[i] += 1
    return out


def _kopien_max(k: dict) -> int:
    mw = _mw(k)
    return 4 if mw <= 3 else 3 if mw <= 5 else 2


class _Stand:
    """Zaehlt Kopien und fehlende Kopien je Seltenheit; entscheidet, wie viele Kopien einer Karte erlaubt sind.
    Stufenregel (P1/P2 Rares nur mit Besitz, P3 hoechstens 4 fehlende Rares) und Auswahl (besitz/wildcards/egal) gelten zusammen."""

    def __init__(self, stufe: int, auswahl: str = "egal", wild: dict | None = None):
        # "wildcards" ohne Zahlen verhaelt sich wie "besitz"
        self.stufe, self.fehl, self.kopien = stufe, dict.fromkeys(SELT, 0), {}
        self.auswahl = "besitz" if auswahl == "wildcards" and wild is None else auswahl
        self.wild = wild or {}

    def _neu_fehlt(self, k: dict, alt: int, n: int) -> int:
        hab = k.get("besitz", 0)
        return max(0, alt + n - hab) - max(0, alt - hab)

    def erlaubt(self, name: str, k: dict, wunsch: int) -> int:
        alt = self.kopien.get(name, 0)
        n = min(wunsch, _kopien_max(k)) - alt
        if n <= 0:
            return 0
        rar = k.get("seltenheit") in ("rare", "mythic")
        hab = k.get("besitz", 0)
        if (rar and self.stufe <= 2) or self.auswahl == "besitz":
            n = min(n, max(0, hab - alt))
        if rar and self.stufe == 3:
            frei = MAX_FEHL_RARE_P3 - self.fehl["rare"] - self.fehl["mythic"]
            n -= max(0, self._neu_fehlt(k, alt, n) - frei)
        if self.auswahl == "wildcards" and k.get("seltenheit") in SELT:
            frei = self.wild.get(k["seltenheit"], 0) - self.fehl[k["seltenheit"]]
            n -= max(0, self._neu_fehlt(k, alt, n) - frei)
        return max(0, n)

    def nehmen(self, name: str, k: dict, n: int) -> None:
        alt = self.kopien.get(name, 0)
        self.kopien[name] = alt + n
        if k.get("seltenheit") in self.fehl:
            self.fehl[k["seltenheit"]] += self._neu_fehlt(k, alt, n)


def _kandidaten(karten: dict, farben: str, strat: str, stufe: int, auswahl: str = "egal") -> list:
    out = []
    for name, k in karten.items():
        if _ist_land(k) or not k.get("kosten") or "Planes" in (k.get("typ") or "") or not _farben_ok(k, farben):
            continue
        if (stufe <= 2 and k.get("seltenheit") in ("rare", "mythic") or auswahl == "besitz") and not k.get("besitz"):
            continue
        out.append((name, k, score(k, strat, stufe)))
    # "wildcards": Besitz zuerst (ganze Karten mit Besitz vor Karten ohne), danach nach Wertung
    out.sort(key=lambda e: (auswahl == "wildcards" and not e[1].get("besitz"), -e[2], e[0]))
    return out


def _zauber(karten: dict, st: _Stand, farben: str, strat: str, stufe: int, anzahl: int, anteil: float, kurve: tuple) -> dict:
    """-> {name: kopien}; Quoten je (Kreatur/Rest, Manawert-Stufe), danach Auffuellen mit den besten Resten."""
    kand = _kandidaten(karten, farben, strat, stufe, st.auswahl)
    gewaehlt = {}
    kre = round(anzahl * anteil)
    for gruppe, g_n in (("Cre", kre), ("Rest", anzahl - kre)):
        for stufe_mw, quote in enumerate(_verteilen(list(kurve), g_n), 1):
            for name, k, _ in kand:
                if quote <= 0:
                    break
                if ("Cre" in k["typ"]) != (gruppe == "Cre") or min(max(_mw(k), 1), 6) != stufe_mw:
                    continue
                n = min(st.erlaubt(name, k, quote), quote)
                if n:
                    st.nehmen(name, k, n)
                    gewaehlt[name], quote = st.kopien[name], quote - n
    while sum(gewaehlt.values()) < anzahl:  # Reste: beste Karten, die noch Platz haben
        for name, k, _ in kand:
            n = min(st.erlaubt(name, k, 4), anzahl - sum(gewaehlt.values()))
            if n:
                st.nehmen(name, k, n)
                gewaehlt[name] = st.kopien[name]
                break
        else:
            break  # Pool erschoepft
    return gewaehlt


def _erzeugte_farben(land: dict) -> set:
    return set(re.findall(r"\{([WUBRG])\}", land.get("text") or ""))


def _duals(karten: dict, st: _Stand, farben: str, stufe: int, anzahl: int) -> dict:
    """Duallands, die nur Farben des Decks erzeugen (mind. 2); bis P3 nur mit Besitz."""
    if len(farben) < 2:
        return {}
    kand = []
    for name, k in karten.items():
        if not _ist_land(k) or k.get("seltenheit") == "land":
            continue
        e = _erzeugte_farben(k)
        if len(e & set(farben)) >= 2 and e <= set(farben) and (stufe >= 4 or k.get("besitz", 0) > 0):
            kand.append((-min(k.get("besitz", 0), 4), len(k.get("text") or ""), name, k))
    out, rest = {}, min(MAX_DUALS, anzahl // 2)
    for _, _, name, k in sorted(kand, key=lambda e: e[:3]):
        n = st.erlaubt(name, k, 4)
        n = min(n if stufe >= 4 else min(n, k.get("besitz", 0)), rest)
        if n > 0:
            st.nehmen(name, k, n)
            out[name], rest = n, rest - n
    return out


def _basis(karten: dict, spiel: dict, farben: str, duals: dict, anzahl: int) -> dict:
    """Basisland-Verteilung nach Farbsymbolen der Zauber; Duallands zaehlen als Quelle beider Farben."""
    sym = {c: 0 for c in farben}
    for name, n in spiel.items():
        for c in re.findall(r"[WUBRG]", karten[name].get("kosten") or ""):
            if c in sym:
                sym[c] += n
    quellen = {c: 0 for c in farben}
    for name, n in duals.items():
        for c in _erzeugte_farben(karten[name]) & set(farben):
            quellen[c] += n
    gesamt = sum(sym.values()) or 1
    ziel = [sym[c] / gesamt * (anzahl + sum(duals.values())) - quellen[c] for c in farben]
    ziel = [max(1.0, z) if sym[c] else 0.0 for z, c in zip(ziel, farben, strict=True)]
    ziel = ziel if any(ziel) else [1.0] * len(farben)  # keine Farbsymbole (nur farblose Karten): gleichmaessig
    return {BASIS[c]: n for c, n in zip(farben, _verteilen(ziel, anzahl), strict=True) if n}


def _zeile(karten: dict, name: str, n: int) -> str:
    k = karten.get(name) or {}
    zusatz = f" ({k['set'].upper()}) {k['nr']}" if k.get("set") and k.get("nr") else ""
    return f"{n} {name}{zusatz}"


def deck(karten: dict, fmt: str, farben: str, stufe: int, strategie: str = "", auswahl: str = "wildcards", wild: dict | None = None) -> dict:
    """Generiertes Deck aus dem Kartenpool (dict wie kartendb["karten"]). ValueError bei ungueltiger Eingabe."""
    fmt, farben, stufe, strat = pruefen(fmt, farben, stufe, strategie)
    auswahl = pruefen_auswahl(auswahl)
    if not karten:
        raise fehler("pool")
    auto = farben == "auto"
    if auto:
        farben = beste_farben(karten)
    laender, anteil, kurve = STRAT[strat]
    st = _Stand(stufe, auswahl, wild)
    spiel = _zauber(karten, st, farben, strat, stufe, 60 - laender, anteil, kurve)
    zahl_zauber = sum(spiel.values())
    laender = 60 - zahl_zauber if zahl_zauber < 60 - laender else laender  # zu kleiner Pool: Rest Basisländer
    duals = _duals(karten, st, farben, stufe, laender)
    basis = _basis(karten, spiel, farben, duals, laender - sum(duals.values()))
    fehlt, fehlt_karten = dict.fromkeys(SELT, 0), []
    for name, n in {**spiel, **duals}.items():
        k = karten[name]
        f = max(0, n - k.get("besitz", 0))
        if f and k.get("seltenheit") in fehlt:
            fehlt[k["seltenheit"]] += f
            fehlt_karten.append({"name": name, "n": f, "seltenheit": k["seltenheit"]})
    nach_mw = lambda e: (_mw(karten[e[0]]), e[0])  # noqa: E731
    kre = sorted(((a, b) for a, b in spiel.items() if "Cre" in karten[a]["typ"]), key=nach_mw)
    rest = sorted(((a, b) for a, b in spiel.items() if "Cre" not in karten[a]["typ"]), key=nach_mw)
    zeilen = [_zeile(karten, a, b) for a, b in kre + rest]
    zeilen += [_zeile(karten, a, b) for a, b in sorted(duals.items())]
    zeilen += [_zeile(karten, a, b) for a, b in sorted(basis.items())]
    name = decknamen.bauen(fmt, farben, "", strat, False, stufe)
    kopf = [
        f"# Format: {fmt}",
        f"# Stufe: P{stufe}",
        f"# Strategie: {strat}",
        "# Generated raw draft from your card pool, not a meta deck. / Generierte Rohfassung, kein Meta-Deck.",
        "Deck",
    ]
    warnung = []
    if zahl_zauber < 60 - STRAT[strat][0]:
        warnung.append({"de": "Kartenpool zu klein: Rest mit Basisländern gefüllt.", "en": "Card pool too small: filled with basic lands."})
    if auto and not any(k.get("besitz") for k in karten.values()):
        warnung.append({"de": "Kein Besitz erkannt: Farben nach Reihenfolge gewählt.", "en": "No ownership found: colours chosen by order."})
    log.info("erzeugt generiert fmt=%s stufe=%d", fmt, stufe)
    return {
        "quelle": "generiert",
        "text": "\n".join(kopf + zeilen),
        "name": {"farben": farben, "thema": "", "strategie": strat, "stufe": stufe, "budget": False},
        "anzeige": name["name"],
        "farben": farben,
        "strategie": strat,
        "auswahl": auswahl,
        "wildcards": "keine" if auswahl == "wildcards" and wild is None else "ok",
        "fehlt": fehlt,
        "fehlt_karten": sorted(fehlt_karten, key=lambda e: (SELT.index(e["seltenheit"]), e["name"])),
        "warnungen": warnung,
        "hinweis": {"de": HINWEIS["generiert"][0], "en": HINWEIS["generiert"][1]},
    }


def fehlt_text(text: str, karten: dict) -> dict | None:
    """Fehlende Kopien je Seltenheit eines Decktexts (Haupt + Sideboard, Basisländer frei); None bei Karte ausserhalb des Pools."""
    _, main, side, _ = deckbau.parse_lines(text.splitlines())
    fehlt = dict.fromkeys(SELT, 0)
    for name in set(main) | set(side):
        k = karten.get(name)
        if k is None:
            return None
        if k.get("seltenheit") in fehlt:
            fehlt[k["seltenheit"]] += max(0, main.get(name, 0) + side.get(name, 0) - k.get("besitz", 0))
    return fehlt


def _passt_auswahl(fehlt: dict | None, auswahl: str, wild: dict | None) -> bool:
    if auswahl == "egal":
        return True
    if fehlt is None:  # nicht pruefbar: gilt als Verstoss
        return False
    grenze = wild if auswahl == "wildcards" and wild is not None else dict.fromkeys(SELT, 0)
    return all(fehlt[k] <= grenze[k] for k in SELT)


def erzeugen(modus: str, fmt, farben, stufe, strategie="", auswahl="wildcards") -> dict:
    """Vorlage zuerst (beste passende, bei gewaehlter Strategie nur gleiche Strategie, nur im Rahmen der Auswahl), sonst generierte Rohfassung."""
    fmt, farben, stufe, strat = pruefen(fmt, farben, stufe, strategie)
    auswahl = pruefen_auswahl(auswahl)
    if modus != "arena":
        raise fehler("format")
    gewaehlt = strategie not in (None, "")
    wild = wildcards()
    db = deckbau.kartendb(fmt)
    karten = (db or {}).get("karten") or {}
    liste = vorlagen.liste(modus, fmt, farben, stufe)["vorlagen"]
    for e in liste:
        if e["passt"] != "genau" or (gewaehlt and e["strategie"] != strat):
            continue
        t = vorlagen.text(modus, e["id"])
        fehlt = fehlt_text(t["text"], karten) if karten else None
        if not _passt_auswahl(fehlt, auswahl, wild):
            continue
        log.info("erzeugt vorlage fmt=%s stufe=%d", fmt, stufe)
        return {
            "quelle": "vorlage",
            "text": t["text"],
            "name": t["name"],
            "anzeige": e["anzeige"],
            "vorlage": {"id": e["id"], "art": e["quelle"]},
            "auswahl": auswahl,
            "wildcards": "keine" if auswahl == "wildcards" and wild is None else "ok",
            "fehlt": fehlt or dict.fromkeys(SELT, 0),
            "hinweis": {"de": HINWEIS["vorlage"][0], "en": HINWEIS["vorlage"][1]},
        }
    return deck(karten, fmt, farben, stufe, strat, auswahl, wild)
