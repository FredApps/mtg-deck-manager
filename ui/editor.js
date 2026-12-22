/* editor.js 2.0.0: Namensfelder (Farbe, Stufe, Strategie, Thema, Budget; Vorschau gegen /api/deckname) und Entwurf im Deck-Editor.
   Name fields (colour, level, strategy, theme, budget; live preview via /api/deckname) and draft recovery in the deck editor.
   Nutzt nur window.DM und window.DMEditor; stellt window.DMNamen bereit (fuer neudeck.js). Fremdtext nur per textContent (DM.h). */
(function () {
  "use strict";
  const E = window.DMEditor,
    DM = window.DM;
  if (!E || !DM) return;
  const $ = (id) => document.getElementById(id),
    h = DM.h;
  // Reihenfolge wie decknamen.FARBNAMEN (32 Eintraege); "C" = farblos (Server: farben "")
  const FARBEN = [
    ["C", "Colorless"],
    ["W", "Mono-White"],
    ["U", "Mono-Blue"],
    ["B", "Mono-Black"],
    ["R", "Mono-Red"],
    ["G", "Mono-Green"],
    ["WU", "Azorius"],
    ["UB", "Dimir"],
    ["BR", "Rakdos"],
    ["RG", "Gruul"],
    ["WG", "Selesnya"],
    ["WB", "Orzhov"],
    ["UR", "Izzet"],
    ["BG", "Golgari"],
    ["WR", "Boros"],
    ["UG", "Simic"],
    ["WUG", "Bant"],
    ["WUB", "Esper"],
    ["UBR", "Grixis"],
    ["BRG", "Jund"],
    ["WRG", "Naya"],
    ["WBG", "Abzan"],
    ["WUR", "Jeskai"],
    ["UBG", "Sultai"],
    ["WBR", "Mardu"],
    ["URG", "Temur"],
    ["WUBR", "4-Color"],
    ["WUBG", "4-Color"],
    ["WURG", "4-Color"],
    ["WBRG", "4-Color"],
    ["UBRG", "4-Color"],
    ["WUBRG", "5-Color"],
  ];
  // wie decknamen.STRATEGIEN / STUFEN
  const STRATEGIEN = ["Aggro", "Tempo", "Midrange", "Control", "Combo", "Ramp"];
  const STUFEN = {
    B: {
      1: { de: "Exhibition: Thema vor Stärke, sehr gemütlich.", en: "Exhibition: theme over power, very casual." },
      2: { de: "Core: wie ein aktuelles Precon.", en: "Core: like a modern precon." },
      3: { de: "Upgraded: verbessert, bis 3 Game Changers.", en: "Upgraded: improved, up to 3 Game Changers." },
      4: { de: "Optimized: stark und schnell, ohne Grenzen.", en: "Optimized: strong and fast, no limits." },
      5: { de: "cEDH: Turnier-Commander, maximal optimiert.", en: "cEDH: competitive Commander, fully optimised." },
    },
    P: {
      1: { de: "Casual: Spaßdeck, ohne Anspruch.", en: "Casual: fun deck, no ambitions." },
      2: {
        de: "Einsteiger: fertige Liste oder Budget, wenige Rares.",
        en: "Starter: ready-made or budget list, few rares.",
      },
      3: { de: "Solide: verbessert, aber kein Meta-Deck.", en: "Solid: improved, but not a meta deck." },
      4: { de: "Meta: konkurrenzfähig, Tier 2.", en: "Meta: competitive, tier 2." },
      5: { de: "Top-Meta: Tier 1, Ranglisten-Spitze.", en: "Top meta: tier 1, top of the ladder." },
    },
  };
  const S = {
    de: {
      farb: "Farben",
      stufe: "Stufe",
      strat: "Strategie",
      thema: "Thema (optional)",
      bud: "Budget",
      auto: "Auto",
      keine: "keine",
      vergeben: "Name ist schon vergeben.",
      fix: (n) => "Thema + " + n,
      entwurf: "Ungespeicherter Entwurf gefunden.",
      wieder: "Wiederherstellen",
      weg: "Verwerfen",
      id: "Wird gespeichert als",
    },
    en: {
      farb: "Colours",
      stufe: "Level",
      strat: "Strategy",
      thema: "Theme (optional)",
      bud: "Budget",
      auto: "Auto",
      keine: "none",
      vergeben: "Name already exists.",
      fix: (n) => "Theme + " + n,
      entwurf: "Unsaved draft found.",
      wieder: "Restore",
      weg: "Discard",
      id: "Will be saved as",
    },
  };
  const s = () => S[DM.lang()];
  const buchstabe = () => (E.fmt() === "Commander" ? "B" : "P");
  const kurz = (t) => t.split(":")[0];
  // Chip als Radio-Knopf; v steht in data-v. Gemeinsam mit neudeck.js.
  const chip = (label, sub, title, v, on, click) =>
    h(
      "button",
      {
        type: "button",
        class: "chip",
        role: "radio",
        "aria-checked": on ? "true" : "false",
        "data-v": String(v),
        title,
        onclick: click,
      },
      h("span", null, label),
      sub ? h("span", { class: "cs" }, sub) : null,
    );
  window.DMNamen = Object.freeze({ FARBEN, STRATEGIEN, STUFEN, chip, kurz });

  let touched = false,
    seq = 0,
    timer = 0,
    dtimer = 0,
    base = "",
    autoName = "",
    stufe = 0,
    strat = "";

  const touch = (v) => {
    touched = v;
    $("eName").dataset.touched = v ? "1" : "0";
  };
  const markieren = () => {
    for (const [host, wert] of [
      ["eStufe", String(stufe)],
      ["eStrat", strat],
    ])
      for (const b of $(host).children) b.setAttribute("aria-checked", b.dataset.v === wert ? "true" : "false");
    $("eStufeTxt").textContent = stufe ? STUFEN[buchstabe()][stufe][DM.lang()] : "";
  };
  const bauenChips = () => {
    const L = buchstabe(),
      t = s();
    $("eStufe").replaceChildren(
      chip("–", t.keine, t.keine, 0, !stufe, () => waehle(0)),
      ...[1, 2, 3, 4, 5].map((n) =>
        chip(L + n, kurz(STUFEN[L][n][DM.lang()]), STUFEN[L][n][DM.lang()], n, stufe === n, () => waehle(n)),
      ),
    );
    if (!$("eStrat").children.length)
      $("eStrat").append(
        ...STRATEGIEN.map((x) =>
          chip(x, "", x, x, strat === x, () => {
            strat = x;
            markieren();
            ber();
          }),
        ),
      );
    markieren();
  };
  const waehle = (n) => {
    stufe = n;
    markieren();
    ber();
  };
  const beschriften = () => {
    const t = s();
    $("eLFarb").textContent = t.farb;
    $("eLStufe").textContent = t.stufe;
    $("eLStrat").textContent = t.strat;
    $("eLThema").textContent = t.thema;
    $("eLBud").textContent = t.bud;
    autoOpt();
    fixText();
    bauenChips();
  };
  const autoOpt = () => {
    const o = $("eFarb").options[0];
    if (o) o.textContent = s().auto + (autoName ? " (" + autoName + ")" : "");
  };
  const bauen = () => {
    const f = $("eFarb");
    if (f.options.length) return;
    f.append(
      h("option", { value: "" }, "Auto"),
      ...FARBEN.map(([k, n]) => h("option", { value: k }, k === "C" ? n : n + " (" + k + ")")),
    );
  };
  const felder = () => {
    const a = E.offen(),
      f = $("eFarb").value;
    const b = {
      modus: E.modus(),
      format: E.fmt(),
      thema: $("eThema").value.trim(),
      strategie: strat,
      budget: $("eBud").checked,
      text: E.text().slice(0, 20000),
    };
    if (f) b.farben = f === "C" ? "" : f;
    if (stufe) b.stufe = stufe;
    if (a) b.alt = a;
    return b;
  };
  // "Thema + n": haengt eine Zahl an; endet das Thema schon auf eine, wird sie erhoeht (Klick statt Tippen bei Namenskollision)
  const naechste = () => {
    const m = /^(.*?)\s*(\d{1,2})$/.exec($("eThema").value.trim());
    return m && m[1] ? { b: m[1], n: +m[2] + 1 } : { b: $("eThema").value.trim(), n: 2 };
  };
  const fixText = () => ($("eFix").textContent = s().fix(naechste().n));
  const fixKlick = () => {
    const { b, n } = naechste(),
      z = " " + n;
    $("eThema").value = (b.slice(0, 30 - z.length).trim() + z).trim();
    fixText();
    ber();
    plan(true);
  };
  // Antwort von /api/deckname in die Vorschau; fehlt id (z. B. Test-Mock), bleibt alles wie es ist
  const setzen = (j) => {
    const nm = $("eName"),
      st = $("eNst"),
      a = E.offen();
    if (j && typeof j.farbname === "string" && !$("eFarb").value && j.farbname !== autoName) {
      autoName = j.farbname;
      autoOpt();
    }
    if (!j || typeof j.id !== "string" || !j.id) return;
    nm.value = j.id;
    nm.dataset.id = j.id;
    const f = Array.isArray(j.fehler) ? j.fehler : [],
      belegt = j.frei === false && j.ok !== false && j.id !== a;
    nm.dataset.ok = j.ok === false || belegt ? "0" : "1";
    st.textContent = f.length ? f.map((x) => DM.t(x)).join(" ") : belegt ? s().vergeben : s().id + " " + j.id;
    st.classList.toggle("bad", !!f.length || belegt);
    $("eFix").hidden = !belegt;
    if (belegt) fixText();
  };
  // Vorschau entprellt 300 ms; ein altes, unberuehrtes Deck behaelt seinen Namen
  const plan = (sofort) => {
    clearTimeout(timer);
    timer = setTimeout(vorschau, sofort ? 0 : 300);
  };
  const vorschau = async () => {
    const n = ++seq,
      a = E.offen();
    if (a && !touched) {
      $("eName").value = $("eName").dataset.id = a;
      $("eName").dataset.ok = "1";
      $("eNst").textContent = "";
      $("eFix").hidden = true;
      return;
    }
    let j;
    try {
      j = await DM.api.post("/api/deckname", felder());
    } catch {
      return;
    }
    if (n === seq) setzen(j);
  };
  // Entwurf in localStorage, Schluessel je Modus und Deck
  const key = () => "entwurf:" + E.modus() + ":" + (E.offen() || "neu");
  const speichern = () => {
    try {
      if (E.text() === base && !touched) localStorage.removeItem(key());
      else
        localStorage.setItem(
          key(),
          JSON.stringify({
            text: E.text(),
            fmt: E.fmt(),
            thema: $("eThema").value,
            strat,
            stufe,
            farb: $("eFarb").value,
            bud: $("eBud").checked,
            touched,
          }),
        );
    } catch {
      /* Speicher voll oder gesperrt: kein Entwurf, kein Fehler */
    }
  };
  const ber = () => {
    touch(true);
    plan();
    clearTimeout(dtimer);
    dtimer = setTimeout(speichern, 600);
  };
  const hatFarbe = (v) => [...$("eFarb").options].some((o) => o.value === v);
  const stufeVon = (x) => {
    const m = /^[BPbp]?([1-5])$/.exec(String(x ?? ""));
    return m ? +m[1] : 0;
  };
  const stratVon = (x) => STRATEGIEN.find((y) => typeof x === "string" && y.toLowerCase() === x.toLowerCase()) || "";
  // Felder setzen, ohne zu melden (Entwurf, altes Deck, setName)
  const setzeFelder = (d) => {
    if ("farb" in d) $("eFarb").value = hatFarbe(d.farb) ? d.farb : "";
    if ("thema" in d)
      $("eThema").value = String(d.thema || "")
        .replace(/-/g, " ")
        .slice(0, 30);
    if ("strat" in d) strat = stratVon(d.strat);
    if ("stufe" in d) stufe = stufeVon(d.stufe);
    if ("bud" in d) $("eBud").checked = !!d.bud;
    bauenChips();
    fixText();
  };
  const wieder = (d) => {
    E.setText(d.text);
    if ([...$("eFmt").options].some((o) => o.value === d.fmt)) $("eFmt").value = d.fmt;
    setzeFelder(d);
    $("eFmt").dispatchEvent(new Event("change", { bubbles: true }));
    touch(!!d.touched);
    plan(true);
    // neues Deck: neudeck.js oeffnet Schritt 2, sonst bliebe der Text hinter Schritt 1
    if (!E.offen()) $("eStart").dispatchEvent(new CustomEvent("entwurf", { detail: d }));
  };
  const angebot = () => {
    const box = $("eOffer");
    box.replaceChildren();
    box.hidden = true;
    let d = null;
    try {
      d = JSON.parse(localStorage.getItem(key()) || "null");
    } catch {
      /* kaputter Eintrag: ignorieren */
    }
    if (!d || typeof d.text !== "string" || (d.text === base && !d.touched)) return;
    const zu = () => (box.hidden = true);
    box.hidden = false;
    box.append(
      h("span", null, s().entwurf),
      h("button", { type: "button", class: "lang", onclick: () => (wieder(d), zu()) }, s().wieder),
      h(
        "button",
        {
          type: "button",
          class: "lang",
          onclick: () => {
            try {
              localStorage.removeItem(key());
            } catch {
              /* egal */
            }
            zu();
          },
        },
        s().weg,
      ),
    );
  };
  const oeffnen = async () => {
    const a = E.offen();
    base = E.text();
    touch(false);
    autoName = "";
    setzeFelder({ farb: "", thema: "", strat: "", stufe: 0, bud: false });
    $("eNst").textContent = "";
    $("eFix").hidden = true;
    $("eName").dataset.id = a || "";
    $("eName").dataset.ok = "1";
    beschriften();
    angebot();
    if (!a) return;
    // altes Deck: Felder aus der Zerlegung des Namens vorbelegen (Antwort mit alt)
    let j;
    try {
      j = await DM.api.post("/api/deckname", {
        modus: E.modus(),
        format: E.fmt(),
        thema: "",
        strategie: "",
        budget: false,
        alt: a,
        text: E.text().slice(0, 20000),
      });
    } catch {
      return;
    }
    const z = j && j.zerlegt;
    if (!z || E.offen() !== a || touched) return;
    setzeFelder({
      farb: z.farben_alt === "" ? "C" : z.farben_alt || "",
      thema: z.thema,
      strat: z.strategie,
      stufe: z.stufe,
      bud: z.budget,
    });
  };

  bauen();
  beschriften();
  E.on("open", oeffnen);
  E.on("close", () => {
    clearTimeout(dtimer);
    clearTimeout(timer);
    seq++;
    try {
      localStorage.removeItem(key());
    } catch {
      /* egal */
    }
    $("eOffer").hidden = true;
  });
  E.on("saved", (gesendet) => {
    clearTimeout(dtimer);
    base = gesendet;
    touch(false);
    try {
      localStorage.removeItem(key());
    } catch {
      /* egal */
    }
  });
  E.on("text", () => {
    if (!E.offen() || touched) plan();
    clearTimeout(dtimer);
    dtimer = setTimeout(speichern, 600);
  });
  // DMEditor.setName(...) aus neudeck.js: Felder setzen, Vorschau sofort
  E.on("name", (n) => {
    if (!n || typeof n !== "object") return;
    setzeFelder({
      farb: n.farben === "" ? "C" : n.farben,
      thema: n.thema,
      strat: n.strategie,
      stufe: n.stufe,
      bud: n.budget,
    });
    ber();
    plan(true);
  });
  E.on("fmt", bauenChips);
  ["eFmt", "eFarb", "eBud"].forEach((id) => $(id).addEventListener("change", ber));
  $("eThema").addEventListener("input", () => {
    fixText();
    ber();
  });
  $("eFix").addEventListener("click", fixKlick);
  DM.on("lang", beschriften);
  DM.on("modus", beschriften);
})();
