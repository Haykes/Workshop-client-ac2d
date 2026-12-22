# Des colonnes Excel aux champs d’un bulletin

Ce dossier rassemble la partie serveur de l’atelier sur les bulletins d’essai. Une commande Symfony lit un classeur Excel et prépare les choix du formulaire.

## Ce que j’ai appris

J’ai appris à transformer les en-têtes en champs et à rattacher chaque option au bon champ, même quand deux colonnes contiennent le même libellé.

## Lire le code

La [commande d’import](src/Command/ImportExcelCommand.php) appelle [ExcelImporterService](src/Service/ExcelImporterService.php). Le service lit la première ligne de la feuille active, puis ignore les cellules vides. [FieldProvider](src/State/FieldProvider.php) transforme les entités Doctrine en ressources API Platform.

Le [classeur fictif](public/Import/import_file.xlsx) contient quatre colonnes et trois choix par colonne. Dans une base vide, l’import doit créer quatre champs et douze options. Le répertoire `public/` est accessible depuis le navigateur. Conserver les fichiers réels ailleurs.

## Essai local du serveur seul

Pour lancer uniquement le serveur depuis `backend/`, utiliser Docker Compose et Make. `make install` exécute aussi les migrations et importe le classeur. Pour lancer le client et le serveur ensemble, suivre le [guide à la racine](../README.md). Copier `.env.example` dans `.env` et remplir `APP_SECRET` et `POSTGRES_PASSWORD` avec deux valeurs hexadécimales aléatoires distinctes. Partir d’une base de développement vide.

```sh
make install
```

Consulter [l’API locale](http://localhost:8075/api). Le Makefile propose également `make phpunit`, `make coverage` et `make phpstan`.

Projet réalisé dans le cadre du Workshop Client de MyDigitalSchool. Tous droits réservés.

Pour le serveur seul, créer un compte après les migrations avec `docker compose exec php php bin/console app:create-admin`. La saisie du mot de passe reste masquée.
