"""Catalogue des scènes animées d'un résumé : documentation donnée à Claude, contrôle des données, traduction.

Une scène = un type, un titre, des données et des étapes. Claude ne dessine rien : il choisit le type qui montre le
mécanisme et remplit les données ; le dessin et l'animation sont dans resume_kit/resume.js (un type = une fonction).
Pour ajouter un type : une fonction dans resume.js, une entrée EXEMPLES, un contrôle _<type> ici.
"""
from __future__ import annotations

import copy
import json
import re
from typing import Any

# Quand choisir chaque type, et un exemple complet et valide (vérifié par les tests).
EXEMPLES: dict[str, tuple[str, dict]] = {
    "flux": ("Un processus : des étapes reliées par des flèches, un objet qui passe de l'une à l'autre. 3 à 6 noeuds, noms "
             "courts (« detail » facultatif, 6 mots au plus). « boucle »: true si la dernière étape ramène à la première. "
             "« actif » : numéro du noeud allumé ; « objet » (facultatif) : ce qui y arrive ou en sort, 5 mots au plus.",
             {"type": "flux", "titre": "Un agent tourne en boucle", "boucle": True,
              "noeuds": [{"nom": "Comprendre", "detail": "la demande"}, {"nom": "Choisir", "detail": "un outil"},
                         {"nom": "Agir"}, {"nom": "Observer", "detail": "le résultat"}],
              "etapes": [{"actif": 0, "objet": "déplacer le rendez-vous", "texte": "Tu demandes de déplacer un rendez-vous. L'agent reformule le but."},
                         {"actif": 1, "objet": "l'agenda", "texte": "Il choisit l'outil utile : ton agenda."},
                         {"actif": 2, "objet": "lire jeudi", "texte": "Il s'en sert pour de vrai : il lit ta journée de jeudi."},
                         {"actif": 3, "objet": "15 h est pris", "texte": "Il regarde ce que l'outil renvoie : 15 h est déjà pris."},
                         {"actif": 0, "objet": "chercher un autre créneau", "texte": "Le but n'est pas atteint : un tour de plus, avec cette information."}]}),
    "jetons": ("Un texte découpé en tokens. « morceaux » : 3 à 16 morceaux qui, mis bout à bout, redonnent le texte (l'espace "
               "est au début du morceau). « numeros » : identifiants illustratifs. « vue » : texte, decoupe ou nombres. "
               "« surligne » : numéros des morceaux montrés.",
               {"type": "jetons", "titre": "Ce que le modèle reçoit", "morceaux": ["Le", " chat", " dé", "vore", " la", " sou", "ris"],
                "numeros": [452, 8921, 1034, 7765, 208, 3310, 954],
                "etapes": [{"vue": "texte", "texte": "Toi, tu lis une phrase."}, {"vue": "decoupe", "texte": "Le modèle, lui, la coupe en morceaux."},
                           {"vue": "decoupe", "surligne": [2, 3], "texte": "Un mot moins courant est coupé en plusieurs morceaux."},
                           {"vue": "nombres", "texte": "Chaque morceau devient un numéro : c'est tout ce que le modèle voit."}]}),
    "probabilites": ("Le choix du mot suivant, avec un curseur de température et un tirage que le lecteur essaie. « debut » : 20 mots au plus. « choix » : 3 à 6 "
                     "mots dont les probabilités « p » font 1. « temperature » : 0.1 à 2 (1 par défaut ; les p donnés valent pour 1). "
                     "« tire » : numéro du mot qui tombe dans la phrase.",
                     {"type": "probabilites", "titre": "Deviner le mot suivant", "debut": "Le chat dort sur le",
                      "choix": [{"mot": "canapé", "p": 0.55}, {"mot": "lit", "p": 0.25}, {"mot": "tapis", "p": 0.15}, {"mot": "frigo", "p": 0.05}],
                      "etapes": [{"texte": "Pour chaque mot possible, le modèle calcule une probabilité."},
                                 {"tire": 0, "texte": "Il tire au sort en suivant ces chances. Souvent, c'est « canapé »."},
                                 {"tire": 2, "texte": "Mais pas toujours : la même question peut donner une autre suite."},
                                 {"temperature": 0.2, "tire": 0, "texte": "Température basse : le favori écrase les autres."},
                                 {"temperature": 1.8, "tire": 3, "texte": "Température haute : même « frigo » a sa chance."}]}),
    "carte": ("Une carte du sens (embeddings, recherche, recommandation). 5 à 14 points, x et y de 0 à 100, bien écartés ; proches = "
              "sens proche. « nom » de 4 mots au plus. « groupe » : numéro dans « groupes » (3 au plus). Par étape : « montre » (points visibles, tous par "
              "défaut), « cible » et « voisins » (reliés à la cible), « fleches » ([départ, arrivée]).",
              {"type": "carte", "titre": "Chercher par le sens", "groupes": ["Vacances", "Bureau"],
               "points": [{"nom": "plage", "x": 20, "y": 75, "groupe": 0}, {"nom": "sable", "x": 34, "y": 88, "groupe": 0}, {"nom": "vagues", "x": 14, "y": 55, "groupe": 0},
                          {"nom": "facture", "x": 80, "y": 22, "groupe": 1}, {"nom": "réunion", "x": 66, "y": 12, "groupe": 1}, {"nom": "contrat", "x": 88, "y": 42, "groupe": 1}],
               "etapes": [{"montre": [0, 3], "texte": "Chaque mot reçoit une position sur la carte."}, {"texte": "Les mots qui se ressemblent par le sens se retrouvent côte à côte."},
                          {"cible": 0, "voisins": [1, 2], "texte": "Chercher « plage », c'est prendre les voisins les plus proches."}]}),
    "attention": ("Ce que chaque mot regarde dans la phrase. « mots » : 4 à 14. Par étape : « de » (numéro du mot qui regarde) et « poids » "
                  "(un nombre par mot, somme 1). Une étape sans « de » montre la phrase seule.",
                  {"type": "attention", "titre": "Lever l'ambiguïté de « souris »", "mots": ["La", "souris", "sans", "fil", "ne", "marche", "plus"],
                   "etapes": [{"texte": "« Souris » : l'animal ou l'accessoire ? Seul, le mot ne le dit pas."},
                              {"de": 1, "poids": [0.05, 0.2, 0.1, 0.45, 0.02, 0.15, 0.03], "texte": "Le mot regarde ses voisins. « Fil » pèse le plus lourd : c'est l'accessoire."},
                              {"de": 5, "poids": [0.03, 0.5, 0.03, 0.12, 0.14, 0.1, 0.08], "texte": "« Marche » regarde « souris » : ici, il veut dire fonctionner."}]}),
    "reseau": ("Un réseau de neurones. « couches » : 2 à 5, n neurones chacune (6 au plus), « nom » de 4 mots au plus. « entrees » et « sorties » : un nom par neurone "
               "de la première et de la dernière couche (facultatif, courts). « phase » : repos, avant (le signal avance), erreur, retour "
               "(l'erreur remonte), ajuste (les poids changent). « scores » : un nombre par sortie, somme 1.",
               {"type": "reseau", "titre": "Un tour d'entraînement", "couches": [{"nom": "Entrée", "n": 3}, {"nom": "Couche cachée", "n": 5}, {"nom": "Sortie", "n": 2}],
                "entrees": ["oreilles", "museau", "taille"], "sorties": ["chat", "chien"],
                "etapes": [{"phase": "repos", "texte": "Chaque trait est un réglage, au hasard au départ."}, {"phase": "avant", "scores": [0.3, 0.7], "texte": "On montre un chat. Le signal avance, et le réseau répond « chien »."},
                           {"phase": "erreur", "texte": "On compare avec la bonne réponse : c'est raté."}, {"phase": "retour", "texte": "L'erreur remonte : quels réglages ont poussé vers « chien » ?"},
                           {"phase": "ajuste", "texte": "On tourne un peu chaque réglage."}, {"phase": "avant", "scores": [0.6, 0.4], "texte": "Même photo : cette fois, « chat » passe devant."}]}),
    "courbe": ("Une évolution. 1 à 3 séries, noms de séries et d'axes de 8 mots au plus, points triés par x (4 à 20 chacun). « log »: true dans « x » ou « y » pour un axe logarithmique (valeurs > 0). "
               "« illustratif »: true si la forme compte et pas les valeurs (affiché). Par étape : « jusqua » (x où s'arrête le tracé), "
               "« series » (numéros visibles), « repere » (trait vertical nommé, 5 mots au plus).",
               {"type": "courbe", "titre": "Quand le modèle apprend par coeur", "illustratif": True, "x": {"nom": "tours d'entraînement"}, "y": {"nom": "erreur"},
                "series": [{"nom": "exemples vus", "points": [[0, 1], [5, 0.55], [10, 0.33], [20, 0.16], [30, 0.08], [40, 0.04]]},
                           {"nom": "exemples nouveaux", "points": [[0, 1.02], [5, 0.62], [10, 0.43], [20, 0.36], [30, 0.44], [40, 0.6]]}],
                "etapes": [{"series": [0], "texte": "Sur les exemples déjà vus, l'erreur baisse sans arrêt."}, {"jusqua": 20, "texte": "Sur des exemples nouveaux, elle baisse aussi, au début."},
                           {"texte": "Puis elle remonte : le modèle récite au lieu de comprendre."}, {"repere": {"x": 20, "nom": "s'arrêter ici"}, "texte": "Le bon moment pour arrêter est au creux."}]}),
    "barres": ("Comparer des grandeurs. 2 à 7 barres, noms de 9 mots au plus, une seule unité (« unite »). « log »: true si les écarts dépassent 100 fois. « max » "
               "facultatif (100 pour des pourcentages). Par étape : « montre », « accent » (numéros), « valeurs » (une par barre, pour les faire changer).",
               {"type": "barres", "titre": "Ce que ça coûte de tout relire", "unite": "tokens", "barres": [{"nom": "Une question courte", "valeur": 30}, {"nom": "Un mail", "valeur": 400}, {"nom": "Un rapport de 20 pages", "valeur": 13000}],
                "etapes": [{"montre": [0, 1], "texte": "Une question ou un mail : presque rien."}, {"accent": [2], "texte": "Un rapport joint compte des dizaines de fois plus."}]}),
    "population": ("Voir une proportion : un point par cas (100 à 1000 en tout). « groupes » : 2 à 4, « nom » de 8 mots au plus, « n » exact. Par étape : « montre » (groupes "
                   "colorés), « trie » (range par groupe), « isole » (ne garde que ces groupes, en grand et côte à côte).",
                   {"type": "population", "titre": "Un test juste à 99 %, une alerte sur deux fausse",
                    "groupes": [{"nom": "malades détectés", "n": 10}, {"nom": "fausses alertes", "n": 10}, {"nom": "personnes saines, test négatif", "n": 980}],
                    "etapes": [{"montre": [], "texte": "Mille personnes passent un test."}, {"montre": [0], "texte": "Dix sont malades, et le test les trouve."},
                               {"montre": [0, 1], "texte": "Mais il se trompe aussi sur 1 % des autres : dix fausses alertes."}, {"isole": [0, 1], "texte": "Parmi les alertes, une sur deux est fausse."}]}),
    "descente": ("La descente de gradient : une bille dans un creux, avec un curseur de taille de pas. « pas » : petit (n'arrive pas au bout), bon, "
                 "grand (rebondit et s'éloigne), absent (bille au départ). « axe » et « hauteur » : noms des axes.",
                 {"type": "descente", "titre": "Descendre vers la plus petite erreur", "axe": "réglage du bouton", "hauteur": "erreur",
                  "etapes": [{"texte": "La hauteur, c'est l'erreur. Le but : arriver au fond du creux."}, {"pas": "petit", "texte": "Pas trop petits : on descend, mais il faut une éternité."},
                             {"pas": "grand", "texte": "Pas trop grands : on saute par-dessus le creux et on s'éloigne."}, {"pas": "bon", "texte": "Bon réglage : quelques pas suffisent."}]}),
    "bruit": ("La diffusion : du bruit à l'image, avec un curseur. « image » : paysage ou chat. « bruit » : 1 (bruit pur) à 0 (image nette).",
              {"type": "bruit", "titre": "De la neige à l'image", "image": "chat",
               "etapes": [{"bruit": 1, "texte": "Au départ : du hasard pur."}, {"bruit": 0.8, "texte": "Le modèle retire un peu de bruit. Une forme s'annonce."},
                          {"bruit": 0.4, "texte": "Il recommence, guidé par ta phrase."}, {"bruit": 0, "texte": "Après quelques dizaines de passages, l'image est là."}]}),
    "matrice": ("Un tableau de nombres coloré selon la valeur : matrice de confusion, scores d'attention, similarités. 2 à 6 lignes, 2 à 6 colonnes, "
                "noms courts ; null pour une case vide (masque). « format » : nombre ou pct (valeurs de 0 à 100). « libelles » (facultatif) : un mot par case. "
                "Par étape : « lignes », « colonnes », « cellules » ([ligne, colonne]) à éclairer.",
                {"type": "matrice", "titre": "Quatre issues possibles", "lignes": ["Vrai spam", "Vrai mail"], "colonnes": ["Classé spam", "Classé mail"], "valeurs": [[95, 5], [2, 898]],
                 "libelles": [["bien vu", "raté"], ["fausse alerte", "bien vu"]],
                 "etapes": [{"texte": "Mille mails, et ce que le filtre en a fait."}, {"cellules": [[0, 0], [1, 1]], "texte": "Ici, il a raison."},
                            {"cellules": [[1, 0]], "texte": "Deux vrais mails partis aux spams : c'est l'erreur qui coûte le plus."}]}),
    "chronologie": ("Des dates. 3 à 7 repères, « date » de 4 mots au plus (une année, une période), « nom » de 12 mots au plus ; « actif » : numéro du repère.",
                    {"type": "chronologie", "titre": "Soixante-dix ans en trois dates", "reperes": [{"date": "1956", "nom": "le mot « intelligence artificielle » naît à Dartmouth"},
                                                                                             {"date": "2012", "nom": "AlexNet gagne le concours ImageNet"}, {"date": "2022", "nom": "ChatGPT ouvre au public"}],
                     "etapes": [{"actif": 0, "texte": "Un nom, et beaucoup d'espoir."}, {"actif": 1, "texte": "Des images en masse et des puces rapides : l'apprentissage profond décolle."}, {"actif": 2, "texte": "Tout le monde peut essayer."}]}),
    "echange": ("Une conversation qui se construit. 2 à 7 « messages » de 45 mots au plus ; « role » : moi, assistant, outil, piege (texte malveillant) ; "
                "« nom » facultatif. Par étape : « jusqua » (nombre de messages visibles), « surligne » (numéros).",
                {"type": "echange", "titre": "La même demande, avec du contexte", "messages": [{"role": "moi", "texte": "Écris un mail pour décaler la réunion."}, {"role": "assistant", "texte": "Bonjour, je souhaite reporter notre réunion. Cordialement."},
                                                                                            {"role": "moi", "texte": "C'est pour Sonia, une cliente que je tutoie. Propose mardi 10 h, en trois phrases."}, {"role": "assistant", "texte": "Salut Sonia, un imprévu m'oblige à décaler. Mardi 10 h t'irait ? Désolé du dérangement."}],
                 "etapes": [{"jusqua": 2, "texte": "Demande vague, réponse passe-partout."}, {"jusqua": 3, "surligne": [2], "texte": "On ajoute à qui, quoi, et sous quelle forme."}, {"jusqua": 4, "surligne": [3], "texte": "La réponse devient utilisable."}]}),
    "tri": ("Ranger des cas dans des catégories. 2 ou 3 « bacs », 4 à 9 « objets » de 6 mots au plus avec le numéro de leur bac. « range » : objets rangés à cette étape ; "
            "à la fin, tous sont rangés.",
            {"type": "tri", "titre": "IA ou simple programme ?", "bacs": ["Règles écrites", "Appris d'exemples"],
             "objets": [{"nom": "calculatrice", "bac": 0}, {"nom": "filtre anti-spam", "bac": 1}, {"nom": "minuteur", "bac": 0}, {"nom": "suggestion de films", "bac": 1}],
             "etapes": [{"texte": "Lesquels ont appris, lesquels suivent une recette ?"}, {"range": [0, 2], "texte": "Ceux-là appliquent des règles qu'un humain a écrites."}, {"range": [1, 3], "texte": "Ceux-ci ont trouvé leurs critères dans des exemples."}]}),
}

# Champs de texte (les seuls qu'une traduction change) ; tout le reste est structure.
TEXTES = {"titre", "texte", "note", "nom", "detail", "objet", "mot", "debut", "unite", "axe", "hauteur", "date",
          "groupes", "entrees", "sorties", "lignes", "colonnes", "libelles", "bacs", "mots", "morceaux"}
# Types où la phrase change de découpage en changeant de langue : la scène traduite remplace l'original en entier.
LIBRES = {"jetons", "attention"}


def catalogue() -> str:
    """Documentation des scènes pour le prompt."""
    return "\n\n".join(f"« {t} » : {doc}\nExemple : {json.dumps(ex, ensure_ascii=False)}" for t, (doc, ex) in EXEMPLES.items())


# --- Contrôle ------------------------------------------------------------------

class _Err(ValueError):
    pass


def _exige(ok: Any, message: str) -> None:
    if not ok:
        raise _Err(message)


def _nombre(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _texte(v: Any, ou: str, mots: int = 60) -> None:
    _exige(isinstance(v, str) and v.strip(), f"{ou} : texte manquant")
    # La limite annoncée à Claude est un objectif : le dessin supporte un léger dépassement, qui ne vaut pas un nouvel appel.
    n = len(re.findall(r"\w+(?:[.,'’-]\w+)*", v))
    _exige(n <= mots + max(3, mots // 2), f"{ou} : {n} mots, {mots} au plus")


def _liste(d: dict, cle: str, mini: int, maxi: int) -> list:
    v = d.get(cle)
    _exige(isinstance(v, list) and mini <= len(v) <= maxi, f"« {cle} » : une liste de {mini} à {maxi} éléments")
    return v


def _noms(d: dict, cle: str, mini: int, maxi: int, mots: int = 6) -> list:
    v = _liste(d, cle, mini, maxi)
    for i, o in enumerate(v):
        _exige(isinstance(o, dict), f"« {cle} »[{i}] : un objet attendu")
        _texte(o.get("nom"), f"« {cle} »[{i}].nom", mots)
    return v


def _indices(v: Any, n: int, ou: str) -> None:
    if v is None:
        return
    _exige(isinstance(v, list) and all(_indice(i, n) for i in v), f"{ou} : des numéros de 0 à {n - 1}")


def _indice(v: Any, n: int) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < n


def _un(v: Any, n: int, ou: str, requis: bool = False) -> None:
    if v is None and not requis:
        return
    _exige(_indice(v, n), f"{ou} : un numéro de 0 à {n - 1}")


def _somme1(v: Any, n: int, ou: str) -> None:
    _exige(isinstance(v, list) and len(v) == n and all(_nombre(p) and 0 <= p <= 1 for p in v), f"{ou} : {n} nombres entre 0 et 1")
    _exige(abs(sum(v) - 1) <= 0.021, f"{ou} : la somme fait {sum(v):.2f}, il faut 1")


def _flux(d, et):
    n = len(_noms(d, "noeuds", 2, 6))
    for i, o in enumerate(d["noeuds"]):
        if o.get("detail"):
            _texte(o["detail"], f"« noeuds »[{i}].detail", 9)
    for i, e in enumerate(et):
        _un(e.get("actif"), n, f"étape {i} « actif »")
        if e.get("objet"):
            _texte(e["objet"], f"étape {i} « objet »", 7)


def _jetons(d, et):
    m = _liste(d, "morceaux", 2, 18)
    _exige(all(isinstance(x, str) and x for x in m), "« morceaux » : des textes non vides")
    if (nb := d.get("numeros")) is not None:
        _exige(isinstance(nb, list) and len(nb) == len(m) and all(_nombre(x) for x in nb), "« numeros » : un nombre par morceau")
    for i, e in enumerate(et):
        _exige(e.get("vue") in ("texte", "decoupe", "nombres"), f"étape {i} « vue » : texte, decoupe ou nombres")
        _exige(e["vue"] != "nombres" or nb, "la vue nombres demande « numeros »")
        _indices(e.get("surligne"), len(m), f"étape {i} « surligne »")


def _probabilites(d, et):
    _texte(d.get("debut"), "« debut »", 20)
    ch = _liste(d, "choix", 2, 6)
    for i, c in enumerate(ch):
        _exige(isinstance(c, dict), f"« choix »[{i}] : un objet attendu")
        _texte(c.get("mot"), f"« choix »[{i}].mot", 4)
    _somme1([c.get("p") for c in ch], len(ch), "« choix ».p")
    for i, e in enumerate(et):
        t = e.get("temperature", 1)
        _exige(_nombre(t) and 0.1 <= t <= 2, f"étape {i} « temperature » : de 0.1 à 2")
        _un(e.get("tire"), len(ch), f"étape {i} « tire »")


def _carte(d, et):
    pts = _noms(d, "points", 3, 16, 4)
    g = d.get("groupes") or []
    _exige(isinstance(g, list) and len(g) <= 3 and all(isinstance(x, str) for x in g), "« groupes » : 3 noms au plus")
    for i, p in enumerate(pts):
        _exige(all(_nombre(p.get(k)) and 0 <= p[k] <= 100 for k in "xy"), f"« points »[{i}] : x et y de 0 à 100")
        _un(p.get("groupe"), max(1, len(g)), f"« points »[{i}].groupe")
        for j, q in enumerate(pts[:i]):
            _exige(abs(p["x"] - q["x"]) + abs(p["y"] - q["y"]) >= 6, f"points {j} et {i} presque confondus : écarte-les")
    for i, e in enumerate(et):
        for k in ("montre", "voisins"):
            _indices(e.get(k), len(pts), f"étape {i} « {k} »")
        _un(e.get("cible"), len(pts), f"étape {i} « cible »", bool(e.get("voisins")))
        for f in e.get("fleches") or []:
            _exige(isinstance(f, list) and len(f) == 2 and f[0] != f[1], f"étape {i} « fleches » : des paires [départ, arrivée]")
            _indices(f, len(pts), f"étape {i} « fleches »")


def _attention(d, et):
    m = _liste(d, "mots", 3, 16)
    _exige(all(isinstance(x, str) and x.strip() for x in m), "« mots » : des textes")
    for i, e in enumerate(et):
        _un(e.get("de"), len(m), f"étape {i} « de »")
        if e.get("de") is not None:
            _somme1(e.get("poids"), len(m), f"étape {i} « poids »")


def _reseau(d, et):
    c = _noms(d, "couches", 2, 5, 4)
    _exige(all(isinstance(x.get("n"), int) and 1 <= x["n"] <= 6 for x in c), "« couches ».n : de 1 à 6")
    for cle, k in (("entrees", c[0]["n"]), ("sorties", c[-1]["n"])):
        if d.get(cle):
            _exige(isinstance(d[cle], list) and len(d[cle]) == k and all(isinstance(x, str) for x in d[cle]), f"« {cle} » : {k} noms")
    for i, e in enumerate(et):
        _exige(e.get("phase") in ("repos", "avant", "erreur", "retour", "ajuste"), f"étape {i} « phase » inconnue")
        if e.get("scores") is not None:
            _exige(d.get("sorties"), "« scores » demande « sorties »")
            _somme1(e["scores"], c[-1]["n"], f"étape {i} « scores »")


def _courbe(d, et):
    _exige("log" not in d, "« log » se met dans « x » ou « y », pas à la racine")
    for a in "xy":
        _exige(isinstance(d.get(a), dict), f"« {a} » : un objet avec « nom »")
        _texte(d[a].get("nom"), f"« {a} ».nom", 8)
    se = _noms(d, "series", 1, 3, 8)
    for i, v in enumerate(se):
        p = v.get("points")
        _exige(isinstance(p, list) and 2 <= len(p) <= 40 and all(isinstance(q, list) and len(q) == 2 and all(map(_nombre, q)) for q in p),
               f"« series »[{i}].points : de 2 à 40 paires [x, y]")
        _exige(all(a[0] < b[0] for a, b in zip(p, p[1:])), f"« series »[{i}].points : x strictement croissants")
        for k, a in enumerate("xy"):
            _exige(not d[a].get("log") or all(q[k] > 0 for q in p), f"axe {a} logarithmique : valeurs > 0")
    x0, x1 = min(v["points"][0][0] for v in se), max(v["points"][-1][0] for v in se)
    for i, e in enumerate(et):
        _indices(e.get("series"), len(se), f"étape {i} « series »")
        _exige(e.get("jusqua") is None or (_nombre(e["jusqua"]) and x0 < e["jusqua"] <= x1), f"étape {i} « jusqua » hors de la courbe")
        if (r := e.get("repere")) is not None:
            _exige(isinstance(r, dict) and _nombre(r.get("x")) and x0 <= r["x"] <= x1, f"étape {i} « repere ».x hors de la courbe")
            _texte(r.get("nom"), f"étape {i} « repere ».nom", 8)


def _barres(d, et):
    b = _noms(d, "barres", 2, 7, 9)
    _exige(all(_nombre(x.get("valeur")) and x["valeur"] >= 0 for x in b), "« barres ».valeur : un nombre positif ou nul")
    _exige(any(x["valeur"] > 0 for x in b), "« barres » : toutes les valeurs sont nulles")
    vals = [x["valeur"] for x in b]
    for i, e in enumerate(et):
        _indices(e.get("montre"), len(b), f"étape {i} « montre »")
        _indices(e.get("accent"), len(b), f"étape {i} « accent »")
        if (v := e.get("valeurs")) is not None:
            _exige(isinstance(v, list) and len(v) == len(b) and all(_nombre(x) and x >= 0 for x in v), f"étape {i} « valeurs » : {len(b)} nombres")
            vals += v
    if (m := d.get("max")) is not None:
        _exige(_nombre(m) and m >= max(vals), "« max » plus petit qu'une valeur")


def _population(d, et):
    g = _noms(d, "groupes", 2, 4, 8)
    _exige(all(isinstance(x.get("n"), int) and x["n"] >= 1 for x in g), "« groupes ».n : un entier positif")
    _exige(20 <= sum(x["n"] for x in g) <= 1000, "« groupes » : de 20 à 1000 points en tout")
    for i, e in enumerate(et):
        for k in ("montre", "isole"):
            _indices(e.get(k), len(g), f"étape {i} « {k} »")


def _descente(d, et):
    for i, e in enumerate(et):
        _exige(e.get("pas") in (None, "petit", "bon", "grand"), f"étape {i} « pas » : petit, bon ou grand")


def _bruit(d, et):
    _exige(d.get("image") in ("paysage", "chat"), "« image » : paysage ou chat")
    for i, e in enumerate(et):
        _exige(_nombre(e.get("bruit")) and 0 <= e["bruit"] <= 1, f"étape {i} « bruit » : de 0 à 1")


def _matrice(d, et):
    l, c = _liste(d, "lignes", 1, 7), _liste(d, "colonnes", 2, 7)
    v = _liste(d, "valeurs", len(l), len(l))
    _exige(all(isinstance(r, list) and len(r) == len(c) and all(x is None or _nombre(x) for x in r) for r in v), f"« valeurs » : {len(c)} nombres (ou null) par ligne")
    _exige(any(x is not None for r in v for x in r), "« valeurs » : tableau vide")
    _exige(d.get("format") in (None, "nombre", "pct"), "« format » : nombre ou pct")
    if (t := d.get("libelles")) is not None:
        _exige(isinstance(t, list) and len(t) == len(l) and all(isinstance(r, list) and len(r) == len(c) for r in t), "« libelles » : même forme que « valeurs »")
    for i, e in enumerate(et):
        _indices(e.get("lignes"), len(l), f"étape {i} « lignes »")
        _indices(e.get("colonnes"), len(c), f"étape {i} « colonnes »")
        for q in e.get("cellules") or []:
            _exige(isinstance(q, list) and len(q) == 2 and _indice(q[0], len(l)) and _indice(q[1], len(c)), f"étape {i} « cellules » : [ligne, colonne]")


def _chronologie(d, et):
    r = _noms(d, "reperes", 2, 8, 16)
    for i, x in enumerate(r):
        _texte(x.get("date"), f"« reperes »[{i}].date", 4)
    for i, e in enumerate(et):
        _un(e.get("actif"), len(r), f"étape {i} « actif »")


def _echange(d, et):
    m = _liste(d, "messages", 2, 8)
    for i, x in enumerate(m):
        _exige(isinstance(x, dict) and x.get("role") in ("moi", "assistant", "outil", "piege"), f"« messages »[{i}].role : moi, assistant, outil ou piege")
        _texte(x.get("texte"), f"« messages »[{i}].texte", 60)
    for i, e in enumerate(et):
        _exige(isinstance(e.get("jusqua"), int) and 0 <= e["jusqua"] <= len(m), f"étape {i} « jusqua » : de 0 à {len(m)}")
        _indices(e.get("surligne"), e["jusqua"], f"étape {i} « surligne » (messages visibles)")


def _tri(d, et):
    b = _liste(d, "bacs", 2, 3)
    _exige(all(isinstance(x, str) and x.strip() for x in b), "« bacs » : des noms")
    o = _noms(d, "objets", 3, 10)
    for i, x in enumerate(o):
        _un(x.get("bac"), len(b), f"« objets »[{i}].bac", True)
    vus: list[int] = []
    for i, e in enumerate(et):
        _indices(e.get("range"), len(o), f"étape {i} « range »")
        vus += e.get("range") or []
    _exige(sorted(vus) == list(range(len(o))), "chaque objet doit être rangé une fois, et une seule, au fil des étapes")


_CONTROLES = {t: globals()[f"_{t}"] for t in EXEMPLES}


def probleme(d: Any) -> str | None:
    """Premier défaut d'une scène, ou None si elle est valide."""
    try:
        _exige(isinstance(d, dict) and d.get("type") in _CONTROLES, f"type inconnu : {d.get('type') if isinstance(d, dict) else d!r}")
        _texte(d.get("titre"), "« titre »", 14)
        et = _liste(d, "etapes", 2, 8)
        for i, e in enumerate(et):
            _exige(isinstance(e, dict), f"étape {i} : un objet attendu")
            _texte(e.get("texte"), f"étape {i} « texte »", 40)
        _CONTROLES[d["type"]](d, et)
    except _Err as e:
        return str(e)
    except (TypeError, KeyError, AttributeError) as e:
        return f"données mal formées ({type(e).__name__} : {e})"
    return None


# --- Traduction ----------------------------------------------------------------

def _reporter(src: Any, tr: Any, texte: bool = False) -> Any:
    """`src` avec les textes de `tr` ; toute la structure (nombres, renvois, types) vient de `src`."""
    if isinstance(src, dict):
        t = tr if isinstance(tr, dict) else {}
        # « lignes » et « colonnes » sont des noms dans une matrice, mais des numéros dans une étape : seules les chaînes changent.
        return {k: _reporter(v, t.get(k), k in TEXTES) for k, v in src.items()}
    if isinstance(src, list):
        t = tr if isinstance(tr, list) and len(tr) == len(src) else [None] * len(src)
        return [_reporter(a, b, texte) for a, b in zip(src, t)]
    return tr if texte and isinstance(src, str) and isinstance(tr, str) and tr.strip() else src


def traduire(src: dict, tr: Any) -> dict:
    """Scène traduite : structure de l'original, textes de la traduction (scène entière pour les types LIBRES)."""
    if src["type"] in LIBRES and isinstance(tr, dict) and tr.get("type") == src["type"] and probleme(tr) is None:
        return copy.deepcopy(tr)
    return _reporter(src, tr)
