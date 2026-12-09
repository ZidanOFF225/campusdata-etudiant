# Commandes usuelles - CampusData

Aide-mémoire des commandes PowerShell à utiliser pendant le développement
local. Les exemples partent de la racine du dépôt étudiant :

```powershell
Set-Location "C:\Users\KOUADIOABRAHAM\Documents\DE1\Project Data\PROJECT\campusdata-etudiant"
```

Ne jamais afficher ni partager le contenu de `.env`. Les variables PowerShell
comme `$API_URL` et `$DATASET_ID` ne sont valables que dans le terminal où
elles ont été définies.

## 1. Activer et vérifier Python

À faire dans chaque nouveau terminal où Python est utilisé :

```powershell
Set-Location "C:\Users\KOUADIOABRAHAM\Documents\DE1\Project Data\PROJECT\campusdata-etudiant"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
python --version
python -c "import sys; print(sys.executable)"
```

Vérifier que la version est Python 3.12.x et que le chemin de l'interpréteur
contient `campusdata-etudiant\.venv`. L'activation peut être omise en lançant
directement `.\.venv\Scripts\python.exe`.

Vérifier les dépendances installées :

```powershell
python -m pip check
python -m pip show fastapi
```

## 2. Démarrer ou contrôler PostgreSQL

Docker Desktop doit être lancé. Depuis la racine du dépôt :

```powershell
docker compose --env-file .\.env -f .\compose.dev.yaml up -d db
docker compose --env-file .\.env -f .\compose.dev.yaml ps
```
Demarrage des services. Depuis la racine du dépôt :

```powershell
docker compose -f compose.dev.yaml up
docker compose -f compose.dev.yaml up -d kafka
```



Attendre l'état `Up (healthy)`. PostgreSQL est accessible depuis le poste à
`127.0.0.1:5433`. Pour afficher ses logs :

```powershell
docker compose --env-file .\.env -f .\compose.dev.yaml logs -f db
```

Quitter l'affichage des logs avec `Ctrl+C` (cela ne stoppe pas le conteneur).
Arrêter la base sans supprimer ses données :

```powershell
docker compose --env-file .\.env -f .\compose.dev.yaml stop db
```

Ne pas ajouter `--volumes` ou `-v` si les données doivent être conservées.

### Connexion depuis pgAdmin installé sur le poste

Créer un serveur avec ces valeurs :

| Champ | Valeur |
|---|---|
| Host name/address | `127.0.0.1` |
| Port | `5433` |
| Maintenance database | `campus` |
| Username | `campus` |
| Password | Valeur locale de `POSTGRES_PASSWORD` dans `.env` |

Utiliser `127.0.0.1`, pas `db` : `db` est le nom réseau utilisé par les
conteneurs Compose.

## 3. Initialiser le schéma et lancer l'API

Pour chaque terminal qui lancera l'API ou le worker, charger `DATABASE_URL`
depuis `.env` sans afficher le mot de passe. Exécuter d'abord depuis la
racine du dépôt :

```powershell
$passwordLine = Get-Content .\.env | Where-Object { $_ -match '^POSTGRES_PASSWORD=' } | Select-Object -First 1
if (-not $passwordLine) { throw "POSTGRES_PASSWORD absent de .env" }
$password = $passwordLine -replace '^POSTGRES_PASSWORD=', ''
$env:DATABASE_URL = "postgresql+psycopg://campus:$password@127.0.0.1:5433/campus"
Remove-Variable password, passwordLine
```

Dans le terminal qui servira à lancer l'API, initialiser les tables une
première fois (ou après une modification du modèle), puis démarrer Uvicorn :

```powershell
Set-Location .\api
python -m app.init_db
python -m uvicorn app.main:app --reload
```

Laisser ce terminal ouvert. L'API est disponible sur
`http://127.0.0.1:8000`. Le dossier courant doit être `api`; depuis la racine,
Python ne trouve pas `app.main`.

Pour ouvrir la documentation interactive :

```powershell
Start-Process "http://127.0.0.1:8000/docs"
```

Pour arrêter l'API, faire `Ctrl+C` dans son terminal.

## 4. Lancer le worker dans un autre terminal

Ouvrir un nouveau terminal, activer le venv, recharger `DATABASE_URL` avec
les commandes de la section 3, puis lancer depuis `api/` :

```powershell
Set-Location .\api
python -m app.worker
```

Le worker traite les ingestions en attente en boucle. Pour traiter une fois
tous les dépôts en attente puis quitter, utiliser plutôt :

```powershell
python -m app.worker --once
```

## 5. Vérifier l'API

Dans un autre terminal :

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
Invoke-RestMethod http://127.0.0.1:8000/api/version
```

Résultats attendus : `ok`, `ready` et `dev` en exécution locale. Définir
l'URL de base pour les commandes suivantes :

```powershell
$API_URL = "http://127.0.0.1:8000"
```

## 6. Créer un jeu et déposer un CSV

Ces commandes s'exécutent depuis la racine du dépôt, avec l'API lancée dans
un autre terminal. Encoder le JSON en UTF-8 évite les erreurs de décodage
dans Windows PowerShell :

```powershell
$datasetName = "Essai $(Get-Date -Format 'yyyyMMdd-HHmmss')"
$json = @{ name = $datasetName } | ConvertTo-Json -Compress
$body = [System.Text.Encoding]::UTF8.GetBytes($json)
$dataset = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets" -ContentType "application/json; charset=utf-8" -Body $body
$DATASET_ID = $dataset.id
"Jeu : $DATASET_ID"
```

Déposer un fichier CSV :

```powershell
$ingestion = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets/$DATASET_ID/ingestions?filename=mesures-salles-2026-10-05.csv" -ContentType "text/csv" -InFile ".\data\mesures-salles-2026-10-05.csv"
$INGESTION_ID = $ingestion.id
"Dépôt : $INGESTION_ID"
```

Consulter le statut et les compteurs :

```powershell
$ingestion = Invoke-RestMethod -Uri "$API_URL/api/ingestions/$INGESTION_ID"
$ingestion | Select-Object status, rows_total, rows_accepted, rows_rejected, rows_duplicate | ConvertTo-Json -Compress
```

Consulter le nombre de mesures dans le jeu :

```powershell
$dataset = Invoke-RestMethod -Uri "$API_URL/api/datasets/$DATASET_ID"
$dataset.measurement_count
```

Le statut peut être `pending` juste après le dépôt. Attendre le worker puis
relire l'ingestion. Pour redéposer le fichier de référence dans le même jeu :

```powershell
$second = Invoke-RestMethod -Method Post -Uri "$API_URL/api/datasets/$DATASET_ID/ingestions?filename=deuxieme.csv" -ContentType "text/csv" -InFile ".\data\mesures-salles-2026-10-05.csv"
$second.status
```

## 7. Lint et tests

Depuis la racine du dépôt, avec le venv activé :

```powershell
python -m ruff check api
```

Pour préparer la base isolée des tests (à faire une fois), vérifier si
`campus_test` existe et la créer si nécessaire :

```powershell
$testDbExists = docker compose --env-file .\.env -f .\compose.dev.yaml exec -T db psql -U campus -d campus -tAc "SELECT 1 FROM pg_database WHERE datname = 'campus_test'"
if ($testDbExists.Trim() -ne "1") {
    docker compose --env-file .\.env -f .\compose.dev.yaml exec -T db createdb -U campus campus_test
}
```

Les tests métier doivent toujours utiliser `campus_test`, jamais `campus`.
Sélectionner cette base dans `DATABASE_URL`, initialiser son schéma, puis
lancer pytest depuis la racine :

```powershell
$passwordLine = Get-Content .\.env | Where-Object { $_ -match '^POSTGRES_PASSWORD=' } | Select-Object -First 1
if (-not $passwordLine) { throw "POSTGRES_PASSWORD absent de .env" }
$password = $passwordLine -replace '^POSTGRES_PASSWORD=', ''
$env:DATABASE_URL = "postgresql+psycopg://campus:$password@127.0.0.1:5433/campus_test"
Remove-Variable password, passwordLine
Set-Location .\api
python -m app.init_db
Set-Location ..
python -m pytest -q
```

Après les tests, restaurer `DATABASE_URL` vers la base locale `campus` avant
de relancer l'API ou le worker dans ce terminal. Ne jamais initialiser ou
nettoyer `campus_test` sans vérifier que le DSN se termine bien par
`/campus_test`.

## 8. Git : vérifier, enregistrer et pousser

Depuis la racine du dépôt :

```powershell
git status --short --branch
git diff --check
```

Ajouter seulement les fichiers voulus, puis relire l'index avant de committer :

```powershell
git add documents/nom-du-fichier.md
git status --short
git diff --cached --check
git diff --cached --stat
git commit -m "Décris le changement"
git push
```

Ne pas ajouter `.env`, `.venv` ou des fichiers contenant des secrets. Après
le push, contrôler le statut avec `git status --short --branch`.

## 9. Dépannage rapide

| Symptôme | Vérification ou correction |
|---|---|
| `No module named 'sqlalchemy'` | Activer le venv et vérifier `python -c "import sys; print(sys.executable)"`. |
| `No module named 'app'` | Se placer dans `api/` avant `python -m uvicorn app.main:app --reload`. |
| `KeyError: 'DATABASE_URL'` | Charger `DATABASE_URL` dans le même terminal avant de démarrer l'API ou le worker. |
| pgAdmin timeout | Vérifier `docker compose ... ps`; utiliser `127.0.0.1:5433` depuis l'hôte. |
| HTTP 415 au dépôt | Envoyer le corps brut avec l'en-tête `Content-Type: text/csv`, pas JSON ni multipart. |
| HTTP 404 au dépôt | Vérifier que `$DATASET_ID` est défini et que `Invoke-RestMethod "$API_URL/api/datasets/$DATASET_ID"` renvoie le jeu. |
| `pending` persiste | Vérifier que le worker tourne, que `DATABASE_URL` est défini dans son terminal et consulter ses logs. |
