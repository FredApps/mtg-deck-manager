/* forge.js 1.1.0: Aktion "Nach Forge" und Abschnitt "Gegen Meta testen (Forge KI)" / action "To Forge" and section "Test against meta (Forge AI)".
   DE: Exportiert das Deck als DM-*.dck nach Forge und startet KI-Testspiele gegen Meta-Decks (POST /api/forge/export, /api/forge/sim,
       GET /api/forge/status). Alles aus, wenn Forge nicht installiert ist; der Meta-Test ist bei Commander-/Brawl-Decks aus (Export bleibt).
   EN: Exports the deck to Forge as DM-*.dck and runs AI test games against meta decks. Everything is off without Forge; the meta test is off for Commander/Brawl decks (export stays).
   Einbindung / include: <script src="ui/forge.js"></script> nach ui/deck-aktionen.js. Text nur per textContent (DM.h). */
(function () {
  "use strict";
  const DM = window.DM;
  if (!DM || !DM.APP) return;
  const h = DM.h,
    q = encodeURIComponent;
  const TX = {
    de: {
      knopf: "Nach Forge",
      tip: "Deck als DM-*.dck in den Forge-Deckordner schreiben",
      ok: (n) => "In Forge unter " + n + " gespeichert.",
      fehl: "Export nach Forge fehlgeschlagen.",
      titel: "Gegen Meta testen (Forge KI)",
      partien: "Partien je Gegner",
      gegner: "Gegner",
      start: "Testspiele starten",
      lauf: (a, b) => "Läuft … " + a + " von " + b + " Gegnern",
      hinweis: "Forge-KI gegen Forge-KI, zeigt Tendenzen, nicht dein Spiel.",
      kopf: ["Gegner", "S–N", "Ø Züge"],
      fehlt: (n) => n + " Karten Forge unbekannt",
      keine: "Mindestens einen Gegner wählen.",
      sfehl: "Start fehlgeschlagen.",
    },
    en: {
      knopf: "To Forge",
      tip: "Write the deck as DM-*.dck into the Forge deck folder",
      ok: (n) => "Saved in Forge as " + n + ".",
      fehl: "Export to Forge failed.",
      titel: "Test against meta (Forge AI)",
      partien: "Games per opponent",
      gegner: "Opponents",
      start: "Start test games",
      lauf: (a, b) => "Running … " + a + " of " + b + " opponents",
      hinweis: "Forge AI against Forge AI: shows tendencies, not your own play.",
      kopf: ["Opponent", "W–L", "Avg turns"],
      fehlt: (n) => n + " cards unknown to Forge",
      keine: "Pick at least one opponent.",
      sfehl: "Start failed.",
    },
  };
  const tx = () => TX[DM.lang()] || TX.en;
  const css = document.createElement("style");
  css.textContent =
    ".fg-opp{display:flex;flex-wrap:wrap;gap:4px 16px;margin:12px 0}" +
    ".fg-opp label{display:inline-flex;align-items:center;gap:8px;min-height:32px;font:400 14px/20px var(--d)}" +
    ".fg-bar{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center}" +
    ".fg-t td:nth-child(n+2),.fg-t th:nth-child(n+2){white-space:nowrap;font-variant-numeric:tabular-nums}";
  document.head.append(css);

  let inst = null; // null = unbekannt, true/false nach der ersten Statusabfrage
  const holen = (d) => DM.api.get("/api/forge/status?modus=" + q(d.modus) + "&deck=" + q(d.id));
  const pruefen = (d) => {
    if (inst !== null) return;
    inst = false; // Platzhalter gegen Doppelabfrage
    holen(d)
      .then((r) => {
        inst = !!(r && r._http === 200 && r.installiert);
        if (inst) DM.refresh();
        else if (!r || r._http !== 200) inst = null; // Fehlschlag: beim naechsten Zeichnen neu fragen
      })
      .catch(() => {
        inst = null;
      });
  };
  const sichtbar = (d) => !!d && Array.isArray(d.cards) && d.cards.length > 0;
  const testbar = (d) => sichtbar(d) && !d.cmd; // Meta-Test nur ohne Kommandozone: die Meta-Decks sind 60er-Decks

  DM.aktion("forge", {
    order: 70,
    render: (d, zeile) => {
      if (!sichtbar(d)) return null;
      pruefen(d);
      if (!inst) return null;
      const l = tx();
      return h(
        "button",
        {
          type: "button",
          class: "btn",
          id: "dForge",
          title: l.tip,
          "aria-label": l.knopf,
          onclick: async () => {
            let r;
            try {
              r = await DM.api.post("/api/forge/export", { modus: d.modus, deck: d.id });
            } catch {
              r = null;
            }
            const ok = !!r && r._http === 200 && typeof r.datei === "string";
            if (zeile) zeile.replaceChildren(h("span", { class: "sw-st" + (ok ? "" : " bad"), role: "status" }, ok ? l.ok(r.datei) : (r && r.fehler && DM.t(r.fehler)) || l.fehl));
          },
        },
        DM.ico("pc"),
        h("span", { class: "bl" }, l.knopf),
      );
    },
  });

  function tabelle(l, ergebnisse, namen) {
    const zeilen = ergebnisse.map((e) => {
      const gesamt = (e.s || 0) + (e.n || 0);
      const wert = e.fehler
        ? h("td", { colspan: "2", class: "bad" }, DM.t(e.fehler))
        : [
            h("td", null, e.s + "–" + e.n + " · " + (gesamt ? Math.round((100 * e.s) / gesamt) : 0) + " %"),
            h("td", null, e.zuege == null ? "–" : String(e.zuege).replace(".", DM.lang() === "de" ? "," : ".")),
          ];
      const fehlt = Array.isArray(e.fehlt) && e.fehlt.length ? h("small", { class: "hint", title: e.fehlt.join(", ") }, " · " + l.fehlt(e.fehlt.length)) : null;
      return h("tr", null, h("td", null, namen[e.gegner] || e.gegner, fehlt), wert);
    });
    return h("div", { class: "tblw" }, h("table", { class: "tbl fg-t" }, h("thead", null, h("tr", null, l.kopf.map((k) => h("th", null, k)))), h("tbody", null, zeilen)));
  }

  DM.deckSlot("forge", {
    order: 90,
    render: (d, el) => {
      if (!testbar(d)) return;
      const l = tx();
      const box = h("div", { class: "card", hidden: true });
      const meld = h("p", { class: "hint", "aria-live": "polite" });
      const ergebnis = h("div");
      el.append(box);
      let partien = 10,
        namen = {},
        wahl = new Set();
      const knopf = h("button", { type: "button", class: "btn copy prim" }, l.start);
      const seg = h("div", { class: "seg", role: "group", "aria-label": l.partien });
      const opp = h("div", { class: "fg-opp" });
      const segZeichnen = () =>
        seg.replaceChildren(
          ...[5, 10, 20].map((n) =>
            h("button", { type: "button", "aria-pressed": n === partien ? "true" : "false", onclick: () => {
                partien = n;
                segZeichnen();
              },
            }, String(n)),
          ),
        );
      const zeigen = (r) => {
        ergebnis.replaceChildren(r.ergebnisse.length ? tabelle(l, r.ergebnisse, namen) : "");
        knopf.disabled = r.laeuft;
        meld.textContent = r.laeuft ? l.lauf(r.fortschritt.fertig, r.fortschritt.gesamt) : "";
      };
      const abfrage = async () => {
        let r;
        try {
          r = await holen(d);
        } catch {
          return;
        }
        if (!r || r._http !== 200) return;
        zeigen(r);
        if (r.laeuft && el.isConnected) setTimeout(abfrage, 2000);
      };
      knopf.onclick = async () => {
        if (!wahl.size) {
          meld.textContent = l.keine;
          return;
        }
        knopf.disabled = true;
        let r;
        try {
          r = await DM.api.post("/api/forge/sim", { modus: d.modus, deck: d.id, gegner: [...wahl], partien });
        } catch {
          r = null;
        }
        if (r && r._http === 409) meld.textContent = (r.fehler && DM.t(r.fehler)) || l.lauf(0, 0); // anderer Lauf aktiv
        if (r && (r._http === 202 || r._http === 409)) abfrage();
        else {
          knopf.disabled = false;
          meld.textContent = (r && r.fehler && DM.t(r.fehler)) || l.sfehl;
        }
      };
      holen(d)
        .then((r) => {
          if (!r || r._http !== 200 || !r.installiert) return;
          r.gegner.forEach((g) => {
            namen[g.id] = g.name;
            wahl.add(g.id);
          });
          opp.replaceChildren(
            ...r.gegner.map((g) =>
              h("label", null, h("input", { type: "checkbox", checked: true, onchange: (e) => (e.target.checked ? wahl.add(g.id) : wahl.delete(g.id)) }), g.name),
            ),
          );
          segZeichnen();
          box.append(
            h("h2", null, l.titel),
            h("div", { class: "fg-bar" }, h("span", { class: "hint" }, l.partien), seg),
            h("div", { class: "hint" }, l.gegner),
            opp,
            h("div", { class: "fg-bar" }, knopf, meld),
            ergebnis,
            h("p", { class: "hint" }, l.hinweis),
          );
          box.hidden = false;
          zeigen(r);
          if (r.laeuft) abfrage();
        })
        .catch(() => {});
    },
  });
})();
