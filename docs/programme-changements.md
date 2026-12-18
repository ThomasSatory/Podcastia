# Programme des bases : ancien → nouveau

On passe de 25 à 24 épisodes, toujours d'environ 10-12 min chacun. Les principes et les sources sont dans
`docs/pedagogie.md`.

**Logique générale.** L'ancien programme suivait l'ordre d'un cours d'ingénieur : histoire, réseaux de
neurones, Transformers, puis la construction de produits à base de LLM, pensée pour des devs. Le nouveau
part de l'usage et de ce qu'on voit, ouvre ensuite le capot, puis revient au travail et à la société.
C'est l'ordre qu'on retrouve dans Elements of AI, AI for Everyone et les cadres UNESCO et AILit, et il
s'appuie sur l'approche top-down et le passage du concret à l'abstrait. Les fondamentaux techniques
restent, mais sont racontés sans équations. Le volet « ingénierie produit » est allégé, et on ajoute
l'usage critique, la vie privée, la sécurité au quotidien et les impacts. Chaque épisode reçoit des
`objectifs` (« à la fin, tu sais… »), un `title_en` et des `rappels` (récupération espacée).

| Ancien | Nouveau | Pourquoi |
|---|---|---|
| 1 Petite histoire de l'IA | **1 L'IA, c'est quoi au juste ?** (l'histoire y est condensée) | Toutes les références commencent par « reconnaître l'IA » (Long & Magerko, compétence 1). Une histoire détaillée en ouverture coûte cher pour peu de rétention. |
| — | **2 Un chatbot, ça marche comment ? Deviner la suite** | Donner tôt un modèle mental juste de l'outil qu'on utilise déjà (top-down). Reprend l'idée clé de l'ancien 7, sans logits ni KV cache. |
| — | **3 Bien se servir d'un assistant au quotidien** | Ajout : c'est la compétence la plus immédiatement utile (AILit « s'engager / créer avec l'IA »). Remplace l'ancien 12 (prompt système, cache), trop orienté dev. |
| 17 Hallucinations et fiabilité | **4 Vérifier une réponse** (avancé en partie 1) | Vérifier et doser sa confiance est central dans tous les cadres d'AI literacy. C'est utile dès le premier jour, donc on le place tôt. |
| — | **5 Tes données et l'IA** | Ajout : vie privée et données (Long & Magerko, UNESCO « éthique »). C'est une question concrète au bureau. |
| 2 Du classifieur au réseau de neurones | **6 Apprendre à partir d'exemples** + **8 Réseaux de neurones, sans équations** | Ancien épisode coupé en deux pour réduire la charge cognitive. « Une machine apprend de données » est le pivot de tous les cursus et mérite son propre épisode. |
| (24, en partie) | **7 Les données décident de tout : qualité et biais** | Biais et données sont avancés et rattachés au mécanisme qui les explique, au lieu d'arriver dans une annexe « éthique ». |
| 16 Évaluer un système à base de LLM | **9 Un modèle est-il bon ? Erreurs, probabilités et mesures** | On garde le fond (mesurer, se méfier des chiffres) dans une version utile à tous (faux positifs, cas du dépistage). Elements of AI consacre un chapitre aux probabilités. Contamination et LLM juge passent en 24, ou sortent. |
| 3 Les modèles de langue avant les LLM | supprimé (l'idée « deviner le mot suivant » passe en 2) | Les n-grammes et LSTM sont de l'histoire d'ingénieur, peu utiles pour comprendre ou utiliser l'IA aujourd'hui. |
| 5 Les tokens | **10 Les tokens** | Gardé, parce que ça explique des choses visibles (prix, limites, erreurs de comptage). Le BPE est simplifié. |
| 4 Les embeddings | **11 Les embeddings : le sens devient une carte** | Gardé, mais placé après les tokens (ordre logique). Le hook ne parle plus de RAG mais de recherche de photos. |
| 6 L'attention et les Transformers | **12 L'attention** | Gardé, mais requête-clé-valeur, multi-têtes et encodage de position sont remplacés par une ambiguïté à lever, avec la fenêtre de contexte. |
| 7 Comment un LLM écrit | fusionné dans 2 et 12 | Température et échantillonnage passent en 2, la fenêtre de contexte en 12. Logits, softmax et KV cache sont jugés trop pointus. |
| 8 Pré-entraînement et lois d'échelle | **13 Pré-entraînement** | Gardé. On ajoute la date de coupure des connaissances (utile en usage) et l'énergie. |
| 9 Fine-tuning et RLHF | **14 Du modèle brut à l'assistant** | Gardé sans LoRA ni DPO. On ajoute la flagornerie (l'assistant qui te donne raison), qui touche directement l'usage critique. |
| 10 Les modèles de raisonnement | **15 Les modèles qui « réfléchissent »** | Gardé, avec un angle pratique : quand choisir un modèle de raisonnement. |
| 11 Architectures récentes | supprimé (petits modèles et distillation passent en 20) | Mixture of experts et modèles à espace d'états sont trop pointus pour ce public. |
| 12 Prompt et contexte + 13 Le RAG de A à Z | **3** (usage) + **16 Donner ses documents à l'IA : contexte et RAG** | Le RAG est expliqué en deux étapes, sans chunking, reranking ni recherche hybride. |
| 14 Outils, agents et MCP | **17 Les agents** | Gardé. Le MCP est juste mentionné, et l'accent est mis sur ce qu'on délègue et ce qu'on valide. |
| 15 Prompter, RAG ou fine-tuner ? | supprimé | C'est une décision d'équipe produit, pas une compétence d'AI literacy. L'essentiel est réparti entre 3, 14 et 16. |
| 18 Coût, latence et inférence + 23 Modèles ouverts et fermés | **20 Choisir son outil** | Fusion autour d'une décision que chacun prend : quel outil, pour quoi, à quel prix. Quantization et batching sont retirés. |
| 19 Sécurité : injection de prompt | **21 Sécurité : arnaques, manipulations et injection de prompt** | Élargi aux risques qui touchent tout le monde (voix clonée, hameçonnage) en plus de l'injection. |
| 20 Les modèles de diffusion | **18 Générer des images et des vidéos** | Gardé, avec en plus les deepfakes et la détection. |
| 21 Le multimodal + 22 La voix | **19 Voir, écouter, parler** | Fusion de deux épisodes proches. On garde le clin d'œil sur les voix du podcast. |
| 24 Alignement, biais et régulation | **22 Encadrer l'IA** (les biais sont passés en 7) | Recentré sur l'alignement, l'AI Act et le droit d'auteur. |
| — | **23 Travail, énergie, apprentissage : les impacts** | Ajout : impacts sociaux et environnementaux (UNESCO « état d'esprit centré sur l'humain », AI for Everyone semaine 4). On y traite aussi le risque de déléguer sa réflexion. |
| 25 Comment lire un papier de recherche | **24 Suivre l'actualité de l'IA sans se faire avoir** | Élargi (effets d'annonce, benchmarks) et toujours le pont vers les épisodes « papiers » de la semaine. |

## Conséquences pratiques

- Les épisodes déjà publiés (`s00e01` à `s00e25`) ne correspondent plus aux numéros ni aux titres : il faut les
  régénérer (FR et EN), et `s00e25` devient orphelin. `state/publies.json` et `state/concepts.json` doivent
  être remis à zéro ou migrés pour les bases.
- Les champs `objectifs` et `rappels` sont nouveaux : le scénariste (`podcast/script.py`) peut s'en servir
  pour l'ouverture et le récap, et la fiche de révision pour ses questions d'auto-évaluation.
