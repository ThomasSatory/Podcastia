# Podcast IA

Un podcast à trois voix pour une équipe mixte (curieux de tech, pour la plupart non développeurs) qui veut se former à l'IA. Chaque épisode existe **en français et en anglais** ; sur le site, on choisit la langue, on bascule de l'une à l'autre, on règle la vitesse (0,75× à 2×), et chaque épisode a son **transcript** et son **résumé animé**.

**Les bases** : un programme d'épisodes d'environ 10 à 12 minutes sur les fondamentaux (`curriculum.yaml`, principes dans `docs/pedagogie.md`), à générer une fois puis à compléter avec les idées des auditeurs. Chacun a un résumé : l'essentiel, deux ou trois scènes animées qui montrent le mécanisme étape par étape, les mots à retenir, des questions pour se tester.

**Les parcours** : en plus des bases (débutants), d'autres programmes pour d'autres publics, au choix sur le site. Le **parcours ingénieur IA** (`curriculum-ingenieur.yaml`, 26 épisodes d'environ 20 minutes) s'adresse aux développeurs : réseaux de neurones, Transformer et attention, multimodal, RAG, agents, déploiement, MLOps. Chaque parcours a dans `config.yaml → parcours` son profil d'auditeurs, les rôles de ses personnages (mêmes voix), sa durée, ses identifiants (`ing01`…) et ses flux (`feed-ingenieur.xml`, `feed-ingenieur-en.xml`). Tout générer, en reprenant là où on s'est arrêté : `setsid nohup ./generer-parcours.sh ingenieur >/dev/null 2>&1 &` (journal `logs/parcours-ingenieur.log`) ; ou à la main : `course --parcours ingenieur --episodes 1-5`, `resume --parcours ingenieur --all`.

**L'épisode de la semaine**, chaque dimanche soir, sur l'actualité IA et les papiers du lundi au dimanche (toute la semaine suivante pour l'écouter) :

1. récupère les papiers de recherche IA les plus votés de la semaine sur **Hugging Face Daily Papers** (sans ceux déjà racontés) ;
2. confie le choix à un **agent éditorial** en deux étapes : présélection sur les résumés, puis lecture complète et décision (utilité, portée, solidité pour le public décrit dans `config.yaml` → `profile`). Chaque décision est notée dans `state/decisions/` ;
3. télécharge leur texte intégral sur arXiv ;
4. choisit jusqu'à cinq **nouvelles de la semaine** dans la veille de [Fellow News](https://www.fellow.news) (`config.yaml` → `actus`), racontées avant les papiers, avec leur source ; si Fellow est indisponible, l'épisode se fait avec les papiers seuls, et une semaine sans papier assez solide garde un épisode d'actualité. Sans l'un ni l'autre, pas d'épisode ;
5. fait **choisir les exemples** par deux appels qui se concertent (un idéateur propose plusieurs analogies du quotidien par notion, un critique qui joue des auditeurs non développeurs retient les meilleures ; plan dans `output/scripts/<id>.plan.json`), puis écrire le **dialogue** en français, et l'**adapter** à l'oral en anglais ;
6. génère l'audio dans les deux langues avec **Gradium Full-Duplex**, avec de vrais temps de respiration (voir « Voix ») ;
7. publie : flux RSS (`feed.xml` en français, `feed-en.xml` en anglais), catalogue de la page, transcripts, et « L'essentiel » avec les liens vers chaque nouvelle (source et page Fellow) et chaque papier (arXiv et PDF).

Claude passe par le module commun **`claude-appel`** (dossier `claude-appel/`) : l'**API Anthropic** d'abord (crédits API du plan, quelques dizaines de centimes par épisode et par langue avec Sonnet 5.5), puis **`claude -p`** sur l'abonnement si l'API échoue. Sans le module, `claude -p` seul (`llm.backend: cli`).

## Installation (VPS)

```bash
sudo apt install ffmpeg python3-venv
git clone <ton-repo> ~/podcast-ia && cd ~/podcast-ia
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# Module commun d'appel à Claude (voir claude-appel/README.md)
sudo mkdir -p /opt/claude-appel && sudo chown $USER: /opt/claude-appel
cp claude-appel/claude_appel.py claude-appel/pyproject.toml /opt/claude-appel/
cp claude-appel/.env.example /opt/claude-appel/.env && chmod 600 /opt/claude-appel/.env
.venv/bin/pip install -e /opt/claude-appel

# Secours par l'abonnement : Claude Code et un jeton longue durée
npm install -g @anthropic-ai/claude-code
claude setup-token   # colle le jeton dans /opt/claude-appel/.env → CLAUDE_CODE_OAUTH_TOKEN
which claude         # mets ce chemin dans config.yaml → llm.command
```

Édite `config.yaml` : `base_url`, `profile`, les personnages et leurs voix, et `llm` (modèle et effort de l'API).

## Utilisation

`--lang fr|en|all` (défaut `all`) choisit la ou les langues. Le français s'écrit toujours d'abord ; l'anglais en est une adaptation orale (`<id>.en.json`).

```bash
# Juger le ton sans générer l'audio (scripts lisibles dans output/scripts/)
.venv/bin/python -m podcast course --episode 1 --script-only

# Toutes les bases : scripts en parallèle (4 à la fois), puis l'audio, un épisode après l'autre
.venv/bin/python -m podcast course --all --jobs 4 --script-only
.venv/bin/python -m podcast course --all --audio-only

# Résumés des bases (web/revision/<id>.<lang>.json, à relire puis commiter)
.venv/bin/python -m podcast resume --all --jobs 4
.venv/bin/python -m podcast resume --episode 3 --force   # réécrit un résumé

# Épisode de la semaine : les meilleurs papiers du lundi à aujourd'hui (selection.weekly_*)
.venv/bin/python -m podcast weekly
.venv/bin/python -m podcast weekly --date 2026-12-16 --script-only
.venv/bin/python -m podcast weekly --audio-only              # audio des scripts de la semaine déjà écrits

# Régénère flux, catalogue, programme et transcripts (et migre state/episodes.json vers le format bilingue)
.venv/bin/python -m podcast feed
```

`python -m podcast daily` (un épisode par jour) existe toujours mais n'est plus planifié : un épisode par semaine suffit.

Fichiers publiés (dans `public/`) : `episodes/<id>.mp3` et `<id>.en.mp3`, `transcripts/<id>.<lang>.json` (répliques avec leur début estimé en secondes), `revision/<id>.<lang>.html` (résumés), `catalogue.json` (lu par la page), `programme.json` (page et widget), `feed.xml`, `feed-en.xml`.

## Planification, le dimanche

`crontab -e` (remplace l'ancienne ligne `run_daily.sh`) :

```
0 17 * * 0  /home/<toi>/podcastia/run_weekly.sh
```

Le cron suit le fuseau de la machine : sur un VPS en UTC, `0 17` tombe à 18h à Paris (19h l'été). L'épisode couvre le lundi au dimanche ; la recherche remonte aussi au samedi et au dimanche précédents, pour ne rien perdre de ce qui est sorti après l'épisode d'avant. Une semaine déjà publiée n'est pas refaite (`weekly --force` pour la refaire).

Les journaux sont dans `logs/`. En cas d'échec, relance simplement : l'état (papiers traités, notions connues) n'est mis à jour qu'après une publication réussie. Si seul l'audio a échoué (Gradium occupé), `weekly --audio-only` reprend les scripts déjà écrits.

## Écouter

Sers le dossier `public/` en HTTPS. Sur le VPS actuel (Traefik géré par Dokploy, déjà sur les ports 80 et 443), un petit conteneur nginx s'en charge, avec un certificat Let's Encrypt :

```bash
R='Host(`podcast.toam.tech`)'
docker run -d --name podcastia-web --restart unless-stopped --network dokploy-network \
  -v $HOME/podcastia/public:/usr/share/nginx/html:ro \
  -l traefik.enable=true \
  -l "traefik.http.routers.podcastia.rule=$R" \
  -l traefik.http.routers.podcastia.entrypoints=websecure \
  -l traefik.http.routers.podcastia.tls.certresolver=letsencrypt \
  -l "traefik.http.routers.podcastia-http.rule=$R" \
  -l traefik.http.routers.podcastia-http.entrypoints=web \
  -l traefik.http.routers.podcastia-http.middlewares=podcastia-https \
  -l traefik.http.middlewares.podcastia-https.redirectscheme.scheme=https \
  -l traefik.http.services.podcastia.loadbalancer.server.port=80 \
  nginx:alpine
```

Sans Traefik, avec Caddy :

```
podcast.ton-domaine.fr {
    root * /home/<toi>/podcast-ia/public
    file_server
}
```

Puis, au choix :

- **Navigateur** : `https://podcast.toam.tech/`, une page d'écoute (`web/index.html`, recopiée dans `public/` à chaque génération du flux) avec reprise, vitesse, raccourcis clavier et touches média ; pour chaque épisode, transcript (recherche, réplique suivie) et résumé, en plein écran et à la taille de texte voulue, sur ordinateur comme sur téléphone.
- **Appli de podcast** : ajoute `https://podcast.toam.tech/feed.xml` (ou `feed-en.xml` pour l'anglais) (Podcasts d'Apple via « Suivre un podcast par URL », Pocket Casts, AntennaPod, gPodder…). Le widget de l'app Podcasts d'Apple lance la lecture d'un tap.
- **Widget Claude sur iPhone** : voir `widget-iphone/`.

Le flux est public : toute personne qui a le lien peut écouter. Pour le garder privé, mets-le derrière un chemin difficile à deviner ou une authentification basique.

## Boîte à idées

Sur le site, les auditeurs proposent des sujets et votent (`podcast/idees_server.py`, servi sur `/api` par un petit conteneur) :

```bash
docker run -d --name podcastia-idees --restart unless-stopped --network dokploy-network --user $(id -u):$(id -g) \
  -v $HOME/podcastia/podcast/idees_server.py:/app/idees_server.py:ro -v $HOME/podcastia/state:/data \
  -e IDEES_FICHIER=/data/idees.json \
  -l traefik.enable=true -l 'traefik.http.routers.podcastia-idees.rule=Host(`podcast.toam.tech`) && PathPrefix(`/api`)' \
  -l traefik.http.routers.podcastia-idees.priority=100 -l traefik.http.routers.podcastia-idees.entrypoints=websecure \
  -l traefik.http.routers.podcastia-idees.tls.certresolver=letsencrypt \
  -l traefik.http.services.podcastia-idees.loadbalancer.server.port=8080 \
  python:3.13-alpine python -u /app/idees_server.py

.venv/bin/python -m podcast idees            # liste, triée par votes
.venv/bin/python -m podcast idees 4 retenue  # statut : proposée, retenue, publiée, écartée
```

Une idée retenue s'ajoute à `curriculum.yaml`, puis `python -m podcast course --episode N`.

## Voix

- `tts.engine: gradium` (par défaut) : Gradium Full-Duplex. Clé `GRADIUM_API_KEY` dans `.env` (jamais commitée). Le script est découpé en blocs d'environ 2 minutes (une session dure 3 min au plus sur l'offre gratuite). Voix par langue dans `speakers[].gradium_voice` (`{fr: ..., en: ...}`) : en français, trois voix françaises natives ; en anglais, trois voix anglaises. Attention : sur l'offre gratuite, l'audio est réservé à un usage interne et non commercial ; Full-Duplex est gratuit jusqu'au 31/12/2026, ensuite il est facturé par caractère et par voix.
- **Rythme** (`tts.gradium`) : pour que l'auditeur ait le temps d'assimiler, `turn_break_s` (balise `<break>` à chaque changement de voix : 1,2 s donne un blanc de 0,6 à 1,2 s ; sans elle, Gradium fait souvent démarrer la réplique suivante avant la fin de la précédente, même avec `turn_gap`), `turn_gap` (20), `padding_bonus` (pauses dans une réplique, -0.75 vif à 0 posé), `pause_between_blocks_ms`. Le scénariste marque aussi les moments à digérer (après une explication clé, une question posée à l'auditeur, un changement de partie) par `"pause": secondes` sur une réplique, converti en balise `<break time="…s"/>` (2 s au plus, une toutes les 30 s au plus). Les balises n'apparaissent jamais dans les transcripts.
- `tts.engine: edge` : voix neuronales Microsoft, gratuites, sans clé (voix par langue dans `speakers[].voice`). Ce n'est pas une API officielle : si elle casse un jour, bascule sur Piper.
- `tts.engine: piper` : 100 % local sur CPU, un peu plus robotique, français seulement. `pip install piper-tts`, puis `python -m piper.download_voices fr_FR-siwis-medium` (et les autres modèles cités dans `config.yaml`).

Pour avoir plus de personnages, ajoute une entrée à `speakers` : le scénario s'adapte tout seul.

## Structure

```
podcast/
  fetch.py    Hugging Face Daily Papers + PDF arXiv
  actus.py    actualité de la semaine : veille Fellow News (serveur MCP) et choix des nouvelles
  select.py   notation de pertinence par Claude
  script.py   concertation sur les exemples, dialogues (semaine et bases), adaptation anglaise
  resume.py   résumés (parcours) et « L'essentiel » (semaine)
  scenes.py   catalogue des scènes animées : documentation pour Claude, contrôle, traduction
  resume_kit/ mise en page et animation des scènes (resume.css, resume.js)
  tts.py      synthèse multi-voix + montage ffmpeg (tts_gradium.py : Gradium Full-Duplex)
  feed.py     état des épisodes, flux RSS fr/en, catalogue, programme, transcripts, copie du site
  llm.py      appel à Claude (module claude-appel, ou claude -p)
claude-appel/   module commun d'appel à Claude : API, puis abonnement en secours
web/            page d'écoute dans le navigateur ; web/revision/ : contenu des résumés
docs/           pédagogie du podcast (principes et sources)
widget-iphone/  widget « Podcast IA » de l'app Claude (copie de référence)
state/          notions connues, papiers traités, épisodes publiés
```
