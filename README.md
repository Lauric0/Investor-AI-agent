# Pilou · Agent d'analyse financière

Pilou lit le rapport annuel PDF d'une société cotée (10-K américain, rapport IFRS, document
d'enregistrement universel, Geschäftsbericht…), en extrait les états financiers, calcule les
ratios clés et produit un **rapport investisseur d'une page** (PNG, PDF et tableau Excel).

On dialogue avec Pilou dans une interface web. Chaque discussion garde sa mémoire, ce qui permet
de poser des questions sur les résultats ou de demander une autre version du rapport. Avec un
modèle d'IA local, tout le traitement reste sur votre machine ou votre serveur.

## Fonctionnalités

- **Extraction automatique** des états financiers, en anglais, en français et en allemand, avec OCR pour les PDF scannés.
- **Identification de la société**, vérifiée en ligne sur Wikidata : nom officiel, ISIN, logo.
- **Cours de bourse** récupéré sur les sites officiels (Nasdaq.com, Euronext), avec conversion au taux de la BCE.
- **Une trentaine de ratios** : rentabilité, liquidité, solvabilité, efficacité, valorisation. Les banques et les documents trimestriels sont reconnus.
- **Quatre styles de rapport** : Aurore, Nuit, Éditorial, et Couleurs de l'entreprise (tirées de son logo officiel, à défaut du PDF).
- **Dialogue avec un modèle d'IA** (Ollama) :
  - questions sur les résultats ;
  - nouvelles versions du rapport (autre style, autre cours, autre exercice) ;
  - points clés rédigés automatiquement.
- **Modèles d'IA au choix**, installés depuis l'interface en parcourant la bibliothèque Ollama en direct, et clairement séparés :
  - **modèles locaux** : exécutés sur votre serveur, rien ne sort de la machine ;
  - **modèles cloud** : exécutés sur les serveurs d'ollama.com, quelle que soit leur taille.
- **Discussions indépendantes** : chacune a son modèle d'IA, son style, ses couleurs, sa mémoire et ses libellés appris. Les réglages peuvent être changés pendant un traitement.
- **Interface aux couleurs de l'entreprise analysée**, avec son logo dans l'en-tête et l'historique.
- **Plusieurs analyses en parallèle**, et supervision de la plateforme avec Prometheus, Grafana et cAdvisor.

## Architecture

Tout s'exécute dans Docker : il n'y a rien à installer sur la machine en dehors de Docker
(ni Python, ni Node.js, ni Ollama).

| Service Docker | Rôle | Adresse |
|---|---|---|
| `app` | Pilou : serveur web (FastAPI), interface, agent d'analyse | http://localhost:8000 |
| `ollama` | Moteur des modèles d'IA ; les modèles locaux sont stockés dans un volume Docker | interne (`http://ollama:11434`) |
| `monitoring` | Prometheus (métriques) | http://localhost:9090 |
| `grafana` | Tableaux de bord | http://localhost:3000 |
| `cadvisor` | Consommation des conteneurs | http://localhost:8080 |

| Fichier | Rôle |
|---|---|
| `agent.py` | Lecture du PDF, extraction, ratios, appels à l'IA (peut aussi s'utiliser seul en ligne de commande) |
| `R_model.py` | Styles et mise en page du rapport (PNG et PDF) |
| `couleurs_marque.py` | Logo et couleurs de l'entreprise (Wikidata, Wikimedia Commons, PDF) |
| `server.py` | Serveur : interface, mémoire des discussions, dialogue avec l'IA, analyses, gestion des modèles |
| `Stark/` | Interface web (React, Vite, Tailwind CSS), compilée dans Docker |
| `Dockerfile`, `docker-compose.yml` | Construction de l'image et définition des services |
| `demarrer.sh` | Démarrage complet de la plateforme |
| `prometheus.yml`, `grafana/provisioning/` | Configuration de la supervision |
| `travaux/` | Rapports produits et mémoire des discussions (créé automatiquement) |

## Prérequis

| | Linux | Windows 10/11 | macOS |
|---|---|---|---|
| Docker | Docker Engine + plugin Compose | Docker Desktop (moteur WSL 2) | Docker Desktop |
| Terminal pour `demarrer.sh` | Terminal habituel | Ubuntu sous WSL 2 | Terminal |
| Processeur et mémoire | 4 cœurs, 16 Go | 4 cœurs, 16 Go (dont 12 Go pour Docker) | 4 cœurs, 16 Go (dont 12 Go pour Docker) |
| Disque libre | 40 Go minimum, plus l'espace des modèles locaux | idem | idem |

Un modèle local occupe de 2 Go (petits modèles) à plus de 40 Go (très grands modèles) ; les
modèles cloud n'occupent presque pas de place. Un accès à Internet est requis pour :
- les images Docker et les modèles d'IA ;
- Wikidata et Wikimedia Commons ;
- Nasdaq.com, Euronext et la BCE.

## Installation

### Linux (Ubuntu, Debian, Fedora…)

```bash
# 1. Docker Engine et Docker Compose
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER          # puis se déconnecter et se reconnecter
docker compose version                 # vérification

# 2. Récupérer le projet
git clone <adresse-du-dépôt> "Agent IA"
cd "Agent IA"

# 3. Démarrer
chmod +x demarrer.sh
./demarrer.sh
```

### Windows 10 / 11 (avec WSL 2, recommandé)

1. **WSL 2 et Ubuntu** : dans PowerShell ouvert en administrateur, lancez la commande ci-dessous, puis redémarrez l'ordinateur et créez votre utilisateur Ubuntu au premier lancement :
   ```powershell
   wsl --install -d Ubuntu
   ```
2. **Docker Desktop** : installez-le depuis https://www.docker.com/products/docker-desktop/, puis réglez :
   - *Settings › General* : « Use the WSL 2 based engine » coché ;
   - *Settings › Resources › WSL integration* : activée pour Ubuntu ;
   - *Settings › Resources* : au moins 12 Go de mémoire et 4 processeurs.
3. **Récupérer le projet et démarrer**, dans le terminal **Ubuntu** et non dans PowerShell :
   ```bash
   cd ~
   git clone <adresse-du-dépôt> "Agent IA"
   cd "Agent IA"
   chmod +x demarrer.sh
   ./demarrer.sh
   ```

Clonez le projet **dans Ubuntu** (`~/…`), et non dans `C:\…` : c'est bien plus rapide, et cela évite
que Git ne convertisse les fins de ligne. Si le script affiche `$'\r': command not found`, lancez
`sed -i 's/\r$//' demarrer.sh`.

**Sans WSL (PowerShell seul)** : `demarrer.sh` n'est pas utilisable, mais la plateforme démarre avec Docker Compose :

```powershell
cd "C:\chemin\vers\Agent IA"
Set-Content .env "UID_HOTE=1000"
docker compose up -d --build
docker compose logs -f app
```

### macOS (Intel ou Apple Silicon)

1. **Docker Desktop** : installez-le depuis https://www.docker.com/products/docker-desktop/ (version « Apple chip » pour les Mac M1 à M4). Dans *Settings › Resources*, réservez au moins 12 Go de mémoire et 4 processeurs.
2. **Récupérer le projet et démarrer** :
   ```bash
   git clone <adresse-du-dépôt> "Agent IA"
   cd "Agent IA"
   chmod +x demarrer.sh
   ./demarrer.sh
   ```

**Option pour les Mac Apple Silicon** : dans Docker, Ollama ne peut pas utiliser la puce graphique
du Mac, et les modèles locaux restent lents. Pour des réponses bien plus rapides, faites tourner
Ollama directement sur le Mac :

1. Installez l'application depuis https://ollama.com/download.
2. Dans `docker-compose.yml`, supprimez le service `ollama`. Dans le service `app` :
   - retirez le bloc `depends_on` ;
   - remplacez `OLLAMA_HOST=http://ollama:11434` par `OLLAMA_HOST=http://host.docker.internal:11434`.

La gestion des modèles depuis l'interface fonctionne de la même façon.

### Supervision sous Windows et macOS

cAdvisor lit des fichiers système propres à Linux. Sous Docker Desktop, il peut refuser de démarrer
et bloquer `docker compose up`. Dans ce cas, mettez en commentaire le service `cadvisor` de
`docker-compose.yml`. Prometheus et Grafana continuent de fonctionner.

### Accélération par carte graphique NVIDIA (facultatif, modèles locaux)

Sous Linux (avec le pilote NVIDIA et `nvidia-container-toolkit`) ou sous Windows (Docker Desktop +
WSL 2 + pilote NVIDIA récent), Ollama peut utiliser la carte graphique pour les modèles locaux.
Ajoutez au service `ollama` de `docker-compose.yml` :

```yaml
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
```

Sous Linux, installez d'abord la boîte à outils NVIDIA :

```bash
sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

## Démarrage

| Commande | Effet |
|---|---|
| `./demarrer.sh` | Vérifications, arrêt, reconstruction complète de l'image (sans cache), démarrage |
| `./demarrer.sh --rapide` | Même chose en réutilisant le cache Docker, en quelques secondes |
| `./demarrer.sh --reinitialiser` | Remise à zéro totale : modèles d'IA, Grafana, Prometheus et analyses passées (avec confirmation) |

## Accès aux interfaces

| Service | Adresse |
|---|---|
| Pilou (interface d'analyse) | http://localhost:8000 |
| Grafana (tableaux de bord) | http://localhost:3000 (`admin` / `admin` au premier accès, à changer) |
| Prometheus (métriques) | http://localhost:9090 |
| cAdvisor (conteneurs) | http://localhost:8080 |

- **Plateforme installée sur votre ordinateur** : ouvrez ces adresses directement dans le navigateur.
- **Plateforme installée sur un serveur distant** (VM Azure, par exemple) : les services n'écoutent que sur le serveur (`127.0.0.1`), car ils n'ont pas d'authentification. Transférez les ports dans l'onglet **Ports** de VS Code, ou ouvrez un tunnel SSH :

```bash
ssh -L 8000:localhost:8000 -L 3000:localhost:3000 -L 9090:localhost:9090 -L 8080:localhost:8080 utilisateur@<IP du serveur>
```

## Premier lancement : installer un modèle d'IA

Aucun modèle d'IA n'est installé d'office : chaque utilisateur choisit les siens. Au premier
chargement de l'interface, la fenêtre **« Modèles d'IA »** s'ouvre automatiquement. Elle reste
accessible à tout moment par **« Réglages de la discussion › Gérer les modèles d'IA… »**, en bas du
panneau de gauche.

La fenêtre présente la bibliothèque Ollama en direct, de trois façons :

- **Les plus récents / Les plus populaires** : la bibliothèque triée. Un clic sur un modèle affiche ses versions.
- **Rechercher un modèle** : la liste se met à jour au fil de la frappe, et un menu propose les modèles correspondants. En choisir un affiche directement ses versions.
- **Installer par nom** : dès deux lettres tapées, des modèles sont proposés. En choisissant un modèle (ou en tapant `:` après son nom), ses versions sont proposées avec leur taille ; il suffit ensuite de cliquer sur **Installer**. On peut aussi saisir directement un nom complet, par exemple `qwen3.5:9b`.

Les menus de propositions se pilotent aussi au clavier : flèches haut et bas pour se déplacer,
Entrée pour choisir, Échap pour fermer.

Les versions de chaque modèle sont présentées en **deux groupes séparés**, décrits ci-dessous :
« Sur votre serveur » (locales) et « Cloud · exécutées sur ollama.com ». Les modèles installés, et
la liste « Modèle d'IA » des réglages, sont séparés de la même façon. Une barre de progression suit
chaque installation, et un modèle installé se supprime avec l'icône de corbeille.

Choisissez un modèle de **texte** (conversation) : les modèles audio, vocaux ou d'image ne
conviennent pas. Les modèles propriétaires accessibles uniquement par API (Claude, GPT…) ne sont
pas dans la bibliothèque Ollama et ne peuvent pas être installés.

### Modèles locaux (« Sur votre serveur »)

- Exécutés sur votre serveur : **rien ne sort de la machine**.
- Toutes les tailles sont proposées, avec leur poids de téléchargement. Pilou prévient, sans l'interdire, avant d'installer un modèle qui dépasse l'espace disque libre ou la mémoire du serveur.
- Repères :

  | Taille du modèle | Poids | Matériel conseillé |
  |---|---|---|
  | Jusqu'à ~9b | 2 à 7 Go | 16 Go de mémoire, processeur seul |
  | 14b à 32b | 9 à 20 Go | 32 Go de mémoire et plus ; lent sans carte graphique |
  | 70b et plus | 40 Go et plus | Carte graphique avec beaucoup de mémoire vidéo |

- Pour les grands modèles locaux, augmentez `DUREE_IA_S` et `DUREE_MAX_S` (voir « Configuration »), et mettez `OLLAMA_MAX_LOADED_MODELS=1` dans le service `ollama`.

En ligne de commande :

```bash
docker compose exec ollama ollama list                 # modèles installés
docker compose exec ollama ollama pull qwen3.5:9b      # installer
docker compose exec ollama ollama rm qwen3.5:9b        # supprimer
```

### Modèles cloud (« Cloud · ollama.com »)

- Exécutés sur les **serveurs d'ollama.com**, quelle que soit leur taille, même sur une petite machine.
- **Le contenu des rapports et des questions est envoyé à ollama.com.** À réserver aux documents publics ou non sensibles.
- Un compte ollama.com connecté à Ollama est nécessaire. La commande suivante affiche une adresse à ouvrir dans le navigateur pour autoriser le serveur ; l'autorisation est conservée dans le volume d'Ollama :

  ```bash
  docker compose exec ollama ollama signin
  ```

- Dans l'interface, ces modèles portent la mention « Cloud ». Une confirmation est demandée avant leur installation, et le choix d'un modèle cloud est signalé sous la liste « Modèle d'IA ».

## Utilisation

### Dans l'interface

1. Cliquez sur **Nouvelle analyse**, puis déposez le rapport annuel au format PDF (50 Mo au maximum).
2. Le cas échéant, ajoutez une demande (« Analyse la solvabilité de ce rapport ») et envoyez.
3. Suivez la barre de progression. Le rapport (PNG, PDF et Excel) s'affiche dans la discussion, avec un aperçu agrandissable.
4. Poursuivez la discussion :
   - « Pourquoi le ROE a-t-il baissé ? » : Pilou répond à partir des chiffres calculés ;
   - « Refais le rapport en style Nuit », « Le cours actuel est de 72 € » : Pilou relance l'analyse avec ces paramètres ;
   - une demande ambiguë : Pilou pose une question pour la préciser.
5. **Réglages de la discussion** (en bas du panneau de gauche) : modèle d'IA (local ou cloud), style du rapport et couleurs de l'entreprise. Ils sont propres à chaque discussion. Modifiés pendant un traitement, ils s'appliquent à l'analyse en cours : le modèle dès la prochaine étape d'IA, le style et les couleurs à la mise en page.

Chaque nouveau fichier joint repart en détection automatique des couleurs : le logo est cherché
en ligne, à défaut les couleurs sont lues dans le PDF.

### En ligne de commande

```bash
docker compose exec app python agent.py Coca.pdf                    # menu de choix du style
docker compose exec app python agent.py Coca.pdf --modele nuit      # style imposé
docker compose exec -e MODELE=qwen3.5:9b app python agent.py Coca.pdf --modele editorial
docker compose exec app python R_model.py                           # rapports d'exemple des styles
```

Le PDF doit se trouver dans le dossier du projet. Les fichiers produits y sont écrits.

## Note de crédit (point de vue d'une banque prêteuse)

À chaque analyse, Pilou établit une note de crédit en deux parties, livrée en PDF
(`note_credit_<société>.pdf`), dans la feuille « Note de crédit » du fichier Excel et, en
résumé, dans sa réponse.

**1. Ce qu'il faut savoir avant d'évaluer le risque**
- **Profil de l'emprunteur** : société et identification, nature (banque ou société non financière), période, devise, cours de bourse, document source.
- **Chiffres clés et leur évolution** : chiffre d'affaires, EBITDA, résultats, charges financières, dette, trésorerie, dette nette, capitaux propres, bilan, liquidité, flux de trésorerie, investissements, dividendes.
- **Lecture pour le banquier** : taille, endettement, capacité bénéficiaire, flux de trésorerie, dividendes versés, tendance.
- **Qualité de l'information** : extraction automatique, contrôles, postes non trouvés, document infra-annuel.
- **À obtenir et vérifier avant toute décision** : échéancier de la dette et lignes disponibles, covenants, sûretés et rang, hors bilan et litiges, opinion des commissaires aux comptes, concentration et expositions, notation et historique de paiement, connaissance client réglementaire (et, pour une banque, ratios prudentiels et prêts non performants).

**2. Risque de crédit**
- **Sociétés non financières** : dette nette / EBITDA, couverture des intérêts, dette / capitaux propres, liquidité générale, flux de trésorerie disponible / dette, autonomie financière, marge nette, évolution du chiffre d'affaires et exercices en perte.
- **Banques** : levier comptable, rentabilité des actifs, coefficient d'exploitation, coût du risque et tendances (analyse simplifiée, sans les ratios réglementaires).
- **Résultat** : chaque indicateur est apprécié de « Solide » à « Critique », avec un niveau de risque, un score sur 100, un équivalent de notation indicatif (de « A ou mieux » à « B ou moins »), les principaux risques et les points forts.

La note est gardée dans la mémoire de la discussion : on peut demander par exemple « Que faut-il
savoir avant de lui prêter ? » ou « Pourquoi le risque est-il élevé ? ».

Cette note est indicative et fondée uniquement sur les comptes publiés. Elle ne constitue ni une
notation de crédit ni une recommandation de prêt.

## Commandes utiles

```bash
docker compose ps                        # état des services
docker compose logs -f app               # journal du serveur, des analyses et des installations de modèles
docker compose logs -f ollama            # journal d'Ollama
docker compose restart app               # après une modification de server.py
./demarrer.sh --rapide                   # après une modification de l'interface (compilée dans Docker)
docker compose down                      # tout arrêter
docker system df                         # espace occupé par Docker
```

`agent.py`, `R_model.py` et `couleurs_marque.py` sont relus à chaque analyse : leurs modifications
s'appliquent sans redémarrage. Une modification de `server.py` demande `docker compose restart app`.

## Configuration

Les réglages se font dans `docker-compose.yml` (bloc `environment:` du service concerné) ou dans
le fichier `.env`.

| Variable | Service | Rôle | Défaut |
|---|---|---|---|
| `UID_HOTE` | `.env` | Identifiant de votre utilisateur (fichiers créés à votre nom), rempli par `demarrer.sh` | `1000` |
| `MODELE` | `app` | Modèle d'IA par défaut, s'il est installé (sinon le premier modèle installé) | `qwen3.5:4b` |
| `MAX_ANALYSES` | `app` | Analyses traitées en même temps | `2` |
| `CONSERVATION_HEURES` | `app` | Durée de conservation des rapports et des mémoires de discussion | `48` |
| `DUREE_MAX_S` | `app` | Durée maximale d'une analyse (à augmenter pour les grands modèles locaux, par exemple `7200`) | `1800` |
| `DUREE_IA_S` | `app` | Durée maximale d'une réponse de l'IA (à augmenter pour les grands modèles locaux, par exemple `1800`) | `300` |
| `TAILLE_MAX_MO` | `app` | Taille maximale d'un PDF | `50` |
| `VERIFICATION_EN_LIGNE` | `app` | Vérification du nom de la société sur Wikidata (`0` pour désactiver) | `1` |
| `OLLAMA_CONTEXT_LENGTH` | `ollama` | Taille du contexte des modèles d'IA | `16384` |
| `OLLAMA_NUM_PARALLEL` | `ollama` | Demandes d'IA traitées en parallèle | `2` |
| `OLLAMA_MAX_LOADED_MODELS` | `ollama` | Modèles gardés en mémoire en même temps (`1` pour les grands modèles locaux) | `2` |

En ligne de commande, les variables `COURS`, `NB_ACTIONS`, `ISIN`, `TICKER`, `ENTREPRISE`,
`ANNEE` et `COULEURS_ENTREPRISE` (par exemple `"#00915A,#1A1A1A"`) permettent d'imposer une valeur
à l'agent, par exemple : `docker compose exec -e COURS=48,2 app python agent.py rapport.pdf`.

## Données et confidentialité

- **Documents et analyses** : ils restent sur la machine, dans `travaux/<identifiant>/` (PDF, rapports, journal) et `travaux/memoires/` (mémoire et libellés appris de chaque discussion). Ils sont supprimés automatiquement après `CONSERVATION_HEURES`.
- **Historique des discussions** : il est enregistré dans le navigateur. Supprimer une discussion la retire de l'historique ; sa mémoire sur le serveur disparaît au terme de la durée de conservation.
- **Modèles d'IA** : les modèles locaux sont stockés dans le volume Docker du service `ollama` (`docker volume ls`).
- **Ce qui sort de la machine** :
  - avec un **modèle local**, rien du contenu des rapports n'est envoyé à un service d'IA extérieur ;
  - avec un **modèle cloud**, les données utiles à l'IA (chiffres extraits, questions, extraits du rapport) sont envoyées à ollama.com.

  Dans tous les cas, les seules autres requêtes vers Internet sont les recherches publiques sur Wikidata et Wikimedia Commons (nom, ISIN, logo), Nasdaq.com et Euronext (cours), la BCE (taux de change) et ollama.com (bibliothèque et téléchargement des modèles).

## Dépannage

| Problème | Solution |
|---|---|
| Les liens `localhost:…` ne s'ouvrent pas | Sur un serveur distant, transférez les ports (onglet Ports de VS Code ou tunnel SSH) |
| `services.app.depends_on must be a array` | Le bloc `depends_on` du service `app` est vide ou mal formé ; il doit contenir `ollama:` puis `condition: service_started` |
| « Aucun modèle installé » ou liste « Modèle d'IA » vide | Installez un modèle : « Réglages de la discussion › Gérer les modèles d'IA… » |
| « Ollama injoignable » dans l'interface | `docker compose logs ollama`, puis rechargez la page (`Ctrl+Maj+R`) |
| La bibliothèque des modèles reste vide | Le serveur doit pouvoir joindre ollama.com : `docker compose exec app python -c "import requests; print(requests.get('https://ollama.com/search', timeout=15).status_code)"` doit afficher `200` |
| Les propositions de modèles tardent à apparaître | La première recherche interroge ollama.com, et l'affichage des versions lit la taille de chacune ; les réponses sont ensuite gardées une heure |
| L'installation d'un modèle local échoue | Vérifiez son nom (`famille:taille`) et l'espace disque (`docker system df`) |
| Un modèle local installé ne répond pas ou est très lent | Il dépasse probablement la mémoire du serveur : choisissez une version plus petite, ou augmentez `DUREE_IA_S` |
| L'installation ou l'utilisation d'un modèle cloud échoue (« unauthorized ») | Connectez Ollama à votre compte : `docker compose exec ollama ollama signin` |
| Une fonction de l'interface renvoie « Le serveur ne répond pas » après une mise à jour | Redémarrez le serveur : `docker compose restart app` |
| `demarrer.sh` signale des fichiers manquants | Créez les fichiers listés avant de relancer |
| `Command 'python' not found` | L'environnement Python est dans le conteneur : utilisez `docker compose exec app python …` |
| L'interface ne reflète pas une modification | `./demarrer.sh --rapide`, puis `Ctrl+Maj+R` |
| Une analyse échoue | Le message d'erreur reprend la fin du journal ; le journal complet est dans `travaux/<identifiant>/journal.txt` |
| `requirements.lock` refusé | `demarrer.sh` le met de côté automatiquement ; regénérez-le une fois la plateforme démarrée : `docker compose exec -T app pip freeze > requirements.lock` |
| Manque de place disque | Supprimez des modèles locaux inutilisés, puis `docker system prune` (images et cache ; les volumes sont conservés) ; sur Azure, agrandissez le disque de la VM |
| Azure : `AllocationFailed` au démarrage de la VM | Réessayez plus tard, ou changez de taille de VM : `az vm resize -g <groupe> -n <vm> --size Standard_D4as_v5` |

## Avertissements

- **Chiffres à vérifier** : les chiffres sont extraits automatiquement, et les points clés sont rédigés par une IA. Vérifiez-les avant toute utilisation.
- **Pas de conseil** : les rapports produits ne constituent pas un conseil en investissement.
- **Modèles cloud** : ils envoient des données à ollama.com. Ne les utilisez pas pour des documents confidentiels.
- **Accès non protégé** : la plateforme n'a pas d'authentification. Sur un serveur, gardez les ports limités à `127.0.0.1` et passez par un tunnel SSH.
