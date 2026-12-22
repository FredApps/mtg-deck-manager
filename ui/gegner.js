/* Gegner-Helfer v1.0.0 / opponent helpers
   DE: gemeinsam fuer matches.js und papiermatches.js: Archetypen laden, Namen, Gegner-Auswahl, Quotenliste. Bereitstellung als window.DMGegner (DM ist eingefroren).
   EN: shared by matches.js and papiermatches.js: load archetypes, names, opponent select, rate list. Exposed as window.DMGegner (DM is frozen). */
(function () {
  "use strict";
  const DM = window.DM;
  if (!DM) return;
  const h = DM.h;
  let archP = null;
  // Fehlerantwort ist ein Objekt -> leere Liste; bei Fehler beim naechsten Mal neu laden
  const archetypen = () => {
    if (!archP)
      archP = DM.api
        .get("/api/archetypen")
        .then((a) => (Array.isArray(a) ? a : []))
        .catch(() => {
          archP = null;
          return [];
        });
    return archP;
  };
  const namen = (arch) => Object.fromEntries(arch.map((a) => [a.id, DM.t(a.name)]));
  const gegnerSelect = (arch, wert, l, onchange, attr) => {
    const s = h(
      "select",
      Object.assign({ "aria-label": l.geg, onchange: onchange }, attr),
      h("option", { value: "" }, l.gegAus),
      arch.map((a) => h("option", { value: a.id }, DM.t(a.name))),
    );
    s.value = wert || "";
    return s;
  };
  const quoteListe = (zeilen, leer) => {
    if (!zeilen.length) return h("p", { class: "hint" }, leer || "");
    return h(
      "ul",
      { class: "bars" },
      zeilen.map((z) => {
        const p = Math.round((100 * z.s) / z.n);
        return h(
          "li",
          null,
          h("span", null, z.name),
          // unter 3 Spielen sagt der Balken wenig: gedaempft / under 3 games the bar is dimmed
          h("span", { class: "bar", style: z.n < 3 ? "opacity:.4" : "" }, h("i", { style: "--w:" + p })),
          h("span", { class: "v" }, z.s + "–" + (z.n - z.s) + " · " + p + " %"),
        );
      }),
    );
  };
  window.DMGegner = Object.freeze({ archetypen, namen, gegnerSelect, quoteListe });
})();
