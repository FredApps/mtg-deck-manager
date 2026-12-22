/* Papier-Matches v1.1.0
   DE: Reiter "Matches" (nur Papier): Match von Hand eintragen, letzte Eintraege, Siegquote je Deck und Gegner; Deck-Abschnitte pergebnis (S/N) und psiegquote.
   EN: "Matches" tab (paper only): enter a match by hand, latest entries, win rate by deck and opponent; deck sections pergebnis (W/L) and psiegquote.
   Freitext (Gegner, Event) wird hier wie im Backend geprueft und nur per textContent angezeigt. */
(function () {
  "use strict";
  const DM = window.DM;
  if (!DM) return;
  const h = DM.h;
  const TX = {
    de: {
      titel: "Match eintragen",
      deck: "Deck",
      erg: "Ergebnis",
      sieg: "Sieg",
      nied: "Niederlage",
      sp: "Spielstand",
      spLeer: "Kein Spielstand",
      geg: "Gegner (Archetyp)",
      gegAus: "Gegner unbekannt",
      gegT: "oder Gegner als Text",
      ev: "Event (optional)",
      hinweis: "Keine Personennamen, keinen Ort oder Adresse eintragen.",
      add: "Eintragen",
      weg: "Letztes löschen",
      gel: { de: "Gelöscht", en: "Deleted" },
      nurLog: "Dieser Eintrag lässt sich nicht löschen.",
      leerDeck: "Noch kein Papier-Deck. Lege im Editor eins an oder kopiere eines aus Arena.",
      ergFehlt: "Wähle Sieg oder Niederlage.",
      f40: "Höchstens 40 Zeichen.",
      fZeichen: "Nur Buchstaben, Ziffern und , . ' & / + ( ) # - erlaubt.",
      fMail: "Kein @ erlaubt.",
      fZiffern: "Keine Ziffernfolge ab 5 Stellen.",
      fNetz: "Eintragen fehlgeschlagen.",
      ok: "Eingetragen.",
      letzte: "Letzte Einträge",
      letzteLeer: "Noch keine Einträge.",
      jeDeck: "Siegquote je Deck",
      jeGeg: "Siegquote je Gegner",
      leerQ: "Noch keine Daten.",
      quote: "Siegquote je Gegner",
      schnell: "Ergebnis eintragen",
    },
    en: {
      titel: "Enter a match",
      deck: "Deck",
      erg: "Result",
      sieg: "Win",
      nied: "Loss",
      sp: "Game score",
      spLeer: "No score",
      geg: "Opponent (archetype)",
      gegAus: "Opponent unknown",
      gegT: "or opponent as text",
      ev: "Event (optional)",
      hinweis: "Do not enter personal names, a place or an address.",
      add: "Add",
      weg: "Remove last",
      gel: { de: "Gelöscht", en: "Deleted" },
      nurLog: "This entry cannot be deleted.",
      leerDeck: "No paper deck yet. Create one in the editor or copy one from Arena.",
      ergFehlt: "Choose win or loss.",
      f40: "At most 40 characters.",
      fZeichen: "Only letters, digits and , . ' & / + ( ) # - allowed.",
      fMail: "No @ allowed.",
      fZiffern: "No run of 5 or more digits.",
      fNetz: "Could not save.",
      ok: "Added.",
      letzte: "Latest entries",
      letzteLeer: "No entries yet.",
      jeDeck: "Win rate by deck",
      jeGeg: "Win rate by opponent",
      leerQ: "No data yet.",
      quote: "Win rate by opponent",
      schnell: "Enter result",
    },
  };
  const SP = ["2-0", "2-1", "1-2", "0-2", "1-0", "0-1", "1-1"];

  document.head.append(
    h(
      "style",
      null,
      "#v-pmatches .pm-f{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px 16px}" +
        "#v-pmatches .pm-f label,[data-slot=pergebnis] label{display:flex;flex-direction:column;gap:4px;font-size:.9em;min-width:0}" +
        "#v-pmatches select,#v-pmatches input,[data-slot=pergebnis] select{max-width:100%;min-width:0;box-sizing:border-box}" +
        "#v-pmatches .pm-hint{margin:12px 0 0}" +
        "#v-pmatches .pm-b,[data-slot=pergebnis] .pm-b{width:140px;box-sizing:border-box;text-align:center}" +
        "#v-pmatches .pm-err{min-height:1.4em;margin:8px 0 0;color:var(--R)}#v-pmatches .pm-ok{color:var(--G)}" +
        "#v-pmatches .pm-row{display:flex;flex-wrap:wrap;gap:2px 12px;padding:6px 0;border-top:1px solid var(--line);font-variant-numeric:tabular-nums}" +
        "#v-pmatches .pm-row span{overflow-wrap:anywhere;min-width:0}" +
        "[data-slot=pergebnis] .pm-t{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:flex-end}",
    ),
  );

  const G = window.DMGegner;
  if (!G) return;
  const { archetypen, namen, quoteListe } = G;
  let zaehl = 0; // nur der letzte Render zeichnet
  // Formularwerte überleben den Neubau (Sprachwechsel); nach dem Speichern zurückgesetzt
  const leer = () => ({ erg: "", deck: "", sp: "", g: "", gt: "", ev: "" });
  let mem = leer();
  let lastG = ""; // Gegnerwahl der Deckseite ueberlebt Neuzeichnen
  // Bilanz des Decks aus der Antwort ins Deck-Objekt, dann Deckseite neu zeichnen
  const setzeBilanz = function (id, b) {
    DM.deckListe("papier").forEach(function (d) {
      if (d.id === id && Array.isArray(b)) d.bilanz = b;
    });
    DM.refresh();
  };
  // gleiche Regeln wie ergebnisse.frei_ok: <=40, Woerter und , . ' & / + ( ) # -, kein @, keine >=5 Ziffern (auch ueber Leerzeichen . / + , _ ' & ( ) # - hinweg; auch ' & ( ) # -); leer = erlaubt (optional)
  const pruefen = function (v, l) {
    if (!v) return "";
    if (v.length > 40) return l.f40;
    if (v.indexOf("@") >= 0) return l.fMail;
    if (/\p{Nd}(?:[ ./+,_'&()#-]*\p{Nd}){4,}/u.test(v)) return l.fZiffern;
    if (!/^[\p{L}\p{N}_ ,.'&/+()#-]+$/u.test(v)) return l.fZeichen;
    return "";
  };
  const post = function (body, ka) {
    const b = Object.assign({ modus: "papier" }, body);
    return window.DMUndo ? window.DMUndo.post("/api/match", b, ka) : DM.api.post("/api/match", b);
  };
  let nurLogFuer = null; // Deck, bei dem "Letztes löschen" nichts löschen konnte (Hinweis überlebt das Neuzeichnen)
  const vorher = function () {
    return window.DMUndo ? window.DMUndo.flush() : Promise.resolve();
  };
  const segBtn = function (val, text, st, onsel) {
    const b = h(
      "button",
      { type: "button", role: "radio", "aria-checked": "false", "data-erg": val, class: "pm-b" },
      text,
    );
    b.onclick = function () {
      st.erg = val;
      onsel();
    };
    return b;
  };

  const addZ = function (m, key, name, sieg) {
    const e = m[key] || (m[key] = { name: name, s: 0, n: 0 });
    e.n += 1;
    if (sieg) e.s += 1;
  };
  const sortN = function (m) {
    return Object.keys(m)
      .map(function (k) {
        return m[k];
      })
      .sort(function (a, b) {
        return b.n - a.n;
      });
  };

  function auswertung(erg, nm, ids) {
    const deck = {},
      geg = {},
      alle = [];
    Object.keys(erg).forEach(function (did) {
      if (ids.indexOf(did) < 0) return;
      (erg[did] || []).forEach(function (x) {
        const i = (x[2] && typeof x[2] === "object" && x[2]) || {};
        addZ(deck, did, did, x[1] === "S");
        const g = i.g ? "g:" + i.g : i.gt ? "t:" + i.gt : "";
        if (g) addZ(geg, g, i.g ? nm[i.g] || i.g : i.gt, x[1] === "S");
        alle.push({ datum: x[0], deck: did, erg: x[1], i: i });
      });
    });
    return { deck: sortN(deck), geg: sortN(geg), alle: alle.reverse() };
  }

  function formKarte(l, decks, arch, st, neu) {
    const ds = h(
      "select",
      { "aria-label": l.deck, "data-f": "deck" },
      decks.map(function (d) {
        return h("option", { value: d.id }, d.name);
      }),
    );
    const cur = DM.deck && DM.deck();
    if (cur && decks.some((d) => d.id === cur.id)) ds.value = cur.id;
    if (st.deck && decks.some((d) => d.id === st.deck)) ds.value = st.deck;
    ds.onchange = () => (st.deck = ds.value);
    const sp = h(
      "select",
      { "aria-label": l.sp, "data-f": "sp" },
      h("option", { value: "" }, l.spLeer),
      SP.map(function (s) {
        return h("option", { value: s }, s);
      }),
    );
    sp.value = st.sp;
    sp.onchange = () => (st.sp = sp.value);
    const gs = G.gegnerSelect(
      arch,
      st.g,
      l,
      function (e) {
        st.g = e.target.value;
      },
      { "data-f": "g" },
    );
    const gt = h("input", {
      type: "text",
      class: "fld",
      maxlength: 40,
      autocomplete: "off",
      "data-f": "gt",
      "aria-label": l.gegT,
      value: st.gt,
    });
    const ev = h("input", {
      type: "text",
      class: "fld",
      maxlength: 40,
      autocomplete: "off",
      "data-f": "ev",
      "aria-label": l.ev,
      value: st.ev,
    });
    gt.oninput = () => (st.gt = gt.value);
    ev.oninput = () => (st.ev = ev.value);
    const err = h("p", { class: "pm-err", role: "alert" });
    const wS = segBtn("S", l.sieg, st, sync),
      wN = segBtn("N", l.nied, st, sync);
    function sync() {
      [wS, wN].forEach(function (b) {
        b.setAttribute("aria-checked", String(b.dataset.erg === st.erg));
      });
    }
    sync();
    const meld = function (t, gut) {
      err.textContent = t;
      err.className = "pm-err" + (gut ? " pm-ok" : "");
    };
    const add = h(
      "button",
      {
        type: "button",
        class: "lang pm-b",
        "data-aktion": "add",
        onclick: async function () {
          const g = gt.value.trim(),
            e = ev.value.trim();
          const f = !st.erg ? l.ergFehlt : pruefen(g, l) || pruefen(e, l);
          if (f) return meld(f, false);
          const body = { deck: ds.value, erg: st.erg };
          if (sp.value) body.sp = sp.value;
          if (g) body.gt = g;
          else if (gs.value) body.gegner = gs.value;
          if (e) body.ev = e;
          add.disabled = true;
          try {
            await vorher();
            const j = await post(body);
            if (!j.ok) throw new Error("x");
            Object.assign(st, leer());
            setzeBilanz(body.deck, j.bilanz);
            neu(l.ok);
          } catch {
            add.disabled = false;
            meld(l.fNetz, false);
          }
        },
      },
      l.add,
    );
    const lab = function (t, k) {
      return h("label", null, h("span", { class: "hint" }, t), k);
    };
    return h(
      "div",
      { class: "card" },
      h("h2", null, l.titel),
      h(
        "div",
        { class: "pm-f" },
        lab(l.deck, ds),
        lab(l.erg, h("div", { class: "seg", role: "radiogroup", "aria-label": l.erg }, wS, wN)),
        lab(l.sp, sp),
        lab(l.geg, gs),
        lab(l.gegT, gt),
        lab(l.ev, ev),
      ),
      h("p", { class: "hint pm-hint" }, l.hinweis),
      err,
      h("div", { class: "tools" }, add),
    );
  }

  function matchesView(el, msg) {
    const l = TX[DM.lang()];
    const mein = ++zaehl;
    el.replaceChildren();
    const decks = DM.deckNamen("papier");
    if (!DM.APP || !decks.length) {
      el.append(h("div", { class: "card" }, h("h2", null, l.titel), h("p", { class: "hint" }, l.leerDeck)));
      return;
    }
    const st = mem;
    const neu = function (m) {
      matchesView(el, m);
    };
    Promise.all([DM.api.get("/api/ergebnisse?modus=papier"), archetypen()]).then(
      function (r) {
        if (mein !== zaehl || !el.isConnected) return;
        const erg = r[0] || {},
          arch = r[1] || [];
        const a = auswertung(
          erg,
          namen(arch),
          decks.map((d) => d.id),
        );
        const nm = {};
        decks.forEach(function (d) {
          nm[d.id] = d.name;
        });
        a.deck.forEach(function (z) {
          z.name = nm[z.name] || z.name;
        });
        const f = formKarte(l, decks, arch, st, neu);
        if (msg) {
          const p = f.querySelector(".pm-err");
          p.textContent = msg;
          p.className = "pm-err pm-ok";
        }
        el.append(
          f,
          h(
            "div",
            { class: "card", "data-pm": "letzte" },
            h("h2", null, l.letzte),
            a.alle.length
              ? a.alle.slice(0, 10).map(function (x) {
                  const i = x.i;
                  return h(
                    "div",
                    { class: "pm-row" },
                    h("span", null, x.datum),
                    h("span", null, nm[x.deck] || x.deck),
                    h("strong", null, x.erg === "S" ? l.sieg : l.nied),
                    i.sp ? h("span", null, i.sp) : null,
                    i.g || i.gt ? h("span", null, i.g ? namen(arch)[i.g] || i.g : i.gt) : null,
                    i.ev ? h("span", { class: "hint" }, i.ev) : null,
                  );
                })
              : h("p", { class: "hint" }, l.letzteLeer),
          ),
          h("div", { class: "card mt-q", "data-pm": "deck" }, h("h2", null, l.jeDeck), quoteListe(a.deck, l.leerQ)),
          h("div", { class: "card mt-q", "data-pm": "geg" }, h("h2", null, l.jeGeg), quoteListe(a.geg, l.leerQ)),
        );
      },
      function () {
        el.append(h("div", { class: "card" }, h("p", { class: "hint" }, l.fNetz)));
      },
    );
  }

  function schnell(d, el) {
    if (!DM.APP) return;
    const l = TX[DM.lang()];
    const sel = G.gegnerSelect([], lastG, l, (e) => (lastG = e.target.value), { "data-f": "g" });
    archetypen().then(function (arch) {
      arch.forEach(function (a) {
        sel.append(h("option", { value: a.id }, DM.t(a.name)));
      });
      sel.value = lastG; // Optionen kommen spaeter: gemerkte Wahl setzen
    });
    const hinw = h("p", { class: "hint", role: "status" }, nurLogFuer === d.id ? l.nurLog : "");
    const weg = function () {
      const alt = d.bilanz || [];
      d.bilanz = alt.slice(0, -1);
      DM.refresh();
      window.DMUndo.spaeter(
        l.gel,
        async function (ka) {
          const j = await post({ deck: d.id, erg: "weg" }, ka);
          if (j.ok && j.geloescht !== false) d.bilanz = j.bilanz;
          else {
            d.bilanz = alt;
            if (j.ok) nurLogFuer = d.id;
          }
          if (!ka) DM.refresh();
        },
        function () {
          d.bilanz = alt;
          DM.refresh();
        },
      );
    };
    const knopf = function (erg, text) {
      return h(
        "button",
        {
          type: "button",
          class: "lang pm-b",
          "data-erg": erg,
          onclick: async function (ev) {
            nurLogFuer = null;
            if (erg === "weg" && window.DMUndo) return weg();
            const gruppe = ev.currentTarget.parentNode.querySelectorAll("button");
            gruppe.forEach(function (b) {
              b.disabled = true;
            });
            try {
              await vorher();
              const j = await post(
                erg === "weg" ? { deck: d.id, erg: erg } : { deck: d.id, erg: erg, gegner: sel.value || undefined },
              );
              if (j.ok && erg === "weg" && j.geloescht === false) hinw.textContent = l.nurLog;
              else if (j.ok) {
                setzeBilanz(d.id, j.bilanz);
                return; // Deckseite wird neu gezeichnet
              }
            } catch {
              /* offline: nichts tun */
            }
            gruppe.forEach(function (b) {
              b.disabled = false;
            });
          },
        },
        text,
      );
    };
    el.append(
      h(
        "div",
        { class: "card" },
        h("h2", null, l.schnell),
        h(
          "div",
          { class: "pm-t" },
          h("label", null, h("span", { class: "hint" }, l.geg), sel),
          knopf("S", l.sieg),
          knopf("N", l.nied),
          (d.bilanz || []).length ? knopf("weg", l.weg) : null,
        ),
        hinw,
      ),
    );
  }

  function quote(d, el) {
    if (!DM.APP) return;
    const l = TX[DM.lang()];
    DM.api.get("/api/siegquote?modus=papier&deck=" + encodeURIComponent(d.id)).then(
      function (j) {
        if (!el.isConnected || !j.je_gegner || !j.je_gegner.length) return;
        el.append(
          h(
            "div",
            { class: "card mt-q" },
            h("h2", null, l.quote),
            quoteListe(
              j.je_gegner.map(function (g) {
                return { name: g.g && g.g.indexOf("t:") === 0 ? g.g.slice(2) : DM.t(g.name), s: g.s, n: g.n };
              }),
              l.leerQ,
            ),
          ),
        );
      },
      function () {
        /* offline: Karte bleibt leer */
      },
    );
  }

  DM.view("pmatches", { tab: { de: "Matches", en: "Matches" }, nur: "papier", order: 20, render: matchesView });
  DM.deckSlot("pergebnis", { nur: "papier", order: 10, render: schnell });
  DM.deckSlot("psiegquote", { nur: "papier", order: 11, render: quote });
})();
