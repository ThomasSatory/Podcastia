# claude-appel

Un seul point d'entrée pour appeler Claude depuis les projets du VPS (ce podcast, plats du jour…).

```python
from claude_appel import demander
texte = demander("Résume ce texte : …", system="…", max_tokens=16000)
```

1. **API Anthropic** d'abord (crédits API du plan) ;
2. si l'API échoue (crédits épuisés, clé refusée, panne, refus du modèle) : **`claude -p`** avec l'abonnement Claude.

## Installation sur le VPS

Le module vit dans `/opt/claude-appel`, partagé entre les projets :

```bash
sudo mkdir -p /opt/claude-appel && sudo chown $USER: /opt/claude-appel
cp claude_appel.py pyproject.toml /opt/claude-appel/
cp .env.example /opt/claude-appel/.env && chmod 600 /opt/claude-appel/.env
~/podcastia/.venv/bin/pip install -e /opt/claude-appel
```

Pour un projet en Docker : monter `/opt/claude-appel:/opt/claude-appel:ro` et définir
`PYTHONPATH=/opt/claude-appel` (y compris dans le script lancé par cron, qui n'hérite pas de l'environnement Docker).

## Réglages

Lus dans l'environnement, puis dans les fichiers de `CLAUDE_APPEL_FICHIERS`
(défaut : `/opt/claude-appel/.env` puis `/opt/pdj/.env`) :

| Variable | Rôle |
|---|---|
| `ANTHROPIC_API_KEY` | clé de l'API ; absente : on passe directement par l'abonnement |
| `CLAUDE_CODE_OAUTH_TOKEN` | jeton longue durée de l'abonnement, créé avec `claude setup-token` |
| `CLAUDE_BIN` | chemin de la commande `claude` (défaut : trouvée dans le PATH) |
| `CLAUDE_APPEL_MODELE` | modèle de l'API (défaut : `claude-sonnet-5-5`) |
| `CLAUDE_APPEL_MODE` | `auto` (défaut), `api` (jamais l'abonnement) ou `abonnement` |

Le jeton longue durée évite les sessions `/login` qui expirent quand plusieurs processus
(machine et conteneurs) partagent le même `~/.claude`.

## Vérifier

```bash
python -m claude_appel --etat          # ce qui est configuré, sans rien afficher de secret
python -m claude_appel "Réponds : ok"  # par l'API (bascule sur l'abonnement si elle échoue)
python -m claude_appel --abonnement    # force le chemin claude -p
```
