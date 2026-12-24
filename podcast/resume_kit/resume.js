/* Scènes animées des résumés. Chaque <figure class="scene"> porte ses données en JSON (catalogue : podcast/scenes.py).
 * Un type de scène = une fonction (vue, d, x) qui dessine et renvoie { montrer(i, anime) } : l'état de l'étape i.
 * montrer(i) ne dépend que de i : on peut avancer, reculer ou redessiner (changement de largeur) à tout moment. */
(() => {
"use strict";
const FR = document.documentElement.lang !== "en";
const L = FR
  ? { lire: "Lire l’animation", pause: "Mettre en pause", revoir: "Revoir depuis le début", prec: "Étape précédente", suiv: "Étape suivante", etape: (i, n) => `Étape ${i} sur ${n}`,
      atoi: "À toi", temp: "Température", tirer: "Tirer un mot", pasage: "Taille du pas", lancer: "Lancer", bruit: "Bruit", erreur: "erreur", reglage: "réglage", attendu: "attendu",
      essais: (n) => `${n} pas`, touche: "Touche un point pour voir ses plus proches voisins.", toucheMot: "Touche un mot souligné pour voir ce qu’il regarde.", moi: "Toi", assistant: "Assistant", outil: "Outil", piege: "Texte piégé" }
  : { lire: "Play the animation", pause: "Pause", revoir: "Replay from the start", prec: "Previous step", suiv: "Next step", etape: (i, n) => `Step ${i} of ${n}`,
      atoi: "Your turn", temp: "Temperature", tirer: "Draw a word", pasage: "Step size", lancer: "Run", bruit: "Noise", erreur: "error", reglage: "setting", attendu: "expected",
      essais: (n) => `${n} steps`, touche: "Tap a point to see its nearest neighbours.", toucheMot: "Tap an underlined word to see what it looks at.", moi: "You", assistant: "Assistant", outil: "Tool", piege: "Booby-trapped text" };
const calme = matchMedia("(prefers-reduced-motion: reduce)");
const borne = (v, a, b) => Math.max(a, Math.min(b, v));
const doux = t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
const nf = (v, d = 2) => v.toLocaleString(FR ? "fr-FR" : "en-US", d && v && Math.abs(v) < .01 ? { maximumSignificantDigits: 2 } : { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : d });
const pct = v => { const x = v * 100; return (x > 0 && x < 1 ? (FR ? "< 1" : "<1") : nf(x, 0)) + (FR ? " %" : "%"); };
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;

const remplir = (e, at, enf) => {
  for (const [k, v] of Object.entries(at || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...enf.flat().filter(c => c != null && c !== false));
  return e;
};
const h = (t, at, ...enf) => remplir(document.createElement(t), at, enf);
const s = (t, at, ...enf) => remplir(document.createElementNS("http://www.w3.org/2000/svg", t), at, enf);
const svg = (W, H) => s("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" });
const hasard = g => () => { g = g + 0x6D2B79F5 | 0; let t = Math.imul(g ^ g >>> 15, 1 | g); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const toile = document.createElement("canvas").getContext("2d");
const large = (txt, px, gras) => { toile.font = `${gras ? 700 : 400} ${px}px system-ui,-apple-system,"Segoe UI",Roboto,sans-serif`; return toile.measureText(txt).width; };
/** Coupe un texte en lignes d'au plus w pixels. */
const lignes = (txt, w, px, gras) => {
  const out = []; let l = "";
  for (const m of String(txt).split(" ")) { const e = l ? l + " " + m : m; if (l && large(e, px, gras) > w) { out.push(l); l = m; } else l = e; }
  out.push(l); return out;
};
const texte = (x, y, ls, at, pas) => s("text", { x, y, ...at }, ls.map((l, i) => s("tspan", { x, dy: i ? pas : 0 }, l)));
const curseur = (nom, min, max, step, val, fmt, on) => {
  const o = h("output", {}, fmt(val));
  const c = h("input", { type: "range", min, max, step, value: val, oninput: () => { o.textContent = fmt(+c.value); on(+c.value); } });
  return { el: h("label", {}, h("span", {}, nom), c, o), mettre: v => { c.value = v; o.textContent = fmt(v); }, get v() { return +c.value; } };
};
const legende = noms => h("div", { class: "legende" }, noms.map(([n, k]) => h("span", { class: "k" + Math.min(k, 3) }, h("i"), n)));

const SCENES = {

  /* Des boîtes reliées par des flèches ; un objet passe de l'une à l'autre. En ligne, en colonne, ou en boucle. */
  flux(vue, d, x) {
    const n = d.noeuds.length, W = x.W, r = rem(), boucle = !!d.boucle, lw = (W - (n - 1) * 2.4 * r) / n,
      motLong = Math.max(...[...d.noeuds.flatMap(o => [o.nom, o.detail || ""]), ...d.etapes.map(e => e.objet || "")].flatMap(t => t.split(" ")).map(m => large(m, .95 * r, true))),
      ligne = !boucle && W / n >= 7.2 * r && motLong + 2.2 * r <= lw;
    const cadre = h("div", { class: "flux", style: "position:relative" }), g = svg(W, 10); g.style.cssText = "position:absolute;inset:0;overflow:visible";
    const paquet = h("div", { class: "paquet" });
    const rangee = !boucle && !ligne && W >= 24 * r; // en colonne, l'objet se pose à droite du nom
    const largeur = boucle ? Math.min(12 * r, W * (n > 4 ? .36 : .4)) : ligne ? lw : Math.min(W, 30 * r);
    const nds = d.noeuds.map((o, i) => {
      const objs = d.etapes.map(e => e.actif === i && e.objet || "");
      return h("div", { class: "nd" + (rangee ? " rangee" : ""), style: `width:${largeur}px` }, h("div", {}, h("b", {}, o.nom), o.detail && h("small", {}, o.detail)),
        objs.some(Boolean) && h("div", { class: "objets" }, objs.map(t => h("span", {}, t))));
    });
    cadre.append(g, ...nds, paquet); vue.append(cadre);
    const H = nds.map(e => e.offsetHeight), hm = Math.max(...H); let haut, pos;
    if (ligne) { haut = hm; pos = nds.map((_, i) => [largeur / 2 + i * (largeur + 2.4 * r), hm / 2]); }
    else if (!boucle) { let y = 0; pos = H.map(v => { const p = [W / 2, y + v / 2]; y += v + 2.3 * r; return p; }); haut = y - 2.3 * r; }
    else {
      // Boucle : un tour dans le sens des aiguilles ; rayon vertical assez grand pour que les boîtes ne se touchent pas.
      const a = i => -Math.PI / 2 + i * 2 * Math.PI / n, rx = Math.min((W - largeur) / 2, 15 * r);
      let ry = hm * .75;
      for (; ry < 900; ry += 6) {
        let ok = true;
        for (let i = 0; i < n && ok; i++) for (let j = i + 1; j < n; j++) {
          const dx = Math.abs(rx * (Math.cos(a(i)) - Math.cos(a(j)))), dy = Math.abs(ry * (Math.sin(a(i)) - Math.sin(a(j))));
          if (dx < largeur + 1.6 * r && dy < (H[i] + H[j]) / 2 + 1.9 * r) { ok = false; break; }
        }
        if (ok) break;
      }
      pos = nds.map((_, i) => [W / 2 + rx * Math.cos(a(i)), ry * Math.sin(a(i))]);
      const y0 = Math.min(...pos.map((p, i) => p[1] - H[i] / 2)); pos.forEach(p => p[1] -= y0);
      haut = Math.max(...pos.map((p, i) => p[1] + H[i] / 2));
    }
    cadre.style.height = haut + "px"; g.setAttribute("height", haut); g.setAttribute("viewBox", `0 0 ${W} ${haut}`);
    nds.forEach((e, i) => { e.style.left = pos[i][0] - largeur / 2 + "px"; e.style.top = pos[i][1] - (ligne ? hm : H[i]) / 2 + "px"; if (ligne) e.style.height = hm + "px"; });
    /* point où la droite a→b sort de la boîte a */
    const bord = (a, b, m) => {
      const [x1, y1] = pos[a], [x2, y2] = pos[b], dx = x2 - x1, dy = y2 - y1, k = Math.min(dx ? (largeur / 2 + m) / Math.abs(dx) : 9, dy ? ((ligne ? hm : H[a]) / 2 + m) / Math.abs(dy) : 9);
      return [x1 + dx * k, y1 + dy * k];
    };
    const segment = (a, b) => [bord(a, b, 5), bord(b, a, 7)];
    for (let i = 0; i < (boucle ? n : n - 1); i++) {
      const [p, q] = segment(i, (i + 1) % n), an = Math.atan2(q[1] - p[1], q[0] - p[0]);
      const f = (r, o) => `${q[0] + r * Math.cos(an + o)},${q[1] + r * Math.sin(an + o)}`;
      g.append(s("line", { class: "lien", x1: p[0], y1: p[1], x2: q[0] - 6 * Math.cos(an), y2: q[1] - 6 * Math.sin(an) }), s("polygon", { class: "pointe", points: `${q[0]},${q[1]} ${f(-10, .5)} ${f(-10, -.5)}` }));
    }
    const allumer = i => {
      const vus = new Set(d.etapes.slice(0, i).map(e => e.actif)), a = d.etapes[i].actif;
      nds.forEach((e, k) => { e.classList.toggle("vu", a == null || vus.has(k)); e.classList.toggle("on", k === a);
        e.querySelectorAll(".objets span").forEach((o, j) => o.classList.toggle("on", j === i && k === a)); });
    };
    return { montrer(i, anime) {
      const a = d.etapes[i].actif, av = i ? d.etapes[i - 1].actif : null;
      paquet.style.opacity = 0;
      if (anime && a != null && av != null && a !== av) {
        // Entre voisins, l'objet suit la flèche ; sinon il va tout droit.
        const [p, q] = segment(av, a);
        x.anime(850, t => { paquet.style.opacity = t < 1 ? 1 : 0; paquet.style.transform = `translate(${p[0] + (q[0] - p[0]) * t}px,${p[1] + (q[1] - p[1]) * t}px)`; if (t >= 1) allumer(i); });
      } else allumer(i);
    } };
  },

  /* Un texte qui se découpe en tokens, puis devient une suite de nombres. */
  jetons(vue, d) {
    const jt = h("div", { class: "jt" }, d.morceaux.map((m, i) => h("span", { class: "k" + i % 3 }, m, h("small", {}, d.numeros ? d.numeros[i] : "\u00a0"))));
    vue.append(jt);
    jt.className = "jt coupe ids"; jt.style.minHeight = jt.offsetHeight + "px"; jt.className = "jt";
    return { montrer(i) {
      const e = d.etapes[i], on = new Set(e.surligne || []);
      jt.classList.toggle("coupe", e.vue !== "texte"); jt.classList.toggle("ids", e.vue === "nombres"); jt.classList.toggle("focus", on.size > 0);
      [...jt.children].forEach((c, k) => c.classList.toggle("on", on.has(k)));
    } };
  },

  /* Le mot suivant : des probabilités, une température, un tirage. */
  probabilites(vue, d, x) {
    const trou = h("span", { class: "trou" }, h("b", {}, "\u00a0")), n = d.choix.length, tirages = Array(n).fill(0);
    const tas = d.choix.map(c => h("div", { class: "li" }, h("span", {}, c.mot), h("span", { class: "v" }), h("div", { class: "rail" }, h("i"))));
    vue.append(h("p", { class: "phrase" }, d.debut + " ", trou), h("div", { class: "bars" }, tas));
    let P = d.choix.map(c => c.p);
    const a = T => { const w = d.choix.map(c => c.p > 0 ? Math.exp(Math.log(c.p) / T) : 0), t = w.reduce((u, v) => u + v, 0); return w.map(v => v / t); };
    const peindre = q => { P = q; const m = 1; tas.forEach((l, i) => { l.querySelector("i").style.width = q[i] / m * 100 + "%"; l.querySelector(".v").replaceChildren(pct(q[i]), tirages[i] ? h("em", {}, "× " + tirages[i]) : ""); }); };
    const vers = (q, anime) => { const p0 = P; x.anime(anime ? 700 : 0, t => peindre(q.map((v, i) => p0[i] + (v - p0[i]) * t))); };
    const poser = (k, anime) => { trou.replaceChildren(h("b", { class: anime ? "tombe" : "" }, k == null ? "\u00a0" : d.choix[k].mot)); tas.forEach((l, i) => l.classList.toggle("on", i === k)); };
    const c = curseur(L.temp, .1, 2, .1, 1, v => nf(v, 1), v => { x.main(); tirages.fill(0); poser(null); x.fin(); peindre(a(v)); });
    x.essai(c.el, h("button", { type: "button", class: "bt", onclick: () => {
      x.main(); x.fin(); const u = Math.random(); let t = 0, k = P.findIndex(p => (t += p) > u); if (k < 0) k = P.indexOf(Math.max(...P));
      tirages[k]++; peindre(P); poser(k, true);
    } }, L.tirer));
    return { montrer(i, anime) {
      const e = d.etapes[i], T = e.temperature || 1; tirages.fill(0); c.mettre(T); vers(a(T), anime);
      poser(e.tire ?? null, anime);
    } };
  },

  /* Une carte où la distance veut dire quelque chose. */
  carte(vue, d, x) {
    const W = x.W, H = Math.round(Math.min(W * .78, 400)), r = rem(), m = 1.1 * r, g = svg(W, H); g.classList.add("carte");
    const px = d.points.map(p => [m + p.x / 100 * (W - 2 * m), H - m - p.y / 100 * (H - 2 * m)]);
    g.append(s("rect", { x: .5, y: .5, width: W - 1, height: H - 1, rx: 10, fill: "none", stroke: "var(--trait)" }));
    const liens = s("g"), groupes = [...new Set(d.points.map(p => p.groupe || 0))]; g.append(liens);
    // Étiquettes : la première position libre parmi droite, gauche, dessus, dessous.
    const pris = px.map(([a, b]) => [a - 8, b - 8, a + 8, b + 8]), t = .88 * r;
    const els = d.points.map((p, i) => {
      const [cx, cy] = px[i], w = large(p.nom, t) + 4; let best = null, cout = 1e9;
      for (const [lx, ly, an] of [[cx + 11, cy + t * .35, "start"], [cx - 11, cy + t * .35, "end"], [cx, cy - 12, "middle"], [cx, cy + 11 + t, "middle"], [cx + 8, cy - 9, "start"], [cx - 8, cy - 9, "end"], [cx + 8, cy + 9 + t * .7, "start"], [cx - 8, cy + 9 + t * .7, "end"]]) {
        const x0 = an === "start" ? lx : an === "end" ? lx - w : lx - w / 2, b = [x0, ly - t, x0 + w, ly + 3];
        let c = Math.max(0, 3 - b[0]) * 50 + Math.max(0, b[2] - W + 3) * 50 + Math.max(0, 3 - b[1]) * 50 + Math.max(0, b[3] - H + 3) * 50;
        pris.forEach((q, k) => { if (k !== i) c += Math.max(0, Math.min(b[2], q[2]) - Math.max(b[0], q[0])) * Math.max(0, Math.min(b[3], q[3]) - Math.max(b[1], q[1])); });
        if (c < cout - .01) { cout = c; best = [lx, ly, an, b]; }
      }
      pris.push(best[3]);
      const e = s("g", { class: `p k${Math.min(p.groupe || 0, 3)}`, onclick: () => { x.main(); x.fin(); proches(i); } }, s("circle", { cx, cy, r: 18, fill: "transparent" }), s("circle", { class: "d", cx, cy, r: 6 }), s("text", { class: "nm halo", x: best[0], y: best[1], "text-anchor": best[2] }, p.nom));
      return e;
    });
    g.append(...els); vue.append(g);
    if (d.groupes?.length > 1) vue.append(legende(groupes.sort().map(k => [d.groupes[k], k])));
    const trait = (a, b, fl) => {
      const [x1, y1] = px[a], [x2, y2] = px[b], an = Math.atan2(y2 - y1, x2 - x1), l = Math.hypot(x2 - x1, y2 - y1) - 9;
      const e = s("g", {}, s("line", { x1, y1, x2: x1, y2: y1, stroke: "var(--vif)", "stroke-width": fl ? 2.5 : 2, "stroke-dasharray": fl ? null : "5 4" }), fl && s("path", { d: "M0 0L-11 -5L-11 5Z", fill: "var(--vif)" }));
      liens.append(e);
      return t => { const ex = x1 + Math.cos(an) * l * t, ey = y1 + Math.sin(an) * l * t; e.firstChild.setAttribute("x2", ex); e.firstChild.setAttribute("y2", ey); e.lastChild.tagName === "path" && e.lastChild.setAttribute("transform", `translate(${ex} ${ey}) rotate(${an * 57.2958})`); };
    };
    const etat = (montre, cible, voisins, fleches, anime) => {
      const vis = new Set(montre || d.points.map((_, i) => i)), foc = new Set([cible, ...(voisins || []), ...(fleches || []).flat()].filter(v => v != null));
      foc.forEach(v => vis.add(v));
      els.forEach((e, i) => { e.classList.toggle("off", !vis.has(i)); e.classList.toggle("gris", vis.has(i) && foc.size > 0 && !foc.has(i)); e.classList.toggle("cible", i === cible); });
      liens.replaceChildren();
      const ts = [...(cible == null ? [] : (voisins || []).map(v => trait(cible, v))), ...(fleches || []).map(([p, q]) => trait(p, q, true))];
      if (ts.length) x.anime(anime ? 800 : 0, t => ts.forEach(f => f(t)));
    };
    const proches = i => etat(null, i, px.map((p, k) => [Math.hypot(p[0] - px[i][0], p[1] - px[i][1]), k]).filter(v => v[1] !== i).sort((p, q) => p[0] - q[0]).slice(0, 3).map(v => v[1]), null, true);
    x.essai(h("strong", {}, L.atoi), h("span", {}, L.touche));
    return { montrer(i, anime) { const e = d.etapes[i]; etat(e.montre, e.cible, e.voisins, e.fleches, anime); } };
  },

  /* Un mot « regarde » les autres : l'épaisseur du lien est le poids. */
  attention(vue, d, x) {
    const lien = d.mots.map((_, k) => d.etapes.findIndex(e => e.de === k)), at = h("div", { class: "att" }), g = svg(x.W, 10);
    const bs = d.mots.map((m, k) => h("button", { type: "button", tabindex: lien[k] < 0 ? -1 : null, "data-ok": lien[k] >= 0, onclick: () => { if (lien[k] >= 0) { x.main(); x.aller(lien[k]); } } }, m, h("small")));
    const boite = h("div", { class: "attention", style: "position:relative" }, g, at); at.append(...bs); vue.append(boite);
    const H = at.offsetHeight, c = bs.map(b => [b.offsetLeft + b.offsetWidth / 2, b.offsetTop]); g.setAttribute("height", H); g.setAttribute("viewBox", `0 0 ${x.W} ${H}`);
    if (new Set(lien.filter(v => v >= 0)).size > 1) x.essai(h("strong", {}, L.atoi), h("span", {}, L.toucheMot));
    return { montrer(i, anime) {
      const e = d.etapes[i], de = e.de; g.replaceChildren();
      const m = de == null ? 1 : Math.max(...e.poids.filter((_, k) => k !== de), .01);
      bs.forEach((b, k) => {
        const p = de == null ? 0 : e.poids[k]; b.classList.toggle("src", k === de);
        b.style.backgroundColor = p > 0 ? `color-mix(in srgb,var(--c0) ${Math.round(12 + 55 * Math.min(1, p / m))}%,transparent)` : "";
        b.style.opacity = de == null || k === de || p >= m * .25 ? 1 : .6;
        b.querySelector("small").textContent = de != null && p >= .01 ? pct(p) : "";
      });
      if (de == null) return;
      const arcs = e.poids.map((p, k) => {
        if (k === de || p < .02) return null;
        const [x1, y1] = c[de], [x2, y2] = c[k], up = Math.min(y1, y2) - borne(Math.abs(x2 - x1) * .3 + 12, 18, 2.9 * rem());
        const a = s("path", { class: "arc", d: `M${x1} ${y1 - 3}C${x1 + (x2 - x1) * .15} ${up} ${x2 - (x2 - x1) * .15} ${up} ${x2} ${y2 - 3}`, pathLength: 1, "stroke-width": 1 + 6 * p / m, opacity: .35 + .6 * p / m, "stroke-dasharray": "1 1" });
        g.append(a); return a;
      }).filter(Boolean);
      x.anime(anime ? 900 : 0, t => arcs.forEach(a => a.setAttribute("stroke-dashoffset", 1 - t)));
    } };
  },

  /* Réseau de neurones : le signal avance, l'erreur revient, les poids bougent. */
  reseau(vue, d, x) {
    const W = x.W, r = rem(), C = d.couches, nm = Math.max(...C.map(c => c.n)), pas = borne(17 * r / nm, 1.8 * r, 3.4 * r), haut = 2.9 * r, H = haut + nm * pas + .4 * r, g = svg(W, H), al = hasard(7);
    const sor = d.sorties || [], ent = d.entrees || [], t = .86 * r;
    // Étroit : les noms passent au-dessus des neurones, et le score dessous, pour laisser toute la largeur au réseau.
    const serre = W < 27 * r && ent.length + sor.length > 0;
    const mg = ent.length && !serre ? Math.min(W * .27, Math.max(...ent.map(v => large(v, t))) + 1.4 * r) : 1.8 * r;
    const md = sor.length && !serre ? Math.min(W * .4, Math.max(...sor.map(v => large(v + " 100 %", t, true))) + 1.7 * r) : 1.8 * r;
    const X = i => mg + i * (W - mg - md) / (C.length - 1), Y = (i, k) => haut + (nm - C[i].n) * pas / 2 + (k + .5) * pas;
    const act = C.map(c => Array.from({ length: c.n }, () => .25 + .75 * al())), liens = [];
    const gl = s("g"), gp = s("g"), gn = s("g"); g.append(gl, gp, gn);
    for (let i = 0; i < C.length - 1; i++) for (let a = 0; a < C[i].n; a++) for (let b = 0; b < C[i + 1].n; b++) {
      const p = .15 + al() * .85, q = borne(p + (al() - .5) * 1.1, .08, 1.2), e = s("line", { x1: X(i), y1: Y(i, a), x2: X(i + 1), y2: Y(i + 1, b), stroke: "var(--encre-3)" });
      gl.append(e); liens.push({ e, i, a, b, p, q });
    }
    const cs = C.map((c, i) => Array.from({ length: c.n }, (_, k) => { const e = s("circle", { cx: X(i), cy: Y(i, k), r: Math.min(.62 * r, pas * .36), fill: "var(--carte)", stroke: "var(--encre-2)", "stroke-width": 1.5 }); gn.append(e); return e; }));
    const lc = (W - mg - md) / (C.length - 1) - 6;
    C.forEach((c, i) => { const ls = lignes(c.nom, Math.max(lc, 4 * r), .8 * r); g.append(texte(borne(X(i), Math.max(...ls.map(l => large(l, .8 * r))) / 2, W - Math.max(...ls.map(l => large(l, .8 * r))) / 2), .85 * r, ls, { class: "pt", "text-anchor": "middle" }, 1 * r)); });
    ent.forEach((v, k) => g.append(s("text", serre ? { class: "nm halo", x: X(0) - .7 * r, y: Y(0, k) - .95 * r } : { class: "nm", x: X(0) - r, y: Y(0, k) + t * .35, "text-anchor": "end" }, v)));
    const out = sor.map((v, k) => { const e = s("text", serre ? { class: "nm halo", x: X(C.length - 1) + .7 * r, y: Y(C.length - 1, k) - .95 * r, "text-anchor": "end" } : { class: "nm", x: X(C.length - 1) + r, y: Y(C.length - 1, k) + t * .35 }, v); g.append(e); return e; });
    vue.append(g);
    const poids = t => liens.forEach(l => { const v = l.p + (l.q - l.p) * t; l.e.setAttribute("stroke-width", .4 + 2.6 * v); l.e.setAttribute("stroke-opacity", .12 + .38 * v); });
    const neurones = (av, coul) => cs.forEach((c, i) => c.forEach((e, k) => { const f = borne(av - i, 0, 1) * act[i][k]; e.style.fill = f > 0 ? `color-mix(in srgb,var(${coul}) ${Math.round(f * 100)}%,var(--carte))` : "var(--carte)"; }));
    /* des impulsions qui parcourent les liens de la couche en cours (av : position en couches, 0 → dernière) */
    const pulser = (av, coul) => { gp.replaceChildren(); const i = Math.floor(av), f = av - i; if (f <= 0 || i >= C.length - 1) return; liens.forEach(l => { if (l.i === i && l.p > .35) gp.append(s("circle", { cx: X(i) + (X(i + 1) - X(i)) * f, cy: Y(i, l.a) + (Y(i + 1, l.b) - Y(i, l.a)) * f, r: 1.5 + 2 * l.p, fill: `var(${coul})` })); }); };
    return { montrer(i, anime) {
      const e = d.etapes[i], ph = e.phase, N = C.length - 1; let aj = d.etapes.slice(0, i).some(v => v.phase === "ajuste") ? 1 : 0;
      gp.replaceChildren(); if (ph !== "ajuste") poids(aj);
      const dernier = d.etapes.slice(0, i + 1).filter(v => v.scores).pop(), scores = dernier && ph !== "repos" ? dernier.scores : null;
      const ecrire = ok => out.forEach((o, k) => { o.replaceChildren(sor[k], scores && ok ? s("tspan", { "font-weight": 700, ...(serre ? { x: X(C.length - 1) - .95 * r, dy: 1.25 * r } : { dx: 5 }) }, pct(scores[k])) : ""); o.style.fill = ok && scores && scores[k] === Math.max(...scores) ? "var(--encre)" : "var(--encre-2)"; });
      if (ph === "avant") { ecrire(false); x.anime(anime ? 650 * N : 0, t => { neurones(t * N + (t >= 1 ? 1 : 0), "--c1"); pulser(t * N, "--c1"); if (t >= 1) ecrire(true); }, true); }
      else if (ph === "retour") { ecrire(true); neurones(N + 1, "--c1"); x.anime(anime ? 650 * N : 0, t => { pulser(N - t * N - .0001, "--c2"); cs.forEach((c, j) => c.forEach(o => o.style.stroke = j >= N - t * N - .01 ? "var(--c2)" : "")); }, true); }
      else { ecrire(true); neurones(ph === "repos" ? -1 : N + 1, "--c1"); if (ph === "ajuste") x.anime(anime ? 1300 : 0, t => poids(t)); }
      if (ph !== "retour") cs.flat().forEach(o => o.style.stroke = "");
      if (ph === "erreur") cs[N].forEach(o => o.style.stroke = "var(--c2)");
      cs.flat().forEach(o => o.setAttribute("stroke-width", o.style.stroke ? 2.5 : 1.5));
    } };
  },

  /* Courbes qui se tracent, avec repères, et lecture des valeurs au survol. */
  courbe(vue, d, x) {
    const W = x.W, r = rem(), H = Math.round(borne(W * .58, 15 * r, 20 * r)), t = .8 * r, multi = d.series.length > 1;
    const tous = d.series.flatMap(v => v.points), lx = !!d.x.log, ly = !!d.y.log;
    const f = (l, v) => l ? Math.log10(v) : v;
    const xs = tous.map(p => p[0]), ys = tous.map(p => p[1]), ax = [Math.min(...xs), Math.max(...xs)], ay = [ly ? Math.min(...ys) : Math.min(0, ...ys), Math.max(...ys)];
    if (ay[0] === ay[1]) ay[1]++;
    const crans = ([a, b], log, n) => {
      if (log) { const o = []; for (let k = Math.ceil(Math.log10(a) - 1e-9); k <= Math.log10(b) + 1e-9; k++) o.push(10 ** k); const p = Math.ceil(o.length / n); return o.filter((_, i) => i % p === 0); }
      const b0 = (b - a) / n, p = 10 ** Math.floor(Math.log10(b0)), q = [1, 2, 2.5, 5, 10].map(v => v * p).find(v => v >= b0), o = []; for (let v = Math.ceil(a / q - 1e-9) * q; v <= b + q * 1e-6; v += q) o.push(Math.abs(v) < q * 1e-6 ? 0 : v); return o;
    };
    if (!ly) ay[1] += (ay[1] - ay[0]) * .06;
    const court = v => { const a = Math.abs(v), M = FR ? [[1e12, " 000 Md"], [1e9, " Md"], [1e6, " M"]] : [[1e12, "T"], [1e9, "B"], [1e6, "M"]]; for (const [k, u] of M) if (a >= k) return (k === 1e12 && FR ? nf(v / 1e12) : nf(v / k)) + u; return nf(v); };
    const cy = crans(ay, ly, 4), mg = Math.max(...cy.map(v => large(court(v), t))) + 10, top = 3.1 * r, bas = 2.9 * r, md = .8 * r;
    const X = v => mg + (f(lx, v) - f(lx, ax[0])) / (f(lx, ax[1]) - f(lx, ax[0])) * (W - mg - md), Y = v => H - bas - (f(ly, v) - f(ly, ay[0])) / (f(ly, ay[1]) - f(ly, ay[0])) * (H - bas - top);
    const g = svg(W, H), id = "c" + Math.random().toString(36).slice(2), clip = s("rect", { x: 0, y: 0, width: 0, height: H }); g.style.touchAction = "pan-y";
    g.append(s("defs", {}, s("clipPath", { id }, clip)), s("text", { class: "pt", x: 0, y: t }, d.y.nom), s("text", { class: "pt", x: W - md, y: H - 5, "text-anchor": "end" }, d.x.nom));
    cy.forEach(v => g.append(s("line", { class: "gr", x1: mg, x2: W - md, y1: Y(v), y2: Y(v) }), s("text", { class: "pt", x: mg - 7, y: Y(v) + t * .35, "text-anchor": "end" }, court(v))));
    let fin = -99; if (d.x.graduations !== false) crans(ax, lx, Math.max(3, Math.floor(W / 95))).forEach(v => { const w = large(court(v), t) / 2, cx = borne(X(v), w, W - w); if (cx - w > fin + 6) { fin = cx + w; g.append(s("text", { class: "pt", x: cx, y: H - bas + t + 6, "text-anchor": "middle" }, court(v))); } });
    g.append(s("line", { class: "ax", x1: mg, x2: W - md, y1: H - bas, y2: H - bas }));
    // Interpolation monotone : la courbe passe par les points sans rebond inventé.
    const chemin = ps => {
      const p = ps.map(v => [X(v[0]), Y(v[1])]), n = p.length, k = [], m = [];
      for (let i = 0; i < n - 1; i++) k.push((p[i + 1][1] - p[i][1]) / (p[i + 1][0] - p[i][0]));
      for (let i = 0; i < n; i++) m.push(i === 0 ? k[0] : i === n - 1 ? k[n - 2] : k[i - 1] * k[i] <= 0 ? 0 : 2 * k[i - 1] * k[i] / (k[i - 1] + k[i]));
      let o = `M${p[0]}`; for (let i = 0; i < n - 1; i++) { const dx = (p[i + 1][0] - p[i][0]) / 3; o += `C${p[i][0] + dx} ${p[i][1] + m[i] * dx} ${p[i + 1][0] - dx} ${p[i + 1][1] - m[i + 1] * dx} ${p[i + 1]}`; } return o;
    };
    const cs = d.series.map((v, i) => s("path", { d: chemin(v.points), fill: "none", stroke: `var(--c${i})`, "stroke-width": 2.5, "stroke-linecap": "round", style: "transition:opacity .4s" }));
    const rep = s("g"), vis = s("line", { class: "ax", y1: top, y2: H - bas, opacity: 0 }); g.append(rep, vis, s("g", { "clip-path": `url(#${id})` }, cs));
    const cadre = h("div", { style: "position:relative" }, g), bulle = h("div", { class: "bulle" }); cadre.append(bulle); vue.append(cadre);
    const leg = multi && legende(d.series.map((v, i) => [v.nom, i])); if (leg) vue.append(leg);
    let cache = new Set(), limite = ax[1];
    const val = (ps, v) => { for (let i = 0; i < ps.length - 1; i++) if (v >= ps[i][0] && v <= ps[i + 1][0]) return ps[i][1] + (ps[i + 1][1] - ps[i][1]) * (v - ps[i][0]) / (ps[i + 1][0] - ps[i][0]); return null; };
    if (!d.illustratif) g.addEventListener("pointermove", ev => {
      const b = g.getBoundingClientRect(), mx = ev.clientX - b.left, cand = [...new Set(xs)].filter(v => v <= limite + 1e-9); if (!cand.length) return;
      const v = cand.reduce((p, q) => Math.abs(X(q) - mx) < Math.abs(X(p) - mx) ? q : p), li = d.series.map((o, i) => [o.nom, cache.has(i) ? null : val(o.points, v)]).filter(o => o[1] != null); if (!li.length) return;
      vis.setAttribute("x1", X(v)); vis.setAttribute("x2", X(v)); vis.setAttribute("opacity", 1); bulle.replaceChildren(h("b", {}, court(v)), ...li.flatMap(([n, w]) => [h("br"), `${n} : ${court(w)}`]));
      bulle.style.opacity = 1; bulle.style.top = top + "px"; bulle.style.left = borne(X(v) + 10, 0, W - bulle.offsetWidth) + "px"; if (X(v) + 10 + bulle.offsetWidth > W) bulle.style.left = Math.max(0, X(v) - 10 - bulle.offsetWidth) + "px";
    });
    g.addEventListener("pointerleave", () => { bulle.style.opacity = 0; vis.setAttribute("opacity", 0); });
    let l0 = ax[0];
    return { montrer(i, anime) {
      const e = d.etapes[i], but = e.jusqua ?? ax[1], on = e.series || d.series.map((_, k) => k), av = i ? d.etapes[i - 1] : null, neufs = on.some(k => av?.series && !av.series.includes(k));
      let de = !anime ? but : i === 0 || neufs ? ax[0] : Math.min(l0, but); limite = but; l0 = but;
      cache = new Set(d.series.map((_, k) => k).filter(k => !on.includes(k)));
      cs.forEach((c, k) => c.style.opacity = cache.has(k) ? 0 : 1); if (leg) [...leg.children].forEach((c, k) => c.style.opacity = cache.has(k) ? .3 : 1);
      rep.replaceChildren();
      if (e.repere) {
        const rx = X(e.repere.x), ls = lignes(e.repere.nom, Math.min(W * .5, 13 * r), t, true), w = Math.max(...ls.map(v => large(v, t, true))), dr = rx + 6 + w < W;
        rep.append(s("line", { x1: rx, x2: rx, y1: top - 4, y2: H - bas, stroke: "var(--vif)", "stroke-width": 2, "stroke-dasharray": "5 4" }), texte(dr ? rx : Math.min(rx, W) - 0, top - .55 * r - (ls.length - 1) * 1 * r, ls, { class: "pt fort", "text-anchor": dr ? "start" : "end", style: "fill:var(--encre)" }, 1 * r));
      }
      x.anime(anime ? 1500 : 0, t => { clip.setAttribute("width", X(ax[0]) + (X(de) - X(ax[0])) + (X(but) - X(de)) * t + (but >= ax[1] && t >= 1 ? 9 : 1)); rep.style.opacity = t; });
    } };
  },

  /* Barres horizontales qui poussent et changent de valeur. */
  barres(vue, d, x) {
    const n = d.barres.length, li = d.barres.map(b => h("div", { class: "li" }, h("span", {}, b.nom), h("span", { class: "v" }), h("div", { class: "rail" }, h("i"))));
    vue.append(h("div", { class: "bars" }, li));
    const toutes = [...d.barres.map(b => b.valeur), ...d.etapes.flatMap(e => e.valeurs || [])], M = d.max || Math.max(...toutes), m = Math.min(...toutes.filter(v => v > 0));
    const lg = v => d.log ? (v <= 0 ? 0 : (Math.log10(v) - Math.floor(Math.log10(m)) + .15) / (Math.log10(M) - Math.floor(Math.log10(m)) + .15)) : v / M;
    let V = Array(n).fill(0), long = Array(n).fill(0);
    const u = d.unite ? (/^[%€$]/.test(d.unite) && !FR ? "" : "\u00a0") + d.unite : "";
    return { montrer(i, anime) {
      const e = d.etapes[i], vis = new Set(e.montre || li.map((_, k) => k)), on = new Set(e.accent || []), but = e.valeurs || d.barres.map(b => b.valeur), v0 = anime ? V.slice() : but, l0 = anime ? long.slice() : but.map(lg);
      li.forEach((l, k) => { l.classList.toggle("off", !vis.has(k)); l.classList.toggle("on", on.has(k)); l.classList.toggle("gris", on.size > 0 && vis.has(k) && !on.has(k)); if (!vis.has(k)) { v0[k] = 0; l0[k] = 0; } });
      x.anime(anime ? 900 : 0, t => li.forEach((l, k) => {
        const c = vis.has(k) ? but[k] : 0, L1 = vis.has(k) ? lg(c) : 0; V[k] = v0[k] + (c - v0[k]) * t; long[k] = l0[k] + (L1 - l0[k]) * t;
        l.querySelector("i").style.width = borne(long[k] * 100, 0, 100) + "%"; l.querySelector(".v").textContent = nf(t >= 1 ? c : V[k], c % 1 ? 2 : 0) + u;
      }));
    } };
  },

  /* Une population de points : pour voir une proportion au lieu de la lire. */
  population(vue, d, x) {
    const W = x.W, N = d.groupes.reduce((a, b) => a + b.n, 0), H = Math.round(borne(W * .55, 200, 330)), dpr = Math.min(devicePixelRatio || 1, 2), c = h("canvas", { width: W * dpr, height: H * dpr, style: `width:${W}px;height:${H}px`, "aria-hidden": "true" }), k = c.getContext("2d"); k.scale(dpr, dpr);
    vue.append(c); const leg = legende(d.groupes.map((g, i) => [`${nf(g.n, 0)} ${g.nom}`, i])); vue.append(leg);
    const pts = d.groupes.flatMap((g, i) => Array.from({ length: g.n }, () => i)), al = hasard(11), mel = pts.map((_, i) => i); for (let i = N - 1; i > 0; i--) { const j = Math.floor(al() * (i + 1)); [mel[i], mel[j]] = [mel[j], mel[i]]; }
    const grille = (nb, w, hh, x0 = 0, y0 = 0) => { let cell = Math.min(Math.sqrt(w * hh / nb) * .97, 40), col = Math.max(1, Math.min(Math.floor(w / cell), Math.ceil(Math.sqrt(nb * w / hh)))); while (Math.ceil(nb / col) * cell > hh && cell > 1) { cell *= .97; col = Math.floor(w / cell); } const l = Math.ceil(nb / col), ox = x0 + (w - Math.min(col, nb) * cell) / 2, oy = y0 + (hh - l * cell) / 2; return i => [ox + (i % col + .5) * cell, oy + (Math.floor(i / col) + .5) * cell, cell * .37]; };
    const couleurs = () => ["--c0", "--c1", "--c2", "--c3"].map(css), fond = () => css("--trait");
    const but = e => {
      const iso = e.isole; if (iso?.length) {
        const gs = iso.map(i => d.groupes[i].n), w = W / iso.length, gri = iso.map((g, j) => grille(gs[j], w - 24, H - 8, j * w + 12, 4)), rr = Math.min(...gri.map(f => f(0)[2])), cpt = {};
        return pts.map((g, i) => { const j = iso.indexOf(g); if (j < 0) return [W / 2, H / 2, 0]; cpt[g] = (cpt[g] ?? -1) + 1; const q = gri[j](cpt[g]); return [q[0], q[1], Math.max(rr, 2)]; });
      }
      const f = grille(N, W, H); return pts.map((_, i) => f(e.trie ? i : mel[i]));
    };
    let P = null, coul = null;
    const rgb = v => { const n = parseInt(v.slice(1).length === 3 ? v.slice(1).replace(/./g, "$&$&") : v.slice(1), 16); return [n >> 16, n >> 8 & 255, n & 255]; };
    return { montrer(i, anime) {
      const e = d.etapes[i], on = new Set(e.montre || e.isole || []), B = but(e);
      if (!e.isole?.length) pts.forEach((g, j) => { if (on.has(g) && d.groupes[g].n < N * .02) B[j][2] = Math.max(B[j][2] * 1.8, 4); }); // un groupe rare reste visible
      const A = anime && P ? P.map(p => p.slice()) : B, C = couleurs(), F = fond(), c1 = pts.map(g => rgb(on.has(g) ? C[Math.min(g, 3)] : F)), c0 = anime && coul ? coul.map(v => v.slice()) : c1;
      [...leg.children].forEach((o, j) => o.style.opacity = on.has(j) ? 1 : .3);
      x.anime(anime ? 1200 : 0, t => { k.clearRect(0, 0, W, H); P = B.map((b, j) => b.map((v, q) => A[j][q] + (v - A[j][q]) * t)); coul = c1.map((v, j) => v.map((w, q) => c0[j][q] + (w - c0[j][q]) * t));
        P.forEach((p, j) => { if (p[2] < .2) return; k.fillStyle = `rgb(${coul[j].map(Math.round)})`; k.beginPath(); k.arc(p[0], p[1], p[2], 0, 7); k.fill(); }); });
    } };
  },

  /* Descente de gradient : une bille, une pente, une taille de pas. */
  descente(vue, d, x) {
    const W = x.W, r = rem(), H = Math.round(borne(W * .5, 13 * r, 18 * r)), g = svg(W, H), f = v => v * v / 2, X = v => W / 2 + v / 4 * (W / 2 - 14), Y = v => H - 2.6 * r - borne(f(v), 0, 8.3) / 8 * (H - 4.6 * r);
    let p = "M"; for (let v = -4; v <= 4.01; v += .1) p += `${X(v)} ${Y(v)} `;
    g.append(s("line", { class: "ax", x1: 8, x2: W - 8, y1: H - 1.6 * r, y2: H - 1.6 * r }), s("text", { class: "pt", x: W - 8, y: H - 4, "text-anchor": "end" }, (d.axe || L.reglage) + " →"), s("text", { class: "pt", x: W / 2, y: r, "text-anchor": "middle" }, "↑ " + (d.hauteur || L.erreur)), s("path", { d: p, fill: "none", stroke: "var(--encre-3)", "stroke-width": 2.5 }));
    const trace = s("g"), b = s("circle", { r: 8, fill: "var(--c0)", stroke: "var(--carte)", "stroke-width": 2 }), n = s("text", { class: "nm fort halo", "text-anchor": "middle" }); g.append(trace, b, n); vue.append(g);
    const PAS = { petit: .08, bon: .45, grand: 2.12 }, NB = 9;
    const placer = v => { b.setAttribute("cx", X(v)); b.setAttribute("cy", Y(v) - 8); };
    const aller = (pas, anime) => {
      const vs = [-3.2]; if (pas) for (let i = 0; i < NB; i++) { const v = vs[i] * (1 - pas); vs.push(borne(v, -4, 4)); if (Math.abs(v) > 4) break; }
      trace.replaceChildren(); n.textContent = ""; const m = vs.length - 1, pts = vs.slice(0, -1).map(v => { const c = s("circle", { cx: X(v), cy: Y(v) - 8, r: 4, fill: "var(--c0)", opacity: 0 }); trace.append(c); return c; });
      if (!m) return placer(vs[0]);
      x.anime(anime ? m * 420 : 0, t => { const u = t * m, i = Math.min(Math.floor(u), m - 1), k = doux(u - i); placer(vs[i] + (vs[i + 1] - vs[i]) * k); pts.forEach((c, j) => c.setAttribute("opacity", j <= i ? .4 : 0)); if (t >= 1) { n.textContent = L.essais(m); n.setAttribute("x", borne(X(vs[m]), 2.5 * r, W - 2.5 * r)); n.setAttribute("y", Math.max(Y(vs[m]) - 24, r * 2.2)); } }, true);
    };
    const c = curseur(L.pasage, .05, 2.2, .05, .45, v => nf(v), () => x.main());
    x.essai(c.el, h("button", { type: "button", class: "bt", onclick: () => { x.main(); x.fin(); aller(c.v, true); } }, L.lancer));
    return { montrer(i, anime) { const v = PAS[d.etapes[i].pas]; if (v) c.mettre(v); aller(v, anime); } };
  },

  /* Diffusion : du bruit pur à l'image. */
  bruit(vue, d, x) {
    const w = 160, H = 104, c = h("canvas", { width: w, height: H, "aria-hidden": "true", style: "width:100%;max-width:30rem;margin:0 auto;border-radius:10px;image-rendering:pixelated" }), k = c.getContext("2d");
    const gr = (a, b, y0, y1) => { const q = k.createLinearGradient(0, y0, 0, y1); q.addColorStop(0, a); q.addColorStop(1, b); return q; }, forme = (cl, ...p) => { k.fillStyle = cl; k.beginPath(); p.forEach(([a, b], i) => i ? k.lineTo(a, b) : k.moveTo(a, b)); k.fill(); }, rond = (cl, a, b, r, q = r) => { k.fillStyle = cl; k.beginPath(); k.ellipse(a, b, r, q, 0, 0, 7); k.fill(); };
    if (d.image === "chat") {
      k.fillStyle = gr("#e9c79a", "#d79f6e", 0, H); k.fillRect(0, 0, w, H); rond("#7c4a2c", 80, 118, 48, 44); forme("#6b3f27", [48, 48], [50, 10], [76, 30]); forme("#6b3f27", [112, 48], [110, 10], [84, 30]); forme("#e39a8b", [54, 38], [55, 20], [68, 31]); forme("#e39a8b", [106, 38], [105, 20], [92, 31]); rond("#7c4a2c", 80, 54, 35, 30);
      rond("#f5e9c8", 66, 50, 8, 9); rond("#f5e9c8", 94, 50, 8, 9); rond("#1d1713", 67, 51, 3.5, 7); rond("#1d1713", 93, 51, 3.5, 7); rond("#f0d9c0", 80, 68, 13, 9); forme("#c8605a", [75, 62], [85, 62], [80, 67]);
      k.strokeStyle = "#f8efe2"; k.lineWidth = 1; [[-1, -3], [-1, 2], [1, -3], [1, 2]].forEach(([a, b]) => { k.beginPath(); k.moveTo(80 + a * 12, 68 + b / 2); k.lineTo(80 + a * 42, 68 + b * 3); k.stroke(); });
    } else {
      k.fillStyle = gr("#3e6fa8", "#f6c58a", 0, 66); k.fillRect(0, 0, w, 70); rond("#fff0c2", 112, 46, 11); forme("#5d6b8c", [0, 70], [34, 26], [58, 52], [82, 18], [126, 70]); forme("#e9edf4", [71, 33], [82, 18], [93, 31], [86, 35], [81, 30], [76, 36]); forme("#3f4d68", [58, 70], [118, 36], [160, 62], [160, 70]);
      k.fillStyle = gr("#4f86a8", "#1f4560", 66, H); k.fillRect(0, 68, w, H - 68); k.fillStyle = "#ffe6ae"; for (let i = 0; i < 9; i++) k.fillRect(112 - 9 + i % 3 * 2, 71 + i * 3.4, 18 - i, 1.2); forme("#5a2f22", [34, 84], [64, 84], [58, 92], [40, 92]); forme("#fbf4e6", [48, 56], [48, 82], [64, 82]); forme("#e8b95a", [46, 60], [46, 82], [36, 82]);
    }
    const img = k.getImageData(0, 0, w, H), al = hasard(5), N = new Float32Array(w * H * 3); for (let i = 0; i < N.length; i++) N[i] = 127 + 74 * Math.sqrt(-2 * Math.log(al() + 1e-9)) * Math.cos(6.2832 * al());
    const out = k.createImageData(w, H); let b0 = 1;
    const peindre = b => { b0 = b; const a = Math.sqrt(1 - b), q = Math.sqrt(b); for (let i = 0, j = 0; i < img.data.length; i += 4, j += 3) { for (let u = 0; u < 3; u++) out.data[i + u] = 127 + (img.data[i + u] - 127) * a + (N[j + u] - 127) * q; out.data[i + 3] = 255; } k.putImageData(out, 0, 0); };
    vue.append(c); const cu = curseur(L.bruit, 0, 100, 1, 100, v => pct(v / 100), v => { x.main(); x.fin(); peindre(v / 100); }); x.essai(cu.el);
    return { montrer(i, anime) { const a = b0, v = d.etapes[i].bruit; x.anime(anime ? 1700 : 0, t => { peindre(a + (v - a) * t); cu.mettre(Math.round(b0 * 100)); }); } };
  },

  /* Un tableau de nombres, dont on éclaire des lignes, des colonnes ou des cases. */
  matrice(vue, d) {
    const pl = d.valeurs.flat().filter(v => v != null), m = Math.min(0, ...pl), M = Math.max(...pl), fm = v => d.format === "pct" ? pct(M > 1 ? v / 100 : v) : nf(v);
    const tb = d.valeurs.map((l, i) => h("tr", {}, h("th", { scope: "row" }, d.lignes[i]), l.map((v, j) => v == null ? h("td", { class: "vide" }) : h("td", { style: `--f:${M > m ? (v - m) / (M - m) : 0}` }, fm(v), d.libelles?.[i]?.[j] && h("small", {}, d.libelles[i][j])))));
    const corps = h("tbody", {}, tb), th = [h("td", { style: "background:none" }), ...d.colonnes.map(c => h("th", { scope: "col" }, c))];
    vue.append(h("div", { class: "mat" }, h("table", {}, h("thead", {}, h("tr", {}, th)), corps)));
    return { montrer(i) {
      const e = d.etapes[i], l = new Set(e.lignes || []), c = new Set(e.colonnes || []), k = new Set((e.cellules || []).map(String));
      corps.classList.toggle("choix", l.size + c.size + k.size > 0);
      tb.forEach((t, a) => { t.children[0].classList.toggle("on", l.has(a)); [...t.children].slice(1).forEach((q, b) => q.classList.toggle("on", !q.classList.contains("vide") && (l.has(a) || c.has(b) || k.has(`${a},${b}`)))); });
      th.slice(1).forEach((q, b) => q.classList.toggle("on", c.has(b)));
    } };
  },

  chronologie(vue, d) {
    const fil = h("span", { class: "fil" }), li = d.reperes.map(q => h("li", {}, h("b", {}, q.date), q.nom)); vue.append(h("ol", { class: "chr" }, li, fil));
    return { montrer(i) { const a = d.etapes[i].actif; li.forEach((e, k) => { e.classList.toggle("on", k === a); e.classList.toggle("vu", a != null && k < a); }); fil.style.height = a == null ? 0 : li[a].offsetTop - li[0].offsetTop + "px"; } };
  },

  echange(vue, d) {
    const b = d.messages.map(m => h("div", { class: m.role }, h("small", {}, m.nom || L[m.role]), m.texte)); vue.append(h("div", { class: "ech" }, b));
    return { montrer(i) { const e = d.etapes[i], on = new Set(e.surligne || []); b.forEach((q, k) => { q.classList.toggle("la", k < e.jusqua); q.classList.toggle("on", on.has(k)); }); } };
  },

  /* Des étiquettes qui rejoignent leur case. */
  tri(vue, d, x) {
    const res = h("ul", { class: "reserve" }), li = d.objets.map(o => h("li", {}, o.nom)), uls = d.bacs.map(() => h("ul"));
    const n = x.W < 440 && d.bacs.length > 2 ? 1 : d.bacs.length, bacs = h("div", { class: "bacs", style: `--n:${n}` }, d.bacs.map((b, i) => h("div", { class: "k" + Math.min(i, 3) }, h("b", {}, b), uls[i]))), boite = h("div", { class: "tri" }, res, bacs);
    vue.append(boite);
    const ranger = ok => li.forEach((e, i) => (ok.has(i) ? uls[d.objets[i].bac] : res).append(e));
    ranger(new Set()); res.style.minHeight = res.offsetHeight + "px"; ranger(new Set(li.keys())); [...bacs.children].forEach(b => b.style.minHeight = b.offsetHeight + "px");
    return { montrer(i, anime) {
      const ok = new Set(d.etapes.slice(0, i + 1).flatMap(e => e.range || [])), on = new Set(d.etapes[i].range || []), b0 = boite.getBoundingClientRect(), av = li.map(e => e.getBoundingClientRect());
      ranger(ok); li.forEach((e, k) => e.classList.toggle("on", on.has(k))); const de = li.map((e, k) => { e.style.transform = ""; const q = e.getBoundingClientRect(); return [av[k].left - q.left, av[k].top - q.top]; });
      x.anime(anime ? 900 : 0, t => li.forEach((e, k) => e.style.transform = t < 1 ? `translate(${de[k][0] * (1 - t)}px,${de[k][1] * (1 - t)}px)` : ""));
    } };
  },
};

/* —— Lecteur d'étapes : démarre quand la scène est visible, une seule à la fois ; pause, étapes, revoir. —— */
const I = { lire: "M7 4.5v15l12.5-7.5z", pause: "M7 5h3.6v14H7zM13.4 5H17v14h-3.6z", revoir: "M12 5V1.8L7 6l5 4.2V7a5.5 5.5 0 1 1-5.5 5.5h-2A7.5 7.5 0 1 0 12 5z", prec: "M15.5 5v14L6 12z", suiv: "M8.500 5v14L18 12z" };
const icone = n => s("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, s("path", { d: I[n] }));
const toutes = []; let active = null;

function Scene(fig) {
  const d = JSON.parse(fig.querySelector("script").textContent), vue = fig.querySelector(".vue"), li = [...fig.querySelectorAll(".etapes li")], n = li.length;
  const essai = h("div", { class: "essai", hidden: true }), S = { fig, vu: 0, joue: false, touche: false, finie: false };
  let i = 0, dessin, W = 0, minuterie, cours = [];
  const x = {
    get W() { return W; },
    /* Anime f(0 → 1) ; ms = 0 : état final tout de suite. */
    anime(ms, f, lineaire) {
      if (!ms || calme.matches) return f(1);
      const o = { f, t0: null }; cours.push(o); f(0);
      const pas = t => { if (o.stop) return; o.t0 ??= t; const u = Math.min(1, (t - o.t0) / ms); f(lineaire ? u : doux(u)); if (u < 1) requestAnimationFrame(pas); else cours = cours.filter(c => c !== o); };
      requestAnimationFrame(pas);
    },
    fin() { cours.forEach(o => { o.stop = true; o.f(1); }); cours = []; },
    main() { S.touche = true; S.pause(); },
    aller(k) { S.aller(k, true); },
    essai(...e) { essai.hidden = false; essai.replaceChildren(...e); },
  };
  const prec = h("button", { type: "button", "aria-label": L.prec, onclick: () => { x.main(); S.aller(i - 1, true); } }, icone("prec")), suiv = h("button", { type: "button", "aria-label": L.suiv, onclick: () => { x.main(); S.aller(i + 1, true); } }, icone("suiv"));
  const lire = h("button", { type: "button", class: "lire", onclick: () => { S.touche = true; if (S.joue) S.pause(); else { if (S.finie) S.aller(0, true); S.jouer(); } } });
  const pas = li.map((_, k) => h("button", { type: "button", "aria-label": L.etape(k + 1, n), onclick: () => { x.main(); S.aller(k, true); } }, h("i", {}, h("b"))));
  fig.querySelector(".etapes").after(h("div", { class: "cmd" }, lire, h("div", { class: "pas" }, pas), prec, suiv), essai);
  fig.querySelector(".etapes").setAttribute("aria-live", "polite");
  const duree = k => Math.max(4200, 1900 + li[k].textContent.trim().split(/\s+/).length * 310);
  const peindre = () => {
    li.forEach((e, k) => e.classList.toggle("ici", k === i));
    pas.forEach((b, k) => { b.classList.toggle("fait", k < i); b.classList.toggle("cours", k === i); b.toggleAttribute("aria-current", k === i); });
    prec.disabled = i === 0; suiv.disabled = i === n - 1; fig.classList.toggle("lecture", S.joue); fig.style.setProperty("--duree", duree(i) + "ms");
    const e = S.joue ? "pause" : S.finie ? "revoir" : "lire"; lire.replaceChildren(icone(e)); lire.setAttribute("aria-label", L[e]);
  };
  S.dessiner = () => {
    const w = Math.floor(vue.clientWidth); if (!w) return; W = w; x.fin();
    fig.classList.add("fige"); vue.replaceChildren(); essai.hidden = true; dessin = SCENES[d.type](vue, d, x); dessin.montrer(i, false); void vue.offsetHeight; requestAnimationFrame(() => fig.classList.remove("fige"));
  };
  S.aller = (k, anime) => { if (k < 0 || k >= n) return; x.fin(); clearTimeout(minuterie); i = k; S.finie = !S.joue && i === n - 1; peindre(); dessin.montrer(i, anime); if (S.joue) programmer(); };
  const programmer = () => { clearTimeout(minuterie); minuterie = setTimeout(() => { if (i < n - 1) S.aller(i + 1, true); else { S.finie = true; S.pause(); suivante(); } }, duree(i)); };
  S.jouer = () => { if (active && active !== S) active.pause(); active = S; S.joue = true; peindre(); if (i === 0) dessin.montrer(0, true); programmer(); };
  S.pause = () => { clearTimeout(minuterie); S.joue = false; if (active === S) active = null; peindre(); };
  S.derniere = () => { S.pause(); i = n - 1; S.dessiner(); peindre(); };
  fig.classList.add("prete"); S.dessiner(); peindre();
  new ResizeObserver(() => { if (Math.floor(vue.clientWidth) !== W) S.dessiner(); }).observe(vue);
  return S;
}
/* Lecture automatique : la scène la plus visible qu'on n'a ni finie ni prise en main ; jamais si l'appareil demande moins d'animations. */
function suivante() {
  if (active || calme.matches || document.hidden) return;
  toutes.filter(S => S.vu >= .55 && !S.touche && !S.finie).sort((a, b) => b.vu - a.vu)[0]?.jouer();
}
const init = () => {
  document.querySelectorAll("figure.scene").forEach(f => { try { toutes.push(Scene(f)); } catch (e) { f.classList.remove("prete", "fige"); f.querySelector(".cmd")?.remove(); f.querySelector(".vue")?.remove(); console.error(e); } });
  const io = new IntersectionObserver(es => { es.forEach(e => { const S = toutes.find(o => o.fig === e.target); S.vu = e.intersectionRatio; if (S.vu < .25 && S.joue) S.pause(); }); suivante(); }, { threshold: [0, .25, .55, .8] });
  toutes.forEach(S => io.observe(S.fig));
  document.addEventListener("visibilitychange", () => { if (document.hidden) active?.pause(); else suivante(); });
  const refaire = () => requestAnimationFrame(() => toutes.forEach(S => S.dessiner()));
  addEventListener("message", e => { if (e.source === parent && e.data?.podcastiaFont) refaire(); }); // taille du texte changée sur le site
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", refaire);
  addEventListener("beforeprint", () => toutes.forEach(S => S.derniere()));
};
document.readyState === "loading" ? addEventListener("DOMContentLoaded", init) : init();
})();
