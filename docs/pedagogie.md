# Pédagogie du podcast : principes, sources, application

Public : une équipe mixte, curieuse de tech, qui veut se former à l'IA (quelques devs, pas la majorité).
Format : épisodes audio de 10-12 min, un transcript et un résumé animé par épisode.
But : apprendre l'essentiel au moindre coût, c'est-à-dire avec peu de temps, peu d'effort inutile et une
bonne rétention.

## 1. Ce que dit la recherche (et ce qu'on en retient)

| Principe | Ce qu'on en retient | Sources |
|---|---|---|
| **Pratique de récupération** | Se rappeler une notion de mémoire la fixe mieux que la réécouter. Parmi les techniques d'étude, c'est l'une des deux seules jugées « très utiles ». | Roediger & Karpicke 2006 ; Dunlosky et al. 2013 |
| **Espacement** | Revoir une notion plusieurs jours plus tard vaut mieux que tout d'un bloc. | Cepeda et al. 2006 ; Dunlosky et al. 2013 |
| **Charge cognitive, segmentation** | La mémoire de travail est petite : une idée centrale par épisode, 3 à 6 notions, pas de détails décoratifs. Découper en parties courtes et annoncées. | Sweller 1988 ; Mayer, *Multimedia Learning* (principes de cohérence, segmentation, signalement) |
| **Pré-entraînement** | Donner tôt le nom et le rôle des notions clés aide à suivre l'explication qui vient ensuite. | Mayer (principe de pré-entraînement) |
| **Du concret vers l'abstrait** (*concreteness fading*) | Partir d'un cas concret et familier, puis dégager le principe général et le nommer. | Fyfe, McNeil, Son & Goldstone 2014 |
| **Analogies** | Une bonne analogie transfère une structure connue vers une inconnue, à condition d'expliciter où elle s'arrête. | Gentner 1983 ; Richland & Simms 2015 |
| **Double codage, multimédia** | Mot + schéma valent mieux que mot seul : le résumé apporte le visuel que l'audio n'a pas. | Paivio 1986 ; Mayer (principe multimédia) |
| **Exemples résolus** | Pour un débutant, voir un cas déroulé pas à pas est plus efficace que chercher seul. | Sweller & Cooper 1985 ; Renkl 2014 |
| **Style conversationnel** | Un ton de conversation (« tu », questions) améliore l'apprentissage par rapport à un ton formel. | Mayer (principe de personnalisation) |
| **Interleaving** | Mélanger des notions proches aide à les distinguer, d'où les rappels croisés entre épisodes. | Kornell & Bjork 2008 ; Dunlosky et al. 2013 |

À l'inverse, relire et surligner font partie des techniques jugées « peu utiles » (Dunlosky et al. 2013) :
le résumé ne doit pas être un simple texte à relire, mais un outil pour se tester.

## 2. Ce qu'enseignent les cursus d'« AI literacy »

- **Long & Magerko 2020** (CHI, « What is AI Literacy? ») : 17 compétences, dont reconnaître l'IA, IA
  spécialisée/générale, forces et faiblesses, rôle des données, apprentissage à partir de données, éthique,
  et des principes de conception (expliquer par l'usage, rendre visible ce qui est caché, partir de ce
  que l'apprenant connaît).
- **Elements of AI** (Univ. Helsinki, gratuit, pour non-spécialistes) : qu'est-ce que l'IA, résolution de
  problèmes, IA réelle et probabilités, machine learning, réseaux de neurones, implications. On part de la
  définition et des exemples, la technique vient ensuite, la société à la fin.
- **AI for Everyone** (DeepLearning.AI, A. Ng) : ce qu'est l'IA, construire un projet IA, l'IA dans
  l'entreprise, IA et société. Aucun prérequis technique : l'accent est mis sur l'usage et les limites.
- **UNESCO, cadre de compétences IA pour les élèves (2024)** : 4 dimensions (état d'esprit centré sur
  l'humain, éthique, techniques et applications, conception), 3 niveaux (comprendre, appliquer, créer).
- **Cadre AILit Commission européenne / OCDE** (brouillon 2025, version finale 2026) : s'engager avec l'IA,
  créer avec l'IA, gérer l'IA, la façonner. L'usage critique et la vérification y ont une place centrale.
- **fast.ai** (« top-down », d'après Perkins, *Making Learning Whole*) : on fait d'abord jouer « le jeu
  entier », puis on ouvre le capot.

Ce qui revient partout : **l'usage d'abord, le capot ensuite, et pour finir les limites et les impacts** ;
l'idée « une machine apprend à partir de données » comme pivot ; la vérification et l'esprit critique ;
l'éthique, les biais, la vie privée et l'impact social traités comme des compétences, pas comme une annexe.
C'est l'ordre du nouveau programme (`curriculum.yaml`) : Premiers pas, puis Comment une machine apprend, puis
Dans le capot d'un LLM, puis L'IA au travail, et enfin L'IA et la société.

## 3. Application (a) : l'écriture des scripts

1. **Ouverture par récupération** (≈ 30 s) : une question à l'auditeur sur une notion d'un épisode
   précédent (champ `rappels`), suivie d'une petite pause, puis de la réponse en une phrase. On ne fait pas
   un résumé passif de l'épisode précédent.
2. **Annonce du plan et des mots clés** (pré-entraînement, signalement) : la question du jour et les 2 ou 3
   termes qu'on va rencontrer.
3. **Chaque notion suit l'ordre cas concret → analogie → nom de la notion → limite de l'analogie.**
   Les exemples viennent de la vie courante, du bureau ou de produits grand public (téléphone, mail, GPS,
   photos, recrutement, banque…), jamais du code ou du SQL. Ils sont choisis en amont : un premier appel
   propose plusieurs candidats, un second, critique au regard de non-spécialiste, retient les meilleurs.
4. **Un exemple déroulé** par épisode (exemple résolu) : on suit pas à pas un cas complet.
5. **Questions posées à l'auditeur et vraies pauses** : 2 ou 3 fois par épisode, après une explication clé
   ou à un changement de partie (pause marquée dans le script). Léa, la sceptique, porte les objections
   et les idées reçues.
6. **Récap final en 3 points**, adossé aux `objectifs`, et teasing de l'épisode suivant.
7. **Ton conversationnel**, phrases courtes, un seul jargon nouveau à la fois. Pas de digressions qui
   n'aident pas à atteindre un objectif (principe de cohérence).

## 4. Application (b) : le résumé

1. **L'essentiel en 3 à 5 phrases.**
2. **Deux ou trois scènes animées** qui montrent le mécanisme central, celui que l'audio ne peut pas dessiner. Une scène
   avance par étapes, à son rythme ou à celui du lecteur (pause, retour, revoir) : une seule chose change à la fois, et une
   phrase dit ce qu'on voit (segmentation, signalement, contiguïté du texte et de l'image : Mayer). Quand c'est utile, le
   lecteur manipule à son tour (température, taille du pas, bruit, voisins sur une carte).
3. **Mots à retenir** : 4 à 6 termes, chacun avec une définition d'une ligne et l'exemple de l'épisode.
4. **3 questions d'auto-évaluation** alignées sur les `objectifs`, réponses repliables. C'est la partie la plus utile
   (récupération) : on y répond avant de déplier la réponse.
5. **Idées reçues** : ce qu'on entend, et ce qu'il en est.
6. **Suite** : l'épisode d'où vient chaque notion rappelée, et celui qui la prolonge (espacement).

Pour les épisodes « papiers » de la semaine, « L'essentiel » est plus court : chaque nouvelle en 2 phrases, puis pour chaque papier,
l'idée en 2 phrases, 3 points clés, ce que ça change, les limites, et le lien vers le papier.

## Sources

- Dunlosky, Rawson, Marsh, Nathan & Willingham (2013). Improving Students' Learning With Effective Learning Techniques. *Psychological Science in the Public Interest*, 14(1), 4-58.
- Roediger & Karpicke (2006). Test-Enhanced Learning. *Psychological Science*, 17(3), 249-255.
- Cepeda, Pashler, Vul, Wixted & Rohrer (2006). Distributed practice in verbal recall tasks. *Psychological Bulletin*, 132(3).
- Sweller (1988). Cognitive load during problem solving. *Cognitive Science*, 12(2) ; Sweller & Cooper (1985), *Cognition and Instruction*, 2(1).
- Mayer (2020). *Multimedia Learning*, 3e éd., Cambridge University Press.
- Fyfe, McNeil, Son & Goldstone (2014). Concreteness fading in mathematics and science instruction: a systematic review. *Educational Psychology Review*, 26, 9-25.
- Gentner (1983). Structure-mapping. *Cognitive Science*, 7(2) ; Richland & Simms (2015). Analogy, higher order thinking, and education. *WIREs Cognitive Science*, 6(2).
- Paivio (1986). *Mental Representations: A Dual Coding Approach*.
- Kornell & Bjork (2008). Learning concepts and categories: is spacing the "enemy of induction"? *Psychological Science*, 19(6).
- Long & Magerko (2020). What is AI Literacy? Competencies and Design Considerations. *CHI 2020* : https://aiunplugged.lmc.gatech.edu/wp-content/uploads/sites/36/2020/08/CHI-2020-AI-Literacy-Paper-Camera-Ready.pdf
- Elements of AI, University of Helsinki & MinnaLearn : https://course.elementsofai.com/
- AI for Everyone, DeepLearning.AI : https://www.deeplearning.ai/courses/ai-for-everyone
- UNESCO (2024). AI competency framework for students : https://unesdoc.unesco.org (résumé : https://raise.mit.edu/ai-competency-framework-for-students)
- Commission européenne & OCDE. Empowering Learners for the Age of AI (AILit Framework) : https://www.oecd.org/en/publications/empowering-learners-for-the-age-of-ai_65cd27d4-en
- Howard & Gugger, fast.ai, *Practical Deep Learning for Coders* (approche top-down) ; Perkins (2009). *Making Learning Whole*.
