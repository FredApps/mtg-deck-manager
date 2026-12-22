"""notizen 1.0.0: eine Notiz je Deck als decks\\notizen\\<id>.md (Papier: decks\\papier\\notizen\\<id>.md), hoechstens 8000 Zeichen.
DE: Streng geprueft (ID, Steuerzeichen), atomar geschrieben. Der Notiztext kommt nie ins Log, nur ID und Laenge.
EN: One note per deck. ID and control characters checked strictly; atomic write. Note text is never logged.
"""

import logging
import re
import time
from pathlib import Path

import ergebnisse
from papierdecks import WINDOWS_GERAET

VERSION = "1.0.0"
MAX = 8000
STEUER = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")  # alles Unsichtbare ausser \n und \t (\r wird vorher zu \n)
log = logging.getLogger("notizen")


def pfad(did: str, modus: str) -> Path:
    """Dateipfad der Notiz; ValueError bei ungueltiger ID oder Modus (kein Pfadtrenner, kein .., kein Geraetename)."""
    ordner = ergebnisse._ordner(modus) if modus in ("arena", "papier") else None
    if ordner is None or not isinstance(did, str) or not ergebnisse.DECK_RE.fullmatch(did):
        raise ValueError("id")
    if WINDOWS_GERAET.fullmatch(did):
        raise ValueError("id")
    return ordner / "notizen" / f"{did}.md"


def _stand(p: Path) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(p.stat().st_mtime)) if p.is_file() else ""


def lesen(did: str, modus: str) -> dict:
    p = pfad(did, modus)
    if not p.is_file():
        return {"text": "", "stand": ""}
    return {"text": p.read_text(encoding="utf-8").replace("\r\n", "\n"), "stand": _stand(p)}


def schreiben(did: str, modus: str, text: str) -> dict:
    """Schreibt die Notiz; ValueError bei ungueltigem Text (kein str, > 8000 Zeichen, Steuerzeichen)."""
    p = pfad(did, modus)
    if not isinstance(text, str):
        raise ValueError("text")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > MAX:
        raise ValueError("laenge")
    if STEUER.search(text):
        raise ValueError("steuerzeichen")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(p)
    log.info("notiz gespeichert id=%s laenge=%d", did, len(text))
    return {"ok": True, "stand": _stand(p)}
