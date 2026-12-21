#!/usr/bin/env bash
# Génère tout un parcours (config.yaml → parcours) : scripts FR+EN puis fiches (en arrière-plan), audio FR, audio EN.
# Reprend là où il en est s'il est relancé. Journal : logs/parcours-<nom>.log.
# Lancement : setsid nohup ./generer-parcours.sh ingenieur >/dev/null 2>&1 &
set -uo pipefail
cd "$(dirname "$0")"
NOM=${1:?nom du parcours}
export PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/usr/local/bin:$PATH"
mkdir -p logs
exec >> "logs/parcours-$NOM.log" 2>&1
exec 9> "logs/parcours-$NOM.lock"
flock -n 9 || { echo "$(date -u +%FT%TZ) déjà en cours, abandon"; exit 1; }

P=.venv/bin/python
S=output/scripts
log() { echo "$(date -u +%FT%TZ) === $*"; }
gradium() { flock logs/gradium.lock "$P" -m podcast "$@"; }   # une seule session Gradium à la fois
PREFIXE=$($P -c "from podcast import config as C; print(C.load_config()['parcours']['$NOM']['prefixe'])")
N_EPS=$($P -c "from podcast import config as C; print(len(C.load_curriculum('$NOM')))")
EPS=$(seq 1 "$N_EPS")
id() { printf "%s%02d" "$PREFIXE" "$1"; }
ECHECS=0

audio_fait() {  # publié dans cette langue, mp3 plus récent que le script
  $P - "$NOM" "$1" "$2" <<'PY'
import sys
from podcast import config as C
from podcast.feed import load_episodes
nom, n, lang = sys.argv[1], int(sys.argv[2]), sys.argv[3]
eid = C.episode_id(nom, n)
e = next((e for e in load_episodes() if e["id"] == eid), None)
mp3 = C.EPISODES_DIR / f"{eid}{C.suffixe(lang)}.mp3"
script = C.SCRIPTS_DIR / f"{eid}{C.suffixe(lang)}.json"
ok = bool((e or {}).get("langs", {}).get(lang)) and mp3.exists() and script.exists() \
     and mp3.stat().st_mtime > script.stat().st_mtime
sys.exit(0 if ok else 1)
PY
}

log "DÉBUT parcours $NOM ($N_EPS épisodes)"

# 1. Scripts FR+EN, 3 en parallèle, en arrière-plan (l'audio commence dès que le premier est prêt).
A_FAIRE=$(for n in $EPS; do [ -s "$S/$(id $n).en.json" ] || echo "$n"; done)
log "1. scripts : $(echo $A_FAIRE | wc -w) à écrire"
# Puis les fiches de révision, sans republier le site (l'audio le republie après chaque épisode, fiches comprises).
(
  [ -n "$A_FAIRE" ] && echo "$A_FAIRE" | xargs -P 3 -I{} sh -c \
    "$P -m podcast course --parcours $NOM --episode {} --script-only || echo 'ÉCHEC script épisode {}'"
  OK=$(for n in $EPS; do [ -s "$S/$(id $n).en.json" ] && echo "$n"; done | paste -sd, -)
  log "3. fiches ($OK)"
  [ -n "$OK" ] && { $P -m podcast revision --parcours "$NOM" --episodes "$OK" --jobs 3 --no-feed || log "fiches : au moins un échec"; }
) &
SCRIPTS_PID=$!

script_pret() {  # attend le script anglais de l'épisode (ou la fin de l'écriture des scripts)
  while [ ! -s "$S/$(id $1).en.json" ] && kill -0 "$SCRIPTS_PID" 2>/dev/null; do sleep 20; done
  [ -s "$S/$(id $1).en.json" ]
}

# 2. Audio français, épisode par épisode, dans l'ordre.
log "2. audio fr"
for n in $EPS; do
  script_pret "$n" || { log "pas de script pour $n"; ECHECS=$((ECHECS+1)); continue; }
  audio_fait "$n" fr && continue
  log "audio $n (fr)"
  gradium course --parcours "$NOM" --episode "$n" --audio-only --lang fr || { log "audio $n (fr) : échec"; ECHECS=$((ECHECS+1)); }
done
wait "$SCRIPTS_PID" 2>/dev/null

# 4. Audio anglais.
log "4. audio en"
for n in $EPS; do
  [ -s "$S/$(id $n).en.json" ] || continue
  audio_fait "$n" en && continue
  log "audio $n (en)"
  gradium course --parcours "$NOM" --episode "$n" --audio-only --lang en || { log "audio $n (en) : échec"; ECHECS=$((ECHECS+1)); }
done

$P -m podcast feed || ECHECS=$((ECHECS+1))
log "PARCOURS_TERMINE ($ECHECS échec(s)) : relancer ./generer-parcours.sh $NOM reprend là où ça s'est arrêté"
