"""Forge 1.3.0: Deck nach Forge exportieren und KI-Testspiele gegen Meta-Decks laufen lassen.
DE: Forge (freie MTG-Engine) liegt in FORGE_DIR (Umgebungsvariable MTG_FORGE_DIR, sonst forge\\ im Projektordner). Ohne
    Forge (z. B. auf go) ist alles aus. Decks werden als DM-*.dck in den Forge-Deckordner geschrieben (Praefix trennt
    von eigenen Forge-Decks), simulieren() startet je Gegner Forge ohne Fenster (Liste, keine Shell) in einem Hintergrund-
    Thread (einer gleichzeitig) und legt den Endstand nach out\\forge_sim.json. Routen: GET /api/forge/status,
    POST /api/forge/export, POST /api/forge/sim. Log nur Anzahlen und Laufzeiten.
EN: Exports a deck to Forge and runs AI test games against meta decks (background thread, one run at a time).
    1.3.0: works with a stock Forge: deck folder from forge.profile.properties, else %APPDATA%\\Forge; Java 17+ from
    JAVA_HOME or PATH. An own forge-sim.cmd in the Forge folder still wins.
    Forge AI plays Forge AI: shows tendencies, not your own play. Without Forge everything is off.
Aufruf / usage: python -I forge.py  (Selbsttest)  |  import forge; forge.simulieren("arena", deck_id, None, 10)
"""

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import deckbau
import ergebnisse

VERSION = "1.3.0"  # 1.3.0: normale Forge-Installation; 1.2.0: Ordner brawl/commander; 1.1.0: [Commander]
HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "forge_sim.json"
META = HERE / "decks" / "meta"
MODI = ("arena", "papier")
MAX_GEGNER = 10
MAX_PARTIEN = 50
KOMMANDEUR = ("Brawl", "Commander")  # Formate mit Kommandozone: .dck mit [Commander]
ORDNER = {"Brawl": "brawl", "Commander": "commander"}
log = logging.getLogger("forge")
_LOCK = threading.Lock()  # schuetzt _STATE und OUT
_STATE = {"laeuft": False, "fertig": 0, "gesamt": 0}
_ERGEBNIS = re.compile(r"Match Result: Ai\(1\)-.*?: (\d+) Ai\(2\)-.*?: (\d+)")
_UNBEKANNT = re.compile(r'An unsupported card was requested: "([^"\r\n]{1,80})"')
_ZUEGE = re.compile(r"Game Outcome: Turn (\d+)")


def forge_dir() -> Path:
    return Path(os.environ.get("MTG_FORGE_DIR") or HERE / "forge")


def _jar() -> Path | None:
    return max(forge_dir().glob("forge-gui-desktop*.jar"), key=lambda p: p.stat().st_mtime, default=None)


def _sim_cmd() -> list[str] | None:
    """Befehl fuer die Simulation: eigene forge-sim.cmd, sonst Java aus JAVA_HOME oder PATH; None ohne beides."""
    eigen = forge_dir() / "forge-sim.cmd"
    if eigen.is_file():
        return [str(eigen)]
    java = Path(os.environ.get("JAVA_HOME") or "") / "bin" / "java.exe"
    java = str(java) if os.environ.get("JAVA_HOME") and java.is_file() else shutil.which("java")
    jar = _jar()
    if not java or not jar:
        return None
    # Schalter wie in Forges eigener forge.cmd, dazu headless
    schalter = ["-Xmx4096m", "-Djava.awt.headless=true", "-Dio.netty.tryReflectionSetAccessible=true"]
    return [java, *schalter, "-Dfile.encoding=UTF-8", "-jar", jar.name, "sim"]


def _profil() -> dict:
    """forge.profile.properties (Java-Properties: Backslash maskiert) -> {Schluessel: Wert}; fehlt sie, leer."""
    try:  # latin-1 wie Java Properties.load, sonst andere Ordner bei Umlauten
        zeilen = (forge_dir() / "forge.profile.properties").read_text(encoding="latin-1").splitlines()
    except OSError:
        return {}
    paare = (z.split("=", 1) for z in zeilen if "=" in z and not z.lstrip().startswith(("#", "!")))
    return {k.strip(): re.sub(r"\\(.)", r"\1", v).strip() for k, v in paare}


def _deckordner(fmt: str = "") -> Path:
    """Forge trennt die Deckordner nach Spielart: Kommandeur-Decks liegen in brawl bzw. commander."""
    p = _profil()  # Reihenfolge und Standard wie ForgeProfileProperties.java; relative Pfade gelten ab dem Forge-Ordner
    nutzer = p.get("userDir") or Path(os.environ.get("APPDATA") or Path.home() / ".forge") / "Forge"
    decks = forge_dir() / (p.get("decksDir") or Path(nutzer) / "decks")
    if fmt not in ORDNER and p.get("decksConstructedDir"):
        return forge_dir() / p["decksConstructedDir"]
    return decks / ORDNER.get(fmt, "constructed")


def installiert() -> bool:
    return _jar() is not None and os.name == "nt"


def _fehler(de: str, en: str) -> dict:
    return {"fehler": {"de": de, "en": en}}


def dck(name: str, main: dict, side: dict, kommandeur: bool = False) -> str:
    """Deck als .dck-Text; Namen unveraendert (auch 'A // B'). Kommandeur-Deck: side = [Commander], kein Sideboard."""
    zeilen = ["[metadata]", f"Name={name}"]
    if kommandeur:
        zeilen += ["[Commander]"] + [f"{n} {k}" for k, n in side.items()]
        side = {}
    zeilen += ["[Main]"] + [f"{n} {k}" for k, n in main.items()]
    if side:
        zeilen += ["[Sideboard]"] + [f"{n} {k}" for k, n in side.items()]
    return "\n".join(zeilen) + "\n"


def forge_name(modus: str, deck_id: str) -> str:
    return f"DM-{deck_id}" if modus == "arena" else f"DMp-{deck_id}"


def _meta_ids() -> list[str]:
    return sorted(p.stem for p in META.glob("*.txt") if ergebnisse.DECK_RE.fullmatch(p.stem))


def gegner_liste() -> list[dict]:
    """Meta-Decks als Gegner (Annahme: im Papier-Modus dieselben Standard-Meta-Decks)."""
    return [{"id": i, "name": i.removeprefix("Standard-Meta-").replace("-", " ")} for i in _meta_ids()]


def _lesen(pfad: Path) -> tuple[dict, dict, str]:
    """-> (main, side, Format); bei Brawl/Commander steht der Kommandeur in side."""
    fmt, main, side, _ = deckbau.parse(str(pfad))
    return main, side, fmt


def exportieren(modus: str, deck_id: str) -> str:
    """Schreibt DM-<id>.dck in den Forge-Deckordner und gibt den Namen (ohne .dck) zurueck."""
    if modus not in MODI or not ergebnisse.deck_ok(deck_id, modus):
        raise ValueError("deck")
    name = forge_name(modus, deck_id)
    _schreibe_dck(name, *_lesen(ergebnisse._ordner(modus) / f"{deck_id}.txt"))
    return name


def _schreibe_dck(name: str, main: dict, side: dict, fmt: str = "") -> None:
    ordner = _deckordner(fmt)
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / f"{name}.dck").write_text(dck(name, main, side, fmt in KOMMANDEUR), encoding="utf-8")


def parse_ausgabe(text: str) -> dict:
    """Forge-Ausgabe -> {s, n, zuege} oder {fehler}; Rauschen wird ignoriert."""
    if "Could not load deck" in text:
        return _fehler(
            "Deck in Forge nicht ladbar (unbekannte Karte?)", "Forge could not load the deck (unknown card?)"
        )
    treffer = _ERGEBNIS.findall(text)
    if not treffer:
        return _fehler("Kein Ergebnis von Forge", "No result from Forge")
    s, n = (int(x) for x in treffer[-1])
    zuege = [int(x) for x in _ZUEGE.findall(text)]
    r = {"s": s, "n": n, "zuege": round(sum(zuege) / len(zuege), 1) if zuege else None}
    fehlt = sorted(set(_UNBEKANNT.findall(text)))  # Forge laesst unbekannte Karten still weg
    if fehlt:
        r["fehlt"] = fehlt[:20]
    return r


def _lauf(a: str, b: str, partien: int) -> dict:
    cmd = [*(_sim_cmd() or ["java"]), "-d", a, b, "-n", str(partien), "-q"]
    try:
        p = subprocess.Popen(  # noqa: S603 - Liste, Namen nur aus geprueften IDs
            cmd,
            cwd=str(forge_dir()),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        return _fehler("Forge startet nicht", "Forge does not start")
    try:
        out, _ = p.communicate(timeout=120 + 10 * partien)
    except subprocess.TimeoutExpired:
        # run(timeout=) beendet nur cmd.exe; Java haelt die Pipe offen -> ganzen Prozessbaum beenden
        subprocess.run(  # noqa: S603
            [r"C:\Windows\System32\taskkill.exe", "/T", "/F", "/PID", str(p.pid)], capture_output=True, check=False
        )
        p.communicate()
        return _fehler("Forge-Lauf abgebrochen (Zeitlimit)", "Forge run stopped (time limit)")
    if p.returncode:
        return _fehler(
            f"Forge endete mit Code {p.returncode} (Java 17 oder neuer?)",
            f"Forge exited with code {p.returncode} (Java 17 or newer?)",
        )
    return parse_ausgabe(out.decode("utf-8", "replace"))


def _speichern(deck_id: str, modus: str, zeilen: list[dict]) -> None:
    """Neuester Lauf ersetzt den alten fuer dasselbe Paar; Schluessel = Modus:Deck."""
    key = f"{modus}:{deck_id}"
    with _LOCK:
        try:
            daten = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
        except (OSError, ValueError):
            daten = {}
        neu = {z["gegner"] for z in zeilen}
        daten[key] = [z for z in daten.get(key, []) if z.get("gegner") not in neu] + zeilen
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_name(OUT.name + ".tmp")
        tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(OUT)


def _ergebnisse(modus: str, deck_id: str) -> list:
    with _LOCK:
        try:
            return json.loads(OUT.read_text(encoding="utf-8")).get(f"{modus}:{deck_id}", []) if OUT.exists() else []
        except (OSError, ValueError, AttributeError):
            return []


def _arbeit(modus: str, deck_id: str, gegner: list[str], partien: int) -> None:
    t0 = time.time()
    zeilen = []
    try:
        eigen = exportieren(modus, deck_id)
        for g in gegner:
            name = f"DMmeta-{g}"
            _schreibe_dck(name, *_lesen(META / f"{g}.txt"))
            z = {"gegner": g, **_lauf(eigen, name, partien), "datum": time.strftime("%Y-%m-%d %H:%M")}
            zeilen.append(z)
            with _LOCK:
                _STATE["fertig"] += 1
        _speichern(deck_id, modus, zeilen)
    except Exception as e:  # noqa: BLE001 - Hintergrund-Thread darf nie still sterben
        log.error("Forge-Lauf fehlgeschlagen: %s", type(e).__name__)  # kein Traceback: Pfade enthalten Deck-IDs
    finally:
        with _LOCK:
            _STATE["laeuft"] = False
        log.info("forge: %d Gegner, %d Partien je Gegner, %.0f s", len(gegner), partien, time.time() - t0)


def simulieren(modus: str, deck_id: str, gegner_ids: list | None, partien: int, warten: bool = False) -> int:
    """Startet den Lauf; 202 gestartet, 409 laeuft schon, 400 ungueltig, 503 ohne Forge."""
    ids = _meta_ids()
    if gegner_ids is None:
        gegner_ids = ids[:MAX_GEGNER]
    if (
        modus not in MODI
        or not ergebnisse.deck_ok(deck_id, modus)
        or not isinstance(partien, int)
        or isinstance(partien, bool)
        or not 1 <= partien <= MAX_PARTIEN
        or not isinstance(gegner_ids, list)
        or not 1 <= len(gegner_ids) <= MAX_GEGNER
        or any(not isinstance(g, str) or g not in ids for g in gegner_ids)
    ):
        return 400
    try:  # Meta-Decks sind 60er-Decks: Kommandeur-Decks (Brawl/Commander) nicht simulieren
        if _lesen(ergebnisse._ordner(modus) / f"{deck_id}.txt")[2] in KOMMANDEUR:
            return 400
    except OSError:
        return 400
    if not installiert() or not _sim_cmd():
        return 503
    gegner = list(dict.fromkeys(gegner_ids))
    with _LOCK:
        if _STATE["laeuft"]:
            return 409
        _STATE.update(laeuft=True, fertig=0, gesamt=len(gegner))
    t = threading.Thread(target=_arbeit, args=(modus, deck_id, gegner, partien), daemon=True)
    t.start()
    if warten:
        t.join()
    return 202


def g_status(q):
    modus, deck = q.get("modus", "arena"), q.get("deck")
    if modus not in MODI or not ergebnisse.deck_ok(deck, modus):
        return 400, _fehler("Deck oder Modus ungültig.", "Invalid deck or mode.")
    with _LOCK:
        st = dict(_STATE)
    return 200, {
        "installiert": installiert(),
        "laeuft": st["laeuft"],
        "fortschritt": {"fertig": st["fertig"], "gesamt": st["gesamt"]},
        "ergebnisse": _ergebnisse(modus, deck),
        "gegner": gegner_liste(),
    }


def p_export(d):
    modus, deck = d.get("modus"), d.get("deck")
    if modus not in MODI or not ergebnisse.deck_ok(deck, modus):
        return 400, _fehler("Deck oder Modus ungültig.", "Invalid deck or mode.")
    if not installiert():
        return 503, _fehler("Forge ist nicht installiert.", "Forge is not installed.")
    try:
        return 200, {"ok": True, "datei": exportieren(modus, deck)}
    except OSError:
        return 503, _fehler("Deck nicht schreibbar.", "Deck not writable.")


def p_sim(d):
    code = simulieren(d.get("modus"), d.get("deck"), d.get("gegner"), d.get("partien"))
    if code == 202:
        return 202, {"ok": True}
    msg = {
        400: _fehler("Eingabe ungültig.", "Invalid input."),
        409: _fehler("Es läuft schon ein Forge-Test.", "A Forge test is already running."),
        503: _fehler("Forge oder Java 17+ nicht gefunden.", "Forge or Java 17+ not found."),
    }
    return code, msg[code]


GET = {"/api/forge/status": g_status}
POST = {"/api/forge/export": p_export, "/api/forge/sim": p_sim}


def selbsttest() -> None:
    t = dck("X", {"A // B": 4}, {"C": 2})
    assert t == "[metadata]\nName=X\n[Main]\n4 A // B\n[Sideboard]\n2 C\n", t  # noqa: S101
    t = dck("X", {"A": 1}, {"K": 1}, True)
    assert t == "[metadata]\nName=X\n[Commander]\n1 K\n[Main]\n1 A\n", t  # noqa: S101
    assert parse_ausgabe("Could not load deck - x, match cannot start")["fehler"]  # noqa: S101


if __name__ == "__main__":
    selbsttest()
    print("forge ok", VERSION)
