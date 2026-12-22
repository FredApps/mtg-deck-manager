"""vorlagen 1.0.0: Vorgebaute Decks als Vorschlaege fuer "Neues Deck" (nur lesen).
DE: liste(modus, fmt, farben, stufe) sucht in decks\\ (eigen), decks\\papier\\ (eigen), decks\\meta\\, decks\\historic\\ (archiv)
    und decks\\vorlagen\\ nach Decks des Formats mit gleichen oder aehnlichen Farben und Stufe.
    Kopfzeilen (optional, vorrangig): "# Stufe: P5|B3", "# Strategie: Aggro", "# Thema: ...", "# Budget: ja".
    Ohne Kopfzeile: Stufe eigen P3 (Budget P2), meta P4, archiv/vorlage P3; Commander ohne Angabe keine Stufe.
    text(modus, vid) liefert die Liste ohne Kommentarzeilen (Format wie /api/deck) und die Namensteile.
    id = "<eigen|papier|meta|archiv|vorlage>:<Dateiname ohne .txt>", wird streng geprueft. Im Log nur Anzahlen.
EN: Prebuilt decks as suggestions for "New deck"; read-only. Test: python -I _test\\test_vorlagen.py
"""

import logging
import re
from pathlib import Path

import deckbau
import decknamen
import editorstand
import ergebnisse

VERSION = "1.0.0"
HERE = Path(__file__).resolve().parent  # Tests lenken das um
log = logging.getLogger("vorlagen")
# (id-Praefix, Kennzeichen, Ordner, Standardstufe)
QUELLEN = (
    ("eigen", "eigen", "decks", 3),
    ("papier", "eigen", "decks/papier", 3),
    ("meta", "meta", "decks/meta", 4),
    ("archiv", "archiv", "decks/historic", 3),
    ("vorlage", "vorlage", "decks/vorlagen", 3),
)
ID_RE = re.compile(r"(eigen|papier|meta|archiv|vorlage):(" + ergebnisse.DECK_RE.pattern + ")")
KOPF_RE = re.compile(r"#\s*(Stufe|Strategie|Thema|Budget)\s*:\s*(.+?)\s*$", re.I)
META_RE = re.compile(r"#\s*Meta:\s*([^,(]+)")
STUFE_RE = re.compile(r"[BP][1-5]")
_cache: dict = {}  # (Pfad, Praefix) -> (mtime, Info)


def _ableiten(fmt: str, name: str) -> dict:
    """Name oder ID -> zerlegte Teile; Format- und "Meta"-Woerter und Stufenkennungen im Thema fallen weg."""
    tok = [t for t in re.split(r"[-_\s]+", name) if t]
    tok = [t for i, t in enumerate(tok) if t.lower() != "meta" and not (i and t.capitalize() in decknamen.FORMATE)]
    if not tok or tok[0].capitalize() not in decknamen.FORMATE:
        tok.insert(0, fmt)
    z = decknamen.zerlegen("-".join(tok))
    z["thema"] = " ".join(t for t in z["thema"].split("-") if t and not STUFE_RE.fullmatch(t.upper()))
    return z


def _info(pre: str, quelle: str, standard: int, pfad: Path) -> dict:
    """Datei lesen und Teile ableiten; Cache nach mtime."""
    key = (str(pfad), pre)
    mt = pfad.stat().st_mtime
    if _cache.get(key, (None,))[0] == mt:
        return _cache[key][1]
    roh = pfad.read_text(encoding="utf-8", errors="replace").splitlines()
    fmt = deckbau.parse_lines(roh)[0]
    kopf = {m.group(1).lower(): m.group(2) for z in roh if (m := KOPF_RE.fullmatch(z.strip()))}
    name = pfad.stem
    if pre == "meta":
        name = next((m.group(1).strip() for z in roh if (m := META_RE.match(z.strip()))), name)
    z = _ableiten(fmt, name)
    soll = "B" if fmt == "Commander" else "P"
    stufe = z["stufe"]
    m = re.fullmatch(rf"{soll}?([1-5])", kopf.get("stufe", ""), re.I)
    if m:
        stufe = int(m.group(1))
    budget = kopf["budget"].lower() in ("ja", "yes", "true", "1") if "budget" in kopf else z["budget"]
    if stufe is None and fmt != "Commander":
        stufe = 2 if budget else standard
    strat = next(
        (s for s in decknamen.STRATEGIEN if s.lower() == kopf.get("strategie", z["strategie"]).lower()),
        "",
    )
    thema = kopf.get("thema", z["thema"]).replace("-", " ")[: decknamen.THEMA_MAX].strip()
    text = "\n".join(z for z in roh if not z.strip().startswith("#")).strip()
    info = {
        "format": fmt,
        "stufe": stufe,
        "strategie": strat,
        "thema": thema,
        "budget": budget,
        "text": text,
        "farben_alt": z["farben_alt"],
    }
    _cache[key] = (mt, info)
    return info


def _dateien(modus: str) -> list:
    """[(Praefix, Kennzeichen, Standardstufe, Pfad)]; nicht _*, kein alt/verworfen; eigen: Ordner des Modus gewinnt."""
    out = []
    for pre, quelle, ordner, std in QUELLEN:
        out += [(pre, quelle, std, p) for p in sorted((HERE / ordner).glob("*.txt")) if not p.name.startswith("_")]
    vorn = "papier" if modus == "papier" else "eigen"
    stems = {p.stem for pre, _, _, p in out if pre == vorn}
    return [e for e in out if not (e[0] in ("eigen", "papier") and e[0] != vorn and e[3].stem in stems)]


def _eintrag(modus: str, pre: str, quelle: str, pfad: Path, info: dict) -> dict:
    fmt = info["format"]
    st = editorstand.stand(modus, fmt, info["text"])
    farben = st["farben"] or info["farben_alt"] or ""
    r = {
        "id": f"{pre}:{pfad.stem}",
        "quelle": quelle,
        "anzeige": decknamen.bauen(fmt, farben, info["thema"], info["strategie"], info["budget"], info["stufe"])[
            "name"
        ],
        "farben": farben,
        "farbname": decknamen.farbname(farben),
        "thema": info["thema"],
        "strategie": info["strategie"],
        "stufe": info["stufe"],
        "budget": info["budget"],
        "besitz": st["besitz"],
        "ziel": st["besitz"] + st["fehlt"],
        "fehlt": st["fehlt"],
    }
    return r | ({"fehlt_eur": st["fehlt_eur"]} if "fehlt_eur" in st else {})


def _passt_farben(wunsch: str, deck: str) -> str | None:
    if wunsch == "auto":
        return "genau"
    a, b = set(wunsch) - {"C"}, set(deck)
    return "genau" if a == b else "aehnlich" if len(a ^ b) == 1 else None


def _passt_stufe(wunsch: int | None, stufe: int | None) -> str | None:
    if wunsch is None:
        return "genau"
    d = None if stufe is None else abs(stufe - wunsch)
    return "genau" if d == 0 else "aehnlich" if d == 1 else None


def liste(modus: str, fmt: str, farben: str, stufe: int | None) -> dict:
    """-> {"vorlagen": [...], "meldung"?: {de, en}}; sortiert genau vor aehnlich, dann Besitzanteil, dann Name."""
    out, fehler = [], 0
    for pre, quelle, std, pfad in _dateien(modus):
        try:
            info = _info(pre, quelle, std, pfad)
            ps = _passt_stufe(stufe, info["stufe"])
            if info["format"] != fmt or ps is None:
                continue
            e = _eintrag(modus, pre, quelle, pfad, info)
        except (OSError, ValueError, KeyError, TypeError):
            fehler += 1
            continue
        pf = _passt_farben(farben, e["farben"])
        if pf:
            out.append(e | {"passt": "genau" if pf == ps == "genau" else "aehnlich"})
    out.sort(
        key=lambda e: (
            e["passt"] != "genau",
            -e["besitz"] / max(1, e["ziel"]),
            e["anzeige"].lower(),
        )
    )
    log.info("liste modus=%s fmt=%s treffer=%d fehler=%d", modus, fmt, len(out), fehler)
    r: dict = {"vorlagen": out}
    if not out and fmt == "Commander":
        r["meldung"] = {
            "de": "Keine vorgebauten Commander-Decks vorhanden. Lege Listen in decks\\vorlagen\\ ab (Kopfzeile # Stufe: B3).",
            "en": "No prebuilt Commander decks available. Put lists in decks\\vorlagen\\ (header line # Stufe: B3).",
        }
    elif not out:
        r["meldung"] = {
            "de": "Keine passenden Vorschläge.",
            "en": "No matching suggestions.",
        }
    return r


def text(modus: str, vid) -> dict:
    """Deckliste fuer den Editor (ohne Kommentarzeilen, ohne "# Format:") und Namensteile; ValueError bei ungueltiger id."""
    m = ID_RE.fullmatch(vid) if isinstance(vid, str) else None
    treffer = [e for e in _dateien(modus) if m and (e[0], e[3].stem) == m.groups()]
    if not treffer:
        raise ValueError("id")
    pre, quelle, std, pfad = treffer[0]
    info = _info(pre, quelle, std, pfad)
    e = _eintrag(modus, pre, quelle, pfad, info)
    name = {k: e[k] for k in ("farben", "thema", "strategie", "stufe", "budget")}
    return {"text": info["text"], "name": name}
