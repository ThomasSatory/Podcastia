"""Fiches de révision affichées à côté du transcript sur le site.

- Les bases : Claude écrit une fiche HTML autonome (résumé, schémas SVG, au plus une petite simulation,
  questions d'auto-évaluation) à partir du script français, puis la traduit en anglais.
  Sources versionnées dans web/revision/<id>.<lang>.html (copiées dans public/ par build_feed).
- Épisode de la semaine : fiche courte « L'essentiel » (par papier : l'idée, trois points clés, ce que ça change,
  les limites, lien vers le papier), contenu demandé à Claude en JSON et mis en page ici, dans public/revision/.

Une fiche est un document autonome : CSS et JS inline, aucune ressource externe ni appel réseau ;
elle s'affiche dans une iframe sandbox="allow-scripts", en clair comme en sombre.
"""
from __future__ import annotations

import html
import logging
import re
from typing import Any

from . import config as C
from .llm import LLMError, ask, ask_json
from .script import clean_text, pedagogie

log = logging.getLogger(__name__)

EXIGENCES = """Exigences (toutes obligatoires) :
- Un seul document HTML autonome qui commence par <!DOCTYPE html> : CSS dans <style>, JS éventuel dans <script> inline.
  Aucune ressource externe : pas de <script src>, de <link>, de police web, d'image distante, de fetch, d'iframe ;
  pas de http:// ni https:// ailleurs que dans le href d'un lien texte <a>.
- Elle s'affiche dans une iframe étroite (320 à 700 px de large) à côté d'un transcript : mise en page fluide, une colonne.
- Tient en une à deux pages imprimées au maximum : 550 à 750 mots de texte visible en tout, dense, sans remplissage
  (phrases courtes ; pas de paragraphe qui répète l'épisode).
- Thème clair et sombre via @media (prefers-color-scheme: dark), contrastes lisibles dans les deux.
- Typographie soignée et sobre : police système (system-ui), taille de base 16 px, interligne 1,5, hiérarchie claire ;
  pas de titre d'épisode énorme (le site l'affiche déjà) : un titre modeste suffit.
- Contenu, dans cet ordre :
  1. L'essentiel en 3 à 5 phrases.
  2. Les notions clés (4 à 6) : pour chacune, une définition en une phrase et l'exemple du quotidien de l'épisode en une phrase.
  3. Un ou deux schémas en SVG inline (viewBox, texte lisible à 320 px, couleurs via currentColor ou variables CSS pour
     suivre le thème) qui montrent un mécanisme ou une relation, pas une décoration.
  4. Au plus UNE petite simulation interactive en JS vanilla (curseur, boutons) si elle aide vraiment à comprendre
     une notion (par exemple la température d'un modèle, un découpage en tokens) ; sinon aucune. Accessible au clavier.
  5. 3 questions d'auto-évaluation (4 au plus) alignées sur les objectifs d'apprentissage, chacune dans un
     <details><summary>question</summary>réponse</details> : on y répond de tête avant de déplier.
  6. Les pièges ou idées reçues à éviter, en 2 ou 3 points.
  7. Pour aller plus loin : une ligne de texte qui cite l'épisode d'où viennent les notions rappelées et celui
     qui prolonge celui-ci (numéro et titre, en texte simple, sans lien).
- Exactitude : chaque schéma, chiffre et calcul de la simulation doit être juste ; une simulation simplifiée
  le dit en une phrase. La simulation fonctionne sans erreur JavaScript, dès le chargement.
- Pas d'emoji. Boutons et curseurs : état actif bien visible (aria-pressed stylé), focus visible.
- Langage clair pour un public non développeur, sans jargon non expliqué, fidèle au contenu de l'épisode."""


# --- Validation ----------------------------------------------------------------

def extraire_html(texte: str) -> str:
    fenced = re.search(r"```(?:html)?\s*(.*?)```", texte, re.S)
    if fenced and "<!DOCTYPE" in fenced.group(1).upper():
        texte = fenced.group(1)
    i = texte.upper().find("<!DOCTYPE")
    texte = texte[i:] if i >= 0 else texte
    j = texte.lower().rfind("</html>")
    return (texte[: j + 7] if j >= 0 else texte).strip()


def mots_visibles(doc: str) -> int:
    """Nombre de mots de texte visible (hors CSS, JS et balises)."""
    texte = re.sub(r"<(script|style)\b.*?</\1>", " ", doc, flags=re.S | re.I)
    return len(re.sub(r"<[^>]+>", " ", html.unescape(texte)).split())


MAX_MOTS = 900   # au-delà, la fiche dépasse deux pages


def problemes(doc: str) -> list[str]:
    """Liste des manquements d'une fiche (vide = valide)."""
    p = []
    if (n := mots_visibles(doc)) > MAX_MOTS:
        p.append(f"trop long : {n} mots de texte visible, il en faut 750 au plus (raccourcis sans perdre les schémas ni les questions)")
    if not doc.upper().startswith("<!DOCTYPE HTML"):
        p.append("le document doit commencer par <!DOCTYPE html>")
    if "</html>" not in doc.lower():
        p.append("document incomplet (pas de </html>)")
    if re.search(r"<script[^>]*\bsrc\s*=", doc, re.I):
        p.append("<script src> interdit")
    if re.search(r"<link\b|@import|<iframe\b|\bfetch\s*\(|XMLHttpRequest|WebSocket|\bimportScripts\b", doc, re.I):
        p.append("ressource externe ou appel réseau interdit (link, @import, iframe, fetch…)")
    sans_liens = re.sub(r"<a\b[^>]*>", "", doc, flags=re.I)
    if re.search(r"https?://", re.sub(r"xmlns(:\w+)?=\"http://www\.w3\.org/[^\"]*\"", "", sans_liens)):
        p.append("http(s):// interdit ailleurs que dans le href d'un lien <a>")
    if "prefers-color-scheme" not in doc:
        p.append("thème sombre absent (@media (prefers-color-scheme: dark))")
    return p


RELECTURE = """Tu relis une fiche de révision HTML autonome avant publication. Elle s'affiche dans une iframe de 320 à
700 px de large, en thème clair ou sombre. Corrige tous les défauts que tu trouves, en particulier ceux-ci, fréquents :
- Rendu CSS : un élément dont on fixe width ou height (barre de jauge, remplissage, pastille) doit être display:block
  ou inline-block (un <span> en ligne ignore width) ; les barres doivent être visibles dans les deux thèmes.
- SVG : chaque texte tient dans sa boîte et dans le viewBox (compte environ 0,6 × font-size par caractère ; sinon
  coupe en <tspan> ou élargis la boîte), aucun chevauchement de libellés, flèches qui pointent vers la bonne boîte,
  et lisible à 320 px (font-size effectif d'au moins 11 px une fois réduit).
- JavaScript : chaque id référencé existe, l'état initial est affiché au chargement, aucun appel réseau, aucune erreur ;
  l'état actif des boutons est visible ; tout marche au clavier.
- Exactitude : chiffres, dates, pourcentages qui se somment, calculs de la simulation ; fidélité à l'épisode.
- Longueur : 550 à 750 mots de texte visible ; si c'est plus long, resserre les phrases (garde schémas et questions).
- Aucune ressource externe, pas d'emoji, @media (prefers-color-scheme: dark) présent.
Renvoie uniquement le document HTML complet corrigé, qui commence par <!DOCTYPE html>, sans commentaire autour.

Fiche :
"""


def _demander_html(prompt: str, cfg: dict[str, Any], relire: bool = True) -> str:
    """Appel à Claude, validation (second essai qui signale les manquements), puis relecture critique."""
    doc = extraire_html(ask(prompt, cfg))
    if err := problemes(doc):
        log.warning("Fiche à reprendre : %s", "; ".join(err))
        doc = extraire_html(ask(prompt + "\n\nUne première version avait ces défauts, corrige-les : " + "; ".join(err), cfg))
    if relire:
        try:
            relu = extraire_html(ask(RELECTURE + doc, cfg))
        except LLMError as e:
            log.warning("Relecture de la fiche impossible : %s", e)
        else:
            if not problemes(relu):
                doc = relu
            else:
                log.warning("Relecture rejetée : %s", "; ".join(problemes(relu)))
    if err := problemes(doc):
        raise LLMError("Fiche invalide : " + "; ".join(err))
    return doc


# --- Fiches des bases ----------------------------------------------------------

def _dialogue(script: dict) -> str:
    return "\n".join(f"{l['speaker']} : {clean_text(l['text'])}" for l in script["lines"])


EXIGENCES_INGENIEUR = {
    "     une notion (par exemple la température d'un modèle, un découpage en tokens) ; sinon aucune. Accessible au clavier.":
    "     une notion (par exemple la température d'un modèle, un découpage en tokens, un calcul d'attention sur trois tokens) ;\n"
    "     sinon aucune. Accessible au clavier.",
    "- Langage clair pour un public non développeur, sans jargon non expliqué, fidèle au contenu de l'épisode.":
    "- Public : des développeurs. Vocabulaire exact du domaine (termes anglais d'usage), formules clés écrites en HTML simple\n"
    "  (<code>, <sub>, <sup>, par exemple softmax(QK<sup>T</sup> / √d<sub>k</sub>) V) avec chaque symbole expliqué,\n"
    "  ordres de grandeur réels ; au plus un très court extrait de pseudo-code ou de Python (5 lignes) s'il éclaire\n"
    "  le mécanisme. Fidèle au contenu de l'épisode.",
}


def _exigences(cfg: dict[str, Any]) -> str:
    if not cfg.get("track"):
        return EXIGENCES
    out = EXIGENCES
    for a, b in EXIGENCES_INGENIEUR.items():
        assert a in out, a
        out = out.replace(a, b)
    return out.replace("l'exemple du quotidien de l'épisode", "l'exemple de l'épisode")


def write_fiche(ep: dict[str, Any], script: dict, cfg: dict[str, Any], plan: dict | None = None,
                curriculum: list[dict] | None = None) -> str:
    """Fiche de révision française d'un épisode (bases ou autre parcours), d'après son script."""
    objectifs = ep.get("objectifs") or []
    principes = pedagogie(r"fiche|révision|revision")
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
    prompt = f"""Écris la fiche de révision de l'épisode {ep['number']} {serie}. La fiche se lit à côté du transcript, pour
retenir l'épisode ou l'apprendre par écrit quand on préfère lire.

Titre : {script.get('title') or ep['title']}
Notions : {', '.join(ep['topics'])}
{"Objectifs d'apprentissage : " + "; ".join(objectifs) if objectifs else ""}
{voisins}{exemples}{("Principes pédagogiques à appliquer (docs/pedagogie.md) :" + chr(10) + principes + chr(10)) if principes else ""}
{_exigences(cfg)}

Langue : français.
Renvoie uniquement le document HTML, sans texte autour.

Script de l'épisode :
{_dialogue(script)}"""
    return _demander_html(prompt, cfg)


def translate_fiche(doc_fr: str, cfg: dict[str, Any]) -> str:
    """Version anglaise d'une fiche : textes traduits, structure, schémas et JS inchangés."""
    prompt = f"""Translate this self-contained HTML revision sheet from French into natural English.
Translate every visible text (including SVG <text>, aria-label, title attributes, button labels and strings shown by
the JavaScript), set <html lang="en">, and keep everything else identical: structure, CSS, SVG geometry, JavaScript logic.
Keep SVG labels within their boxes: if an English label is longer than the French one, shorten it or wrap it in <tspan>.
Return only the HTML document, starting with <!DOCTYPE html>.

{doc_fr}"""
    return _demander_html(prompt, cfg, relire=False)


# --- « L'essentiel » de l'épisode de la semaine -------------------------------

def essentiel(papers: list[dict], script_fr: dict, cfg: dict[str, Any]) -> dict:
    """Contenu de la fiche courte, en français et en anglais (JSON)."""
    liste = "\n".join(f"- {p['id']} : {p['title']}" for p in papers)
    prompt = f"""Voici le script d'un épisode de podcast qui présente les papiers de recherche IA de la semaine,
pour une équipe de curieux de tech, pour la plupart non développeurs.

Papiers :
{liste}

Pour chaque papier, résume ce que l'épisode en dit, en français ET en anglais, en langage simple :
- "titre" : un titre court et parlant pour un non-spécialiste (le titre original, souvent jargonneux, reste affiché en dessous) ;
- "idee" : l'idée en deux phrases ;
- "points" : trois points clés, une phrase chacun ;
- "change" : ce que ça change concrètement, en une phrase ;
- "limites" : les limites ou réserves, en une phrase.
Ajoute "intro" : une phrase qui relie les papiers de la semaine.

Format : {{"intro": {{"fr": "...", "en": "..."}}, "papiers": [{{"id": "identifiant arXiv", "titre": {{"fr": "...", "en": "..."}}, "idee": {{"fr": "...", "en": "..."}},
"points": {{"fr": ["...", "...", "..."], "en": ["...", "...", "..."]}}, "change": {{"fr": "...", "en": "..."}},
"limites": {{"fr": "...", "en": "..."}}}}]}}

Script :
{_dialogue(script_fr)}"""
    return ask_json(prompt, cfg)


LIBELLES = {
    "fr": {"titre": "L'essentiel", "points": "Points clés", "change": "Ce que ça change", "limites": "Limites",
           "lire": "Lire le papier", "pdf": "PDF"},
    "en": {"titre": "Key takeaways", "points": "Key points", "change": "Why it matters", "limites": "Limits",
           "lire": "Read the paper", "pdf": "PDF"},
}

STYLE = """:root{color-scheme:light dark;--fond:#fff;--texte:#1b1b1f;--doux:#5b5b66;--trait:#e4e4ea;--accent:#7a1f5c;--carte:#f7f6f9}
@media (prefers-color-scheme:dark){:root{--fond:#16161a;--texte:#ececf1;--doux:#a3a3b0;--trait:#2c2c33;--accent:#f0a6d2;--carte:#1e1e24}}
*{box-sizing:border-box}body{margin:0;padding:20px 18px 28px;background:var(--fond);color:var(--texte);
font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
h1{font-size:1.15rem;margin:0 0 .4rem;letter-spacing:-.01em}.intro{color:var(--doux);margin:0 0 1.2rem}
article{background:var(--carte);border:1px solid var(--trait);border-radius:12px;padding:14px 16px;margin:0 0 14px}
h2{font-size:1rem;margin:0 0 .5rem;line-height:1.35}h3{font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;
color:var(--doux);margin:.9rem 0 .25rem}p{margin:0}ul{margin:0;padding-left:1.15rem}li{margin:.15rem 0}
.orig{color:var(--doux);font-size:.82rem;font-style:italic;margin:-.3rem 0 .6rem}.liens{margin-top:.8rem;display:flex;gap:14px;flex-wrap:wrap}.liens a{color:var(--accent);font-weight:600;text-decoration:none}
.liens a:hover,.liens a:focus-visible{text-decoration:underline}"""


def render_essentiel(data: dict, papers: list[dict], lang: str) -> str:
    L = LIBELLES.get(lang, LIBELLES["en"])
    e = lambda s: html.escape(str(s or ""))  # noqa: E731
    liste = [x for x in data.get("papiers") or [] if isinstance(x, dict)]
    contenu = {x.get("id"): x for x in liste}
    blocs = []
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


def publish_essentiel(eid: str, papers: list[dict], script_fr: dict, cfg: dict[str, Any], langs: list[str]) -> None:
    """Fiche « L'essentiel » de l'épisode de la semaine, dans public/revision/. Contenu gardé dans output/scripts/."""
    f = C.SCRIPTS_DIR / f"{eid}.essentiel.json"
    data = C.read_json(f, None)
    if data is None:
        try:
            data = essentiel(papers, script_fr, cfg)
        except Exception as e:  # noqa: BLE001 - la fiche est un plus : sans elle, on publie quand même (liens seuls)
            log.warning("Fiche « L'essentiel » non générée : %s", e)
            data = {}
        else:
            C.write_json(f, data)
    for lang in langs:
        doc = render_essentiel(data, papers, lang)
        C.REVISION_DIR.mkdir(parents=True, exist_ok=True)
        (C.REVISION_DIR / f"{eid}.{lang}.html").write_text(doc, encoding="utf-8")
