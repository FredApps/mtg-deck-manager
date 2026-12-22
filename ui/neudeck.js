/* neudeck.js 2.0.3: "Neues Deck" in zwei Schritten. Schritt 1: Format, Farben (Mana-Symbole), Stufe, Spielweise, Karten, dann "Deck erzeugen" oder eine Vorlage
   uebernehmen (GET /api/vorlagen, /api/vorlage; POST /api/deck/erzeugen, speichert nie). Schritt 2: Schritt 1 klappt zu einer Zeile zusammen, der Editor erscheint.
   "New deck" in two steps. Step 1 picks format, colours (mana symbols), level, playstyle, cards; then generate or take a template. Step 2 shows the editor.
   Braucht window.DM, DMEditor, DMNamen (editor.js). Fremdtext nur per textContent. */
(function () {
  "use strict";
  const E = window.DMEditor,
    DM = window.DM,
    N = window.DMNamen,
    host = document.getElementById("eStart");
  if (!E || !DM || !N || !host) return;
  const h = DM.h,
    ed = host.nextElementSibling, // das Editor-Formular (.ed): bei neuem Deck erst in Schritt 2 sichtbar
    fmtSel = document.getElementById("eFmt");
  const T = {
    de: {
      kopf: "Neues Deck",
      format: "Format",
      farbe: "Farben",
      stufe: "Stufe",
      strat: "Spielweise",
      wahl: "Karten",
      auto: "Auto",
      autoT: "Farben automatisch wählen",
      nehmen: "Übernehmen",
      aehnlich: "ähnlich",
      leer: "Leer starten",
      aendern: "Ändern",
      lade: "Lade …",
      nein: "Vorschläge nicht verfügbar.",
      keine: "Keine passenden Vorschläge.",
      ladefehler: "Der Vorschlag konnte nicht geladen werden.",
      cmd: "Commander-Listen gehören nach decks\\vorlagen\\.",
      vorl: "Passende Vorlagen",
      owned: "im Besitz",
      von: "von",
      missing: "fehlen",
      gen: "Deck erzeugen",
      genHint: "Nimmt die passendste Vorlage, sonst eine Rohfassung.",
      genCmd: "Für Commander gibt es Vorlagen, für Commander und Brawl keinen Generator.",
      genPap: "Der Generator rechnet nur mit Arena-Karten.",
      genLade: "Erzeuge …",
      genFehler: "Das Deck konnte nicht erzeugt werden.",
      zuVorlage: "aus Vorlage:",
      zuGen: "aus Rohfassung (kein Meta-Deck)",
      zuLeer: "leer gestartet",
      zuEntwurf: "aus Entwurf",
      verwerfen: "Vorhandenen Text im Editor verwerfen?",
      fehlt: "Fehlende Wildcards:",
      wahlO: "Nur meine",
      wahlW: "Mit Wildcards",
      wahlA: "Alle",
      wahlOT: "Nur Karten, die du besitzt (höchstens so viele Kopien wie vorhanden).",
      wahlWT: "Besitz zuerst; Fehlendes nur, solange deine Wildcards je Seltenheit reichen.",
      wahlAT: "Alles aus dem Kartenpool; fehlende Wildcards werden ausgewiesen.",
      keineWc: "Keine Wildcard-Zahlen vorhanden: es zählt nur dein Besitz (wie \"Nur meine\"). Wildcards im Reiter Wildcards eintragen.",
      stratStd: "Midrange",
      stratTip: "Ohne Wahl: Midrange",
      mana: { W: "Weiß", U: "Blau", B: "Schwarz", R: "Rot", G: "Grün" },
      sel: { common: "Common", uncommon: "Uncommon", rare: "Rare", mythic: "Mythic" },
      q: { meta: "Meta", eigen: "Eigen", archiv: "Archiv", vorlage: "Vorlage" },
    },
    en: {
      kopf: "New deck",
      format: "Format",
      farbe: "Colours",
      stufe: "Level",
      strat: "Playstyle",
      wahl: "Cards",
      auto: "Auto",
      autoT: "Pick the colours automatically",
      nehmen: "Use",
      aehnlich: "similar",
      leer: "Start empty",
      aendern: "Change",
      lade: "Loading …",
      nein: "Suggestions unavailable.",
      keine: "No matching suggestions.",
      ladefehler: "Could not load this suggestion.",
      cmd: "Put Commander lists in decks\\vorlagen\\.",
      vorl: "Matching templates",
      owned: "owned",
      von: "of",
      missing: "missing",
      gen: "Generate deck",
      genHint: "Uses the best matching template, else a raw draft.",
      genCmd: "Commander has templates; neither Commander nor Brawl has a generator.",
      genPap: "The generator only works with Arena cards.",
      genLade: "Generating …",
      genFehler: "Could not generate the deck.",
      zuVorlage: "from template:",
      zuGen: "from a raw draft (not a meta deck)",
      zuLeer: "started empty",
      zuEntwurf: "from draft",
      verwerfen: "Discard the existing text in the editor?",
      fehlt: "Missing wildcards:",
      wahlO: "Owned only",
      wahlW: "With wildcards",
      wahlA: "Any",
      wahlOT: "Only cards you own (at most as many copies as you have).",
      wahlWT: "Owned cards first; missing cards only while your wildcards per rarity suffice.",
      wahlAT: "Anything from the card pool; missing wildcards are reported.",
      keineWc: "No wildcard numbers available: only your owned cards count (like \"Owned only\"). Enter wildcards in the Wildcards tab.",
      stratStd: "Midrange",
      stratTip: "Without a choice: Midrange",
      mana: { W: "White", U: "Blue", B: "Black", R: "Red", G: "Green" },
      sel: { common: "common", uncommon: "uncommon", rare: "rare", mythic: "mythic" },
      q: { meta: "Meta", eigen: "Own", archiv: "Archive", vorlage: "Template" },
    },
  };
  const t = () => T[DM.lang()];
  const WUBRG = ["W", "U", "B", "R", "G"];
  const NAME = Object.fromEntries(N.FARBEN);
  const buch = () => (E.fmt() === "Commander" ? "B" : "P");
  let gewaehlt = new Set(), // gewaehlte Farben; leer = Auto
    stufe = 3,
    strat = "",
    wahl = "wildcards",
    seq = 0,
    zeilen = [],
    meldung = null,
    status = "",
    zu = false,
    zusammen = null; // {art: "vorlage"|"gen"|"leer", name} fuer die Zeile in Schritt 2

  const farbKey = () => WUBRG.filter((c) => gewaehlt.has(c)).join("") || "auto"; // WUBRG-Reihenfolge wie decknamen.FARBNAMEN

  // --- Aufbau ---
  const reihe = (nr, label, ...inhalt) => {
    const l = h("span", { class: "nvl" }, h("span", { class: "nvn", "aria-hidden": "true" }, nr), label);
    return { el: h("div", { class: "nvs" }, l, h("div", { class: "nvi" }, ...inhalt)), label: l.lastChild };
  };
  const gruppe = (cls, role) => h("div", { class: cls, role }); // role="radiogroup" bei Einfachwahl
  const selFmt = h("select", { id: "nvFmt", "aria-labelledby": "nvLF" });
  const manaBox = gruppe("nvmana", "group"),
    farbName = h("span", { class: "nvfn", "aria-live": "polite" }),
    autoKnopf = h("button", { type: "button", class: "lang nvauto", onclick: () => waehleFarbe(null) });
  const chS = gruppe("chips", "radiogroup"),
    chT = gruppe("chips", "radiogroup"),
    chW = gruppe("chips", "radiogroup"),
    stufeTxt = h("p", { class: "hint nvhint" });
  const rF = reihe("1", "", selFmt),
    rC = reihe("2", "", manaBox, farbName, autoKnopf),
    rS = reihe("3", "", chS, stufeTxt),
    rT = reihe("4", "", chT),
    rW = reihe("5", "", chW);
  rF.el.querySelector(".nvl").id = "nvLF";
  // Gruppen nach ihrer Zeile benennen (Screenreader sagt "Farben, Gruppe" statt nur "Gruppe")
  [[rC, manaBox, "nvLC"], [rS, chS, "nvLS"], [rT, chT, "nvLT"], [rW, chW, "nvLW"]].forEach(([r, g, id]) => {
    r.el.querySelector(".nvl").id = id;
    g.setAttribute("aria-labelledby", id);
  });
  rC.el.classList.add("nvfarb");
  const titel = h("span", { class: "nvt" }),
    leerKnopf = h("button", { type: "button", class: "nvleer", id: "nvLeer", onclick: () => einklappen("leer") });
  const genKnopf = h("button", { type: "button", class: "nvgo", id: "nvGen", onclick: () => erzeugen() }),
    genHint = h("span", { class: "hint", id: "nvGenH" }),
    genInfo = h("p", { id: "nvGenInfo", class: "hint", role: "status", hidden: true });
  const vorlKopf = h("p", { class: "nvvk" }),
    st = h("p", { id: "nvSt", role: "status" }),
    liste = h("div", { id: "nvList" });
  const vonTxt = h("span"),
    aendern = h("button", {
      type: "button",
      class: "lang",
      id: "nvAend",
      onclick: () => (!E.text().trim() || confirm(t().verwerfen)) && aufklappen(), // Text nur nach Rueckfrage verwerfen
    });
  const kopf = h("div", { class: "row nvk" }, titel, leerKnopf);
  const body = h(
    "div",
    { class: "nvb" },
    rF.el,
    rC.el,
    rS.el,
    rT.el,
    rW.el,
    h("div", { class: "nvact" }, genKnopf, genHint),
    vorlKopf,
    st,
    liste,
  );
  const vonZeile = h("p", { id: "nvVon", class: "hint", hidden: true }, vonTxt, aendern);
  host.append(h("div", { class: "nv" }, kopf, body, vonZeile, genInfo));

  // Pfeiltasten bewegen den Fokus innerhalb einer Gruppe; Leertaste/Eingabe schaltet (native Knoepfe)
  host.addEventListener("keydown", (e) => {
    const k = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    const g = e.target.closest && e.target.closest(".nvmana,.chips");
    if (!k || !g) return;
    const bs = [...g.querySelectorAll("button")],
      i = bs.indexOf(e.target);
    if (i < 0) return;
    e.preventDefault();
    bs[(i + k + bs.length) % bs.length].focus();
  });

  // --- Zustand zeigen ---
  const manaBild = (c) => {
    const p = window.ASSETS && window.ASSETS.mana && window.ASSETS.mana[c];
    if (typeof p === "string" && /^(?:[\w-]+\/)?[\w-]+\.svg$/i.test(p)) {
      const i = document.createElement("img");
      i.src = "assets/" + p;
      i.alt = "";
      i.decoding = "async";
      return i;
    }
    return h("span", { class: "nvpip", style: "background:var(--" + c + ")" });
  };
  const manaKnoepfe = () => {
    const x = t();
    manaBox.replaceChildren(
      ...WUBRG.map((c) => {
        const b = h(
          "button",
          {
            type: "button",
            class: "nvm",
            "data-v": c,
            "aria-pressed": gewaehlt.has(c) ? "true" : "false",
            "aria-label": c + " " + x.mana[c],
            title: c + " " + x.mana[c],
            onclick: () => waehleFarbe(c),
          },
          manaBild(c),
        );
        return b;
      }),
    );
  };
  const markieren = () => {
    for (const b of manaBox.children) b.setAttribute("aria-pressed", gewaehlt.has(b.dataset.v) ? "true" : "false");
    autoKnopf.setAttribute("aria-pressed", gewaehlt.size ? "false" : "true");
    const k = farbKey();
    farbName.textContent = k === "auto" ? "" : NAME[k] || "";
    for (const b of chS.children) b.setAttribute("aria-checked", b.dataset.v === String(stufe) ? "true" : "false");
    for (const b of chT.children) b.setAttribute("aria-checked", b.dataset.v === strat ? "true" : "false");
    for (const b of chW.children) b.setAttribute("aria-checked", b.dataset.v === wahl ? "true" : "false");
    stufeTxt.textContent = N.STUFEN[buch()][stufe][DM.lang()]; // nur der Text der gewaehlten Stufe
    sperre();
  };
  // Deck erzeugen: nur Arena, nicht Commander
  const sperre = () => {
    const cmd = ["Commander", "Brawl"].includes(E.fmt()),
      pap = DM.modus() !== "arena";
    genKnopf.disabled = cmd || pap;
    genHint.textContent = cmd ? t().genCmd : pap ? t().genPap : t().genHint;
    rW.el.hidden = pap; // Kartenwahl nur im Arena-Modus
  };
  const formate = () => {
    selFmt.replaceChildren(...[...fmtSel.options].map((o) => h("option", { value: o.value }, o.textContent)));
    selFmt.value = fmtSel.value;
  };
  const chips = () => {
    const x = t(),
      L = buch();
    chS.replaceChildren(
      ...[1, 2, 3, 4, 5].map((n) => {
        const c = N.chip(L + n, "", N.STUFEN[L][n][DM.lang()], n, stufe === n, () => waehleStufe(n));
        c.classList.add("nvchip");
        return c;
      }),
    );
    chT.replaceChildren(
      N.chip(x.stratStd, "", x.stratTip, "", strat === "", () => waehleStrat("")),
      ...N.STRATEGIEN.filter((s) => s !== "Midrange").map((s) => N.chip(s, "", s, s, strat === s, () => waehleStrat(s))),
    );
    chW.replaceChildren(
      ...[
        ["besitz", x.wahlO, x.wahlOT],
        ["wildcards", x.wahlW, x.wahlWT],
        ["egal", x.wahlA, x.wahlAT],
      ].map(([v, l, tip]) => N.chip(l, "", tip, v, wahl === v, () => waehleWahl(v))),
    );
    for (const c of host.querySelectorAll(".chip")) c.classList.add("nvchip");
  };
  const zeile = () => {
    // Schritt 2: "Izzet, P3, Control, aus Vorlage: P3 Izzet Tempo"
    if (!zusammen) return "";
    // Vorlage oder Rohfassung bringt ihre eigenen Werte (j.name) mit; die zeigen wir, nicht die Wahl aus Schritt 1
    const x = t(),
      n = zusammen.n || {},
      k = typeof n.farben === "string" ? n.farben || "C" : farbKey(),
      s = n.stufe ? +String(n.stufe).replace(/\D/g, "") || stufe : stufe,
      teile = [k === "auto" ? x.auto : NAME[k] || k, buch() + s, n.strategie || strat || x.stratStd];
    teile.push(zusammen.art === "vorlage" ? x.zuVorlage + " " + zusammen.name : zusammen.art === "gen" ? x.zuGen : zusammen.art === "entwurf" ? x.zuEntwurf : x.zuLeer);
    if (zusammen.art === "gen" && zusammen.name) teile.push(zusammen.name);
    return teile.join(", ");
  };
  const beschriften = () => {
    const x = t();
    titel.textContent = x.kopf;
    leerKnopf.textContent = x.leer;
    rF.label.textContent = x.format;
    rC.label.textContent = x.farbe;
    rS.label.textContent = x.stufe;
    rT.label.textContent = x.strat;
    rW.label.textContent = x.wahl;
    autoKnopf.textContent = x.auto;
    autoKnopf.title = x.autoT;
    genKnopf.textContent = x.gen;
    vorlKopf.textContent = x.vorl;
    aendern.textContent = x.aendern;
    vonTxt.textContent = zeile();
    formate();
    manaKnoepfe();
    chips();
    markieren();
    zeichne();
  };

  // --- Vorlagenliste ---
  const besitz = (v) => {
    const x = t();
    if (DM.modus() === "papier" && typeof v.fehlt_eur === "number") return "€" + Math.round(v.fehlt_eur) + " " + x.missing;
    return v.besitz + " " + x.von + " " + v.ziel + " " + x.owned;
  };
  const karte = (v) => {
    const x = t();
    return h(
      "div",
      { class: "nvc", "data-id": v.id },
      h(
        "div",
        null,
        h("strong", null, v.anzeige),
        h(
          "span",
          { class: "m" },
          h("span", null, v.farbname + (v.farben ? " (" + v.farben + ")" : "")),
          v.stufe ? h("span", null, buch() + v.stufe) : null,
          h("span", null, x.q[v.quelle] || v.quelle),
          h("span", null, besitz(v)),
        ),
        v.passt === "aehnlich" ? h("span", { class: "badge" }, x.aehnlich) : null,
      ),
      h("button", { type: "button", class: "lang", onclick: () => nehmen(v) }, x.nehmen),
    );
  };
  const zeichne = () => {
    liste.replaceChildren(...zeilen.map(karte));
    let m = status;
    if (!m && meldung) m = DM.t(meldung);
    if (!m && !zeilen.length) m = t().keine;
    if (!status && !zeilen.length && E.fmt() === "Commander" && !/vorlagen/i.test(m)) m += " " + t().cmd;
    st.textContent = m;
    vorlKopf.hidden = !zeilen.length;
  };
  const laden = async () => {
    const n = ++seq;
    status = t().lade;
    zeilen = [];
    meldung = null;
    zeichne();
    let j = null;
    try {
      j = await DM.api.get(
        "/api/vorlagen?modus=" +
          E.modus() +
          "&fmt=" +
          encodeURIComponent(E.fmt()) +
          "&farben=" +
          farbKey() +
          "&stufe=" +
          (stufe || ""),
      );
    } catch {
      /* Route fehlt oder offline: Hinweis unten */
    }
    if (n !== seq) return;
    const gut = j && !(j._http >= 400) && Array.isArray(j.vorlagen);
    status = gut ? "" : t().nein;
    zeilen = gut ? j.vorlagen.filter((v) => v && typeof v.id === "string" && typeof v.anzeige === "string") : [];
    meldung = gut && j.meldung ? j.meldung : null;
    zeichne();
  };

  // --- Wahl ---
  const waehleFarbe = (c) => {
    if (c === null) gewaehlt = new Set();
    else if (gewaehlt.has(c)) gewaehlt.delete(c);
    else gewaehlt.add(c);
    markieren();
    laden();
  };
  const waehleStufe = (n) => {
    stufe = n;
    markieren();
    laden();
  };
  const waehleWahl = (w) => {
    wahl = w;
    markieren();
  };
  const waehleStrat = (s) => {
    strat = s;
    markieren();
  };
  selFmt.addEventListener("change", () => {
    // Format wirkt auf das Editor-Feld; dessen change-Ereignis meldet "fmt" (siehe unten)
    fmtSel.value = selFmt.value;
    fmtSel.dispatchEvent(new Event("change", { bubbles: true }));
  });

  // --- Schritt 1 <-> Schritt 2 ---
  const zeigen = (el) => {
    el.hidden = false;
    el.classList.remove("nvein");
    void el.offsetWidth; // Animation neu starten; prefers-reduced-motion schaltet sie global ab
    el.classList.add("nvein");
  };
  const aufklappen = () => {
    zu = false;
    body.hidden = kopf.hidden = false;
    vonZeile.hidden = genInfo.hidden = true;
    ed.hidden = true;
    laden();
    const b = manaBox.firstElementChild;
    if (b) b.focus();
  };
  const einklappen = (art, name, n) => {
    seq++;
    zu = true;
    zusammen = { art, name: name || "", n };
    if (art === "leer") {
      const k = farbKey(); // Wahl aus Schritt 1 in die Editorfelder uebernehmen
      E.setName({ farben: k === "auto" ? undefined : k, strategie: strat || "Midrange", stufe });
      E.setText(""); // nach "Ändern" stand sonst noch die erzeugte Liste im Editor
    }
    body.hidden = kopf.hidden = true;
    genInfo.hidden = true;
    vonTxt.textContent = zeile();
    zeigen(vonZeile);
    zeigen(ed);
    aendern.focus();
  };
  // Hinweis unter der Zeile: Rohfassung, fehlende Wildcards (alles per textContent)
  const infoZeigen = (j) => {
    const x = t(),
      f = j.fehlt && typeof j.fehlt === "object" ? j.fehlt : {},
      teile = ["common", "uncommon", "rare", "mythic"].filter((k) => f[k] > 0).map((k) => f[k] + " " + x.sel[k]),
      w = Array.isArray(j.warnungen) ? j.warnungen.map((m) => DM.t(m)) : [];
    genInfo.textContent = [j.hinweis ? DM.t(j.hinweis) : "", teile.length ? x.fehlt + " " + teile.join(", ") + "." : "", j.wildcards === "keine" ? x.keineWc : "", ...w]
      .filter(Boolean)
      .join(" ");
    genInfo.hidden = !genInfo.textContent;
  };
  const erzeugen = async () => {
    if (genKnopf.disabled) return;
    const n = ++seq,
      x = t();
    status = x.genLade;
    st.textContent = status;
    let j = null;
    try {
      j = await DM.api.post("/api/deck/erzeugen", {
        modus: "arena",
        format: E.fmt(),
        farben: farbKey(),
        stufe,
        strategie: strat,
        auswahl: wahl,
      });
    } catch {
      /* Meldung unten */
    }
    if (n !== seq) return;
    status = "";
    if (!j || j._http >= 400 || typeof j.text !== "string") {
      status = j && j.fehler ? DM.t(j.fehler) : x.genFehler;
      st.textContent = status;
      return;
    }
    E.setText(j.text);
    E.setName(j.name || {});
    einklappen(j.quelle === "vorlage" ? "vorlage" : "gen", typeof j.anzeige === "string" ? j.anzeige : "", j.name);
    infoZeigen(j);
  };
  const nehmen = async (v) => {
    const n = ++seq;
    status = t().lade;
    st.textContent = status;
    let j = null;
    try {
      j = await DM.api.get("/api/vorlage?modus=" + E.modus() + "&id=" + encodeURIComponent(v.id));
    } catch {
      /* Meldung unten */
    }
    if (n !== seq) return;
    status = "";
    if (!j || j._http >= 400 || typeof j.text !== "string") {
      status = t().ladefehler;
      st.textContent = status;
      return;
    }
    E.setText(j.text);
    E.setName(j.name || {});
    einklappen("vorlage", v.anzeige, j.name);
  };

  // wiederhergestellter Entwurf (editor.js): direkt Schritt 2, Text bleibt
  host.addEventListener("entwurf", ({ detail: d }) =>
    einklappen("entwurf", "", { farben: d.farb === "C" ? "" : d.farb || undefined, strategie: d.strat, stufe: d.stufe }),
  );
  E.on("open", () => {
    const neu = E.offen() === null;
    host.hidden = !neu;
    ed.hidden = neu; // bestehendes Deck: Editor wie bisher, ohne Schritt 1
    seq++;
    if (!neu) return;
    gewaehlt = new Set();
    stufe = 3;
    strat = "";
    wahl = "wildcards";
    zusammen = null;
    genInfo.hidden = true;
    status = "";
    beschriften();
    body.hidden = kopf.hidden = false;
    vonZeile.hidden = true;
    zu = false;
    laden();
  });
  E.on("close", () => {
    host.hidden = true;
    ed.hidden = false;
    seq++;
  });
  // Formatwechsel: B/P-Stufen neu beschriften und Liste neu laden (nur bei offenem Schritt 1)
  E.on("fmt", () => {
    if (host.hidden || E.offen() !== null) return;
    selFmt.value = E.fmt();
    chips();
    markieren();
    if (!zu) laden();
  });
  DM.on("lang", () => host.hidden || beschriften());
  DM.on("modus", () => host.hidden || beschriften());
})();
