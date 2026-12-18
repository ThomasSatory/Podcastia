# Podcast papiers IA

Chaque matin du lundi au vendredi, cette pipeline :

1. récupère les papiers de recherche IA les plus votés sur **Hugging Face Daily Papers** (3 derniers jours, sans les papiers déjà traités) ;
2. confie le choix à un **agent éditorial** en deux étapes : présélection sur les résumés, puis lecture complète et décision (utilité, portée, solidité pour le public décrit dans `config.yaml` → `profile`, note minimale 7/10). Un jour sans papier assez solide, aucun épisode n'est produit ; chaque décision est notée dans `state/decisions/` ;
3. télécharge leur texte intégral sur arXiv ;
4. fait écrire par Claude un **dialogue à plusieurs voix** en français, qui explique d'abord les notions de base que tu n'as pas encore vues (`state/concepts.json`) ;
5. génère l'audio avec **Gradium Full-Duplex** (la conversation à trois voix est générée d'un seul tenant) et le publie dans un **flux RSS**.

Il y a aussi **Les bases** : 25 épisodes en 5 parties sur les fondamentaux (`curriculum.yaml`), à générer une fois, puis à compléter avec les idées des auditeurs.

Les épisodes n'ont pas de durée imposée : Claude prend le temps qu'il faut, même au-delà de trente minutes.

Claude passe par le module commun **`claude-appel`** (dossier `claude-appel/`) : l'**API Anthropic** d'abord (crédits API du plan, environ 20 centimes par épisode quotidien avec Sonnet 5.5), puis **`claude -p`** sur l'abonnement si l'API échoue. Sans le module, `claude -p` seul (`llm.backend: cli`).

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

```bash
# Juger le ton sans générer l'audio (script lisible dans output/scripts/)
.venv/bin/python -m podcast course --episode 1 --script-only

# Saison 0 complète, audio compris (≈ 10 appels Claude, ça prend un moment)
.venv/bin/python -m podcast course --all

# Écrire tous les scripts d'abord, puis l'audio
.venv/bin/python -m podcast course --all --script-only
.venv/bin/python -m podcast course --all --audio-only

# Épisode du jour
.venv/bin/python -m podcast daily

# Épisode de la semaine : les meilleurs papiers du lundi à aujourd'hui (barre plus basse, selection.weekly_*)
.venv/bin/python -m podcast weekly
.venv/bin/python -m podcast daily --date 2026-12-16 --script-only
```

## Planification, du lundi au vendredi

`crontab -e` :

```
30 6 * * 1-5  /home/<toi>/podcast-ia/run_daily.sh
```

Le cron suit le fuseau de la machine : sur un VPS en UTC, `30 6` tombe à 7h30 à Paris (8h30 l'été).

Les journaux sont dans `logs/`. En cas d'échec, relance simplement : l'état (papiers traités, notions connues) n'est mis à jour qu'après une publication réussie.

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

- **Navigateur** : `https://podcast.toam.tech/`, une page d'écoute (`web/index.html`, recopiée dans `public/` à chaque génération du flux) avec reprise, vitesse, raccourcis clavier et touches média.
- **Appli de podcast** : ajoute `https://podcast.toam.tech/feed.xml` (Podcasts d'Apple via « Suivre un podcast par URL », Pocket Casts, AntennaPod, gPodder…). Le widget de l'app Podcasts d'Apple lance la lecture d'un tap.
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

- `tts.engine: gradium` (par défaut) : Gradium Full-Duplex. Clé `GRADIUM_API_KEY` dans `.env` (jamais commitée). Le script est découpé en blocs d'environ 1 min 30 (une session dure 3 min au plus sur l'offre gratuite). Voix dans `speakers[].gradium_voice`. Attention : sur l'offre gratuite, l'audio est réservé à un usage interne et non commercial ; Full-Duplex est gratuit jusqu'au 31/12/2026, ensuite il est facturé par caractère et par voix.

- `tts.engine: edge` : voix neuronales Microsoft, gratuites, sans clé. Ce n'est pas une API officielle : si elle casse un jour, bascule sur Piper.
- `tts.engine: piper` : 100 % local sur CPU, un peu plus robotique. `pip install piper-tts`, puis `python -m piper.download_voices fr_FR-siwis-medium` (et les autres modèles cités dans `config.yaml`).

Pour avoir plus de personnages, ajoute une entrée à `speakers` : le scénario s'adapte tout seul.

## Structure

```
podcast/
  fetch.py    Hugging Face Daily Papers + PDF arXiv
  select.py   notation de pertinence par Claude
  script.py   écriture des dialogues (quotidien et saison 0)
  tts.py      synthèse multi-voix + montage ffmpeg
  feed.py     flux RSS (et copie de la page d'écoute)
  llm.py      appel à Claude (module claude-appel, ou claude -p)
claude-appel/   module commun d'appel à Claude : API, puis abonnement en secours
web/            page d'écoute dans le navigateur
widget-iphone/  widget « Podcast IA » de l'app Claude (copie de référence)
state/          notions connues, papiers traités, épisodes publiés
```
