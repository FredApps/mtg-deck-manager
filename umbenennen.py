"""umbenennen 1.3.1:Decks umbenennen mit Trockenlauf, Sicherungs-ZIP, Journal und Rollback (nur rename/replace, nie loeschen).
DE: Je Paar ziehen Deckdatei, Verlauf, Notiz, Spielweise (decks\\spielweise\\<id>.json, 1.3.0), out\\deck_<id>.arena.txt, Deckbild, Zeile in assets.js, Ergebnis-Schluessel,
    deck_vorschlag und Alias (decks\\namen.json) mit. Der Aufrufer haelt A.lock und ergebnisse.LOCK. Log: nur Anzahlen.
    1.2.0: Vorschau haengt bei gleichem Ziel -2, -3 an; migration() nimmt nur das Format vorn aus den IDs (liest nur).
EN: Renames decks with dry run, backup ZIP, journal and rollback. The caller holds A.lock and ergebnisse.LOCK. Log: counts only.
    1.2.0: preview appends -2, -3 for equal targets; migration() only strips the leading format from ids (read-only).
Aufruf / usage: python -I umbenennen.py --vorschau arena   |   python -I umbenennen.py --migration arena [--text]
                python -I umbenennen.py --reparieren
"""

import argparse
import json
import logging
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomar  # noqa: E402
import deckbau  # noqa: E402
import decknamen  # noqa: E402
import papierdecks  # noqa: E402
import papierregeln  # noqa: E402

VERSION = "1.3.1"  # 1.3.1: Brawl; 1.3.0: Spielweise-Datei wandert mit
HERE = Path(__file__).resolve().parent  # Tests lenken das um
log = logging.getLogger("umbenennen")
DECK_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,59}")
MODI = ("arena", "papier")
MAX_PAARE = 50
BILD = ("jpg", "jpeg", "png", "webp", "svg")
ZEILE = re.compile(r'^([ \t]*)"([A-Za-z0-9_-]+)": "decks/([A-Za-z0-9_-]+)\.(jpg|jpeg|png|webp|svg)"(,[ \t]*\r?)$', re.M)
ERG = {"arena": "ergebnisse.json", "papier": "ergebnisse_papier.json"}
OFFEN = "ergebnisse_offen.json"
ASSETS = "assets/assets.js"
NAMEN = "decks/namen.json"
JOURNAL = "out/umbenennen.journal.json"
SICHERUNG = "out/sicherung"
TEXTE = {
    "liste": ("1 bis 50 Paare nötig.", "1 to 50 pairs needed."),
    "ungueltig": ("Ungültiges Paar oder ungültiger Name.", "Invalid pair or invalid name."),
    "fehlt": ("Deck nicht gefunden.", "Deck not found."),
    "doppelt": ("Deck oder Ziel doppelt.", "Deck or target used twice."),
    "kollision": ("Zielname gibt es schon.", "Target name already exists."),
    "muster": ("assets.js: Zeile passt nicht zum Muster.", "assets.js: line does not match the pattern."),
    "kaputt": ("JSON-Datei nicht lesbar.", "JSON file not readable."),
    "offen": ("Altes Umbenennen offen, erst reparieren.", "Previous rename still open, repair first."),
    "abbruch": ("Abbruch, alles zurückgesetzt.", "Aborted, everything rolled back."),
    "reparieren": ("Abbruch, Rücksetzen unvollständig: --reparieren.", "Aborted, rollback incomplete: --repair."),
}


def _p(rel: str) -> Path:
    if Path(rel).is_absolute() or ".." in Path(rel).parts:  # Journal-Pfade nie ausserhalb des Projekts
        raise ValueError("pfad")
    return HERE / rel


def _rel(p: Path) -> str:
    return p.relative_to(HERE).as_posix()


def _fehler(art: str, alt: str = "") -> dict:
    de, en = TEXTE[art]
    zusatz = f" ({alt})" if alt else ""
    return {"de": de + zusatz, "en": en + zusatz, "art": art, "alt": alt}


def _vorlagen(modus: str) -> list[tuple[Path, str, str]]:
    """(Ordner, Vorsilbe, Endung) aller Dateien und Ordner, die die Deck-ID im Namen tragen."""
    b = HERE / "decks" if modus == "arena" else HERE / "decks" / "papier"
    v = [(b, "", ".txt"), (b / "verlauf", "", ""), (b / "notizen", "", ".md"), (b / "spielweise", "", ".json")]
    if modus == "arena":
        v.append((HERE / "out", "deck_", ".arena.txt"))
        v += [(HERE / "assets" / "decks", "", "." + e) for e in BILD]
    return v


def _json(rel: str, leer: dict) -> dict | None:
    """Datei lesen; fehlt = leer, kaputt = None."""
    p = _p(rel)
    if not p.exists():
        return leer
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def _dump(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, indent=1)  # wie ergebnisse.schreiben_roh


def _gruppen(paare: object, fehler: list) -> dict[str, dict[str, str]]:
    """Paare pruefen -> {modus: {alt: neu}}; unveraenderte Paare fallen weg."""
    g: dict[str, dict[str, str]] = {m: {} for m in MODI}
    if not isinstance(paare, list) or not 0 < len(paare) <= MAX_PAARE:
        fehler.append(_fehler("liste"))
        return g
    ziele: dict[str, set] = {m: set() for m in MODI}
    vorhanden = {m: {p.stem for p in _vorlagen(m)[0][0].glob("*.txt")} for m in MODI}
    for p in paare:
        modus, alt, neu = (p.get(k) for k in ("modus", "alt", "neu")) if isinstance(p, dict) else (None, None, None)
        alt_ok = isinstance(alt, str) and bool(DECK_RE.fullmatch(alt))
        if modus not in MODI or not alt_ok or not isinstance(neu, str) or not DECK_RE.fullmatch(neu):
            fehler.append(_fehler("ungueltig", alt if alt_ok else ""))
        elif papierdecks.deck_id(neu) != neu:
            fehler.append(_fehler("ungueltig", alt))
        elif alt not in vorhanden[modus]:  # genaue Schreibweise, Windows ignoriert Gross/Klein
            fehler.append(_fehler("fehlt", alt))
        elif alt == neu:
            continue
        elif alt in g[modus] or neu.lower() in ziele[modus]:
            fehler.append(_fehler("doppelt", alt))
        else:
            g[modus][alt] = neu
            ziele[modus].add(neu.lower())
    return g


def _dateien(g: dict, fehler: list) -> list[tuple]:
    """Verschiebungen [(modus, alt, quelle, ziel)]; Kollision, wenn ein Ziel existiert und nicht frei wird."""
    mv = []
    for modus, m in g.items():
        frei = {a.lower() for a in m}
        for alt, neu in m.items():
            for ordner, vor, end in _vorlagen(modus):
                q, z = ordner / f"{vor}{alt}{end}", ordner / f"{vor}{neu}{end}"
                if z.exists() and neu.lower() not in frei:
                    fehler.append(_fehler("kollision", alt))
                if q.exists():
                    mv.append((modus, alt, q, z))
    return mv


def _ergebnisse(g: dict, fehler: list, neu: dict, betr: dict) -> None:
    """Ergebnis-Schluessel je Modus und deck_vorschlag in ergebnisse_offen.json (alle Paare zugleich, auch Tausch)."""
    for modus, m in g.items():
        erg = _json(ERG[modus], {}) if m else {}
        if erg is None:
            fehler.append(_fehler("kaputt"))
            continue
        frei = {a.lower() for a in m}
        for alt, n in m.items():
            if n in erg and n.lower() not in frei:
                fehler.append(_fehler("kollision", alt))
            if alt in erg:
                betr.setdefault((modus, alt), []).append(f"{ERG[modus]}: {alt}")
        if any(a in erg for a in m):
            neu[ERG[modus]] = _dump({m.get(k, k): v for k, v in erg.items()})
    m = g["arena"]
    off = _json(OFFEN, {}) if m else {}
    if off is None:
        fehler.append(_fehler("kaputt"))
        return
    zahl = 0
    for e in off.get("offen") or []:
        v = e.get("deck_vorschlag") if isinstance(e, dict) else None
        if isinstance(v, str) and v in m:
            betr.setdefault(("arena", v), []).append(f"{OFFEN}: deck_vorschlag")
            e["deck_vorschlag"] = m[v]
            zahl += 1
    if zahl:
        neu[OFFEN] = _dump(off)


def _alias(g: dict, fehler: list, neu: dict, betr: dict) -> None:
    """decks\\namen.json {"arena":{urspruenglich: aktuell},"papier":{}}: Ketten fortschreiben, neue Eintraege anlegen."""
    if not any(g.values()):
        return
    d = _json(NAMEN, {})
    if d is None or not all(isinstance(d.get(k, {}), dict) for k in MODI):
        fehler.append(_fehler("kaputt"))
        return
    for modus, m in g.items():
        a = d.get(modus, {})
        werte = set(a.values())
        b = {k: m.get(v, v) for k, v in a.items()}
        for alt, n in m.items():
            if alt not in werte and alt not in a:  # Schluessel schon vergeben: Deck ist kein Original
                b[alt] = n
            betr.setdefault((modus, alt), []).append(f"{NAMEN}: {modus}.{alt}")
        d[modus] = {k: v for k, v in b.items() if k != v}
    neu[NAMEN] = _dump(d)


def _block(text: str, modus: str) -> tuple[int, int] | None:
    key = "decks" if modus == "arena" else "decksPapier"
    m = re.search(rf"(?m)^[ \t]*{key}:[ \t]*\{{([^}}]*)\}}", text)
    return m.span(1) if m else None


def _zeile(z: re.Match, modus: str, m: dict) -> str:
    k = z.group(2)
    if k not in m:
        return z.group(0)
    bild = m[k] if modus == "arena" else z.group(3)  # Papier: Bild kann zum Arena-Deck gehoeren, bleibt
    return f'{z.group(1)}"{m[k]}": "decks/{bild}.{z.group(4)}"{z.group(5)}'


def _assets(g: dict, fehler: list, neu: dict, betr: dict) -> None:
    """Schluesselzeile in assets.js nur im Block decks:{ bzw. decksPapier:{ und nur in exakter Form."""
    p = _p(ASSETS)
    if not any(g.values()) or not p.is_file():
        return
    roh = p.read_bytes().decode("utf-8")  # Bytes: Zeilenenden bleiben wie sie sind
    text = roh
    for modus, m in g.items():
        span = _block(text, modus) if m else None
        if span is None:
            continue
        inhalt = text[span[0] : span[1]]
        treffer = {z.group(2): z for z in ZEILE.finditer(inhalt)}
        pb = _block(text, "papier") if modus == "arena" else None
        frei = {a.lower() for a in m}
        for alt, n in m.items():
            if f'"{n}":' in inhalt and n.lower() not in frei:
                fehler.append(_fehler("kollision", alt))
            z = treffer.get(alt)
            if f'"{alt}":' in inhalt and (z is None or (modus == "arena" and z.group(3) != alt)):
                fehler.append(_fehler("muster", alt))
            elif z is not None:
                betr.setdefault((modus, alt), []).append(f"{ASSETS}: {modus}.{alt}")
            if pb and f'"decks/{alt}.' in text[pb[0] : pb[1]]:  # Bild auch vom Papier-Deck genutzt
                fehler.append(_fehler("muster", alt))
        text = text[: span[0]] + ZEILE.sub(lambda z, mo=modus, mm=m: _zeile(z, mo, mm), inhalt) + text[span[1] :]
    if text != roh:
        neu[ASSETS] = text.encode("utf-8")


def _pruefen(g: dict, fehler: list) -> tuple[list, dict, dict]:
    """-> (Verschiebungen, neue Inhalte {rel: str|bytes}, betroffene Schluessel {(modus, alt): [text]})."""
    neu: dict = {}
    betr: dict = {}
    mv = _dateien(g, fehler)
    _ergebnisse(g, fehler, neu, betr)
    _alias(g, fehler, neu, betr)
    _assets(g, fehler, neu, betr)
    return mv, neu, betr


def _planen(paare: object) -> tuple:
    fehler: list = [_fehler("offen")] if offen() else []
    g = _gruppen(paare, fehler)
    mv, neu, betr = _pruefen(g, fehler)
    fehler = list({(f["art"], f["alt"]): f for f in fehler}.values())
    return g, mv, neu, betr, fehler


def plan(paare: object) -> dict:
    """Trockenlauf: jede Datei und jeder JSON-Schluessel als Schritt; aendert nichts."""
    g, mv, _, betr, fehler = _planen(paare)
    schritte = [
        {"art": "ordner" if q.is_dir() else "datei", "modus": mo, "alt": a, "von": _rel(q), "nach": _rel(z)}
        for mo, a, q, z in mv
    ]
    for (mo, a), liste in sorted(betr.items()):
        schritte += [{"art": "schluessel", "modus": mo, "alt": a, "neu": g[mo][a], "was": w} for w in liste]
    return {"schritte": schritte, "fehler": fehler}


def _ops(mv: list, neu: dict) -> list[dict]:
    """Erst alles auf Temp-Namen ~u-<n> (Ketten und Tausch), dann auf die Zielnamen, dann die Inhalte."""
    hin, her, n = [], [], 0
    for _, _, q, z in mv:
        while (q.parent / f"~u-{n}").exists():
            n += 1
        t = q.parent / f"~u-{n}"
        n += 1
        hin.append({"op": "mv", "von": _rel(q), "nach": _rel(t)})
        her.append({"op": "mv", "von": _rel(t), "nach": _rel(z)})
    return hin + her + [{"op": "inhalt", "datei": d, "neu": not _p(d).exists()} for d in sorted(neu)]


def _sichern(mv: list, neu: dict) -> str:
    """Sicherungs-ZIP aller betroffenen Dateien vor dem ersten Schritt -> relativer Pfad."""
    o = _p(SICHERUNG)
    o.mkdir(parents=True, exist_ok=True)
    stamm = f"umbenennen-{datetime.now():%Y%m%d-%H%M%S}"
    z, i = o / f"{stamm}.zip", 1
    while z.exists():
        i += 1
        z = o / f"{stamm}-{i}.zip"
    dateien = [f for *_, q, _ in mv for f in ([q] if q.is_file() else sorted(x for x in q.rglob("*") if x.is_file()))]
    dateien += [_p(d) for d in sorted(neu) if _p(d).exists()]
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in dateien:
            zf.write(f, _rel(f))
    return _rel(z)


def _schritt(op: dict, neu: dict) -> None:
    """Ein Schritt; Tests ersetzen diese Funktion fuer die Absturz-Injektion."""
    if op["op"] == "mv":
        von, nach = _p(op["von"]), _p(op["nach"])
        if nach.exists():
            raise FileExistsError("ziel")
        von.replace(nach)
    else:
        atomar.schreiben(_p(op["datei"]), neu[op["datei"]])


def _zurueck(j: dict) -> int:
    """Rollback rueckwaerts; wiederholbar. Neue Dateien wandern in die Sicherung.
    Scheitert etwas, bleiben nur die offenen Schritte im Journal (nichts wird zweimal zurueckgesetzt)."""
    n, rest = 0, list(j["schritte"])
    try:
        with zipfile.ZipFile(_p(j["zip"])) as zf:
            for i in reversed(range(len(rest))):
                op = rest[i]
                if op["op"] == "mv":
                    von, nach = _p(op["von"]), _p(op["nach"])
                    if nach.exists() and not von.exists():
                        nach.replace(von)
                        n += 1
                    elif nach.exists() and nach.name.startswith("~u-"):
                        # unter dem alten Namen liegt inzwischen etwas Neues: Original bleibt im Journal
                        log.error("umbenennen: %s ist belegt, Datei wegbewegen und neu starten", op["von"])
                        continue
                elif op["neu"]:
                    p = _p(op["datei"])
                    if p.exists():
                        p.replace(_p(SICHERUNG) / f"{p.name}.rollback-{datetime.now():%Y%m%d-%H%M%S}")
                        n += 1
                else:
                    atomar.schreiben(_p(op["datei"]), zf.read(op["datei"]))
                    n += 1
                del rest[i]
        if rest:
            raise FileExistsError("belegt")
    except Exception:
        j["schritte"] = rest
        _journal(j)
        raise
    return n


def _journal(j: dict) -> None:
    atomar.schreiben(_p(JOURNAL), json.dumps(j, ensure_ascii=False))


def _journal_weg(zip_rel: str, art: str) -> None:
    _p(JOURNAL).replace(_p(SICHERUNG) / f"{Path(zip_rel).stem}.{art}.journal.json")  # nie loeschen


def offen() -> bool:
    """True, wenn ein Journal liegt (Umbenennen abgebrochen, --reparieren noetig)."""
    return _p(JOURNAL).exists()


def ausfuehren(paare: object) -> dict:
    """Umbenennen; Aufrufer haelt A.lock und ergebnisse.LOCK. -> {"ok","umbenannt":{alt:neu},"sicherung","fehler"}."""
    g, mv, neu, _, fehler = _planen(paare)
    umb = {a: n for m in g.values() for a, n in m.items()}
    if fehler or not umb:
        log.info("umbenennen paare=%d fehler=%d", len(umb), len(fehler))
        return {"ok": not fehler, "umbenannt": {}, "sicherung": "", "fehler": fehler}
    zip_rel = _sichern(mv, neu)
    ops = _ops(mv, neu)
    j = {"version": VERSION, "zip": zip_rel, "schritte": []}
    try:
        for op in ops:
            j["schritte"].append(op)
            _journal(j)  # vor dem Schritt: Rollback ueberspringt nicht ausgefuehrte
            _schritt(op, neu)
    except Exception as e:  # noqa: BLE001 - jeder Fehler fuehrt zum Rollback
        log.error("umbenennen abbruch %s nach %d schritten", type(e).__name__, len(j["schritte"]))
        try:
            _zurueck(j)
            _journal_weg(zip_rel, "rollback")
        except Exception as e2:  # noqa: BLE001 - Journal bleibt fuer --reparieren
            log.error("umbenennen rollback %s", type(e2).__name__)
            return {"ok": False, "umbenannt": {}, "sicherung": zip_rel, "fehler": [_fehler("reparieren")]}
        return {"ok": False, "umbenannt": {}, "sicherung": zip_rel, "fehler": [_fehler("abbruch")]}
    _journal_weg(zip_rel, "ok")
    log.info("umbenennen paare=%d schritte=%d ok", len(umb), len(ops))
    return {"ok": True, "umbenannt": umb, "sicherung": zip_rel, "fehler": []}


def reparieren() -> dict:
    """Offenes Journal zurueckrollen -> {"ok","schritte"}; ohne Journal nichts zu tun."""
    if not offen():
        return {"ok": True, "schritte": 0}
    try:
        j = json.loads(_p(JOURNAL).read_text(encoding="utf-8"))
        n = _zurueck(j)
        _journal_weg(j["zip"], "repariert")
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
        log.error("umbenennen reparieren %s", type(e).__name__)
        return {"ok": False, "schritte": 0, "fehler": type(e).__name__}
    log.info("umbenennen repariert schritte=%d", n)
    return {"ok": True, "schritte": n}


def _belegt(modus: str, weg: set) -> set:
    """IDs (casefold), die nach dem Umbenennen noch belegt sind: Deck, Verlauf, Notiz, Datei, Bild, Ergebnis-Schluessel.
    weg = IDs, die umbenannt werden und damit frei werden."""
    b = set()
    for ordner, vor, end in _vorlagen(modus):
        for p in ordner.iterdir() if ordner.is_dir() else ():
            n = p.name
            if n.startswith(vor) and (n.endswith(end) if end else p.is_dir()):
                b.add(n[len(vor) : len(n) - len(end)].casefold())
    b |= {k.casefold() for k in _json(ERG[modus], {}) or {}}
    return b - weg


def _unsicher(modus: str, did: str) -> int:
    """Karten ohne Daten, wenn die Farben aus den uebrigen Karten gebildet werden (teilweise Daten); sonst 0.
    Ganz ohne Daten nimmt decknamen die Farben aus dem alten Namen, das ist sicher."""
    fmt, main, side, _ = deckbau.parse(str(_vorlagen(modus)[0][0] / f"{did}.txt"))
    karten = decknamen._karten(modus, fmt)  # noqa: SLF001 - gleiche Quelle wie decknamen.vorschlag
    namen = [c for c in (side if fmt in ("Commander", "Brawl") else main) if not papierregeln.ist_basic(c)]
    fehlt = sum(1 for c in namen if c not in karten)
    return fehlt if fehlt < len(namen) else 0


def _rang(fmt: str, alt: str) -> tuple:
    """Reihenfolge bei gleichem Ziel: Format wie decknamen.FORMATE (Standard zuerst), dann alte ID; Erster ohne -2."""
    return (decknamen.FORMATE.index(fmt) if fmt in decknamen.FORMATE else len(decknamen.FORMATE), alt.casefold())


def vorschau(modus: str) -> list[dict]:
    """Vorschlag alt -> neu fuer alle Decks der obersten Ebene (Archive nie); liest nur.
    Gleiches Ziel zweimal oder Ziel belegt: der Vorschlag bekommt -2, -3 ... (decknamen.eindeutig).
    Je Eintrag: alt, neu (Datei-ID), name (Anzeige), farben, thema, strategie, stufe, budget, kollision, betroffen, ok, fehler."""
    if modus not in MODI:
        return []
    vs = [decknamen.vorschlag(modus, p.stem) for p in sorted(_vorlagen(modus)[0][0].glob("*.txt"))]
    um = [v for v in vs if v["ok"] and v["id"] != v["alt"]]
    belegt = _belegt(modus, {v["alt"].casefold() for v in um})
    for v in sorted(um, key=lambda v: _rang(v.get("format", ""), v["alt"])):
        neu = decknamen.eindeutig(v["id"], belegt)
        belegt.add(neu.casefold())
        if neu != v["id"]:
            v.update(id=neu, name=decknamen.anzeige(neu))
    g: dict = {m: {} for m in MODI}
    g[modus] = {v["alt"]: v["id"] for v in um if v["id"] != v["alt"]}
    fehler: list = []
    mv, _, betr = _pruefen(g, fehler)
    koll = {f["alt"] for f in fehler if f["art"] in ("kollision", "muster")}
    out = []
    for v in vs:
        a = v["alt"]
        dateien = [_rel(q) + ("/" if q.is_dir() else "") for mo, x, q, _ in mv if x == a]
        out.append(
            {
                "alt": a,
                "neu": v["id"],
                "farben": v.get("farben", ""),
                "thema": v.get("thema", ""),
                "strategie": v.get("strategie", ""),
                "stufe": v.get("stufe"),
                "budget": v.get("budget", False),
                "kollision": a in koll,
                "betroffen": dateien + betr.get((modus, a), []),
                "name": v.get("name", ""),
                "format": v.get("format", ""),
                "ok": v["ok"],
                "fehler": v["fehler"],
                "unsicher": _unsicher(modus, a),
            }
        )
    return out


def migration(modus: str) -> dict:
    """Format vorn aus allen Datei-IDs nehmen, sonst nichts aendern (auch Arena-Vorlagen: "Explorer-Player_X" -> "Player_X").
    Gleiches Ziel zweimal oder Ziel belegt: -2, -3 ... (Standard zuerst). Liest nur.
    -> {"modus","paare":[{modus,alt,neu}],"bleibt":[IDs ohne Format],"stapel":[[paare], ...] je hoechstens 50,
        "plaene":[plan(stapel)]}; die Stapel gehen nacheinander an POST /api/decks/umbenennen."""
    if modus not in MODI:
        return {"modus": modus, "paare": [], "bleibt": [], "stapel": [], "plaene": []}
    alle = sorted(p.stem for p in _vorlagen(modus)[0][0].glob("*.txt"))
    teil = {a: decknamen.ohne_format(a) for a in alle}
    gut = lambda r: bool(DECK_RE.fullmatch(r)) and papierdecks.deck_id(r) == r  # noqa: E731 - wie _gruppen
    um = [a for a in alle if teil[a][0] and gut(teil[a][1])]
    belegt = _belegt(modus, {a.casefold() for a in um})
    paare = []
    for a in sorted(um, key=lambda a: _rang(teil[a][0], a)):
        neu = decknamen.eindeutig(teil[a][1], belegt)
        belegt.add(neu.casefold())
        paare.append({"modus": modus, "alt": a, "neu": neu})
    stapel = [paare[i : i + MAX_PAARE] for i in range(0, len(paare), MAX_PAARE)]
    bleibt = [a for a in alle if a not in set(um)]
    return {"modus": modus, "paare": paare, "bleibt": bleibt, "stapel": stapel, "plaene": [plan(s) for s in stapel]}


def migration_text(m: dict) -> str:
    """Liste alt -> neu als Text, mit Fehlern des Probelaufs."""
    z = [f"{m['modus']}: {len(m['paare'])} umbenennen / rename, {len(m['bleibt'])} bleiben / stay"]
    z += [f"  {p['alt']}  ->  {p['neu']}" for p in m["paare"]]
    z += [f"  (bleibt / stays) {a}" for a in m["bleibt"]]
    for pl in m["plaene"]:
        z += [f"  FEHLER / ERROR: {f['de']} / {f['en']}" for f in pl["fehler"]]
        z.append(f"  Probelauf / dry run: {len(pl['schritte'])} Schritte / steps, {len(pl['fehler'])} Fehler / errors")
    return "\n".join(z)


def main() -> int:
    ap = argparse.ArgumentParser(description="Decks umbenennen / rename decks")
    ap.add_argument("--vorschau", choices=MODI, help="nur lesen / read only")
    ap.add_argument("--migration", choices=MODI, help="Format aus den IDs nehmen, nur Liste / strip format, list only")
    ap.add_argument("--text", action="store_true", help="--migration als Text statt JSON / as text instead of JSON")
    ap.add_argument("--reparieren", action="store_true", help="offenes Journal zurueckrollen / roll back open journal")
    ap.add_argument("--version", action="version", version=VERSION)
    a = ap.parse_args()
    if a.vorschau:
        print(json.dumps(vorschau(a.vorschau), ensure_ascii=False, indent=1))
        return 0
    if a.migration:
        m = migration(a.migration)
        print(migration_text(m) if a.text else json.dumps(m, ensure_ascii=False, indent=1))
        return 0
    if not a.reparieren:
        ap.print_usage(sys.stderr)
        return 2
    (HERE / "logs").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger().addHandler(logging.FileHandler(HERE / "logs" / "umbenennen.log", encoding="utf-8"))
    r = reparieren()
    print(json.dumps(r))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
