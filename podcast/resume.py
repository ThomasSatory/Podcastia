"""Résumés affichés à côté du transcript sur le site.

- Les parcours (bases, ingénieur) : Claude écrit le contenu du résumé en JSON (essentiel, scènes animées, notions,
  questions, idées reçues) à partir du script français, le relit, puis le traduit. Il ne dessine rien : les scènes sont
  choisies dans le catalogue de scenes.py et dessinées par resume_kit/ (resume.css, resume.js).
  Sources versionnées dans web/revision/<id>.<lang>.json ; build_feed les met en page dans public/revision/<id>.<lang>.html.
  Une amélioration du kit profite donc à tous les résumés, sans rappeler Claude.
- Épisode de la semaine : « L'essentiel » (l'actualité en bref, puis par papier : l'idée, trois points clés, ce que ça change,
  les limites, lien vers le papier), contenu demandé à Claude en JSON et mis en page ici, dans public/revision/.

Un résumé est un document autonome : CSS et JS inline, aucune ressource externe ni appel réseau ;
il s'affiche dans une iframe sandbox="allow-scripts", en clair comme en sombre.
(Le dossier et les adresses gardent leur nom d'origine, « revision », pour ne pas casser les liens déjà partagés.)
"""
from __future__ import annotations

import html
import json
import logging
import re
from functools import cache
from pathlib import Path
from typing import Any

from . import config as C
from . import scenes
from .llm import LLMError, ask_json
from .script import clean_text, pedagogie

log = logging.getLogger(__name__)
KIT = Path(__file__).resolve().parent / "resume_kit"

EXIGENCES = """Contenu du résumé (JSON) :
{"essentiel": "L'essentiel de l'épisode en 3 à 5 phrases.",
 "scenes": [ 2 ou 3 scènes animées (4 au plus) du catalogue ci-dessous, dans l'ordre où l'épisode aborde les notions ],
 "notions": [{"terme": "...", "definition": "une phrase", "exemple": "l'exemple du quotidien de l'épisode, une phrase"}],   (4 à 6)
 "questions": [{"question": "...", "reponse": "une à trois phrases"}],   (3, 4 au plus, alignées sur les objectifs d'apprentissage)
 "pieges": [{"idee": "l'idée reçue, telle qu'on l'entend", "realite": "ce qu'il en est, une ou deux phrases"}],   (2 ou 3)
 "suite": "une phrase qui cite l'épisode d'où viennent les notions rappelées et celui qui prolonge celui-ci (numéro et titre)"}

Les scènes sont le coeur du résumé : elles montrent ce que l'audio ne peut pas dessiner.
- Choisis d'abord le mécanisme que l'auditeur a le plus de mal à se représenter, puis le type de scène qui le montre.
  Une scène explique un « comment » ou un « pourquoi » ; elle ne redit pas une liste. Types différents d'une scène à l'autre.
- Chaque scène raconte une petite histoire en 3 à 6 étapes : la situation, ce qui se passe, la conséquence. À chaque étape,
  une seule chose change à l'écran, et le texte (une ou deux phrases, 25 mots au plus) dit ce qu'on voit et pourquoi ça compte.
- Pars du cas concret de l'épisode (mêmes exemples, mêmes personnages), avec de vraies données plausibles, pas « A, B, C ».
- Le titre (14 mots au plus) dit ce qu'on va comprendre, pas le nom de la notion (« Pourquoi il se trompe avec aplomb », pas « Les hallucinations »).
- Exactitude : chiffres de l'épisode ou calculs justes. Si les valeurs sont inventées pour l'exemple ou le mécanisme
  simplifié, dis-le dans le champ facultatif « note » de la scène (une phrase).
- Respecte les longueurs indiquées dans le catalogue : ces textes tiennent dans de petites boîtes.
- Les numéros (noeuds, mots, points, barres…) commencent à 0.

Style :
- 500 à 750 mots en tout, dense, sans remplissage ni répétition entre les parties. Pas d'emoji.
- Dans essentiel, definition, exemple, reponse, realite et le « texte » des étapes, seules balises permises : <strong>, <em>,
  <code>, <sub>, <sup>. Partout ailleurs, du texte simple.
- Langage clair pour un public non développeur, sans jargon non expliqué, fidèle au contenu de l'épisode."""

EXIGENCES_INGENIEUR = {
    "l'exemple du quotidien de l'épisode, une phrase": "l'exemple de l'épisode, une phrase",
    "- Langage clair pour un public non développeur, sans jargon non expliqué, fidèle au contenu de l'épisode.":
    "- Public : des développeurs. Vocabulaire exact du domaine (termes anglais d'usage), formules clés écrites en HTML simple\n"
    "  (par exemple <code>softmax(QK<sup>T</sup> / √d<sub>k</sub>) V</code>) avec chaque symbole expliqué, ordres de grandeur\n"
    "  réels ; au moins une scène déroule un calcul avec de petits nombres justes. Fidèle au contenu de l'épisode.",
}


def _exigences(cfg: dict[str, Any]) -> str:
    if not cfg.get("track"):
        return EXIGENCES
    out = EXIGENCES
    for a, b in EXIGENCES_INGENIEUR.items():
        assert a in out, a
        out = out.replace(a, b)
    return out


# --- Validation ----------------------------------------------------------------

BALISES = "strong|em|code|sub|sup"
MAX_MOTS = 1000
# champ → (minimum, maximum, champs de texte de chaque élément)
LISTES = {"notions": (3, 7, ("terme", "definition", "exemple")), "questions": (2, 4, ("question", "reponse")),
          "pieges": (1, 4, ("idee", "realite"))}


def riche(texte: Any) -> str:
    """Texte échappé, où seules quelques balises de mise en forme, sans attribut et bien fermées, survivent."""
    brut = str(texte or "")
    out = re.sub(rf"&lt;(/?)({BALISES})&gt;", r"<\1\2>", html.escape(brut, quote=False))
    pile = []
    for ferme, nom in re.findall(rf"<(/?)({BALISES})>", out):
        if not ferme:
            pile.append(nom)
        elif not pile or pile.pop() != nom:
            pile = ["mal fermé"]
            break
    if pile:
        out = html.escape(re.sub(rf"</?({BALISES})>", "", brut), quote=False)
    return re.sub(r"&amp;(lt|gt|amp);", r"&\1;", out)  # le modèle a parfois déjà échappé « <UNK> »


def _mots(valeur: Any) -> int:
    if isinstance(valeur, dict):
        return sum(_mots(v) for k, v in valeur.items() if k not in ("type", "role", "vue", "phase", "pas", "image", "format"))
    if isinstance(valeur, list):
        return sum(_mots(v) for v in valeur)
    return len(valeur.split()) if isinstance(valeur, str) else 0


def problemes(r: Any) -> list[str]:
    """Liste des manquements d'un résumé (vide = valide)."""
    if not isinstance(r, dict):
        return ["un objet JSON est attendu"]
    p = [f"« {k} » : texte manquant" for k in ("essentiel", "suite") if not (isinstance(r.get(k), str) and r[k].strip())]
    sc = r.get("scenes")
    if not isinstance(sc, list) or not 1 <= len(sc) <= 4:
        p.append("« scenes » : une liste de 2 ou 3 scènes")
    else:
        p += [f"scène {i} ({s.get('type') if isinstance(s, dict) else '?'}) : {e}" for i, s in enumerate(sc) if (e := scenes.probleme(s))]
    for k, (mini, maxi, champs) in LISTES.items():
        v = r.get(k)
        if not isinstance(v, list) or not mini <= len(v) <= maxi:
            p.append(f"« {k} » : une liste de {mini} à {maxi} éléments")
        elif any(not isinstance(x, dict) or any(not isinstance(x.get(c), str) or not x[c].strip() for c in champs) for x in v):
            p.append(f"« {k} » : chaque élément a besoin de {', '.join(champs)}")
    if not p and (n := _mots(r)) > MAX_MOTS:
        p.append(f"trop long : {n} mots, 750 au plus")
    return p


RELECTURE = """Tu relis le résumé d'un épisode de podcast avant publication, au format JSON. Corrige ce qui doit l'être :
- Scènes : à chaque étape, le texte décrit-il bien ce que les données montrent à cet instant (bons numéros, bonnes valeurs) ?
  L'enchaînement fait-il comprendre le mécanisme à quelqu'un qui n'a pas écouté l'épisode ? Sinon, réécris les étapes,
  ou remplace la scène par un type du catalogue plus parlant.
- Exactitude : chiffres, dates, sommes, calculs ; fidélité à l'épisode. Une valeur inventée est signalée dans « note ».
- Répétitions entre l'essentiel, les scènes, les notions et les questions : garde la meilleure formulation, une fois.
- Phrases courtes, concrètes ; aucun jargon non expliqué ; pas d'emoji.
Renvoie le JSON complet corrigé, même structure.
"""


def _demander(prompt: str, cfg: dict[str, Any], essais: int = 4) -> dict:
    """Appel à Claude, contrôle, et nouveaux essais qui signalent les manquements."""
    suite, err = "", []
    for _ in range(essais):
        r = ask_json(prompt + suite, cfg)
        if not (err := problemes(r)):
            return r
        log.warning("Résumé à reprendre : %s", " ; ".join(err))
        suite = ("\n\nTa version précédente :\n" + json.dumps(r, ensure_ascii=False)
                 + "\n\nElle a ces défauts, corrige-les et renvoie le JSON complet : " + " ; ".join(err))
    raise LLMError("Résumé invalide : " + " ; ".join(err))


# --- Résumés des parcours --------------------------------------------------------

def _dialogue(script: dict) -> str:
    return "\n".join(f"{l['speaker']} : {clean_text(l['text'])}" for l in script["lines"])


def write_resume(ep: dict[str, Any], script: dict, cfg: dict[str, Any], plan: dict | None = None,
                 curriculum: list[dict] | None = None) -> dict:
    """Résumé français d'un épisode (bases ou autre parcours), d'après son script."""
    objectifs = ep.get("objectifs") or []
    principes = pedagogie(r"résumé")
    exemples = ""
    if plan and plan.get("notions"):
        exemples = "Exemples retenus pour l'épisode :\n" + "\n".join(
            f"- {n.get('notion')} : {n.get('exemple')}" for n in plan["notions"]) + "\n"
    voisins = ""
    if curriculum:
        avant = [e for e in curriculum if e["number"] in (ep.get("rappels") or [])]
        apres = [e for e in curriculum if e["number"] == ep["number"] + 1]
        voisins = "".join([
            ("Épisodes rappelés : " + " ; ".join(f"{e['number']}. {e['title']}" for e in avant) + "\n") if avant else "",
            (f"Épisode suivant : {apres[0]['number']}. {apres[0]['title']}\n") if apres else ""])
    serie = (f"du parcours « {C.par_langue(cfg['track']['nom'], 'fr')} », un podcast qui fait comprendre l'IA moderne de "
             "l'intérieur à des développeurs" if cfg.get("track") else
             "des « bases », un podcast qui enseigne l'IA\nà une équipe de curieux de tech, pour la plupart non développeurs")
    reference = f"""Catalogue des scènes (n'utilise que ces types et ces champs) :

{scenes.catalogue()}

Script de l'épisode :
{_dialogue(script)}"""
    prompt = f"""Écris le résumé de l'épisode {ep['number']} {serie}. Il se lit à côté du transcript, pour
retenir l'épisode ou l'apprendre par écrit quand on préfère lire.

Titre : {script.get('title') or ep['title']}
Notions : {', '.join(ep['topics'])}
{"Objectifs d'apprentissage : " + "; ".join(objectifs) if objectifs else ""}
{voisins}{exemples}{("Principes pédagogiques à appliquer (docs/pedagogie.md) :" + chr(10) + principes + chr(10)) if principes else ""}
{_exigences(cfg)}

Langue : français.

{reference}"""
    r = _demander(prompt, cfg)
    try:
        relu = _demander(f"{RELECTURE}\nRésumé à relire :\n{json.dumps(r, ensure_ascii=False)}\n\nRègles du résumé :\n{_exigences(cfg)}\n\n{reference}", cfg, essais=2)
    except LLMError as e:
        log.warning("Relecture du résumé impossible, première version gardée : %s", e)
        return r
    return relu


def translate_resume(r: dict, cfg: dict[str, Any]) -> dict:
    """Version anglaise : textes traduits, structure et données des scènes inchangées."""
    prompt = f"""Translate this JSON episode summary from French into natural English.
Translate every visible text; keep keys, numbers, indices, "type", "role", "vue", "phase", "pas", "image" and "format" values unchanged,
and keep every list the same length and in the same order. Keep labels short (they sit inside drawings).
Exception: in scenes of type "jetons" and "attention", rewrite the sentence so that it works in English, with its own
"morceaux" / "mots", and adjust "numeros", "poids" (one per word, summing to 1), "de" and "surligne" accordingly.
Keep the inline tags (<strong>, <em>, <code>, <sub>, <sup>).

{json.dumps(r, ensure_ascii=False)}"""
    tr = ask_json(prompt, cfg)
    if not isinstance(tr, dict):
        raise LLMError("Traduction du résumé invalide")
    out = {k: scenes._reporter(r[k], tr.get(k), True) for k in ("essentiel", "suite")}
    for k, (_, _, champs) in LISTES.items():
        t = tr.get(k) if isinstance(tr.get(k), list) and len(tr[k]) == len(r[k]) else None
        if t is None or any(not isinstance(x, dict) for x in t):
            raise LLMError(f"Traduction du résumé incomplète : « {k} »")
        out[k] = [{c: str(x.get(c) or "") for c in champs} for x in t]
    ts = tr.get("scenes") if isinstance(tr.get("scenes"), list) and len(tr["scenes"]) == len(r["scenes"]) else None
    if ts is None:
        raise LLMError("Traduction du résumé incomplète : « scenes »")
    out["scenes"] = [scenes.traduire(a, b) for a, b in zip(r["scenes"], ts)]
    if err := problemes(out):
        raise LLMError("Traduction du résumé invalide : " + " ; ".join(err))
    return out


# --- Mise en page ----------------------------------------------------------------

TITRES = {
    "fr": {"titre": "Résumé", "scenes": "En images", "notions": "Les mots à retenir", "questions": "Teste-toi",
           "consigne": "Réponds de tête avant d'ouvrir.", "pieges": "Idées reçues", "illustratif": "Courbes illustratives : la forme compte, pas les valeurs.",
           "bruit": "Ici, l'image de départ est connue et on la brouille ; un vrai modèle, lui, doit deviner le bruit à enlever."},
    "en": {"titre": "Summary", "scenes": "In pictures", "notions": "Words to remember", "questions": "Test yourself",
           "consigne": "Answer in your head before opening.", "pieges": "Common misconceptions", "illustratif": "Illustrative curves: the shape matters, not the values.",
           "bruit": "Here the original picture is known and we blur it with noise; a real model has to guess which noise to remove."},
}


@cache
def _kit() -> tuple[str, str]:
    js = (KIT / "resume.js").read_text(encoding="utf-8")
    assert "</script" not in js.lower()
    return (KIT / "resume.css").read_text(encoding="utf-8"), js


def _typo(v: Any, lang: str) -> Any:
    """Espaces insécables du français (« mot », 99 %, pourquoi ?), pour qu'un signe ne parte pas seul à la ligne."""
    if lang != "fr":
        return v
    if isinstance(v, dict):
        return {k: w if k in ("morceaux", "mots") else _typo(w, lang) for k, w in v.items()}
    if isinstance(v, list):
        return [_typo(w, lang) for w in v]
    return re.sub(r" (?=[?!:;»%])|(?<=«) ", "\u00a0", v) if isinstance(v, str) else v


def _render_scene(s: dict, T: dict) -> str:
    etapes = "".join(f"<li>{riche(e['texte'])}</li>" for e in s["etapes"])
    # Les données partent dans la page sans les textes d'étapes (déjà dans la liste) ; « < » échappé : pas de </script> possible.
    d = {**s, "etapes": [{k: v for k, v in e.items() if k != "texte"} for e in s["etapes"]]}
    donnees = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    notes = [n for n in (s.get("note"), T["illustratif"] if s.get("illustratif") else None, T["bruit"] if s["type"] == "bruit" else None) if n]
    return f"""<figure class="scene">
<h3>{html.escape(s['titre'])}</h3>
<div class="vue"></div>
<ol class="etapes">{etapes}</ol>
{f'<p class="mention">{riche(" ".join(notes))}</p>' if notes else ''}
<script type="application/json">{donnees}</script>
</figure>"""


def render_resume(r: dict, lang: str) -> str:
    """Document HTML autonome d'un résumé."""
    T = TITRES.get(lang, TITRES["en"])
    css, js = _kit()
    r, T = _typo(r, lang), _typo(T, lang)
    nl = "\n"
    notions = nl.join(f'<div><dt>{html.escape(n["terme"])}</dt><dd>{riche(n["definition"])}</dd><dd class="ex">{riche(n["exemple"])}</dd></div>' for n in r["notions"])
    questions = nl.join(f"<details><summary>{riche(q['question'])}</summary><p>{riche(q['reponse'])}</p></details>" for q in r["questions"])
    pieges = nl.join(f"<li><b>{riche(p['idee'])}</b><span>{riche(p['realite'])}</span></li>" for p in r["pieges"])
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{T['titre']}</title><style>{css}</style></head>
<body>
<main>
<h1>{T['titre']}</h1>
<p class="essentiel">{riche(r['essentiel'])}</p>
<h2>{T['scenes']}</h2>
{nl.join(_render_scene(s, T) for s in r['scenes'])}
<h2>{T['notions']}</h2>
<dl class="notions">
{notions}
</dl>
<h2>{T['questions']}</h2>
<p class="mention" style="margin:-.5rem 0 .8rem">{T['consigne']}</p>
{questions}
<h2>{T['pieges']}</h2>
<ul class="pieges">
{pieges}
</ul>
<p class="suite">{riche(r['suite'])}</p>
</main>
<script>{js}</script>
</body>
</html>
"""


def publier(src: Path, dest: Path) -> None:
    """Met en page les résumés de `src` (<id>.<lang>.json) dans `dest`. Une ancienne fiche .html est recopiée telle quelle
    tant que son résumé .json n'existe pas."""
    dest.mkdir(parents=True, exist_ok=True)
    for f in src.glob("*.html"):
        if not f.with_suffix(".json").exists():
            (dest / f.name).write_bytes(f.read_bytes())
    for f in src.glob("*.json"):
        r = C.read_json(f, None)
        if err := problemes(r):
            log.error("Résumé %s ignoré : %s", f.name, " ; ".join(err))
            continue
        (dest / f"{f.stem}.html").write_text(render_resume(r, f.stem.rsplit(".", 1)[-1]), encoding="utf-8")


# --- « L'essentiel » de l'épisode de la semaine -------------------------------

def essentiel(papers: list[dict], script_fr: dict, cfg: dict[str, Any], actus: list[dict] = ()) -> dict:
    """Contenu de « L'essentiel », en français et en anglais (JSON)."""
    liste = "\n".join(f"- {p['id']} : {p['title']}" for p in papers)
    nouvelles = "\n".join(f"- {a['url']} : {C.par_langue(a['title'], 'fr')}" for a in actus)
    prompt = f"""Voici le script d'un épisode de podcast qui présente l'actualité et les papiers de recherche IA de la semaine,
pour une équipe de curieux de tech, pour la plupart non développeurs.

Nouvelles :
{nouvelles or "aucune"}

Papiers :
{liste or "aucun"}

Pour chaque nouvelle, "texte" : ce qui s'est passé et ce que ça change, en deux phrases, en français ET en anglais.
Pour chaque papier, résume ce que l'épisode en dit, en français ET en anglais, en langage simple :
- "titre" : un titre court et parlant pour un non-spécialiste (le titre original, souvent jargonneux, reste affiché en dessous) ;
- "idee" : l'idée en deux phrases ;
- "points" : trois points clés, une phrase chacun ;
- "change" : ce que ça change concrètement, en une phrase ;
- "limites" : les limites ou réserves, en une phrase.
Ajoute "intro" : une phrase qui relie les sujets de la semaine.

Format : {{"intro": {{"fr": "...", "en": "..."}},
"actus": [{{"url": "lien de la nouvelle", "texte": {{"fr": "...", "en": "..."}}}}],
"papiers": [{{"id": "identifiant arXiv", "titre": {{"fr": "...", "en": "..."}}, "idee": {{"fr": "...", "en": "..."}},
"points": {{"fr": ["...", "...", "..."], "en": ["...", "...", "..."]}}, "change": {{"fr": "...", "en": "..."}},
"limites": {{"fr": "...", "en": "..."}}}}]}}

Script :
{_dialogue(script_fr)}"""
    return ask_json(prompt, cfg)


LIBELLES = {
    "fr": {"titre": "L'essentiel", "points": "Points clés", "change": "Ce que ça change", "limites": "Limites",
           "lire": "Lire le papier", "pdf": "PDF", "actus": "L'actualité", "papiers": "Les papiers", "source": "Lire la source"},
    "en": {"titre": "Key takeaways", "points": "Key points", "change": "Why it matters", "limites": "Limits",
           "lire": "Read the paper", "pdf": "PDF", "actus": "In the news", "papiers": "The papers", "source": "Read the source"},
}

STYLE = """:root{color-scheme:light dark;--fond:#fff;--texte:#1b1b1f;--doux:#5b5b66;--trait:#e4e4ea;--accent:#7a1f5c;--carte:#f7f6f9}
@media (prefers-color-scheme:dark){:root{--fond:#16161a;--texte:#ececf1;--doux:#a3a3b0;--trait:#2c2c33;--accent:#f0a6d2;--carte:#1e1e24}}
*{box-sizing:border-box}body{margin:0;padding:20px 18px 28px;background:var(--fond);color:var(--texte);
font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
h1{font-size:1.15rem;margin:0 0 .4rem;letter-spacing:-.01em}.intro{color:var(--doux);margin:0 0 1.2rem}
article{background:var(--carte);border:1px solid var(--trait);border-radius:12px;padding:14px 16px;margin:0 0 14px}
.partie{font-size:1.05rem;margin:1.4rem 0 .6rem}article h2{font-size:1rem;margin:0 0 .5rem;line-height:1.35}h3{font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;
color:var(--doux);margin:.9rem 0 .25rem}p{margin:0}ul{margin:0;padding-left:1.15rem}li{margin:.15rem 0}
.orig{color:var(--doux);font-size:.82rem;font-style:italic;margin:-.3rem 0 .6rem}.liens{margin-top:.8rem;display:flex;gap:14px;flex-wrap:wrap}.liens a{color:var(--accent);font-weight:600;text-decoration:none}
.liens a:hover,.liens a:focus-visible{text-decoration:underline}"""


def render_essentiel(data: dict, papers: list[dict], lang: str, actus: list[dict] = ()) -> str:
    L = LIBELLES.get(lang, LIBELLES["en"])
    e = lambda s: html.escape(str(s or ""))  # noqa: E731
    liste = [x for x in data.get("papiers") or [] if isinstance(x, dict)]
    contenu = {x.get("id"): x for x in liste}
    blocs = []
    if actus:
        textes = {x.get("url"): x.get("texte") for x in data.get("actus") or [] if isinstance(x, dict)}
        blocs.append(f'<h2 class="partie">{L["actus"]}</h2>')
        for a in actus:
            texte = C.par_langue(textes.get(a["url"]) or "", lang)
            fellow = f'<a href="{e(a["fellow"])}" target="_blank" rel="noopener">Fellow News</a>' if a.get("fellow") else ""
            blocs.append(f"""<article>
<h2>{e(C.par_langue(a["title"], lang))}</h2>
{f'<p>{e(texte)}</p>' if texte else ''}
<p class="liens"><a href="{e(a['url'])}" target="_blank" rel="noopener">{e(a.get("source") or L["source"])}</a>{fellow}</p>
</article>""")
        if papers:
            blocs.append(f'<h2 class="partie">{L["papiers"]}</h2>')
    for i, p in enumerate(papers):
        # Par identifiant arXiv, sinon dans l'ordre (si Claude a mal recopié l'identifiant).
        c = contenu.get(p["id"]) or (liste[i] if i < len(liste) else {})
        tr = lambda k: C.par_langue((c or {}).get(k) or "", lang)  # noqa: E731
        points = "".join(f"<li>{e(x)}</li>" for x in (tr("points") or []))
        blocs.append(f"""<article>
<h2>{e(tr('titre') or p['title'])}</h2>
{f'<p class="orig">{e(p["title"])}</p>' if tr('titre') else ''}
<p>{e(tr('idee'))}</p>
{f'<h3>{L["points"]}</h3><ul>{points}</ul>' if points else ''}
{f'<h3>{L["change"]}</h3><p>{e(tr("change"))}</p>' if tr("change") else ''}
{f'<h3>{L["limites"]}</h3><p>{e(tr("limites"))}</p>' if tr("limites") else ''}
<p class="liens"><a href="{e(p['url'])}" target="_blank" rel="noopener">{L['lire']}</a><a href="{e(p['pdf'])}" target="_blank" rel="noopener">{L['pdf']}</a></p>
</article>""")
    intro = C.par_langue(data.get("intro") or "", lang)
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{L['titre']}</title><style>{STYLE}</style></head>
<body>
<h1>{L['titre']}</h1>
{f'<p class="intro">{e(intro)}</p>' if intro else ''}
{chr(10).join(blocs)}
</body>
</html>
"""


def publish_essentiel(eid: str, papers: list[dict], script_fr: dict, cfg: dict[str, Any], langs: list[str],
                      actus: list[dict] = ()) -> None:
    """« L'essentiel » de l'épisode de la semaine, dans public/revision/. Contenu gardé dans output/scripts/."""
    f = C.SCRIPTS_DIR / f"{eid}.essentiel.json"
    data = C.read_json(f, None)
    if data is None:
        try:
            data = essentiel(papers, script_fr, cfg, actus)
        except Exception as e:  # noqa: BLE001 - c'est un plus : sans lui, on publie quand même (liens seuls)
            log.warning("« L'essentiel » non généré : %s", e)
            data = {}
        else:
            C.write_json(f, data)
    for lang in langs:
        doc = render_essentiel(data, papers, lang, actus)
        C.REVISION_DIR.mkdir(parents=True, exist_ok=True)
        (C.REVISION_DIR / f"{eid}.{lang}.html").write_text(doc, encoding="utf-8")
