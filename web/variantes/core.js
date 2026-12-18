/* Socle commun des maquettes : données du flux, lecture, progression, boîte à idées.
 * Chaque maquette ne fait que l'affichage : elle lit l'état ici et s'abonne aux événements.
 *
 *   <meta name="podcast-root" content="../demo/">   dossier où lire feed.xml et programme.json ("" en production)
 *   <meta name="podcast-demo" content="1">          boîte à idées simulée (pas d'API /api/idees)
 *   <script src="../core.js"></script>
 *
 * API : window.Podcast
 *   .bases, .daily, .programme, .current, .audio
 *   .on(evt, fn)   evt : "data" | "track" | "time" | "play" | "volume" | "rate" | "progress"
 *   .play(ep) .toggle() .jump(s) .seek(s) .cycleSpeed() .setVolume(v) .toggleMute()
 *   .state(ep) -> { done, pos, pct, label }     .next()  -> épisode conseillé
 *   .fmt(s) .mins(ep) .longDay(d) .shortDay(d) .esc(s) .byGuid(g)
 *   .ideas.load() -> Promise<liste>  .ideas.vote(id)  .ideas.propose({sujet,details,prenom,site})  .ideas.voted (Set)
 */
(() => {
  const meta = n => document.querySelector(`meta[name="${n}"]`)?.content;
  const ROOT = meta("podcast-root") ?? "";
  const DEMO = meta("podcast-demo") === "1";
  const audio = new Audio(); audio.preload = "metadata";
  const SPEEDS = [1, 1.25, 1.5, 1.75, 2];
  const subs = {};
  const emit = (evt, ...a) => (subs[evt] || []).forEach(fn => fn(...a));

  const P = {
    bases: [], daily: [], programme: [], current: null, audio, loaded: false,
    on(evt, fn) { (subs[evt] ||= []).push(fn); if (evt === "data" && P.loaded) fn(P); return P; },

    fmt(s) { s = Math.max(0, Math.floor(s || 0)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = String(s % 60).padStart(2, "0");
      return h ? `${h}:${String(m).padStart(2, "0")}:${x}` : `${m}:${x}`; },
    mins: e => Math.max(1, Math.round(e.dur / 60)) + " min",
    longDay: d => d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }),
    shortDay: d => d.toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }).replace(/\./g, ""),
    esc: s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])),
    byGuid: g => [...P.bases, ...P.daily].find(e => e.guid === g),

    pos: e => +localStorage.getItem("pos:" + e.guid) || 0,
    done: e => !!localStorage.getItem("done:" + e.guid),
    state(e) {
      if (P.done(e)) return { done: true, pos: 0, pct: 100, label: "écouté" };
      const p = P.pos(e);
      if (p > 30 && e.dur) return { done: false, pos: p, pct: Math.min(99, Math.round(p / e.dur * 100)), label: `${P.fmt(p)} / ${P.mins(e)}` };
      return { done: false, pos: 0, pct: 0, label: P.mins(e) };
    },
    /** Épisode conseillé : la prochaine base non écoutée, sinon le dernier quotidien. */
    next: () => P.bases.find(e => !P.done(e)) || P.daily[0] || P.bases[0],
    /** Programme des bases complet, publié ou non : [{n, partie, titre, ep|null}] */
    syllabus() {
      const byNo = new Map(P.bases.map(e => [e.ep, e]));
      const prog = P.programme.length ? P.programme : P.bases.map(e => ({ n: e.ep, partie: "", titre: e.title }));
      return prog.map(p => ({ n: p.n, partie: p.partie, titre: p.titre, ep: byNo.get(p.n) || null }));
    },

    play(e) {
      if (!e) return;
      if (P.current !== e) {
        P.current = e;
        audio.src = e.url;
        audio.playbackRate = +localStorage.getItem("speed") || 1;
        const p = P.pos(e);
        restored = false; // ne rien enregistrer avant d'avoir replacé la lecture à la position retenue
        audio.addEventListener("loadedmetadata", () => { if (p > 5 && p < audio.duration - 10) audio.currentTime = p; restored = true; }, { once: true });
        document.title = e.title + " · Papiers IA du jour";
        if ("mediaSession" in navigator) navigator.mediaSession.metadata = new MediaMetadata({ title: e.title, artist: "Papiers IA du jour", album: e.base ? "Les bases" : "L’actualité des papiers" });
        emit("track", e);
      }
      audio.play().catch(() => {});
    },
    toggle() { if (!P.current) return P.play(P.next()); audio.paused ? audio.play() : audio.pause(); },
    jump(s) { if (P.current) audio.currentTime = Math.min(Math.max(0, audio.currentTime + s), audio.duration || 0); },
    seek(s) { if (P.current) audio.currentTime = s; },
    cycleSpeed() { const n = SPEEDS[(SPEEDS.indexOf(audio.playbackRate) + 1) % SPEEDS.length]; audio.playbackRate = n; localStorage.setItem("speed", n); },
    speedLabel: () => String(audio.playbackRate).replace(".", ",") + "×",
    setVolume(v, keep = true) {
      audio.volume = Math.min(1, Math.max(0, v));
      if (audio.volume === 0) audio.muted = true;
      if (keep && audio.volume > 0) localStorage.setItem("volume", audio.volume);
      emit("volume", audio.muted ? 0 : audio.volume, audio.muted);
    },
    toggleMute() { audio.muted = !audio.muted; if (!audio.muted && audio.volume === 0) audio.volume = 0.5; P.setVolume(audio.volume, false); },
  };

  audio.onplay = audio.onpause = () => emit("play", !audio.paused);
  audio.onratechange = () => emit("rate", P.speedLabel());
  audio.ondurationchange = () => emit("time", audio.currentTime, audio.duration);
  let lastSave = 0, restored = true;
  audio.ontimeupdate = () => {
    emit("time", audio.currentTime, audio.duration);
    if (P.current && restored && Date.now() - lastSave > 5000) { localStorage.setItem("pos:" + P.current.guid, Math.floor(audio.currentTime)); lastSave = Date.now(); emit("progress"); }
  };
  audio.onended = () => { if (!P.current) return; localStorage.setItem("done:" + P.current.guid, 1); localStorage.removeItem("pos:" + P.current.guid); emit("progress"); };

  if ("mediaSession" in navigator) {
    navigator.mediaSession.setActionHandler("play", () => audio.play());
    navigator.mediaSession.setActionHandler("pause", () => audio.pause());
    navigator.mediaSession.setActionHandler("seekbackward", () => P.jump(-15));
    navigator.mediaSession.setActionHandler("seekforward", () => P.jump(30));
  }
  document.addEventListener("keydown", e => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const t = e.target.tagName;
    if (t === "TEXTAREA" || (t === "INPUT" && e.target.type !== "range")) return;
    if (t === "INPUT" && e.code.startsWith("Arrow")) return;
    if (e.code === "Space") { e.preventDefault(); P.toggle(); }
    else if (e.code === "ArrowLeft") P.jump(-15);
    else if (e.code === "ArrowRight") P.jump(30);
    else if (e.code === "ArrowUp") { e.preventDefault(); audio.muted = false; P.setVolume(audio.volume + 0.05); }
    else if (e.code === "ArrowDown") { e.preventDefault(); P.setVolume(audio.volume - 0.05); }
    else if (e.code === "KeyM") P.toggleMute();
  });

  function parse(xml, feedUrl) {
    const doc = new DOMParser().parseFromString(xml, "application/xml");
    return [...doc.querySelectorAll("item")].map(it => {
      const q = s => it.querySelector(s)?.textContent?.trim() || "";
      const tag = n => it.getElementsByTagName(n)[0]?.textContent?.trim() || "";
      const dur = (tag("itunes:duration") || "0").split(":").map(Number).reduce((a, b) => a * 60 + b, 0);
      const title = q("title"), m = title.match(/^Les bases (\d+)\/\d+ · (.*)$/);
      const ep = +tag("itunes:episode") || (m ? +m[1] : 0);
      const enc = it.querySelector("enclosure")?.getAttribute("url");
      return { title: m ? m[2] : title, full: title, description: q("description"), guid: q("guid"),
        url: enc && new URL(enc, feedUrl).href, date: new Date(q("pubDate")), dur, ep, base: !!m || /^s00e/.test(q("guid")) };
    }).filter(e => e.url);
  }

  const feedUrl = new URL(ROOT + "feed.xml", location.href).href;
  Promise.all([
    fetch(feedUrl, { cache: "no-cache" }).then(r => r.text()),
    fetch(ROOT + "programme.json", { cache: "no-cache" }).then(r => r.ok ? r.json() : []).catch(() => []),
  ]).then(([xml, prog]) => {
    P.programme = prog;
    const all = parse(xml, feedUrl);
    P.bases = all.filter(e => e.base).sort((a, b) => a.ep - b.ep);
    P.daily = all.filter(e => !e.base).sort((a, b) => b.date - a.date);
    P.loaded = true;
    emit("data", P);
  }).catch(() => emit("error"));

  // —— Boîte à idées ——
  const voted = new Set(JSON.parse(localStorage.getItem("votes") || "[]"));
  const keepVotes = () => localStorage.setItem("votes", JSON.stringify([...voted]));
  let demoList = null;
  const demo = async () => demoList ||= JSON.parse(localStorage.getItem("demo:idees") || "null") || await fetch(ROOT + "idees.json").then(r => r.json());
  const saveDemo = () => localStorage.setItem("demo:idees", JSON.stringify(demoList));
  P.ideas = {
    voted,
    async load() {
      if (DEMO) return (await demo()).slice().sort((a, b) => b.votes - a.votes);
      return (await fetch("api/idees", { cache: "no-store" })).json();
    },
    async vote(id) {
      if (voted.has(id)) return false;
      if (DEMO) { (await demo()).find(i => i.id === id).votes++; saveDemo(); }
      else if (!(await fetch(`api/idees/${id}/vote`, { method: "POST" })).ok) return false;
      voted.add(id); keepVotes(); return true;
    },
    /** Rejette avec un message lisible en cas d'erreur. */
    async propose(data) {
      if ((data.sujet || "").trim().length < 3) throw new Error("Écris au moins quelques mots pour le sujet.");
      let id;
      if (DEMO) { const l = await demo(); id = Math.max(0, ...l.map(i => i.id)) + 1;
        l.push({ id, sujet: data.sujet.trim(), details: (data.details || "").trim(), prenom: (data.prenom || "").trim(), votes: 1, statut: "proposée" }); saveDemo(); }
      else {
        const r = await fetch("api/idees", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
        const out = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(out.erreur || "Envoi impossible");
        id = out.id;
      }
      if (id) { voted.add(id); keepVotes(); }
      return id;
    },
  };

  const v = localStorage.getItem("volume");
  P.setVolume(v !== null ? +v : 1, false);
  window.Podcast = P;
})();
