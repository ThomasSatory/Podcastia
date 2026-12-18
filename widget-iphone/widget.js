// Podcast IA : l'épisode du jour, à écouter d'un tap, et la suite de la saison 0.
const FEED = "https://podcast.toam.tech/feed.xml";
const SEASON = ["Du classifieur de photos au réseau de neurones", "Les embeddings : transformer le sens en coordonnées", "L'attention et les Transformers",
  "Comment un LLM écrit : tokens et mot suivant", "Pré-entraînement, fine-tuning et RLHF", "Les modèles de raisonnement", "Les modèles de diffusion",
  "Le multimodal : quand un modèle voit et entend", "Benchmarks et évaluation : ne pas se faire avoir", "Comment lire un papier de recherche IA"];

const FULL = { maxWidth: "infinity", maxHeight: "infinity" };
const system = ({ ground = { light: "#FFFFFF", dark: "#1F1F1F" }, well = { light: "#F4F4F4", dark: "#2C2C2C" }, ink = { light: "#1A1A1A", dark: "#EFEFEF" }, gray = { light: "#1A1A1AB3", dark: "#EFEFEFB3" }, accent = ink, muted = { light: "#1A1A1A9E", dark: "#EFEFEF8C" } } = {}) => {
  const t = (s, font, weight, o = {}) => Text(String(s), { font, weight, color: ink, lineLimit: 1, ...o }), pill = (label, color, { icon, font = 15, ...o }) => HStack({ spacing: 6, clip: "capsule", ...o }, icon ? Icon(icon, { font: 17, weight: "semibold", color }) : null, t(label, font, "semibold", { color, padding: { trailing: icon ? 4 : 0 } }));
  return { ground, well, ink, gray, accent, muted, t, pill, second: (s, font = 15, o = {}) => t(s, font, "regular", { color: gray, ...o }),
    round: (icon, label, action, args, o = {}) => Button({ action, args }, Icon(icon, { label, font: 17, color: gray, width: 32, height: 32, ...o })),
    pair: (title, line, font = 15, o = {}) => VStack({ align: "leading", spacing: font > 13 ? 6 : 4, maxWidth: "infinity", frameAlign: "leading" }, t(title, font, "semibold", o), line ? t(line, font, "regular", { color: gray, ...o }) : null),
    root: { containerBackground: { linear: [ground, ground] }, tint: accent, color: ink, lineGap: 3, padding: 4, ...FULL } }; };
const P = (light, dark) => ({ light, dark }), LEFT = { maxWidth: "infinity", frameAlign: "leading" };
const S = system({ ground: P("#930660", "#61073F"), well: P("#79014E", "#49022E"), ink: P("#FFFFFF", "#FFFFFF"), gray: P("#FFFFFFC7", "#FFFFFFB8"), accent: P("#FED2A0", "#FED2A0"), muted: P("#FFFFFFBF", "#FFFFFF9E") });
const { t, second, round, pair, root } = S;

const DAY = 86400000;
const dayAt = (year, month, day) => Date.UTC(year, month - 1, day) / DAY;
const FORMATS = new Map(), formatOf = (locale, options) => { const key = locale + JSON.stringify(options); if (!FORMATS.has(key)) FORMATS.set(key, new Intl.DateTimeFormat(locale, options)); return FORMATS.get(key); };
const dayOf = (when, zone) => {
  if (typeof when === "string" && /^\d{4}-\d{2}-\d{2}([T ][\d:.]+)?$/.test(when)) return dayAt(+when.slice(0, 4), +when.slice(5, 7), +when.slice(8, 10));
  if (typeof when === "number" && Math.abs(when) < 1e7) return when;
  const date = new Date(typeof when === "number" && when >= 1e9 && when < 4e9 ? when * 1000 : when ?? NaN), p = {};
  if (isNaN(date)) return NaN;
  for (const { type, value } of formatOf("en-US", { timeZone: zone, year: "numeric", month: "numeric", day: "numeric" }).formatToParts(date)) p[type] = +value;
  return dayAt(p.year, p.month, p.day);
};
const sayDay = (day, locale, options = { weekday: "short", month: "short", day: "numeric" }) => formatOf(locale, { ...options, timeZone: "UTC" }).format(new Date(day * DAY));

const tag = (xml, name) => { const m = xml.match(new RegExp("<" + name + "[^>]*>([\\s\\S]*?)</" + name + ">")); return m ? m[1].trim() : ""; };
const unxml = s => s.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, "\"").replace(/&#39;|&apos;/g, "'").replace(/&amp;/g, "&");
const parse = xml => (xml.match(/<item>[\s\S]*?<\/item>/g) || []).map(it => {
  const url = (it.match(/<enclosure[^>]*url="([^"]+)"/) || [])[1] || "", d = tag(it, "itunes:duration").split(":").map(Number);
  const secs = d.length === 3 ? d[0] * 3600 + d[1] * 60 + d[2] : d.length === 2 ? d[0] * 60 + d[1] : 0;
  const title = unxml(tag(it, "title")), base = +((title.match(/^Les bases (\d+)\//) || [])[1] || 0);
  return { title, base, url: unxml(url), min: Math.max(1, Math.round(secs / 60)), at: Date.parse(tag(it, "pubDate")) || 0 };
}).filter(e => e.title && e.url.startsWith("https://")).sort((a, b) => b.at - a.at).slice(0, 30);

const loc = ctx => String(ctx.locale || "fr-FR").replace("_", "-");
const when = (ctx, e) => { const d = dayOf(e.at, ctx.timeZone); return isNaN(d) ? "" : sayDay(d, loc(ctx), { day: "numeric", month: "short" }); };
const meta = (ctx, e) => e.min + " min" + (when(ctx, e) ? " · " + when(ctx, e) : "");
const listen = (e, height, o = {}) => Link(e ? e.url : FEED, HStack({ spacing: 6, height, padding: { horizontal: 16 }, background: S.ink, clip: "capsule", hidden: !e, ...o },
  Icon("play", { font: 17, style: "fill", color: S.ground }), t("Écouter", 15, "semibold", { color: S.ground, padding: { trailing: 4 } })));
// 1 point par minute d'écoute : la longueur de l'épisode, d'un coup d'œil
const minutes = (e, w, cols = 30) => { const n = Math.max(30, Math.ceil((e ? e.min : 0) / 10) * 10), rows = Math.ceil(n / cols); return Dots({ data: Array.from({ length: n }, (_, i) => (e && i < e.min ? 1 : 0)), columns: cols, gap: 0.35, color: S.accent, empty: { color: "#FFFFFF", opacity: 0.2 }, width: w, height: w / cols * rows, label: e ? e.min + " minutes d'écoute" : "Aucun épisode" }); };
// Un épisode des bases se reconnaît à son titre « Les bases N/10 · … »
const has = (eps, n) => eps.some(e => e.base === n || e.title === SEASON[n - 1]);
const season = (eps, w) => Dots({ data: SEASON.map((s, i) => (has(eps, i + 1) ? 1 : 0)), columns: 10, gap: 0.4, shape: "rounded", color: S.accent, empty: { color: "#FFFFFF", opacity: 0.2 }, width: w, height: w / 10, label: "Saison zéro" });
const rest = eps => SEASON.map((s, i) => ({ s, n: i + 1 })).filter(x => !has(eps, x.n));
const row = (ctx, it, h) => it.e
  ? Link(it.e.url, HStack({ spacing: 10, height: h, ...LEFT }, Icon("play", { font: 17, style: "fill", color: S.accent, width: 20, label: "Écouter" }),
      t(it.e.title, 13, "semibold", { lineLimit: 2, ...LEFT }), second(it.e.min + " min", 13, { fixedSize: true })))
  : HStack({ spacing: 10, height: h, ...LEFT }, t(String(it.n), 13, "semibold", { color: S.muted, width: 20 }),
      t(it.s, 13, "semibold", { color: S.gray, lineLimit: 2, ...LEFT }), second("à venir", 13, { color: S.muted, fixedSize: true }));
const titleOf = e => (e ? e.title : "Premier épisode en préparation");

widget = {
  layout: 2,
  initialState: { eps: [] },
  refreshMinutes: 60,
  async load(ctx) {
    const r = await fetch(FEED);
    if (!r.ok) throw new Error("HTTP " + r.status + " for feed: " + (await r.text()).slice(0, 200));
    ctx.state.eps = parse(await r.text());
  },
  actions: { async refresh(ctx) { await widget.load(ctx); } },
  leftOut: { small: ["refresh"] },
  extraWide: ctx => widget.render(ctx),
  lockScreen: {
    circular: ctx => { const e = (ctx.state.eps || [])[0]; return VStack({ spacing: 0 }, Icon("headphones", { font: 20, label: "Podcast" }), Text(e ? e.min + " min" : "—", { font: 13, weight: "semibold", lineLimit: 1, minScale: 0.6 })); },
    rectangular: ctx => { const e = (ctx.state.eps || [])[0]; return VStack({ align: "leading", spacing: 0, ...LEFT },
      Text("Podcast IA", { font: 15, weight: "semibold", lineLimit: 1 }), Text(e ? "Épisode du jour" : "Bientôt", { font: 15, lineLimit: 1 }), Text(e ? meta(ctx, e) : "", { font: 15, color: "secondary", lineLimit: 1, minScale: 0.6 })); },
    inline: ctx => { const e = (ctx.state.eps || [])[0]; return Text(e ? "Podcast IA · " + e.min + " min" : "Podcast IA"); },
  },
  render(ctx) {
    const f = ctx.family, eps = ctx.state.eps || [], e = eps[0], W = ctx.width - 40;
    const label = (font, o = {}) => HStack({ spacing: 6, ...o }, Icon("headphones", { font: 17, color: S.accent }), second(f === "small" ? "Podcast IA" : "Épisode du jour", font));
    const refresh = round("arrow-clockwise", "Actualiser", "refresh", undefined, { frameAlign: "trailing" });
    const play = Link(e ? e.url : FEED, Icon("play", { font: 17, style: "fill", color: S.ground, width: 36, height: 36, background: S.ink, clip: "circle", hidden: !e, label: "Écouter l'épisode" }));
    if (f === "small") return VStack({ ...root, align: "leading", spacing: 0 },
      HStack({ height: 36, ...LEFT, margin: { trailing: -4, top: -4 } }, Icon("headphones", { font: 17, color: S.accent, label: "Podcast IA" }), Spacer({ minLength: 4 }), play),
      Spacer({ minLength: 6 }), second("Épisode du jour", 13),
      t(e ? when(ctx, e) || e.min + " min" : "Bientôt", 28, "bold", { ...LEFT, padding: { top: 2 }, accentable: true }),
      second(e ? e.min + " min d'écoute" : "En préparation", 13, { padding: { top: 2 } }));
    const bottom = (w, cols) => HStack({ spacing: 12, margin: { leading: -4 } }, listen(e, 36, { width: 132 }),
      VStack({ align: "leading", spacing: 4, ...LEFT }, minutes(e, w - 148, cols), second(e ? meta(ctx, e) : "Bientôt", 13)));
    if (f === "medium") return ZStack({ ...root, align: "topTrailing" },
      VStack({ align: "leading", spacing: 0, ...FULL }, t(titleOf(e), 13, "bold", { lineLimit: 4, ...LEFT, height: 74, frameAlign: "topLeading", padding: { trailing: 32 }, accentable: true }), Spacer({ minLength: 6 }),
        VStack({ margin: { bottom: -4 } }, bottom(W, 15))),
      VStack({ margin: { top: -4, trailing: -4 } }, refresh));
    const items = rest(eps), xl = f === "extraLarge", wide = f === "extraWide", colW = wide ? (W - 32) / 2 : W;
    const hero = VStack({ align: "leading", spacing: 0, ...LEFT },
      t(titleOf(e), 15, "bold", { lineLimit: 4, ...LEFT, height: 84, frameAlign: "topLeading", padding: { trailing: wide ? 0 : 32 }, accentable: true }), VStack({ padding: { top: 10 } }, bottom(colW, 15)));
    const done = SEASON.filter((s, i) => has(eps, i + 1)).length;
    const plan = VStack({ align: "leading", spacing: 8, ...LEFT }, second("Saison 0 · " + done + " sur " + SEASON.length + " publiés", 15), season(eps, colW));
    const H = ctx.height - 40, avail = wide ? H - 32 : H - 134 - 8 - 24 - (xl ? 76 : 0), n = Math.max(1, Math.floor(avail / 48)), rowH = Math.floor(avail / n);
    const rows = items.map(it => row(ctx, it, rowH));
    if (f === "large") return ZStack({ ...root, align: "topTrailing" }, VStack({ align: "leading", spacing: 0, ...FULL }, hero,
      VStack({ padding: { top: 20 } }, plan),
      items.length ? VStack({ align: "leading", spacing: 6, padding: { top: 16 }, ...LEFT }, second("Prochain de la saison", 13), t(items[0].s, 15, "semibold", { lineLimit: 2, ...LEFT })) : null,
      Spacer({ minLength: 0 })),
      VStack({ margin: { top: -4, trailing: -4 } }, refresh));
    if (wide) return HStack({ ...root, spacing: 32, align: "top" },
      VStack({ align: "leading", spacing: 0, width: colW, maxHeight: "infinity" }, hero, Spacer({ minLength: 16 }), plan),
      ZStack({ align: "topTrailing", width: colW, maxHeight: "infinity" },
        List({ id: "eps", spacing: 0 }, Header({ height: 32, align: "center", padding: { trailing: 32 } }, t("Saison 0", 17, "semibold", { maxWidth: "infinity", frameAlign: "leading", minScale: 0.8 })), rows),
        VStack({ height: 32, margin: { trailing: -4 } }, refresh)));
    return ZStack({ ...root, align: "topTrailing" }, VStack({ align: "leading", spacing: 0, ...FULL }, hero,
      xl ? VStack({ padding: { top: 20 } }, plan) : null, VStack({ padding: { top: 8 }, maxHeight: "infinity" }, List({ id: "eps", spacing: 0 }, rows))),
      VStack({ margin: { top: -4, trailing: -4 } }, refresh));
  },
};
