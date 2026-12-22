/* plan-rechner.js 1.0.0: Rechner und Auswertungen im Reiter "Planen" / calculators and analysis in the "Plan" tab.
   DE: Mana-Rechner (Laender und Farbquellen bis Zug k), Deck-Vergleich (zwei Decks gegenueber) und Auswertung
       (Siegquote je Stufe, Strategie, Farbe, Monat). Zusammengelegt aus mana.js, vergleich.js, auswertung.js (je 1.0.0).
   EN: Mana calculator, deck compare and results by group, merged from mana.js, vergleich.js and auswertung.js. Each part is its own IIFE.
   Einbindung / include: <script src="ui/plan-rechner.js"></script> nach dem Template-Skript (braucht window.DM).
   Nur Zahlen bzw. Deck-IDs gehen an den Server; nichts wird gespeichert. Anzeige nur per DM.h (textContent). */

/* ---------- Mana-Rechner / Mana calculator ---------- */
(function () {
  "use strict";
  const DM = window.DM;
  if (!DM) return;
  const T = {
    titel: { de: "Mana-Rechner", en: "Mana calculator" },
    hint: {
      de: "Wie wahrscheinlich sind genug Länder bis Zug k? Zahlen aus dem gewählten Deck, frei änderbar.",
      en: "How likely are enough lands by turn k? Numbers come from the selected deck and can be changed.",
    },
    karten: { de: "Karten im Deck", en: "Cards in deck" },
    laender: { de: "Länder im Deck", en: "Lands in deck" },
    quellen: { de: "Quellen einer Farbe (leer = aus)", en: "Sources of one colour (empty = off)" },
    mind: { de: "Mindestens Quellen", en: "At least sources" },
    spielen: { de: "Auf der Spielseite (kein Ziehen in Zug 1)", en: "On the play (no draw on turn 1)" },
    zug: { de: "Zug", en: "Turn" },
    zeile: { de: "Länder (min.) / Zug →", en: "Lands (min.) / turn →" },
    anz: { de: "Mindestens … Länder", en: "At least … lands" },
    farbe: { de: "Farbquellen", en: "Colour sources" },
    hand: { de: "Starthand mit 7 Karten", en: "Opening hand of 7 cards" },
    behalten: { de: "Behalten (2 bis 5 Länder)", en: "Keepable (2 to 5 lands)" },
    mull: { de: "Wird gespielt mit 7 / 6 / 5 Karten", en: "Played with 7 / 6 / 5 cards" },
    erw: { de: "Erwartete Handgröße", en: "Expected hand size" },
    verteilung: { de: "Länder in der Starthand", en: "Lands in the opening hand" },
    err: { de: "Rechner nicht erreichbar oder Eingabe ungültig.", en: "Calculator not available or invalid input." },
    file: { de: "Nur in der App verfügbar.", en: "Only available in the app." },
  };
  const t = (k) => DM.t(T[k]);
  const pct = (x) => Math.round(x * 100) + " %";

  function laenderImDeck(d) {
    if (!d || !Array.isArray(d.cards)) return { n: 60, l: 24 };
    const haupt = d.cards.slice(0, d.nmain || d.cards.length);
    let n = 0;
    let l = 0;
    for (const [anz, , info] of haupt) {
      n += anz;
      if (info && typeof info.typ === "string" && /land/i.test(info.typ)) l += anz;
    }
    return { n: n || 60, l: l };
  }

  function feld(id, label, wert, min, max) {
    const input = DM.h("input", {
      class: "fld",
      id: id,
      type: "number",
      inputmode: "numeric",
      min: min,
      max: max,
      value: wert,
    });
    return [DM.h("label", { for: id }, DM.h("span", {}, label), input), input];
  }

  function tabelle(kopf, zeilen) {
    return DM.h(
      "div",
      { class: "tblw" },
      DM.h(
        "table",
        { class: "tbl" },
        DM.h(
          "thead",
          {},
          DM.h(
            "tr",
            {},
            kopf.map((k, i) => DM.h("th", { class: i ? "num" : "" }, k)),
          ),
        ),
        DM.h(
          "tbody",
          {},
          zeilen.map((z) =>
            DM.h(
              "tr",
              {},
              z.map((c, i) => DM.h("td", { class: i ? "num" : "" }, c)),
            ),
          ),
        ),
      ),
    );
  }

  function zeichne(aus, r, mitFarbe) {
    aus.replaceChildren();
    const zuege = r.gesehen.map((_, i) => String(i + 1));
    aus.append(
      DM.h("h2", {}, t("anz")),
      tabelle(
        [t("zeile"), ...zuege],
        r.laender.map((zeile, i) => [String(i + 1), ...zeile.map(pct)]),
      ),
    );
    if (mitFarbe && r.farbe) {
      aus.append(DM.h("h2", {}, t("farbe")), tabelle([t("zug"), ...zuege], [[t("farbe"), ...r.farbe.map(pct)]]));
    }
    const s = r.starthand;
    const m = r.mulligan;
    aus.append(
      DM.h("h2", {}, t("hand")),
      DM.h(
        "ul",
        { class: "bars" },
        s.verteilung.map((p, k) =>
          DM.h(
            "li",
            {},
            DM.h("span", {}, k + " " + t("verteilung").split(" ")[0]),
            DM.h("span", { class: "bar" }, DM.h("i", { style: "--w:" + Math.round(p * 100) })),
            DM.h("span", { class: "v" }, pct(p)),
          ),
        ),
      ),
      DM.h("p", {}, DM.h("b", {}, t("behalten") + ": "), pct(s.behalten)),
      DM.h("p", {}, DM.h("b", {}, t("mull") + ": "), m.stufen.slice(0, 3).map(pct).join(" / ")),
      DM.h("p", { class: "hint" }, t("erw") + ": " + m.erwartete_hand),
    );
  }

  DM.planSlot("mana", {
    titel: T.titel,
    order: 40,
    render: function (el) {
      if (!DM.APP) return el.append(DM.h("p", { class: "hint" }, t("file")));
      const werte = laenderImDeck(DM.deck());
      const [lk, ik] = feld("mrK", t("karten"), werte.n, 20, 250);
      const [ll, il] = feld("mrL", t("laender"), werte.l, 0, 250);
      const [lq, iq] = feld("mrQ", t("quellen"), "", 0, 250);
      const [lm, im] = feld("mrM", t("mind"), 1, 1, 4);
      const cb = DM.h("input", { type: "checkbox", id: "mrP", checked: true });
      const lp = DM.h("label", { class: "chk", for: "mrP" }, cb, " ", DM.h("span", {}, t("spielen")));
      const aus = DM.h("div", { "aria-live": "polite" });
      let timer = 0;
      let lauf = 0;
      function los() {
        const mein = ++lauf;
        const q = new URLSearchParams({
          karten: String(parseInt(ik.value, 10)),
          laender: String(parseInt(il.value, 10)),
          spielen: cb.checked ? "1" : "0",
          mind: String(parseInt(im.value, 10) || 1),
        });
        const mitFarbe = iq.value.trim() !== "";
        if (mitFarbe) q.set("quellen", String(parseInt(iq.value, 10)));
        DM.api.get("/api/mana?" + q.toString()).then(
          (r) => {
            if (mein !== lauf) return;
            if (!r || !r.laender) return aus.replaceChildren(DM.h("p", { class: "hint" }, t("err")));
            zeichne(aus, r, mitFarbe);
          },
          () => mein === lauf && aus.replaceChildren(DM.h("p", { class: "hint" }, t("err"))),
        );
      }
      const spaeter = () => {
        clearTimeout(timer);
        timer = setTimeout(los, 250);
      };
      [ik, il, iq, im].forEach((i) => i.addEventListener("input", spaeter));
      cb.addEventListener("change", los);
      el.append(DM.h("p", { class: "hint" }, t("hint")), DM.h("div", { class: "frow" }, lk, ll, lq, lm, lp), aus);
      los();
    },
  });
})();

/* ---------- Deck-Vergleich / Deck compare ---------- */
(function () {
  "use strict";
  const DM = window.DM;
  if (!DM) return;
  const T = {
    titel: { de: "Decks vergleichen", en: "Compare decks" },
    hint: {
      de: "Wähle zwei Decks. Gleiche Karten stehen unten mit beiden Anzahlen, Unterschiede oben.",
      en: "Pick two decks. Shared cards show both counts at the bottom, differences at the top.",
    },
    a: { de: "Deck A", en: "Deck A" },
    b: { de: "Deck B", en: "Deck B" },
    nurA: { de: "Nur in A", en: "Only in A" },
    nurB: { de: "Nur in B", en: "Only in B" },
    beide: { de: "In beiden (A / B)", en: "In both (A / B)" },
    kurve: { de: "Manakurve ohne Länder (6 = 6 und mehr)", en: "Mana curve without lands (6 = 6 and up)" },
    kennzahl: { de: "Kennzahl", en: "Figure" },
    karten: { de: "Karten", en: "Cards" },
    laender: { de: "Länder", en: "Lands" },
    mw: { de: "Manawert ø", en: "Mana value avg" },
    geteilt: { de: "Gemeinsame Exemplare", en: "Shared copies" },
    keine: { de: "keine", en: "none" },
    zwei: { de: "Mindestens zwei Decks nötig.", en: "At least two decks needed." },
    err: { de: "Vergleich nicht erreichbar.", en: "Comparison not available." },
    file: { de: "Nur in der App verfügbar.", en: "Only available in the app." },
  };
  const t = (k) => DM.t(T[k]);
  const ZEILEN = 40;

  function liste(titel, zeilen, fmt) {
    const rest = Math.max(0, zeilen.length - ZEILEN);
    return DM.h(
      "div",
      {},
      DM.h("h2", {}, titel + " (" + zeilen.length + ")"),
      zeilen.length
        ? DM.h(
            "ul",
            { class: "tips" },
            zeilen.slice(0, ZEILEN).map((z) => DM.h("li", {}, fmt(z))),
            rest ? DM.h("li", { class: "hint" }, "+" + rest) : null,
          )
        : DM.h("p", { class: "hint" }, t("keine")),
    );
  }

  function kurve(r) {
    if (!r.a.kurve || !r.b.kurve) return null;
    const max = Math.max(1, ...r.a.kurve, ...r.b.kurve);
    const zeile = (name, k) =>
      DM.h(
        "li",
        {},
        DM.h("span", {}, name),
        DM.h("span", { class: "bar" }, DM.h("i", { style: "--w:" + Math.round((k / max) * 100) })),
        DM.h("span", { class: "v" }, String(k)),
      );
    const bl = [];
    for (let i = 0; i < 7; i++) {
      bl.push(
        DM.h(
          "div",
          {},
          DM.h("p", { class: "hint" }, t("kurve").split(" ")[0] + " " + i),
          DM.h("ul", { class: "bars" }, zeile("A", r.a.kurve[i]), zeile("B", r.b.kurve[i])),
        ),
      );
    }
    return DM.h("div", {}, DM.h("h2", {}, t("kurve")), ...bl);
  }

  function zahlen(r) {
    const z = (k, a, b) => [k, a == null ? "–" : String(a), b == null ? "–" : String(b)];
    return DM.h(
      "div",
      { class: "tblw" },
      DM.h(
        "table",
        { class: "tbl" },
        DM.h(
          "thead",
          {},
          DM.h(
            "tr",
            {},
            [t("kennzahl"), "A", "B"].map((x, i) => DM.h("th", { class: i ? "num" : "" }, x)),
          ),
        ),
        DM.h(
          "tbody",
          {},
          [
            z(t("karten"), r.a.karten, r.b.karten),
            z(t("laender"), r.a.laender, r.b.laender),
            z(t("mw"), r.a.manawert_schnitt, r.b.manawert_schnitt),
            [t("geteilt"), String(r.geteilt)],
          ].map((row) =>
            DM.h(
              "tr",
              {},
              row.map((c, i) => DM.h("td", { class: i ? "num" : "", colspan: row.length === 2 && i ? 2 : null }, c)),
            ),
          ),
        ),
      ),
    );
  }

  DM.planSlot("vergleich", {
    titel: T.titel,
    order: 50,
    render: function (el) {
      if (!DM.APP) return el.append(DM.h("p", { class: "hint" }, t("file")));
      const decks = DM.deckNamen();
      if (decks.length < 2) return el.append(DM.h("p", { class: "hint" }, t("zwei")));
      const modus = DM.modus();
      const opt = (sel) =>
        decks.map((d, i) => DM.h("option", { value: d.id, selected: i === sel ? true : null }, d.name));
      const sa = DM.h("select", { id: "vgA" }, opt(0));
      const sb = DM.h("select", { id: "vgB" }, opt(1));
      const aus = DM.h("div", { "aria-live": "polite" });
      let lauf = 0;
      function los() {
        const mein = ++lauf;
        const q = new URLSearchParams({ modus: modus, a: sa.value, b: sb.value });
        DM.api.get("/api/deckvergleich?" + q.toString()).then(
          (r) => {
            if (mein !== lauf) return;
            if (!r || !r.nur_a) return aus.replaceChildren(DM.h("p", { class: "hint" }, t("err")));
            aus.replaceChildren(
              ...[
                zahlen(r),
                kurve(r),
                DM.h(
                  "div",
                  { class: "two" },
                  liste(t("nurA"), r.nur_a, (z) => z[1] + "× " + z[0]),
                  liste(t("nurB"), r.nur_b, (z) => z[1] + "× " + z[0]),
                ),
                liste(t("beide"), r.beide, (z) => z[1] + " / " + z[2] + "× " + z[0]),
              ].filter(Boolean),
            );
          },
          () => mein === lauf && aus.replaceChildren(DM.h("p", { class: "hint" }, t("err"))),
        );
      }
      sa.addEventListener("change", los);
      sb.addEventListener("change", los);
      el.append(
        DM.h("p", { class: "hint" }, t("hint")),
        DM.h(
          "div",
          { class: "frow" },
          DM.h("label", { for: "vgA" }, DM.h("span", {}, t("a")), sa),
          DM.h("label", { for: "vgB" }, DM.h("span", {}, t("b")), sb),
        ),
        aus,
      );
      los();
    },
  });
})();

/* ---------- Auswertung / Results by group ---------- */
(function () {
  "use strict";
  const DM = window.DM;
  if (!DM) return;
  const T = {
    titel: { de: "Auswertung", en: "Results by group" },
    stufe: { de: "Stufe", en: "Tier" },
    strategie: { de: "Strategie", en: "Strategy" },
    farbe: { de: "Farbe", en: "Colours" },
    monat: { de: "Monat", en: "Month" },
    gesamt: { de: "Gesamt", en: "Overall" },
    spiele: { de: "Spiele", en: "games" },
    leer: {
      de: "Noch keine Ergebnisse. Trage Matches ein oder lies sie aus dem Arena-Log ein.",
      en: "No results yet. Record matches or import them from the Arena log.",
    },
    hint: {
      de: "Gruppen kommen aus dem Deck-Namen. ? heißt: alte ID ohne Stufe, Strategie oder Farbname. Wenige Spiele sagen wenig.",
      en: "Groups come from the deck name. ? means an old id without tier, strategy or colour name. Few games say little.",
    },
    err: { de: "Auswertung nicht erreichbar.", en: "Results not available." },
    file: { de: "Nur in der App verfügbar.", en: "Only available in the app." },
  };
  const t = (k) => DM.t(T[k]);
  const GRUPPEN = ["stufe", "strategie", "farbe", "monat"];
  const pct = (x) => Math.round(x * 100) + " %";

  DM.planSlot("auswertung", {
    titel: T.titel,
    order: 45,
    render: function (el) {
      if (!DM.APP) return el.append(DM.h("p", { class: "hint" }, t("file")));
      let gruppe = "stufe";
      let daten = null;
      const seg = DM.h("div", { class: "seg", role: "radiogroup", "aria-label": DM.t(T.titel) });
      const aus = DM.h("div", { "aria-live": "polite" });
      function zeichne() {
        seg.replaceChildren(
          ...GRUPPEN.map((g) =>
            DM.h(
              "button",
              {
                type: "button",
                role: "radio",
                "aria-checked": g === gruppe ? "true" : "false",
                onclick: () => ((gruppe = g), zeichne()),
              },
              t(g),
            ),
          ),
        );
        aus.replaceChildren();
        if (!daten) return;
        const [s, n] = daten.gesamt;
        if (!n) return aus.append(DM.h("p", { class: "hint" }, t("leer")));
        aus.append(
          DM.h("p", {}, DM.h("b", {}, t("gesamt") + ": "), s + " / " + n + " " + t("spiele") + " (" + pct(s / n) + ")"),
        );
        aus.append(
          DM.h(
            "ul",
            { class: "bars" },
            (daten[gruppe] || []).map((z) =>
              DM.h(
                "li",
                {},
                DM.h("span", {}, z.name ? DM.t(z.name) : z.k),
                DM.h(
                  "span",
                  { class: "bar", style: z.n < 3 ? "opacity:.4" : null },
                  DM.h("i", { style: "--w:" + Math.round(z.quote * 100) }),
                ),
                DM.h("span", { class: "v" }, z.s + "–" + (z.n - z.s) + " · " + pct(z.quote)),
              ),
            ),
          ),
        );
      }
      el.append(DM.h("p", { class: "hint" }, t("hint")), seg, aus);
      zeichne();
      DM.api.get("/api/auswertung?modus=" + DM.modus()).then(
        (r) => {
          if (!r || !Array.isArray(r.gesamt)) return aus.replaceChildren(DM.h("p", { class: "hint" }, t("err")));
          daten = r;
          zeichne();
        },
        () => aus.replaceChildren(DM.h("p", { class: "hint" }, t("err"))),
      );
    },
  });
})();
