# Guide de setup du projet étudiant

Ce guide décrit la préparation sous Windows avec PowerShell, la création du
dépôt étudiant et l'installation des dépendances Python. Les commandes Git
partent du dossier parent qui contient `campusdata-starter` et
`campusdata-etudiant`.

## 1. Installer Python 3.12

Dans PowerShell, installer Python avec WinGet :

```powershell
winget install --exact --id Python.Python.3.12
```

Si WinGet demande d'accepter les conditions de la source Microsoft Store,
les lire avant de répondre. Ouvrir un nouveau terminal, puis vérifier que
Python 3.12 est disponible :

```powershell
py -0p
py -3.12 --version
```

## 2. Créer le dépôt étudiant sur GitHub

1. Créer un dépôt séparé du kit `campusdata-starter` (par exemple
   `campusdata-etudiant`) et choisir la visibilité demandée par le cours
   (le dépôt créé pour ce projet est privé).
2. Pour un dépôt vide, ne pas demander à GitHub de créer un README, un
   `.gitignore` ou une licence : ces fichiers viennent du kit.
3. Depuis GitHub, copier l'URL HTTPS du dépôt. Dans PowerShell, se placer
   dans le dossier parent du kit et cloner le dépôt :

```powershell
Set-Location "C:\chemin\vers\PROJECT"
git clone "COLLER_ICI_L_URL_HTTPS_DU_DEPOT"
```

Remplacer le texte entre guillemets par l'URL HTTPS copiée. Le dossier cloné
doit être à côté de `campusdata-starter`.

## 3. Copier le kit sans l'environnement local ni les secrets

Depuis le dossier parent, copier les fichiers du kit dans le dépôt cloné :

```powershell
robocopy ".\campusdata-starter" ".\campusdata-etudiant" /E /XD ".venv" ".git" /XF ".env" ".env.*" "cloud.env"
```

La commande exclut l'environnement virtuel, le dossier Git et les fichiers
d'environnement. `robocopy` peut retourner un code de sortie compris entre
0 et 7 même si la copie s'est déroulée normalement ; un code de 8 ou plus
signale une erreur de copie.

La règle `.env.*` exclut aussi le modèle `.env.example`. Si ce modèle existe
dans le kit, le copier séparément :

```powershell
if (Test-Path ".\campusdata-starter\.env.example") {
    Copy-Item ".\campusdata-starter\.env.example" ".\campusdata-etudiant\.env.example"
}
```

Le `.env.example` doit contenir uniquement des valeurs fictives ou des
placeholders. Ne pas copier ni versionner `.env`, `cloud.env`, des mots de
passe réels, des jetons ou des clés privées.

## 4. Créer le venv dans le dépôt étudiant

Créer l'environnement virtuel à la racine de `campusdata-etudiant`, et non
dans `campusdata-starter`. L'environnement est local à la machine et ne doit
pas être copié dans Git :

```powershell
Set-Location ".\campusdata-etudiant"
py -3.12 -m venv .venv
```

PowerShell peut bloquer l'activation des scripts. Autoriser l'activation
pour le terminal courant uniquement, puis activer le venv :

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

Cette politique ne persiste pas après la fermeture du terminal. Si
l'activation reste bloquée, utiliser directement l'interpréteur du venv :

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r api/requirements-dev.lock
.\.venv\Scripts\python.exe -m pip check
```

## 5. Installer et vérifier les dépendances

Avec le venv activé, vérifier Python et installer le lock de développement :

```powershell
python --version
python -c "import sys; print(sys.executable)"
python -m pip install -r api/requirements-dev.lock
python -m pip check
```

`python --version` doit afficher Python 3.12.x et le chemin de
`sys.executable` doit pointer vers `campusdata-etudiant\.venv`. Le lock de
développement inclut les dépendances runtime, les outils de test et Ruff.
`pip check` vérifie les incompatibilités entre dépendances ; il ne remplace
pas l'exécution des tests.

Pour vérifier si un paquet particulier est installé dans l'interpréteur actif :

```powershell
python -m pip show fastapi
```

Cette commande affiche la version installée, mais ne garantit pas qu'elle
correspond au lock. Pour vérifier le lock sans installer ni modifier de
paquets, utiliser :

```powershell
python -m pip install --dry-run --no-deps -r api/requirements-dev.lock
```

La mise à jour de pip est facultative. Si elle est souhaitée, l'effectuer avec
le venv activé :

```powershell
python -m pip install --upgrade pip
```

Elle ne change pas les versions des dépendances déclarées dans les locks.

## 6. Configurer `.env` et démarrer PostgreSQL et l'API

Depuis la racine de `campusdata-etudiant`, créer `.env` à partir du modèle
uniquement s'il n'existe pas déjà :

```powershell
if (-not (Test-Path .\.env)) { Copy-Item .\.env.example .\.env }
```

Générer un mot de passe aléatoire et le copier dans le presse-papiers sans
l'afficher dans le terminal :

```powershell
$bytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$secret = -join ($bytes | ForEach-Object { $_.ToString("x2") })
$rng.Dispose()
Set-Clipboard -Value $secret
Remove-Variable secret, bytes, rng
```

Ouvrir `.env` et remplacer les deux occurrences de `CHANGE_ME` par ce mot de
passe, puis enregistrer. Ne pas partager le contenu de `.env`. Conserver
`DATABASE_URL` avec l'hôte `db` et le port `5432` dans ce fichier : il sert à
Compose. Le `.gitignore` exclut `.env`; vérifier avec :

```powershell
git check-ignore .env
```

Vérifier que Docker Desktop est lancé, puis démarrer uniquement la base de
données de développement :

```powershell
docker compose --env-file .\.env -f .\compose.dev.yaml up -d db
docker compose --env-file .\.env -f .\compose.dev.yaml ps
```

Le résultat attendu est un service `db` `Up (healthy)` et le port
`127.0.0.1:5433` relié au port PostgreSQL `5432` du conteneur.

Pour lancer l'API sur le poste, utiliser un DSN qui pointe vers
`127.0.0.1:5433`. Dans le terminal qui servira à lancer Uvicorn, se placer à
la racine du dépôt et activer le venv. Si c'est un nouveau terminal, la
politique `Process` peut devoir être réappliquée :

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
python --version
python -c "import sys; print(sys.executable)"
```

Vérifier que Python affiche `3.12.x` et que son chemin contient
`campusdata-etudiant\.venv`. Toujours depuis la racine du dépôt, charger le
mot de passe depuis `.env` sans l'afficher, puis se placer dans `api/` avant
de démarrer Uvicorn :

```powershell
$passwordLine = Get-Content .\.env | Where-Object { $_ -match '^POSTGRES_PASSWORD=' } | Select-Object -First 1
if (-not $passwordLine) { throw "POSTGRES_PASSWORD absent de .env" }
$password = $passwordLine -replace '^POSTGRES_PASSWORD=', ''
$env:DATABASE_URL = "postgresql+psycopg://campus:$password@127.0.0.1:5433/campus"
Remove-Variable password, passwordLine
Set-Location .\api
python -m uvicorn app.main:app --reload
```

Le terminal doit maintenant se trouver dans
`campusdata-etudiant\api`. Ce changement de dossier est nécessaire : le
paquet `app` se trouve dans `api\app`. Si Uvicorn est lancé depuis la racine
du dépôt, l'erreur `No module named 'app'` apparaît.

Laisser ce terminal ouvert. Dans un second terminal, vérifier les sondes :

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
Invoke-RestMethod http://127.0.0.1:8000/api/version
```

La réponse attendue est `ok` pour la liveness, `ready` pour la readiness et
`dev` pour la version locale. La readiness vérifie une connexion PostgreSQL
avec `SELECT 1`; elle ne valide pas encore les tables métier. Le starter ne
fournit que ces routes de santé et de version.

Pour arrêter l'API, utiliser `Ctrl+C` dans son terminal. Pour arrêter la base
sans supprimer ses données, depuis la racine du dépôt :

```powershell
docker compose --env-file .\.env -f .\compose.dev.yaml stop db
```

Ne pas ajouter `--volumes` à une commande de nettoyage si les données locales
doivent être conservées.

## 7. Vérifier, committer et pousser le dépôt

Se placer dans le dossier parent qui contient `campusdata-etudiant` avant les
commandes Git ci-dessous :

```powershell
Set-Location "C:\chemin\vers\PROJECT"
git -C .\campusdata-etudiant status --short --branch
```

Avant le premier commit, vérifier que les secrets ne sont pas inclus et que
`.env.example` ne contient que des placeholders. Le `.gitignore` du kit
exclut `.venv/`, `.env`, `.env.*` (sauf `.env.example`) et `cloud.env`.

Ajouter les fichiers, puis vérifier ce qui sera commité :

```powershell
git -C .\campusdata-etudiant add .
git -C .\campusdata-etudiant status --short
git -C .\campusdata-etudiant diff --cached --check
git -C .\campusdata-etudiant diff --cached --stat
```

Si la liste est attendue et qu'aucun secret ou fichier local n'est indexé,
créer le commit initial et le pousser :

```powershell
git -C .\campusdata-etudiant commit -m "Initialise le dépôt étudiant"
git -C .\campusdata-etudiant push -u origin main
git -C .\campusdata-etudiant status --short --branch
```

Après le push, le statut attendu est `## main...origin/main` sans fichier
modifié. Un `M` devant un chemin indique une modification locale non commitée :
`git push` ne l'envoie pas. Examiner le changement avec `git diff -- chemin`,
puis l'ajouter, le vérifier, le committer et le pousser s'il doit être partagé.

## 8. Essayer les routes à la main avec PowerShell

Ces commandes remplacent l'exemple Bash `curl`/`jq` du support. Garder le
terminal 1 avec l'API en marche et exécuter les commandes suivantes une par
une dans le terminal 2. Elles supposent que l'API locale est disponible sur
`http://127.0.0.1:8000`, que PostgreSQL est démarré, et que les tables ont été
créées avec `python -m app.init_db`.

Depuis la racine du dépôt étudiant, définir l'adresse de l'API :

```powershell
Set-Location "C:\chemin\vers\campusdata-etudiant"
$API_URL = "http://127.0.0.1:8000"
```

### Créer un jeu

Le nom inclut une date et une heure afin de pouvoir rejouer l'exemple sans
réutiliser un nom déjà pris. Il est écrit sans accent pour éviter une
différence d'encodage du terminal. Convertir explicitement le JSON en octets
UTF-8 évite l'erreur de décodage du corps HTTP :

```powershell
$datasetName = "Batiment A $(Get-Date -Format 'yyyyMMdd-HHmmss')"
$createJson = @{ name = $datasetName } | ConvertTo-Json -Compress
$createBody = [System.Text.Encoding]::UTF8.GetBytes($createJson)
$dataset = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets" -ContentType "application/json; charset=utf-8" -Body $createBody
$DATASET_ID = $dataset.id
"Jeu : $DATASET_ID"
```

La réponse attendue contient un UUID après `Jeu :`. Si la requête échoue,
PowerShell affiche l'erreur HTTP; ne continuez pas avec un identifiant vide.

### Déposer le CSV et lire le statut

Exécuter depuis la racine, où se trouve le dossier `data` :

```powershell
$ingestion = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets/$DATASET_ID/ingestions?filename=mesures-salles-2026-10-05.csv" -ContentType "text/csv" -InFile ".\data\mesures-salles-2026-10-05.csv"
$INGESTION_ID = $ingestion.id
"Dépôt : $INGESTION_ID"
```

Lire ensuite le statut du dépôt :

```powershell
$resultat = Invoke-RestMethod -Method Get -Uri "$API_URL/api/ingestions/$INGESTION_ID"
$resultat.status
```

Le statut initial attendu est `pending` : l'API a reçu le fichier, mais le
worker ne l'a pas encore traité. Le corps CSV doit respecter la limite de
taille configurée par l'API.

### Essayer les trois fichiers CSV

Chaque fichier est déposé dans son propre jeu de données. Pour pouvoir
redéposer ensuite le fichier de référence dans le même jeu, la boucle
mémorise son identifiant dans `$DATASET_ID`. Exécuter depuis la racine du
dépôt, dans le même terminal que celui où `$API_URL` est défini :

```powershell
$files = @(
    "mesures-avec-erreurs.csv",
    "en-tete-invalide.csv",
    "mesures-salles-2026-10-05.csv"
)

foreach ($file in $files) {
    $name = "Essai $file $(Get-Random)"
    $json = @{ name = $name } | ConvertTo-Json -Compress
    $body = [System.Text.Encoding]::UTF8.GetBytes($json)
    $newDataset = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets" -ContentType "application/json; charset=utf-8" -Body $body

    if ($file -eq "mesures-salles-2026-10-05.csv") {
        $DATASET_ID = $newDataset.id
    }

    $ingestion = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets/$($newDataset.id)/ingestions?filename=$file" -ContentType "text/csv" -InFile ".\data\$file"
    "{0} : {1}" -f $ingestion.filename, $ingestion.status
}
"Jeu de référence : $DATASET_ID"
```

Les trois dépôts devraient d'abord afficher `pending`; le worker les traitera
ensuite. La variable `$DATASET_ID` correspond au jeu qui contient le fichier
de référence, pas à un identifiant supposé ou à l'un des autres jeux.

### Déposer une deuxième fois le fichier de référence

Cette étape réutilise le jeu de référence créé par la boucle ci-dessus. Il
faut rester dans le même terminal afin de conserver `$DATASET_ID` :

```powershell
$second = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets/$DATASET_ID/ingestions?filename=deuxieme.csv" -ContentType "text/csv" -InFile ".\data\mesures-salles-2026-10-05.csv"
$second.status
```

La réponse attendue est initialement `pending`. Si ce terminal a été fermé,
les variables PowerShell ont été perdues : recréer le jeu de référence et
réexécuter la boucle, ou restaurer `$DATASET_ID` avec l'UUID du jeu existant.

### Consulter le résultat du traitement

Les variables `$API_URL`, `$DATASET_ID` et `$INGESTION_ID` doivent toujours
être définies dans ce terminal. Si vous ouvrez un nouveau terminal, redéfinir
`$API_URL` et recopier les UUID affichés lors de la création du jeu et du
dépôt. Une fois le worker passé, lire le statut et les compteurs :

```powershell
$ingestion = Invoke-RestMethod -Uri "$API_URL/api/ingestions/$INGESTION_ID"
$ingestion | Select-Object status, rows_accepted, rows_rejected, rows_duplicate | ConvertTo-Json -Compress
```

Le résultat est un objet JSON compact contenant le statut et les nombres de
lignes acceptées, rejetées et comptées comme doublons.

Vérifier ensuite le nombre total de mesures enregistrées pour le jeu :

```powershell
$dataset = Invoke-RestMethod -Uri "$API_URL/api/datasets/$DATASET_ID"
$dataset.measurement_count
```

Le nombre affiché doit correspondre aux mesures enregistrées pour ce jeu.
Si le dépôt est encore `pending`, le worker n'a peut-être pas fini : attendre
un instant puis relire l'ingestion et le nombre de mesures.

### Consulter les indicateurs et la liste des dépôts

Après que le worker a traité le fichier de référence, afficher les indicateurs
de la salle `A101` :

```powershell
$stats = Invoke-RestMethod -Uri "$API_URL/api/datasets/$DATASET_ID/stats?room=A101"
$stats.rooms[0] | Select-Object measurements, co2_avg, co2_min, co2_max | ConvertTo-Json -Compress
```

Lister ensuite les dépôts du jeu et leurs statuts :

```powershell
$ingestions = Invoke-RestMethod -Uri "$API_URL/api/datasets/$DATASET_ID/ingestions"
$ingestions | ForEach-Object { "{0} {1}" -f $_.filename, $_.status }
```

### Vérifier la relance et une période invalide

La relance d'un dépôt déjà `succeeded` doit être refusée avec le code `409`.
La période où `from` est après `to` doit produire `422`. `curl.exe` permet
d'afficher ces codes sans que PowerShell interrompe la séquence sur l'erreur :

```powershell
curl.exe -sS -o NUL -w "relance d'un depot succeeded : %{http_code}`n" -X POST "$API_URL/api/ingestions/$INGESTION_ID/retry"
curl.exe -sS -o NUL -w "periode inversee : %{http_code}`n" "$API_URL/api/datasets/$DATASET_ID/stats?from=2026-10-06T00:00:00Z&to=2026-10-05T00:00:00Z"
```

Vérifier que `$INGESTION_ID` désigne bien une ingestion dont le statut est
`succeeded`; sinon, la relance peut être acceptée ou produire un autre résultat.

### Vérifier les réponses d'erreur

`curl.exe` affiche uniquement le code HTTP, sans nécessiter `jq`. La première
commande réutilise le JSON du jeu créé et doit obtenir `409` (nom déjà pris).
Les deux autres doivent obtenir `415` (type non accepté) et `422` (corps vide).

```powershell
curl.exe -sS -o NUL -w "nom déjà pris : %{http_code}`n" -X POST "$API_URL/api/datasets" -H "Content-Type: application/json" --data-raw $createJson
curl.exe -sS -o NUL -w "type JSON : %{http_code}`n" -X POST "$API_URL/api/datasets/$DATASET_ID/ingestions?filename=a.csv" -H "Content-Type: application/json" --data "{}"
curl.exe -sS -o NUL -w "corps vide : %{http_code}`n" -X POST "$API_URL/api/datasets/$DATASET_ID/ingestions?filename=a.csv" -H "Content-Type: text/csv" --data-binary ""
```

## 9. Construire et inspecter l'image Docker de l'API

Exécuter ces commandes PowerShell depuis la racine du dépôt étudiant. Elles
construisent l'image décrite par `api/Dockerfile`, en étiquetant la version
avec l'identifiant du commit actuellement checkouté :

```powershell
$APP_VERSION = git rev-parse HEAD
docker build --build-arg "APP_VERSION=$APP_VERSION" -t campus-api:local .\api
```

`git rev-parse HEAD` renvoie le hash du commit courant. La variable
`APP_VERSION` le transmet au Dockerfile, qui l'écrit dans `app/VERSION` pour
que l'API puisse l'exposer via `/api/version`. Les changements non commités
ne sont pas identifiés par ce hash; pour une version traçable, vérifier
`git status` et committer les changements avant le build.

Le dernier argument `.\api` est le contexte de build : Docker y cherche le
Dockerfile et les fichiers référencés par ses commandes `COPY`. L'option
`-t campus-api:local` donne à l'image le nom `campus-api` et l'étiquette
`local`.

Vérifier l'utilisateur configuré dans l'image et sa taille affichée par Docker :

```powershell
docker run --rm --entrypoint id campus-api:local
docker image ls campus-api:local
```

`docker run` crée un conteneur temporaire, remplace le démarrage Uvicorn par
la commande Linux `id`, affiche l'identité de l'utilisateur puis supprime le
conteneur grâce à `--rm`. L'image reste disponible. La liste affiche son
identifiant, son étiquette et sa taille locale estimée; des couches partagées
avec d'autres images peuvent rendre l'espace réellement ajouté différent.

## 10. Passer de Compose de développement à la pile Docker

Exécuter les commandes PowerShell suivantes depuis la racine du dépôt étudiant.
Elles arrêtent d'abord `compose.dev.yaml` sans supprimer son volume, chargent
les variables Compose nécessaires sans afficher le contenu de `.env`, puis
construisent les images de `compose.yaml` et démarrent sa base de données.

Arrêter la pile de développement sans `-v` afin de conserver ses volumes :

```powershell
docker compose -f .\compose.dev.yaml down
```

Charger la version Git et l'adresse DB pour la pile Docker. Dans `.env`,
`DATABASE_URL` doit utiliser le nom de service `db` et le port `5432` (et non
`127.0.0.1:5433`, qui sert à l'API lancée directement sur le poste) :

```powershell
$APP_VERSION = (git rev-parse HEAD).Trim()
$databaseUrlLine = Get-Content .\.env | Where-Object { $_ -match '^DATABASE_URL=' } | Select-Object -First 1
if (-not $databaseUrlLine) { throw "DATABASE_URL absent de .env" }
$env:DATABASE_URL = $databaseUrlLine.Substring("DATABASE_URL=".Length)
Remove-Variable databaseUrlLine
if ($env:DATABASE_URL -notmatch '@db:5432/') { throw "Pour Compose, DATABASE_URL doit cibler db:5432" }
```

Construire les images définies dans `compose.yaml`, démarrer uniquement la
base, puis contrôler son état :

```powershell
docker compose build
docker compose up -d db
docker compose ps
```

`docker compose build` construit les images API et Web, en transmettant
`APP_VERSION` au build de l'API. `docker compose up -d db` démarre uniquement
PostgreSQL en arrière-plan; attendre que son état soit `healthy` avant de
continuer. Ces commandes utilisent `compose.yaml` par défaut, pas
`compose.dev.yaml`.

La pile de développement et la pile complète ont des volumes de base
distincts. Le volume conservé par `down` n'est pas transféré à l'autre pile.
Ne pas ajouter `-v` à `down` si les données de développement doivent rester.

### Tâche 6 — Prouver la persistance

Après avoir initialisé le schéma et démarré toute la pile Compose, créer un
jeu témoin et déposer le fichier de référence depuis la racine du dépôt
étudiant. Le cmdlet adapté à la création du témoin est `Invoke-RestMethod`.
Le nom horodaté permet de rejouer le scénario :

```powershell
New-Item -ItemType Directory -Force -Path .\proofs | Out-Null
$env:CAMPUS_URL = "http://127.0.0.1:8080"
$proof = ".\proofs\s3-persistance.txt"

$datasetName = "Témoin S3 $(Get-Date -Format 'yyyyMMdd-HHmmss')"
$createJson = @{ name = $datasetName } | ConvertTo-Json -Compress
$createBody = [System.Text.Encoding]::UTF8.GetBytes($createJson)
$dataset = Invoke-RestMethod -Method Post -Uri "$env:CAMPUS_URL/api/datasets" -ContentType "application/json; charset=utf-8" -Body $createBody
$DATASET_ID = $dataset.id
if (-not $DATASET_ID) { throw "La création du jeu témoin n'a retourné aucun identifiant." }

$ingestion = Invoke-RestMethod -Method Post -Uri "$env:CAMPUS_URL/api/datasets/$DATASET_ID/ingestions?filename=ref.csv" -ContentType "text/csv" -InFile ".\data\mesures-salles-2026-10-05.csv"
$INGESTION_ID = $ingestion.id
if (-not $INGESTION_ID) { throw "Le dépôt du fichier témoin n'a retourné aucun identifiant." }

$ingestion = Invoke-RestMethod -Uri "$env:CAMPUS_URL/api/ingestions/$INGESTION_ID"
$deadline = (Get-Date).AddSeconds(60)
while ($ingestion.status -ne "succeeded" -and $ingestion.status -ne "failed" -and (Get-Date) -lt $deadline) {
  Start-Sleep -Seconds 2
  $ingestion = Invoke-RestMethod -Uri "$env:CAMPUS_URL/api/ingestions/$INGESTION_ID"
}
if ($ingestion.status -ne "succeeded") { throw "L'ingestion du témoin n'a pas réussi (statut : $($ingestion.status))." }

"== AVANT" | Tee-Object -FilePath $proof
Invoke-RestMethod -Uri "$env:CAMPUS_URL/api/datasets/$DATASET_ID" |
  Select-Object id, measurement_count |
  ConvertTo-Json -Compress |
  Tee-Object -FilePath $proof -Append
```

Recréer les conteneurs PostgreSQL et API sans supprimer le volume nommé
`pgdata`, puis vérifier avec `docker compose ps` que la base et l'API sont
`healthy` :

```powershell
docker compose up -d --force-recreate db api
docker compose ps
```

Relire le même jeu et ajouter la réponse au fichier. L'identifiant doit être
identique et le nombre de mesures conservées après la recréation :

```powershell
"== APRÈS" | Tee-Object -FilePath $proof -Append
Invoke-RestMethod -Uri "$env:CAMPUS_URL/api/datasets/$DATASET_ID" |
  Select-Object id, measurement_count |
  ConvertTo-Json -Compress |
  Tee-Object -FilePath $proof -Append
```

La preuve `proofs/s3-persistance.txt` doit montrer le même identifiant et le
même `measurement_count` avant et après. Ne pas exécuter `docker compose down
-v` pendant ce scénario : cela supprimerait le volume PostgreSQL et les
données à vérifier.

### Tâche 7 — Simuler une panne de base (20 min)

**But :** vérifier que l'application signale l'indisponibilité de la base et
redevient prête quand PostgreSQL revient. Exécuter depuis la racine du dépôt
étudiant, avec la pile Compose démarrée :

```powershell
docker compose stop db
curl.exe -sS -o NUL -w 'live  : %{http_code}\n' 'http://127.0.0.1:8080/health/live'
curl.exe -sS -o NUL -w 'ready : %{http_code}\n' 'http://127.0.0.1:8080/health/ready'
docker compose logs --tail=5 worker
```

Pendant la panne, `live` doit rester `200` et `ready` doit signaler une erreur
HTTP. Les logs du worker doivent montrer l'erreur de connexion à la base.
Rétablir PostgreSQL, attendre que son état soit `healthy`, puis vérifier le
retour de la readiness :

```powershell
docker compose start db
docker compose ps
curl.exe -sS -o NUL -w 'ready après reprise : %{http_code}\n' 'http://127.0.0.1:8080/health/ready'
```

Après reprise, `ready` doit retourner `200`.

### Tâche 7b — Arrêter le consommateur : Kafka garde les messages (15 min)

**But :** prouver qu'aucune mesure du flux n'est perdue quand le consommateur
s'arrête. Kafka conserve les messages pendant l'arrêt de `stream`, puis le
consommateur reprend à son dernier offset validé. Le lag représente le nombre
de messages reçus mais pas encore traités.

Exécuter depuis la racine du dépôt étudiant, avec la pile Compose démarrée et
le groupe `campus-stream` déjà créé :

```powershell
New-Item -ItemType Directory -Force -Path .\proofs | Out-Null

function Show-StreamLag {
  docker compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --group campus-stream
}

docker compose stop stream
Start-Sleep -Seconds 30

"== consommateur arrêté" | Tee-Object -FilePath .\proofs\s3-flux.txt
Show-StreamLag | Tee-Object -FilePath .\proofs\s3-flux.txt -Append

docker compose start stream
Start-Sleep -Seconds 10

"== consommateur relancé" | Tee-Object -FilePath .\proofs\s3-flux.txt -Append
Show-StreamLag | Tee-Object -FilePath .\proofs\s3-flux.txt -Append

docker compose logs --since 15s stream | Select-Object -First 8
```

Le lag doit augmenter pendant l'arrêt de `stream`, puis diminuer après son
redémarrage. Les logs affichent le rattrapage du consommateur.
