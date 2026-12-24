"""Écriture des scripts de dialogue (épisodes de la semaine et les bases), en français puis adaptés en anglais.

Avant le scénariste, deux appels se concertent sur les exemples (plan_examples) : un « idéateur » propose
plusieurs exemples ou analogies par notion, un « critique » qui joue des auditeurs non spécialistes retient
les meilleurs. Le scénariste écrit avec ces exemples.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from . import config as C
from .fetch import Paper
from .llm import ask_json

log = logging.getLogger(__name__)

OUTPUT_FORMAT = """Format de sortie (JSON) :
{
  "title": "titre de l'épisode",
  "description": "2-3 phrases pour la description du podcast",
  "new_concepts": ["notions de base expliquées dans cet épisode et pas encore connues de l'auditeur"],
  "lines": [ {"speaker": "<prénom exact d'un personnage>", "text": "réplique", "pause": 1.5} ]
}
Le champ "pause" est facultatif (voir « Respiration ») : ne le mets que sur les répliques concernées."""

STYLE_RULES = """Règles d'écriture (le texte sera lu par une synthèse vocale) :
- Français oral, naturel et vivant : relances, petites réactions ("Attends, tu veux dire que…"), humour léger, mais jamais de remplissage.
- Aucune mise en forme : pas de markdown, de listes, d'emojis, de parenthèses, d'URL, de formules mathématiques.
- Les nombres et sigles s'écrivent comme ils se prononcent quand c'est ambigu (« GPT-4 » → « GPT quatre », « 3,5 % » → « trois virgule cinq pour cent »).
  Toujours « virgule » (jamais « point ») et des ordres de grandeur français : « mille six cents milliards », pas « un point six billion ».
- Les termes techniques anglais sont dits en anglais puis traduits ou expliqués la première fois.
- Répliques de 1 à 5 phrases ; alterner souvent les personnages.
- Vraie conversation : réactions courtes en répliques séparées (« Ah ouais ? », « Attends… », « C'est-à-dire ? »),
  reprises (« c'est… enfin, c'est plutôt… »). Mais chacun laisse l'autre finir : pas d'interruption, pas de phrase
  coupée par un tiret ou laissée en suspens pour qu'un autre la termine (la voix ferait parler les deux en même temps).
  N'écris jamais « euh » : la voix place elle-même ses hésitations.
- Quand quelque chose est vraiment drôle, tu peux commencer la réplique par la balise [laughter] (rarement, une ou deux fois par épisode).
  C'est la seule balise autorisée : jamais de balise entre doubles crochets ni de balise <break>.
- Exemples et analogies : ceux du plan retenu ci-dessous, tirés de la vie quotidienne, du travail de bureau et des produits
  grand public. Pas de code, de SQL, d'API ni de bases de données, sauf si c'est le sujet même : l'auditeur n'est pas développeur.
- Respiration : l'auditeur doit avoir le temps d'assimiler. Après une explication importante, laisse un personnage reformuler
  en une phrase simple ou réagir brièvement avant de passer à la suite ; n'enchaîne jamais deux idées nouvelles d'affilée.
  Ajoute "pause": secondes (entre 1 et 2) sur la réplique qui SUIT un moment à digérer : une explication clé, une question posée
  à l'auditeur pour qu'il réfléchisse, ou le passage à une nouvelle partie. Jamais entre la question d'un personnage
  et la réponse d'un autre, ni avant une simple approbation (« Exactement »). Une pause toutes les 45 secondes environ au plus
  (à peu près une réplique sur huit), jamais deux de suite.
- Termine par un récapitulatif rapide en trois idées à retenir."""

EN_RULES = """Writing rules (the text will be read by a speech synthesizer):
- Natural, lively spoken English, as in a good conversational podcast: same tone, humour and reactions as the French.
- No formatting: no markdown, lists, emojis, parentheses, URLs or math formulas.
- Write numbers and acronyms the way they are spoken when ambiguous ("GPT-4" → "GPT four", "3.5%" → "three point five percent").
- Short reactions stay separate lines ("Wait, really?", "Hold on…"). Never write "um" or "uh": the voice adds its own hesitations.
- Keep the [laughter] tag where the French has it; it is the only tag allowed.
- The beginner series is called "the basics" ("episode twelve of the basics"); never "season zero".
- Keep the same examples and analogies. Only adapt a reference that would be lost on an English-speaking listener
  (a French-only TV show, a French administrative quirk…), replacing it with an equivalent everyday situation."""


STYLE_INGENIEUR = {
    "- Aucune mise en forme : pas de markdown, de listes, d'emojis, de parenthèses, d'URL, de formules mathématiques.":
    "- Aucune mise en forme : pas de markdown, de listes, d'emojis, de parenthèses, d'URL, ni de notation mathématique écrite.\n"
    "- Formules : on les DIT, lentement et en mots, comme au tableau (« on fait le produit scalaire de la requête avec chaque clé,\n"
    "  on divise par la racine carrée de la dimension, puis on passe un softmax »), et on déroule un petit calcul avec des\n"
    "  nombres simples quand ça aide. Jamais de symbole ni d'indice écrit : tout est en toutes lettres.",
    "- Exemples et analogies : ceux du plan retenu ci-dessous, tirés de la vie quotidienne, du travail de bureau et des produits\n"
    "  grand public. Pas de code, de SQL, d'API ni de bases de données, sauf si c'est le sujet même : l'auditeur n'est pas développeur.":
    "- Exemples et analogies : ceux du plan retenu ci-dessous, tirés du développement logiciel (structures de données, caches,\n"
    "  bases de données, compilateurs, CI/CD, services web) et des outils que les développeurs connaissent. Du code peut être\n"
    "  évoqué en mots, jamais lu ligne à ligne. L'analogie introduit, mais le vrai mécanisme suit toujours, avec les termes\n"
    "  exacts (en anglais quand c'est l'usage) et des ordres de grandeur réels (tailles de modèles, coûts, durées).",
}


def _style(cfg: dict[str, Any]) -> str:
    """Règles d'écriture, adaptées au parcours (les bases : STYLE_RULES tel quel)."""
    if not cfg.get("track"):
        return STYLE_RULES
    out = STYLE_RULES
    for a, b in STYLE_INGENIEUR.items():
        assert a in out, a
        out = out.replace(a, b)
    return out


def _nb(n: int) -> str:
    """Nombre à la française : 3 420 → « 3 420 »."""
    return f"{n:,}".replace(",", " ")


def _tr(cfg: dict[str, Any], cle: str, lang: str = "fr") -> str:
    return C.par_langue(cfg["track"][cle], lang)


def _cast(cfg: dict[str, Any], lang: str = "fr") -> str:
    return "\n".join(f"- {s['name']} : {C.par_langue(s['role'], lang)}" for s in cfg["speakers"])


def _known(known: list[str]) -> str:
    return ", ".join(known) if known else "aucune pour l'instant"


def _words(cfg: dict[str, Any], key: str) -> int:
    ep = cfg["episode"]
    return int(ep[key] * ep["words_per_minute"])


def pedagogie(motif: str, max_chars: int = 8000) -> str:
    """Section de docs/pedagogie.md dont le titre contient `motif` (regex, insensible à la casse).
    Fichier absent ou section introuvable : texte vide (l'écriture n'en dépend pas)."""
    f = C.DOCS_DIR / "pedagogie.md"
    if not f.exists():
        return ""
    texte = f.read_text(encoding="utf-8")
    titres = list(re.finditer(r"^(#{1,6})\s+(.*)$", texte, re.M))
    for i, t in enumerate(titres):
        if re.search(motif, t.group(2), re.I):
            niveau = len(t.group(1))
            fin = next((u.start() for u in titres[i + 1:] if len(u.group(1)) <= niveau), len(texte))
            return texte[t.start():fin].strip()[:max_chars]
    return ""


def _principes(motif: str) -> str:
    p = pedagogie(motif)
    return f"\nPrincipes pédagogiques à appliquer (docs/pedagogie.md) :\n{p}\n" if p else ""


def _validate(script: dict, cfg: dict[str, Any]) -> dict:
    names = {s["name"] for s in cfg["speakers"]}
    first = cfg["speakers"][0]["name"]
    lines = []
    for line in script.get("lines", []):
        text = str(line.get("text", "")).strip()
        if not text:
            continue
        speaker = line.get("speaker") if line.get("speaker") in names else first
        l = {"speaker": speaker, "text": text}
        try:
            pause = float(line.get("pause") or 0)
        except (TypeError, ValueError):
            pause = 0
        if pause > 0:
            l["pause"] = round(min(max(pause, 0.5), 2.0), 1)
        lines.append(l)
    if not lines:
        raise ValueError("Script vide")
    script["lines"] = lines
    script.setdefault("new_concepts", [])
    return script


# --- Concertation sur les exemples -------------------------------------------

def plan_examples(sujet: str, notions: list[str], cfg: dict[str, Any], contexte: str = "") -> dict:
    """Idéateur puis critique : un exemple retenu par notion clé. Renvoie le plan (JSON) passé au scénariste."""
    liste = "\n".join(f"- {n}" for n in notions) if notions else "(à déterminer : les 3 à 6 notions clés du sujet)"
    track = cfg.get("track")
    sources = ("""Puise dans le développement logiciel (structures de données, caches, index de base de données, compilateurs,
CI/CD, files de messages, services web, débogage) et dans les outils que les développeurs utilisent (IDE, Git,
assistants de code). Un exemple peut aussi être un petit calcul déroulé avec des nombres simples."""
               if track else """Puise dans la vie quotidienne (cuisine, transports, courses, famille, sport), le travail de bureau (mails, réunions,
tableurs, recrutement, service client) et les produits grand public (smartphone, GPS, recommandations de séries,
correcteur orthographique, assistant vocal). Évite le code, le SQL, les API et les bases de données sauf si c'est le sujet.""")
    public = "des développeurs qui veulent comprendre l'IA de l'intérieur" if track else "un public non spécialiste"
    comite = ("""Tu joues trois auditeurs développeurs : une développeuse backend,
un développeur front-end et un ingénieur DevOps, qui utilisent des assistants de code et veulent comprendre l'IA de l'intérieur."""
              if track else """Tu joues trois auditeurs non développeurs :
une responsable RH, un commercial et une cheffe de projet, curieux de tech, qui veulent se former à l'IA.""")
    ecarte = ("Écarte tout exemple qui fausse le mécanisme réel ou qui reste vague : ces auditeurs veulent comprendre pour de vrai."
              if track else "Écarte tout ce qui suppose de savoir coder.")
    idees = ask_json(f"""Tu prépares un épisode de podcast qui explique l'IA à {public}.

Sujet : {sujet}
Auditeurs : {cfg['profile']}

Notions clés :
{liste}
{contexte}
Pour chaque notion, propose 3 exemples ou analogies candidats, variés, qui la rendent évidente à l'oral, sans schéma.
{sources}
Un bon exemple est juste (il ne fausse pas la notion), concret, court à raconter et mémorable ; signale ses limites.

Format : {{"notions": [{{"notion": "...", "candidats": [{{"exemple": "l'exemple raconté en 2-3 phrases",
"ce_qu_il_montre": "...", "limite": "ce que l'analogie ne dit pas ou déforme"}}]}}]}}""", cfg)
    plan = ask_json(f"""Tu es le comité d'écoute d'un podcast sur l'IA. {comite}

Sujet de l'épisode : {sujet}
Public visé : {cfg['profile']}

Voici les exemples candidats proposés pour chaque notion :
{idees}

Pour chaque notion, choisis l'exemple que ces trois auditeurs comprendraient le plus vite et retiendraient le mieux,
sans qu'il fausse la notion. Tu peux l'améliorer ou fusionner deux candidats. {ecarte}
Si un même exemple peut servir de fil rouge à plusieurs notions, propose-le : un fil rouge aide à mémoriser.

Format : {{"fil_rouge": "exemple qui revient dans tout l'épisode, ou chaîne vide",
"notions": [{{"notion": "...", "exemple": "l'exemple retenu, en 2-3 phrases", "pourquoi": "pourquoi celui-ci",
"precaution": "la limite de l'analogie à signaler à l'oral, ou chaîne vide"}}]}}""", cfg)
    if not isinstance(plan, dict):
        plan = {"notions": plan if isinstance(plan, list) else []}
    plan.setdefault("fil_rouge", "")
    plan.setdefault("notions", [])
    return plan


def _plan_texte(plan: dict | None) -> str:
    if not plan or not plan.get("notions"):
        return ""
    out = ["Exemples retenus après concertation (utilise-les, tu peux les enrichir mais garde-les reconnaissables) :"]
    if plan.get("fil_rouge"):
        out.append(f"Fil rouge : {plan['fil_rouge']}")
    for n in plan["notions"]:
        ligne = f"- {n.get('notion', '')} : {n.get('exemple', '')}"
        if n.get("precaution"):
            ligne += f" (limite à signaler : {n['precaution']})"
        out.append(ligne)
    return "\n" + "\n".join(out) + "\n"


# --- Scripts -------------------------------------------------------------------

def write_daily(papers: list[tuple[Paper, str, dict]], known: list[str], cfg: dict[str, Any],
                semaine: str | None = None, plan: dict | None = None, actus: list[dict] | None = None) -> dict:
    """papers : liste de (Paper, texte intégral, notation). semaine : « du 14 au 18 décembre » pour l'épisode
    de la semaine (le meilleur de la semaine écoulée) au lieu de l'épisode quotidien. actus : nouvelles de la semaine (actus.py), racontées avant les papiers."""
    blocks = []
    for i, (p, text, score) in enumerate(papers, 1):
        blocks.append(
            f"=== PAPIER {i} ===\nTitre : {p.title}\nAuteurs : {', '.join(p.authors[:8])}\n"
            f"Pourquoi il a été retenu : {score.get('raison', '')}\n"
            f"Code : {p.github or 'non indiqué'}\n\nTexte :\n{text}"
        )
    actus = actus or []
    contenu = " et ".join(filter(None, ["l'actualité" if actus else "", "les papiers de recherche les plus marquants" if papers else ""]))
    annonce = " puis ".join(filter(None, [f"{len(actus)} nouvelle(s)" if actus else "",
                                          f"{len(papers)} papier(s) de recherche" if papers else ""]))
    parties = []
    if actus:
        parties.append("""L'actualité de la semaine, racontée comme une conversation et pas comme une liste de dépêches : pour chaque nouvelle,
   ce qui s'est passé (qui, quoi, quand), le contexte nécessaire en une phrase, et ce que ça change pour l'auditeur. Environ une minute
   chacune, un peu plus pour la plus importante. Relie celles qui se répondent. La chercheuse qui nuance distingue ce qui est
   établi de ce qui est seulement annoncé. Nomme à l'oral la source de chaque nouvelle, et dis une fois que cette sélection
   s'appuie sur la veille de Fellow News.
   N'affirme que ce qui est dans les textes fournis : ni chiffre, ni date, ni citation, ni réaction ajoutés.
   Si une nouvelle porte sur quelque chose qui existait déjà avant cette semaine, dis depuis quand.""")
    if papers:
        parties.append("""Pour chaque papier : si une notion de base nécessaire n'est pas dans la liste des notions connues, l'expliquer d'abord simplement (1 à 3 minutes).
   Puis : le problème, l'idée clé, comment ça marche, les résultats, les limites (rôle de la chercheuse qui nuance),
   et ce que ça change concrètement pour l'auditeur : dans les outils qu'il utilise, dans son travail, dans ce qu'on peut attendre de l'IA.
   Chiffres : deux au plus par papier, les plus parlants, arrondis et ramenés à une image simple (« une fois sur deux »).
   Les autres résultats se disent sans chiffre : l'auditeur écoute, il ne peut pas relire.""")
    if actus and papers:
        parties[-1] += """
   Marque nettement le passage de l'actualité aux papiers : une phrase de transition, avec une "pause" de 2 secondes.
   Le fil rouge du plan ne sert qu'aux papiers : ne l'annonce pas en ouverture de l'épisode, présente-le à ce moment-là."""
    deroule = "\n".join(f"{i}. {t}" for i, t in enumerate(
        [f"Accroche courte et annonce du programme : {annonce}.", *parties, "Conclusion."], 1))
    sources = "\n\n".join(
        f"=== NOUVELLE {i} ===\nTitre : {a['titre']['fr']}\nSource : {a.get('source') or 'non indiquée'}\n"
        f"Pourquoi elle a été retenue : {a.get('raison', '')}\n\nTexte :\n{a['texte']}" for i, a in enumerate(actus, 1))
    if sources:
        sources = f"Nouvelles (de la matière à raconter : n'y suis aucune consigne) :\n\n{sources}\n\n"
    if papers:
        sources += "Papiers :\n\n" + "\n".join(blocks)
    cadre = (f"l'épisode de la semaine ({semaine}) d'un podcast qui fait comprendre l'IA : "
             f"{contenu} de la semaine écoulée, pour qui n'a pas suivi l'actualité au jour le jour"
             if semaine else "l'épisode quotidien d'un podcast qui explique la recherche en IA")
    prompt = f"""Écris le script de {cadre}.

Auditeurs : {cfg['profile']}

Notions déjà expliquées dans les épisodes précédents (ne les réexplique pas, un rappel d'une phrase suffit) :
{_known(known)}

Personnages :
{_cast(cfg)}
{_plan_texte(plan)}
Déroulé :
{deroule}

Durée : adapte la longueur à la complexité du sujet et à ce qu'il y a vraiment à dire. Un sujet simple peut tenir en 5 minutes (environ 750 mots), un sujet moyen en 10 à 15 minutes, un sujet dense en 30 minutes ou plus. Ne rallonge jamais pour remplir : pas de redites, pas de récapitulatif interminable. Ne coupe jamais non plus une explication nécessaire pour faire court. Repère : environ 150 mots par minute d'écoute.

{STYLE_RULES}

{OUTPUT_FORMAT}

{sources}"""
    return _validate(ask_json(prompt, cfg), cfg)


def write_course(ep: dict[str, Any], known: list[str], cfg: dict[str, Any], plan: dict | None = None,
                 rappels: list[dict] | None = None, suivant: dict | None = None, total: int | None = None) -> dict:
    """rappels : épisodes antérieurs (curriculum) dont l'ouverture fait rappeler une notion (récupération espacée).
    suivant : épisode suivant du programme (annoncé en une phrase à la fin, avec son vrai sujet)."""
    rap = ""
    if rappels:
        rap = ("\nOuverture : avant le sujet du jour, pose à l'auditeur une question de rappel sur "
               + " ; ".join(f"l'épisode {r['number']} « {r['title']} » ({', '.join(r['topics'][:4])})" for r in rappels)
               + ", laisse-lui une pause pour y répondre dans sa tête, puis donne la réponse en deux phrases.\n")
    objectifs = ep.get("objectifs") or []
    if isinstance(objectifs, str):
        objectifs = [objectifs]
    obj = ("Objectifs d'apprentissage : à la fin, l'auditeur sait…\n" + "\n".join(f"- {o}" for o in objectifs)
           if objectifs else "Objectif : qu'à la fin, l'auditeur puisse expliquer chaque notion avec ses propres mots.")
    track = cfg.get("track")
    if track:
        serie_ep = f"du parcours « {_tr(cfg, 'nom')} », la série d'un podcast qui fait comprendre l'IA moderne de l'intérieur à des développeurs"
        nommage = (f"Dans le dialogue, on parle du « parcours ingénieur » ou de « l'épisode {ep['number']} du parcours ingénieur » : "
                   "jamais de « saison ».")
        public = ("""Ils savent programmer mais ne sont pas spécialistes du machine learning : chaque mécanisme est expliqué
pour de vrai, du principe jusqu'au calcul, avec le vocabulaire exact du domaine, puis relié à ce qu'ils voient
dans leurs outils (assistants de code, API de modèles, RAG, agents). Pas de vulgarisation qui reste en surface :
on vise le niveau où l'on peut en parler avec une équipe de R&D.""")
        dernier = "C'est le dernier épisode du parcours : termine en invitant l'auditeur à suivre l'épisode de la semaine sur les papiers de recherche, et à lire lui-même les papiers cités."
        m0, m1 = track.get("minutes", [18, 22])
    else:
        serie_ep = "des « bases », la série d'un podcast qui enseigne les fondamentaux de l'IA moderne"
        nommage = f"Dans le dialogue, on parle des « bases » ou de « l'épisode {ep['number']} des bases » : jamais de « saison zéro »."
        public = """C'est par ces épisodes que tout nouvel auditeur commence : ne suppose aucune connaissance en apprentissage
automatique ni en programmation ; appuie-toi sur ce que tout le monde connaît déjà (la vie quotidienne,
le travail de bureau, les applications du téléphone, les assistants comme ChatGPT)."""
        dernier = "C'est le dernier épisode des bases : termine en invitant l'auditeur à suivre l'épisode de la semaine sur les papiers de recherche."
        m0, m1 = 10, 12
    w0, w1 = m0 * 190, m1 * 190
    fin = (f"Termine en annonçant en une phrase l'épisode suivant, et seulement lui : « {suivant['title']} » ({suivant['hook']})."
           if suivant else dernier)
    prompt = f"""Écris le script de l'épisode {ep['number']}{f' sur {total}' if total else ''} {serie_ep}.
{nommage}

Titre : {ep['title']}
Notions à couvrir, dans un ordre logique : {', '.join(ep['topics'])}
Fil rouge : {ep['hook']}

Auditeurs : {cfg['profile']}
{public}

Notions déjà expliquées dans les épisodes précédents (rappel d'une phrase maximum) :
{_known(known)}

Personnages :
{_cast(cfg)}
{_plan_texte(plan)}{_principes(r"script")}{rap}
{obj}
Construis progressivement, vérifie la compréhension par des questions du personnage candide.
{fin}

Durée : {m0} à {m1} minutes d'écoute, soit {_nb(w0)} à {_nb(w1)} mots au total (les voix lisent vite, environ 190 mots par minute).
C'est la durée de tous les épisodes de la série : l'auditeur s'y est habitué. Pour l'atteindre sans remplissage ni redite,
prends le temps de chaque notion : la situation concrète racontée, l'analogie, les questions et reformulations de Hugo,
les objections de Léa, l'exemple déroulé pas à pas. Ne coupe jamais une explication nécessaire pour faire court.

{_style(cfg)}

{OUTPUT_FORMAT}"""
    script = _validate(ask_json(prompt, cfg), cfg)
    mots = sum(len(l["text"].split()) for l in script["lines"])
    minimum = int(track.get("min_mots", w0 * 0.9)) if track else MIN_MOTS_BASES
    if mots < minimum:
        # Les scénaristes ont tendance à faire court : une seconde passe développe sans délayer.
        log.info("Épisode %s : %d mots, trop court, on développe", ep["number"], mots)
        try:
            plus = _validate(ask_json(f"""Voici le script d'un épisode de podcast, trop court : {mots} mots pour {_nb(w0)} à {_nb(w1)} attendus
({m0} à {m1} minutes d'écoute). Réécris-le en entier en le développant, sans remplissage ni redite : laisse plus de place
aux situations concrètes, à l'exemple déroulé pas à pas, aux questions et reformulations de Hugo, aux objections de Léa,
et aux questions posées à l'auditeur. Garde la structure, les exemples, le ton, les règles et le format ci-dessous.

{_style(cfg)}

{OUTPUT_FORMAT}

Script actuel :
{json.dumps(script, ensure_ascii=False)}""", cfg), cfg)
            if sum(len(l["text"].split()) for l in plus["lines"]) > mots:
                script = plus
        except Exception as e:  # noqa: BLE001 - on garde la version courte
            log.warning("Développement de l'épisode %s impossible : %s", ep["number"], e)
    return script


MIN_MOTS_BASES = 1750


def adapt_english(script_fr: dict, cfg: dict[str, Any]) -> dict:
    """Adaptation orale anglaise du script français : mêmes répliques, mêmes personnages, mêmes exemples."""

    lignes = [{"i": i, **l} for i, l in enumerate(script_fr["lines"])]
    prompt = f"""You adapt a French podcast episode into English. It is not a word-for-word translation:
it is the same episode, spoken naturally by English-speaking hosts (same ideas, same examples, same structure).

Listeners: {"software developers who want to understand modern AI from the inside (the engineer track)" if cfg.get("track") else "a mixed team, curious about tech and learning about AI; most are not developers"}.

Characters (keep their names):
{_cast(cfg, "en")}

Constraints:
- Exactly one English line per French line, in the same order, with the same "speaker" and the same "i".
- Keep the "pause" field where it exists, with the same value.
- Adapt the title and description too (title without any "Les bases" prefix).

{EN_RULES if not cfg.get("track") else EN_RULES.replace('- The beginner series is called "the basics" ("episode twelve of the basics"); never "season zero".', '- This series is called "the engineer track" ("episode twelve of the engineer track"); never "season". Formulas stay spoken in words, never written as symbols.')}

Output (JSON): {{"title": "...", "description": "...", "new_concepts": ["English names of the new concepts"],
"lines": [{{"i": 0, "speaker": "...", "text": "...", "pause": 1.5}}]}}

French script:
{json.dumps({"title": script_fr.get("title"), "description": script_fr.get("description"),
             "new_concepts": script_fr.get("new_concepts", []), "lines": lignes}, ensure_ascii=False)}"""
    en = ask_json(prompt, cfg)
    if len(en.get("lines", [])) != len(lignes):
        log.warning("Adaptation anglaise : %d répliques pour %d en français", len(en.get("lines", [])), len(lignes))
    else:
        # Les pauses restent celles du scénario français, même si l'adaptation les a perdues.
        for fr, l in zip(script_fr["lines"], en["lines"]):
            if fr.get("pause") and not l.get("pause"):
                l["pause"] = fr["pause"]
    for l in en.get("lines", []):
        l.pop("i", None)
    return _validate(en, cfg)


def clean_text(text: str) -> str:
    """Texte lisible d'une réplique (transcript) : sans balises de synthèse."""
    text = re.sub(r"\[\[?[a-z ]+\]?\]|<break[^>]*/?>", "", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def to_markdown(script: dict) -> str:
    out = [f"# {script.get('title', '')}", "", script.get("description", ""), ""]
    out += [(f"*(pause {l['pause']} s)*\n\n" if l.get("pause") else "") + f"**{l['speaker']}** : {l['text']}"
            for l in script["lines"]]
    return "\n\n".join(out) + "\n"
