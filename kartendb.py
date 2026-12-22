"""Card database per format: all legal, unbanned non-token cards with lowest rarity (v0.6.0; no Alchemy rebalanced in Standard/Explorer; allowedTitleIds count).
DE: Liest Arena-DB + Formatblock (GetFormats) aus Player.log + out\\mtga_collection.json (nur Besitzzahlen je Kartenname).
    Schreibt out\\karten_<Format>.json und out\\kandidaten_<Format>.txt. Log: logs\\kartendb.log (ohne Account-/Besitzdetails).
EN: Reads Arena DB + format block (GetFormats) from Player.log + out\\mtga_collection.json (owned counts per card name only).
    Writes out\\karten_<format>.json and out\\kandidaten_<format>.txt. Log: logs\\kartendb.log (no account/ownership details).
Usage: python -I kartendb.py [Format ...]   (default: Standard Historic)
"""
import datetime, json, os, re, sqlite3, sys

VERSION = "0.6.0"  # 0.6.0: ident, legendaer; 0.5.0: Brawl (= HistoricBrawl); 0.4.0: allowedTitleIds
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I nimmt den Skriptordner nicht auf
import mtga_export  # noqa: E402

LOG = os.path.join(mtga_export.ARENA_LOG_DIR, "Player.log")
LOG_PREV = os.path.join(mtga_export.ARENA_LOG_DIR, "Player-prev.log")
MSG = {
    "de": "Kein Formatblock (GetFormats) in der Arena-Log. Arena starten, kurz Decks oeffnen, dann erneut ausfuehren.",
    "en": "No format block (GetFormats) in the Arena log. Start Arena, open Decks briefly, then run again.",
}
MSG_DB = {
    "de": "Arena-Kartendatenbank nicht gefunden.",
    "en": "Arena card database not found.",
}
TYPES = {1: "Art", 2: "Cre", 3: "Ench", 4: "Inst", 5: "Land", 8: "Planes", 10: "Sorc"}
COLORS = {1: "W", 2: "U", 3: "B", 4: "R", 5: "G"}
RAR = {1: "land", 2: "common", 3: "uncommon", 4: "rare", 5: "mythic"}


def besitz(own, nm):
    """Sammlung fuehrt Namen ohne "A-", die Arena-DB mit (Rebalanced)."""
    return own.get(nm) or own.get(nm.removeprefix("A-"), 0)


# App-Name -> Arena-Name: Arena-"Brawl" ist Standard-Brawl (60), das 100-Karten-Format heisst dort "HistoricBrawl"
ARENA_NAME = {"Brawl": "HistoricBrawl"}
OHNE_REBALANCED = {"Standard", "Explorer"}  # Alchemy-Rebalanced ("A-") ist dort nicht legal


def zulaessig(fmt, rebalanced):
    """Rebalanced-Drucke tragen den Set-Code des Originals; legalSets allein reicht nicht."""
    return not (rebalanced and fmt in OHNE_REBALANCED)


def im_format(code, title, regel):
    """Druck legal: Set in legalSets oder Titel in allowedTitleIds, und Titel nicht gebannt. regel = (sets, banned, allowed)."""
    sets, banned, allowed = regel
    return ((code or "") in sets or title in allowed) and title not in banned


def log(msg):
    os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
    with open(os.path.join(HERE, "logs", "kartendb.log"), "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} v{VERSION} {msg}\n")


def db_pfad():
    db = mtga_export.db_pfad()
    if not db:
        raise SystemExit(f"{MSG_DB['de']} / {MSG_DB['en']}")
    return db


def formats():
    """-> (Formate, Logdatei); nur der GetFormats-JSON wird gelesen, sonst nichts aus der Log. Fehlt er in Player.log, gilt Player-prev.log."""
    for pfad in (LOG, LOG_PREV):
        if not os.path.exists(pfad):
            continue
        with open(pfad, encoding="utf-8", errors="replace") as f:
            t = f.read()
        i = t.find("<== GetFormats")
        if i < 0:
            continue
        o, _ = json.JSONDecoder().raw_decode(t[t.find("{", i):])
        # allowedTitleIds: Karten, die unabhaengig vom Set legal sind (Explorer: Reprints z. B. aus KLR, FCA, SLD)
        return {f["name"]: (set(f.get("legalSets", [])), set(f.get("bannedTitleIds", [])), set(f.get("allowedTitleIds", [])))
                for f in o["Formats"]}, pfad
    log("no GetFormats block")
    raise SystemExit(f"{MSG['de']} / {MSG['en']}")


SQL_KARTEN = ("select TitleId,ExpansionCode,CollectorNumber,Types,Colors,OldSchoolManaText,Rarity,AbilityIds,"
              "Power,Toughness,IsRebalanced,%s from Cards where IsToken=0")
SPALTEN_MIT = "ColorIdentity,Supertypes"
SPALTEN_OHNE = "'',''"  # alte DB ohne die Spalten: leere Werte, deckbau.ident() naehert dann


def lese_karten(con):
    """-> (Zeilen, hat_ident). ColorIdentity/Supertypes nur, wenn pragma table_info sie meldet (nicht geraten)."""
    spalten = {c[1] for c in con.execute("pragma table_info(Cards)")}
    hat_ident = {"ColorIdentity", "Supertypes"} <= spalten
    sql = SQL_KARTEN % (SPALTEN_MIT if hat_ident else SPALTEN_OHNE)  # noqa: S608 - nur feste Konstanten
    return con.execute(sql).fetchall(), hat_ident


def main():
    names = sys.argv[1:] or ["Standard", "Historic"]
    fm, quelle = formats()
    datum = datetime.date.fromtimestamp(os.path.getmtime(quelle)).isoformat()
    own = {}
    for c in json.load(open(os.path.join(HERE, "out", "mtga_collection.json"), encoding="utf-8"))["cards"]:
        own[c["name"]] = own.get(c["name"], 0) + c["count"]
    con = sqlite3.connect("file:" + db_pfad().replace("\\", "/") + "?mode=ro", uri=True)
    loc = {l: t for l, f, t in con.execute("select LocId,Formatted,Loc from Localizations_enUS order by Formatted desc")}
    ab = {i: loc.get(t, "") for i, t in con.execute("select Id,TextId from Abilities")}
    cards, hat_ident = lese_karten(con)
    for name in names:
        arena = ARENA_NAME.get(name, name)
        if arena not in fm:
            log("format not found: " + name)
            raise SystemExit("format not found: " + name)
        regel = fm[arena]
        best, alle_sets = {}, {}
        for title, code, num, typ, cols, cost, rar, abil, pw, tg, reb, ci, sup in cards:
            if not im_format(code, title, regel) or not zulaessig(name, reb):
                continue
            nm = loc.get(title, "")
            if not nm or rar not in RAR:
                continue
            alle_sets.setdefault(nm, set()).add(code)  # fuer die Rotations-Warnung: alle legalen Drucke
            key = (rar, 0 if besitz(own, nm) else 1)  # lower rarity first, then owned print
            if nm not in best or key < best[nm][0]:
                best[nm] = (key, (code or "").lower(), num, typ, cols, cost, rar, abil, pw, tg, ci, sup)
        res, lines = {}, []
        for nm, (_, code, num, typ, cols, cost, rar, abil, pw, tg, ci, sup) in sorted(best.items()):
            n = besitz(own, nm)
            ts = "/".join(TYPES.get(int(x), x) for x in (typ or "").split(",") if x)
            cl = "".join(COLORS.get(int(x), "?") for x in (cols or "").split(",") if x) or "-"
            txt = " | ".join(ab.get(int(a.split(":")[0]), "") for a in (abil or "").split(",") if a)
            txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", txt)).replace("CARDNAME", nm)
            txt = re.sub(r"\{o(\w+)\}", r"{\1}", txt)
            c = re.sub(r"o(\([^)]*\)|\w)", r"\1", cost or "")  # o2oRo(U/R) -> 2R(U/R)
            res[nm] = {"seltenheit": RAR[rar], "set": code, "nr": num, "besitz": n,
                       "kosten": c, "typ": ts, "pt": f"{pw}/{tg}" if pw or tg else "", "text": txt,
                       "farbe": cl if cl != "-" else "", "sets": sorted(alle_sets[nm])}
            if hat_ident:  # Farbidentitaet (WUBRG-Reihenfolge) und Legendary aus der Arena-DB
                ids = {COLORS.get(int(x)) for x in (ci or "").split(",") if x}
                res[nm]["ident"] = "".join(f for f in "WUBRG" if f in ids)
                res[nm]["legendaer"] = "2" in (sup or "").split(",")
            txt = txt[:220]  # kandidaten.txt bleibt kurz
            lines.append(f"1x {nm} [{c}] {ts} {cl} {pw}/{tg} R{rar} :: {txt} besitz {n}".replace(" /", ""))
        out = os.path.join(HERE, "out")
        ziel = os.path.join(out, f"karten_{name}.json")
        with open(ziel + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"format": name, "log_datum": datum, "karten": res}, f, ensure_ascii=False)
        os.replace(ziel + ".tmp", ziel)
        ziel = os.path.join(out, f"kandidaten_{name}.txt")
        with open(ziel + ".tmp", "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        os.replace(ziel + ".tmp", ziel)
        log(f"{name}: {len(res)} cards, log date {datum}")
        print(f"{name}: {len(res)} cards, log date {datum}")


if __name__ == "__main__":
    main()
