"""atomar 1.0.0: Dateien atomar schreiben, auch wenn unter Windows gerade eine andere Anfrage liest.
DE: Windows lehnt replace/lesen mit PermissionError ab, solange die Zieldatei offen ist bzw. gerade ersetzt wird:
    kurz warten und wiederholen. Jeder Schreiber nutzt eine eigene .tmp. Nur Standardbibliothek (keine Zirkelbezuege).
EN: Atomic writes that survive concurrent readers on Windows (retry on PermissionError); one .tmp per writer.
"""

import os
import threading
import time
from pathlib import Path

VERSION = "1.0.0"
VERSUCHE, PAUSE = 10, 0.05


def _geduldig(aktion):
    for _ in range(VERSUCHE - 1):
        try:
            return aktion()
        except PermissionError:
            time.sleep(PAUSE)
    return aktion()  # letzter Versuch: Fehler weiterreichen


def schreiben(ziel, daten: str | bytes, newline: str | None = None) -> None:
    ziel = Path(ziel)
    tmp = ziel.with_name(f"{ziel.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        if isinstance(daten, bytes):
            tmp.write_bytes(daten)
        else:
            tmp.write_text(daten, encoding="utf-8", newline=newline)
        _geduldig(lambda: os.replace(tmp, ziel))
    finally:
        tmp.unlink(missing_ok=True)  # nach Erfolg schon weg; sonst bleibt kein Rest liegen


def lesen(pfad) -> str:
    return _geduldig(lambda: Path(pfad).read_text(encoding="utf-8"))
