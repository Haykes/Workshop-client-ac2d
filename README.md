# Bulletins d’essai

Cet atelier relie une interface Next.js à une API Symfony pour renseigner et consulter des bulletins d’essai.

## Ce que j’ai appris

J’ai appris à suivre une session entre le navigateur et l’API, du renouvellement de son identifiant à la connexion jusqu’à son invalidation à la déconnexion.

## Suivre une connexion

Le [contrôleur Symfony](backend/src/Controller/AuthController.php) gère la session. Côté Next.js, [useAuth](frontend/src/interfaces/hooks/useAuth.ts) s’occupe de la connexion et [useReports](frontend/src/interfaces/hooks/useReports.ts) de la consultation des bulletins.

## Démarrage local

Avec Docker Compose, copier `backend/.env.example` dans `backend/.env`. Renseigner `APP_SECRET` et `POSTGRES_PASSWORD` avec deux valeurs hexadécimales aléatoires distinctes. Utiliser une base de développement vide.

```sh
docker compose --env-file backend/.env up -d --build
docker compose --env-file backend/.env exec backend-php composer install
docker compose --env-file backend/.env exec backend-php php bin/console doctrine:migrations:migrate
docker compose --env-file backend/.env exec backend-php php bin/console app:import-excel public/Import/import_file.xlsx
```

L’interface est accessible sur [localhost:3000](http://localhost:3000) et l’API sur [localhost:8075/api](http://localhost:8075/api). Les ports se règlent avec `FRONTEND_PORT` et `BACKEND_PORT`. Le [classeur d’exemple](backend/public/Import/import_file.xlsx) est fictif. Garder les fichiers réels hors du dossier public.

Pour travailler seulement sur le client, définir `NEXT_PUBLIC_API_URL` dans `frontend/.env.local`, puis lancer `npm ci` et `npm run dev` dans `frontend/`. Pour utiliser la [configuration Docker du client seul](frontend/docker-compose.yml), copier d’abord `frontend/.env.docker.example` dans `frontend/.env.docker`.

Atelier de formation à MyDigitalSchool. [Documentation du serveur](backend/readme.md).

Après les migrations, créer le premier compte avec `docker compose --env-file backend/.env exec backend-php php bin/console app:create-admin`. Le terminal masque la saisie du mot de passe. Aucun compte partagé n’est créé. Sur une base existante, remplacer les accès de démonstration avant toute réutilisation.

Les champs et les bulletins exigent une session de technicien ou d’administrateur. La liste des utilisateurs est réservée aux administrateurs. Si le port de l’interface change, adapter aussi `CORS_ALLOW_ORIGIN` dans `backend/.env`.
