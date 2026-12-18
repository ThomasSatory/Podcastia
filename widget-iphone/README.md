# Widget iPhone (Claude)

Copie de référence du widget « Podcast IA » de l'app Claude : `widget.js` et `widget.json`.
Il lit `https://podcast.toam.tech/feed.xml` environ toutes les heures et affiche l'épisode du jour
(titre, durée, bouton « Écouter » qui ouvre le MP3), et la suite de la saison 0 dans les grandes tailles.

Le widget vit dans les artefacts du compte Claude : il s'ajoute depuis l'app Claude sur iPhone
(Artefacts → Podcast IA, puis Widgets de Claude sur l'écran d'accueil). Un widget iOS ne peut pas
jouer de son : pour lancer la lecture directement, le widget de l'app Podcasts d'Apple, abonnée au flux, le fait.
