# Podcast papiers IA

Chaque matin du lundi au vendredi, cette pipeline :

1. récupère les papiers de recherche IA les plus votés sur **Hugging Face Daily Papers** (3 derniers jours, sans les papiers déjà traités) ;
2. demande à **Claude** de les noter selon ton profil (`config.yaml` → `profile`) et garde les 1 à 3 plus pertinents ; un jour sans papier pertinent, aucun épisode n'est produit ;
3. télécharge leur texte intégral sur arXiv ;
4. fait écrire par Claude un **dialogue à plusieurs voix** en français, qui explique d'abord les notions de base que tu n'as pas encore vues (`state/concepts.json`) ;
5. génère l'audio avec **edge-tts** (gratuit) et le publie dans un **flux RSS** pour ton appli de podcast.

Il y a aussi une **saison 0** de 10 épisodes sur les fondamentaux (`curriculum.yaml`), à générer une fois.

Coût : 0 €. Claude passe par **Claude Code en mode non interactif** (`claude -p`), avec ton abonnement : ça consomme ton quota, rien d'autre.

## Installation (VPS)

```bash
sudo apt install ffmpeg python3-venv
git clone <ton-repo> ~/podcast-ia && cd ~/podcast-ia
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# Claude Code, connecté à ton compte (une seule fois)
npm install -g @anthropic-ai/claude-code
claude   # puis /login, et quitter
which claude   # mets ce chemin dans config.yaml → llm.command
```

Édite `config.yaml` : `base_url`, `profile`, les personnages et leurs voix.

## Utilisation

```bash
# Juger le ton sans générer l'audio (script lisible dans output/scripts/)
.venv/bin/python -m podcast course --episode 1 --script-only

# Saison 0 complète, audio compris (≈ 10 appels Claude, ça prend un moment)
.venv/bin/python -m podcast course --all

# Épisode du jour
.venv/bin/python -m podcast daily
.venv/bin/python -m podcast daily --date 2026-12-16 --script-only
```

## Planification, du lundi au vendredi

`crontab -e` :

```
30 6 * * 1-5  /home/<toi>/podcast-ia/run_daily.sh
```

Les journaux sont dans `logs/`. En cas d'échec, relance simplement : l'état (papiers traités, notions connues) n'est mis à jour qu'après une publication réussie.

## Écouter

Sers le dossier `public/` en HTTPS, par exemple avec Caddy :

```
podcast.ton-domaine.fr {
    root * /home/<toi>/podcast-ia/public
    file_server
}
```

Puis ajoute `https://podcast.ton-domaine.fr/feed.xml` dans ton appli de podcast (Pocket Casts, AntennaPod, Podcasts d'Apple via « Suivre un podcast par URL »…). Pour garder le flux privé, mets-le derrière un chemin difficile à deviner ou une authentification basique.

## Voix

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
  feed.py     flux RSS
  llm.py      appel à `claude -p`
state/        notions connues, papiers traités, épisodes publiés
```
