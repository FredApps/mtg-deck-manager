"""spielweise 1.0.1: Spielweise eines Decks von Claude schreiben lassen (Claude Code CLI im Druckmodus), pruefen, speichern.
DE: Nur auf Knopfdruck (POST /api/deck/spielweise), nie automatisch: jeder Aufruf dauert 30-90 s und kostet Claude-Kontingent.
    An Claude gehen nur Format, Deckname und die Kartenliste (Main + Sideboard) mit Kosten, Typ, P/T und Regeltext.
    Keine Sammlung, keine Ergebnisse, keine Notizen, keine Spieler- oder Kontodaten.
    Die Antwort wird streng geprueft (nur erlaubte Felder und Typen, Laengen gedeckelt, Schluesselkarten nur aus dem Deck,
    Steuerzeichen raus). Ablage je Deck-ID wie die Notizen: decks\\spielweise\\<id>.json, Papier decks\\papier\\spielweise\\<id>.json.
    Log: nie Prompt, Antwort oder Kartenliste.
EN: On button press only. Claude gets format, deck name and the card list with cost, type, P/T and rules text, nothing else.
    The answer is validated strictly; stored per deck id next to the notes. Never logs prompt, answer or card list.
"""

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I laesst den Skriptordner weg
import deckbau  # noqa: E402
import decknamen  # noqa: E402

VERSION = "1.0.1"
log = logging.getLogger("spielweise")
ORDNER = "spielweise"
ZEIT = 180  # Sekunden fuer den Claude-Aufruf
UMGEBUNG = dict(os.environ)  # echte Umgebung beim Start: claude braucht USERPROFILE/APPDATA/LOCALAPPDATA zum Anmelden
SYSTEM = (
    "Du schreibst kurze Spielanleitungen fuer Magic: The Gathering Decks. Du antwortest nur mit einem JSON-Objekt. "
    "You write short play guides for Magic: The Gathering decks. You answer with one JSON object only."
)
# Claude Code 2.1.334: Druckmodus, JSON-Ausgabe, keine Werkzeuge, keine MCP-Server, keine Hooks/Plugins/CLAUDE.md,
# keine Skills, keine gespeicherte Sitzung, eigener System-Prompt. Ohne Werkzeuge bleibt es bei einem Turn.
FLAGS = [
    "-p",
    "--output-format",
    "json",
    "--tools",
    "",
    "--strict-mcp-config",
    "--safe-mode",
    "--disable-slash-commands",
    "--no-session-persistence",
    "--system-prompt",
    SYSTEM,
]
MAX = 600  # Zeichen je Text
KURZ = 80  # Spielart, Phasen-Titel
MAX_PLAN, MAX_KEYS, MAX_TIPS = 5, 8, 5
MAX_ANTWORT = 200_000
MAX_KARTENTEXT = 700
UNSICHTBAR = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")
STAND_RE = re.compile(r"\d{4}-\d\d-\d\d(?:T\d\d:\d\d:\d\d)?")
INFO_FORMATE = ("Timeless", "Historic", "Explorer", "Alchemy", "Standard")
FELDER = ("archetype", "idea", "plan", "keys", "mull", "weak", "tips")


class Fehler(Exception):
    """Fehler mit HTTP-Code, Text DE/EN und Ergebnisart fuers Log."""

    def __init__(self, code: int, de: str, en: str, art: str):
        super().__init__(art)
        self.code, self.de, self.en, self.art = code, de, en, art


UNGUELTIG = (
    502,
    "Claude hat keine gültige Spielweise geliefert. Nichts gespeichert. Bitte noch einmal versuchen.",
    "Claude did not return a valid play guide. Nothing saved. Please try again.",
    "ungueltig",
)


# ---------- Ablage ----------
def pfad(did: str, modus: str) -> Path:
    """decks\\spielweise\\<id>.json bzw. decks\\papier\\spielweise\\<id>.json; ValueError bei ungueltiger ID/Modus."""
    import ergebnisse  # noqa: PLC0415 - erst hier: seite_bauen braucht nur lesen/anwenden
    from papierdecks import WINDOWS_GERAET  # noqa: PLC0415

    ordner = ergebnisse._ordner(modus) if modus in ("arena", "papier") else None
    if ordner is None or not isinstance(did, str) or not ergebnisse.DECK_RE.fullmatch(did):
        raise ValueError("id")
    if WINDOWS_GERAET.fullmatch(did):
        raise ValueError("id")
    return ordner / ORDNER / f"{did}.json"


def liste_hash(main: dict, side: dict) -> str:
    """Hash ueber die normalisierte Kartenliste: Main und Side je sortiert, ohne Set/Nummer (deckbau.parse nimmt sie weg)."""
    norm = [sorted([c, n] for c, n in teil.items() if n > 0) for teil in (main, side)]
    return hashlib.sha256(json.dumps(norm, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def speichern(did: str, modus: str, felder: dict, h: str) -> str:
    """Schreibt die gepruefte Spielweise atomar; -> stand."""
    p = pfad(did, modus)
    stand = time.strftime("%Y-%m-%dT%H:%M:%S")
    daten = {**{k: felder[k] for k in FELDER}, "stand": stand, "quelle": "claude", "liste_hash": h, "version": VERSION}
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    tmp.replace(p)
    log.info("spielweise gespeichert modus=%s", modus)
    return stand


def lesen_datei(datei) -> dict | None:
    """Gespeicherte Spielweise roh; fehlt oder kaputt = None."""
    try:
        d = json.loads(Path(datei).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def anwenden(d: dict, datei, main: dict, side: dict) -> dict:
    """Seitenbau: gespeicherte Spielweise ersetzt die Texte des Decks (auch handgeschriebene: sie wurde per Knopf
    angefordert) und setzt d["sw"] = {stand, veraltet}. veraltet: Liste hat sich seit dem Erzeugen geaendert."""
    roh = lesen_datei(datei)
    if roh is None:
        return d
    try:
        f = pruefen(roh, set(main) | set(side))
    except ValueError:
        log.warning("spielweise datei ungueltig, uebersprungen")
        return d
    stand = roh.get("stand") if isinstance(roh.get("stand"), str) and STAND_RE.fullmatch(roh["stand"]) else ""
    d.update(f)
    d["eigen"] = False  # Hinweis "ohne Spielweise-Texte" passt nicht mehr
    d["sw"] = {"stand": stand, "veraltet": roh.get("liste_hash") != liste_hash(main, side)}
    return d


# ---------- Antwort pruefen ----------
def _text(x, n: int) -> str:
    if not isinstance(x, str):
        raise ValueError("typ")
    s = " ".join(UNSICHTBAR.sub(" ", x).split())
    if len(s) > n:
        kurz = s[: n - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") or s[: n - 1]
        s = kurz + "…"
    return s


def _zwei(x, n: int, pflicht: bool) -> dict:
    if x is None and not pflicht:
        return {"de": "", "en": ""}
    if not isinstance(x, dict):
        raise ValueError("typ")
    out = {k: _text(x.get(k, ""), n) for k in ("de", "en")}
    if pflicht and not (out["de"] and out["en"]):
        raise ValueError("leer")
    return out


def pruefen(roh, karten: set) -> dict:
    """Antwort von Claude (oder gespeicherte Datei) -> nur erlaubte Felder; ValueError, wenn Pflichtteile fehlen
    oder Typen falsch sind. Texte werden gekuerzt, Schluesselkarten ausserhalb des Decks fallen weg."""
    if not isinstance(roh, dict):
        raise ValueError("objekt")
    plan_roh = roh.get("plan")
    if not isinstance(plan_roh, list) or not plan_roh:
        raise ValueError("plan")
    plan = []
    for s in plan_roh[:MAX_PLAN]:
        if not isinstance(s, dict):
            raise ValueError("plan")
        plan.append({"t": _zwei(s.get("t"), KURZ, True), "d": _zwei(s.get("d"), MAX, True)})
    keys_roh = roh.get("keys", [])
    if not isinstance(keys_roh, list):
        raise ValueError("keys")
    gross = {c.casefold(): c for c in karten}
    keys, gesehen = [], set()
    for k in keys_roh:
        if not isinstance(k, list) or len(k) != 2 or not isinstance(k[0], str):
            raise ValueError("keys")
        name = k[0] if k[0] in karten else gross.get(" ".join(k[0].split()).casefold())
        rolle = _zwei(k[1], MAX, False)
        if name is None or name in gesehen or len(keys) >= MAX_KEYS:
            continue  # nicht im Deck, doppelt oder zu viele
        gesehen.add(name)
        keys.append([name, rolle])
    tips_roh = roh.get("tips", {"de": [], "en": []})
    if not isinstance(tips_roh, dict):
        raise ValueError("tips")
    tips = {}
    for sp in ("de", "en"):
        liste = tips_roh.get(sp, [])
        if not isinstance(liste, list):
            raise ValueError("tips")
        tips[sp] = [t for t in (_text(x, MAX) for x in liste) if t][:MAX_TIPS]
    return {
        "archetype": _zwei(roh.get("archetype"), KURZ, True),
        "idea": _zwei(roh.get("idea"), MAX, True),
        "plan": plan,
        "keys": keys,
        "mull": _zwei(roh.get("mull"), MAX, False),
        "weak": _zwei(roh.get("weak"), MAX, False),
        "tips": tips,
    }


def json_aus(text) -> object:
    """JSON-Objekt aus der Antwort, auch wenn es in einem Codeblock oder zwischen Text steckt; ValueError ohne JSON."""
    if not isinstance(text, str) or len(text) > MAX_ANTWORT:
        raise ValueError("text")
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S | re.I)
    for kandidat in ([m.group(1).strip()] if m else []) + [t]:
        try:
            return json.loads(kandidat)
        except ValueError:
            a, b = kandidat.find("{"), kandidat.rfind("}")
            if 0 <= a < b:
                try:
                    return json.loads(kandidat[a : b + 1])
                except ValueError:
                    pass
    raise ValueError("kein json")


# ---------- Prompt ----------
def _info_quelle(fmt: str, modus: str):
    """-> Funktion name -> Kartendaten (kosten, typ, pt, text) oder None; Fehler 503, wenn es gar keine Kartendaten gibt."""
    if modus == "papier":
        import ergebnisse  # noqa: PLC0415

        try:
            db = json.loads((ergebnisse.HERE / "out" / "papier_karten.json").read_text(encoding="utf-8")).get("karten")
        except (OSError, ValueError, AttributeError):
            db = None
        dbs = [db] if isinstance(db, dict) and db else []
    else:
        dbs = [x["karten"] for f in (fmt, *INFO_FORMATE) if isinstance(x := deckbau.kartendb(f), dict) and x.get("karten")]
    if not dbs:
        raise Fehler(
            503,
            "Kartendaten fehlen. Im Reiter Karten auslesen 'Nur neu bauen' ausführen.",
            "Card data missing. Run 'Rebuild only' on the Read cards tab.",
            "kartendaten",
        )
    return lambda c: next((db[c] for db in dbs if isinstance(db.get(c), dict)), None)


def _zeile(n: int, c: str, k: dict | None) -> str:
    if not k:
        return f"{n} {c} | (keine Kartendaten / no card data)"
    teile = [_text(str(k.get(f) or ""), MAX_KARTENTEXT if f == "text" else 80) for f in ("kosten", "typ", "pt", "text")]
    return f"{n} {c} | " + " | ".join(t or "-" for t in teile)


AUFTRAG = """Schreibe eine kurze Spielanleitung zu genau diesem Deck. Write a short play guide for exactly this deck.
Nutze nur die Karten und Kartentexte unten. Erfinde keine Karten und keine Regeln.
Antworte ausschliesslich mit EINEM JSON-Objekt, ohne Text davor oder danach, in diesem Format:
{"archetype":{"de":"...","en":"..."},
 "idea":{"de":"...","en":"..."},
 "plan":[{"t":{"de":"Runde 1 bis 2","en":"Turns 1 to 2"},"d":{"de":"...","en":"..."}}],
 "keys":[["Kartenname",{"de":"...","en":"..."}]],
 "mull":{"de":"...","en":"..."},
 "weak":{"de":"...","en":"..."},
 "tips":{"de":["..."],"en":["..."]}}
Regeln:
- archetype: Spielart in wenigen Woertern, z. B. "Tempo mit Zaubern" / "Spells tempo".
- idea: 2 bis 3 Saetze: wie gewinnt das Deck?
- plan: 3 bis 5 Eintraege nach Runden oder Phasen; t = Phase, d = 1 bis 3 Saetze.
- keys: 4 bis 8 Karten aus dem Deck, Name genau wie in der Liste, dazu ihre Rolle in wenigen Worten.
- mull: welche Starthand du behaeltst. weak: Schwaechen des Decks.
- tips: 2 bis 5 kurze Tipps je Sprache.
- Kurze aktive Saetze, nur Fakten aus den Kartentexten. Jeder Text hoechstens 400 Zeichen.
- de und en mit gleichem Inhalt. Kartennamen bleiben englisch.
"""


def prompt(did: str, modus: str) -> tuple[str, set, str]:
    """-> (Prompt, Kartennamen im Deck, Listen-Hash). Nur Format, Deckname und Karten mit Kartendaten."""
    p = pfad(did, modus).parent.parent / f"{did}.txt"
    fmt, main, side, _ = deckbau.parse(str(p))
    if not any(n > 0 for n in main.values()) and not any(n > 0 for n in side.values()):
        raise Fehler(400, "Das Deck hat keine Karten.", "The deck has no cards.", "leer")
    info = _info_quelle(fmt, modus)
    cmd = (modus == "papier" and fmt == "Commander") or fmt == "Brawl"
    z = [AUFTRAG, f"Deck: {decknamen.anzeige(did)}", f"Format: {fmt}" + (" (Papier / paper)" if modus == "papier" else "")]
    for titel, teil in (("Hauptdeck / Main deck", main), ("Kommandeur / Commander" if cmd else "Sideboard", side)):
        if any(n > 0 for n in teil.values()):
            z.append(f"\n{titel} ({sum(teil.values())}):")
            z += [_zeile(n, c, info(c)) for c, n in teil.items() if n > 0]
    return "\n".join(z) + "\n", set(main) | set(side), liste_hash(main, side)


# ---------- Claude-Aufruf ----------
def aufrufen(auftrag: str, timeout: int = ZEIT) -> str:
    """Claude Code CLI im Druckmodus; Prompt ueber stdin, shell=False, leerer Temp-Ordner als Arbeitsordner.
    -> Antworttext (result). Fehler: 503 claude fehlt, 504 Zeitlimit, 502 Aufruf fehlgeschlagen."""
    exe = shutil.which("claude", path=UMGEBUNG.get("PATH"))
    if not exe:
        raise Fehler(
            503,
            "Claude Code (claude) ist auf diesem PC nicht installiert oder nicht im PATH.",
            "Claude Code (claude) is not installed on this PC or not in PATH.",
            "claude_fehlt",
        )
    with tempfile.TemporaryDirectory(prefix="dm-spielweise-") as leer:  # Agent sieht keine Projektdateien
        try:
            p = subprocess.run(  # noqa: S603 - feste Argumente, Prompt nur ueber stdin
                [exe, *FLAGS],
                input=auftrag,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                cwd=leer,
                env=UMGEBUNG,
                shell=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            raise Fehler(
                504,
                f"Claude hat nicht innerhalb von {timeout} s geantwortet. Nichts gespeichert.",
                f"Claude did not answer within {timeout} s. Nothing saved.",
                "zeitlimit",
            ) from None
        except OSError:
            raise Fehler(
                503,
                "Claude Code (claude) lässt sich nicht starten.",
                "Claude Code (claude) cannot be started.",
                "claude_start",
            ) from None
    out = None
    for kandidat in [p.stdout or ""] + (p.stdout or "").splitlines()[::-1]:
        try:
            out = json.loads(kandidat)
            break
        except ValueError:
            continue
    if p.returncode != 0 or not isinstance(out, dict) or out.get("is_error") or not isinstance(out.get("result"), str):
        grund = _text(out["result"], 160) if isinstance(out, dict) and isinstance(out.get("result"), str) else ""
        zusatz = f" ({grund})" if grund and isinstance(out, dict) and out.get("is_error") else ""
        raise Fehler(
            502,
            f"Claude-Aufruf fehlgeschlagen (Code {p.returncode}){zusatz}. Ist Claude Code angemeldet? Nichts gespeichert.",
            f"Claude call failed (code {p.returncode}){zusatz}. Is Claude Code signed in? Nothing saved.",
            "aufruf",
        )
    return out["result"]


def erzeugen(did: str, modus: str) -> tuple[dict, str]:
    """Prompt bauen, Claude fragen, Antwort pruefen -> (Felder, Listen-Hash). Speichert nichts. Fehler als Fehler."""
    auftrag, karten, h = prompt(did, modus)
    text = aufrufen(auftrag)
    try:
        return pruefen(json_aus(text), karten), h
    except ValueError:
        raise Fehler(*UNGUELTIG) from None


if __name__ == "__main__":
    assert _text("a\x00b\u202ec  d", 600) == "a b c d"  # noqa: S101
    assert len(_text("wort " * 200, 600)) <= 600  # noqa: S101
    assert json_aus('Hier:\n```json\n{"a": 1}\n```') == {"a": 1}  # noqa: S101
    assert liste_hash({"B": 1, "A": 2}, {}) == liste_hash({"A": 2, "B": 1}, {})  # noqa: S101
    print("selbsttest ok", VERSION)
