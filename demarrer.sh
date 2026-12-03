#!/usr/bin/env bash
# demarrer.sh : démarre de zéro toute la plateforme Pilou
# (Ollama, modèles d'IA, agent, interface, Prometheus, Grafana, cAdvisor).
#
#   ./demarrer.sh                   arrêt, reconstruction complète de l'image (sans cache), démarrage
#   ./demarrer.sh --rapide          idem, en réutilisant le cache Docker (bien plus rapide)
#   ./demarrer.sh --reinitialiser   remet aussi à zéro les modèles d'IA téléchargés, Grafana,
#                                   Prometheus et les analyses passées (avec confirmation)
#
# Le fichier libelles_appris.json (libellés appris par l'agent) est toujours conservé.

set -euo pipefail
cd "$(dirname "$0")"

URL_APP="http://127.0.0.1:8000"
DEBUT=$(date +%s)

vert()  { printf '\033[32m%s\033[0m\n' "$*"; }
jaune() { printf '\033[33m%s\033[0m\n' "$*"; }
rouge() { printf '\033[31m%s\033[0m\n' "$*" >&2; }
etape() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
arret() { rouge "✗ $*"; exit 1; }

MODE="complet"
case "${1:-}" in
  "") ;;
  --rapide) MODE="rapide" ;;
  --reinitialiser) MODE="reinitialiser" ;;
  -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
  *) arret "Option inconnue : $1 (voir ./demarrer.sh --help)" ;;
esac

# ------------------------------------------------------------------
etape "1/6 Vérification des prérequis"
# ------------------------------------------------------------------
command -v docker >/dev/null || arret "Docker n'est pas installé."
docker compose version >/dev/null 2>&1 || arret "Le plugin « docker compose » est absent."
docker info >/dev/null 2>&1 || arret "Docker est inaccessible. Démarrez-le (sudo systemctl start docker) \
ou ajoutez votre utilisateur au groupe docker (sudo usermod -aG docker \$USER), puis reconnectez-vous."
command -v curl >/dev/null || arret "curl est absent : sudo apt install curl"
vert "✓ Docker $(docker version --format '{{.Server.Version}}') et Docker Compose disponibles"

dispo=$(df -BG --output=avail "$(docker info --format '{{.DockerRootDir}}')" 2>/dev/null | tail -1 | tr -dc '0-9' || true)
if [ -n "$dispo" ] && [ "$dispo" -lt 40 ]; then
  jaune "• Attention : ${dispo} Go libres pour Docker ; les modèles d'IA en demandent plusieurs dizaines."
fi

# ------------------------------------------------------------------
etape "2/6 Vérification des fichiers du projet"
# ------------------------------------------------------------------
if [ -d graphana ] && [ ! -d grafana ]; then
  mv graphana grafana
  jaune "• Dossier « graphana » renommé en « grafana »"
fi

manquants=()
for f in Dockerfile docker-compose.yml requirements.txt agent.py R_model.py server.py prometheus.yml \
         grafana/provisioning/datasources/prometheus.yml \
         Stark/package.json Stark/package-lock.json Stark/index.html Stark/vite.config.js \
         Stark/src/main.jsx Stark/src/App.jsx Stark/src/index.css Stark/src/lib/api.js \
         Stark/src/components/{ChatMessage,Composer,EmptyState,FileCard,FilePreview,Logo,ProgressCard,Sidebar}.jsx; do
  [ -f "$f" ] || manquants+=("$f")
done
if ((${#manquants[@]})); then
  rouge "✗ Fichiers manquants :"
  printf '   - %s\n' "${manquants[@]}" >&2
  exit 1
fi

if [ -f requirements.lock ] && grep -qvE '^[A-Za-z0-9_.-]+==[^[:space:]]+$|^$|^#' requirements.lock; then
  mv requirements.lock requirements.lock.invalide
  jaune "• requirements.lock contenait autre chose que des versions : mis de côté (requirements.lock.invalide)"
fi
vert "✓ Tous les fichiers sont présents"

# ------------------------------------------------------------------
etape "3/6 Configuration"
# ------------------------------------------------------------------
touch .env
if [ -s .env ] && [ -n "$(tail -c1 .env)" ]; then echo >> .env; fi
if grep -q '^UID_HOTE=' .env; then
  sed -i "s/^UID_HOTE=.*/UID_HOTE=$(id -u)/" .env
else
  echo "UID_HOTE=$(id -u)" >> .env
fi
vert "✓ .env : UID_HOTE=$(id -u)"

# ------------------------------------------------------------------
etape "4/6 Arrêt de l'existant"
# ------------------------------------------------------------------
if [ "$MODE" = "reinitialiser" ]; then
  jaune "Cette option supprime les modèles d'IA téléchargés, les données Grafana et Prometheus,"
  jaune "et les analyses passées (dossier travaux/). Le prochain démarrage retéléchargera les modèles."
  read -r -p "Confirmer la réinitialisation ? [o/N] " rep
  [[ "$rep" =~ ^[oOyY]$ ]] || arret "Réinitialisation annulée."
  docker compose down --volumes --remove-orphans
  rm -rf travaux resume_agent.json 2>/dev/null || sudo rm -rf travaux resume_agent.json
else
  docker compose down --remove-orphans
fi
vert "✓ Conteneurs arrêtés"

# ------------------------------------------------------------------
etape "5/6 Construction et démarrage"
# ------------------------------------------------------------------
if [ "$MODE" = "rapide" ]; then
  docker compose build app
else
  docker compose build --pull --no-cache app
fi
vert "✓ Image construite (interface React + agent Python)"

echo "Démarrage des services. Au premier lancement, le téléchargement des modèles d'IA peut prendre longtemps…"
if ! docker compose up -d; then
  rouge "✗ Le démarrage a échoué. Dernières lignes du téléchargement des modèles :"
  docker compose logs --tail 30 ollama-pull >&2 || true
  exit 1
fi

# ------------------------------------------------------------------
etape "6/6 Attente de l'application"
# ------------------------------------------------------------------
attente=$(date +%s)
until curl -fsS -o /dev/null "$URL_APP/modeles"; do
  if (( $(date +%s) - attente > 180 )); then
    rouge "✗ L'application ne répond pas après 3 minutes. Dernières lignes de son journal :"
    docker compose logs --tail 40 app >&2 || true
    exit 1
  fi
  sleep 3
done
vert "✓ Application prête"

modeles=$(curl -fsS "$URL_APP/modeles-ia" | grep -o '"nom":"[^"]*"' | cut -d'"' -f4 | paste -sd, - | sed 's/,/, /g' || true)
duree=$(( $(date +%s) - DEBUT ))

echo
docker compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
cat <<EOF

$(vert "✓ Plateforme démarrée en $((duree / 60)) min $((duree % 60)) s")
  Modèles d'IA ..... ${modeles:-aucun : vérifiez « docker compose logs ollama-pull »}

  Pilou ............ http://localhost:8000
  Grafana .......... http://localhost:3000   (admin / admin au premier accès)
  Prometheus ....... http://localhost:9090
  cAdvisor ......... http://localhost:8080

Depuis votre ordinateur : transférez ces ports dans l'onglet « Ports » de VS Code, ou :
  ssh -L 8000:localhost:8000 -L 3000:localhost:3000 -L 9090:localhost:9090 -L 8080:localhost:8080 azureuser@<IP de la VM>

Suivre les analyses : docker compose logs -f app
Tout arrêter        : docker compose down
EOF