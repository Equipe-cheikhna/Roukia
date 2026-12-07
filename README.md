# Centre Roukia

Site vitrine Django en français et en arabe, avec formulaire de contact et
interface d'administration pour consulter les demandes reçues. Une page
dédiée à la Ruqya sous le nom Centre Cheikhna est disponible à `/ruqya/`.

## Lancer le site en local

Dans PowerShell, depuis ce dossier :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Ouvrir ensuite http://127.0.0.1:8000/.

Le sélecteur `FR` / `العربية` dans l’en-tête change la langue des pages et
conserve la préférence lors de la navigation.

La page interne Centre Cheikhna est accessible à
http://127.0.0.1:8000/ruqya/. Pour obtenir un lien public en `.com`, il faudra
enregistrer le domaine puis le faire pointer vers l’hébergement du site.

## Publier du contenu sans écrire de code

Connectez-vous avec un compte administrateur ou éditeur existant, puis ouvrez
http://127.0.0.1:8000/gestion/publications/. La page de connexion Django
apparaît si nécessaire. Depuis cet espace, vous pouvez créer, modifier,
dépublier ou supprimer des publications composées de texte, photos, vidéos,
audios et documents. Les fichiers acceptés sont notamment JPG, PNG, WebP, MP4,
WebM, MP3, WAV, PDF et DOCX; chaque publication peut contenir jusqu’à huit
fichiers de 100 Mo maximum chacun.

Les publications visibles par le public sont disponibles à
http://127.0.0.1:8000/publications/. En production, configurez l’hébergement
des fichiers téléversés et prévoyez leur sauvegarde avec la base de données.
Chaque publication permet aussi aux visiteurs de laisser un commentaire qui
apparaît immédiatement. Les commentaires peuvent être consultés et supprimés
depuis l’administration ou le lien « Gérer les commentaires » de l’espace
éditeur.

L’espace éditeur propose également des compteurs, une recherche par titre,
rubrique ou texte, des filtres pour les publications en ligne et les brouillons,
une pagination et un bouton pour publier ou dépublier rapidement un contenu.

## Communauté de discussion

La communauté est accessible à `/communaute/`. Les visiteurs choisissent un
pseudonyme lié au cookie de leur navigateur, puis peuvent échanger dans les
salons publics ou par messages privés. Le texte est actualisé périodiquement;
les notes vocales peuvent être enregistrées depuis un navigateur compatible ou
ajoutées depuis le téléphone. Elles peuvent être écoutées et supprimées avant
l’envoi; la taille maximale est de 15 Mo. Ce n’est pas un service d’appels
vocaux en direct.
Les fichiers vocaux privés sont conservés hors du dossier public des médias et
ne sont transmis qu’aux participants de la conversation.

L’inscription est facultative. Un compte avec nom d’utilisateur et mot de passe
conserve le profil, les messages et les conversations en base de données entre
les connexions; une session invitée peut être rattachée au compte lors de
l’inscription ou de la connexion. Un pseudonyme invité seul reste lié au
navigateur. L’adresse e-mail est facultative et aucune récupération automatique
de mot de passe n’est configurée.

Le forum public est accessible à `/communaute/forum/`. Il propose sept rubriques
en français et en arabe : Tawhid et Aqida, Fiqh, Hadith et Tafsir, Roqya Chariya,
Sira Nabawiyya, Jeunesse et éducation, Débats et échanges. Les membres peuvent
publier des sujets, répondre, modifier ou supprimer leurs propres contenus,
rechercher des discussions et consulter les profils communautaires. Les auteurs
reçoivent une notification sur le site lorsqu’une réponse est publiée.

La charte du forum demande le respect du Coran et de la Sunna, des savants, des
divergences reconnues et de la vie privée; elle interdit les insultes et les
accusations sans preuve. Les membres peuvent signaler un contenu. Le personnel
connecté peut traiter les signalements et marquer une réponse comme vérifiée
depuis `/communaute/forum/moderation/` ou depuis l’administration Django.
Une réponse modifiée perd son badge de vérification jusqu’à une nouvelle relecture.

L’interface s’adapte aux téléphones, tablettes et ordinateurs. Pour l’ouvrir
sur un téléphone Android connecté au même Wi-Fi que l’ordinateur de
développement, relever l’adresse IPv4 de l’ordinateur avec `ipconfig`, puis
lancer temporairement le serveur dans PowerShell en autorisant cette adresse :

```powershell
$env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1,192.168.1.25"
python manage.py runserver 0.0.0.0:8000
```

Remplacer `192.168.1.25` par l’adresse IPv4 réelle, puis ouvrir
`http://192.168.1.25:8000/` sur le téléphone. Les deux appareils doivent être
sur le même réseau. Cette commande ne sert qu’aux essais sur un réseau de
confiance; ne publiez pas le serveur de développement sur Internet. Pour une
mise en ligne, utilisez un hébergement HTTPS. Les navigateurs mobiles exigent
HTTPS (ou localhost) pour autoriser l’accès au microphone; l’envoi d’un fichier
audio reste disponible si l’enregistrement n’est pas pris en charge. Sur
Android, le sélecteur de fichiers peut également proposer l’enregistreur vocal
du téléphone.

La capacité n’est pas illimitée : cette version locale utilise SQLite et des
requêtes périodiques, adaptées à un démarrage et non à une forte audience. Une
mise en production à grande échelle nécessitera notamment un hébergement
dimensionné, PostgreSQL, un système temps réel et un stockage de médias adaptés.

## Recevoir les alertes WhatsApp

Le formulaire enregistre chaque demande dans la base de données. Après avoir
configuré l’API WhatsApp Business, copier `.env.example` vers `.env` avec
`Copy-Item .env.example .env` dans PowerShell, puis renseigner
`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` et
`WHATSAPP_API_VERSION`. Les destinataires des alertes sont définis par `WHATSAPP_RECIPIENTS`, à renseigner dans le fichier `.env` local ou dans la configuration privée du service de déploiement. Les numéros publics du site restent visibles dans la page principale.

Créer et faire approuver dans Meta Business Manager un modèle WhatsApp nommé
`website_contact_notification`, en français (`fr`), sans variable, avec ce
texte : « Une nouvelle demande a été reçue sur le site. Connectez-vous à
l’administration pour la consulter. » Les alertes sont envoyées aux numéros
définis dans `.env`; le texte et les coordonnées de la personne restent dans
l’administration du site et ne sont pas transmis à WhatsApp.

Ne pas partager le jeton WhatsApp et ne pas ajouter le fichier `.env` au dépôt.
En production, définir ces mêmes variables dans les paramètres secrets de
l’hébergeur. Un compte administrateur doit être créé avec
`python manage.py createsuperuser` pour consulter les demandes sur `/admin/`.

## Consulter les demandes

Créer un compte administrateur avec `python manage.py createsuperuser`, puis
ouvrir http://127.0.0.1:8000/admin/. Les messages envoyés depuis le formulaire
apparaissent dans « Demandes de contact ».

## Préparer la mise en ligne

Définir les variables d'environnement `DJANGO_SECRET_KEY` avec une clé secrète
forte, `DJANGO_DEBUG=0` et `DJANGO_ALLOWED_HOSTS` avec les noms de domaine
autorisés, séparés par des virgules. Avant le déploiement, exécuter
`python manage.py check --deploy` et configurer HTTPS ainsi qu'une base de
données adaptée à l'hébergeur.

Les textes et le style du site se trouvent dans `accueil/templates/accueil/`
et `accueil/static/accueil/style.css`.

## Déployer sur PythonAnywhere

Avec le compte PythonAnywhere `centrecheikhna`, l’adresse gratuite sera
`https://centrecheikhna.pythonanywhere.com/`. Depuis un **Bash console** :

```bash
git clone <URL_DU_DEPOT_GIT> centre-roukia
cd centre-roukia
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

Dans la page **Web** PythonAnywhere :

1. Créez une application avec `Manual configuration` et Python 3.12 ou la
   version disponible la plus proche.
2. Sélectionnez `/home/centrecheikhna/centre-roukia/.venv` comme virtualenv.
3. Définissez le répertoire source sur
   `/home/centrecheikhna/centre-roukia`.
4. Configurez les variables d’environnement et remplacez les valeurs par celles
   du compte dans **WSGI configuration file** :

```python
import os
import sys

project_home = "/home/centrecheikhna/centre-roukia"
if project_home not in sys.path:
    sys.path.insert(0, project_home)

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
os.environ["DJANGO_SECRET_KEY"] = "<CLÉ_SECRÈTE_FORTE>"
os.environ["DJANGO_DEBUG"] = "0"
os.environ["DJANGO_ALLOWED_HOSTS"] = "centrecheikhna.pythonanywhere.com"

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

Dans l’onglet **Static files**, ajoutez :

| URL | Chemin |
| --- | --- |
| `/static/` | `/home/centrecheikhna/centre-roukia/staticfiles/` |
| `/media/` | `/home/centrecheikhna/centre-roukia/media/` |

Cliquez ensuite sur **Reload**. Pour un domaine personnalisé, ajoutez son nom
à `DJANGO_ALLOWED_HOSTS` après l’avoir configuré dans PythonAnywhere.

## Déployer gratuitement sur Railway

Railway peut démarrer le site avec des crédits gratuits, mais les crédits sont
temporaires et peuvent être épuisés. La base PostgreSQL et le stockage des
fichiers doivent être vérifiés avant une mise en service publique.

1. Poussez ce projet sur GitHub.
2. Dans Railway, cliquez sur **New Project** puis **Deploy from GitHub repo**.
3. Ajoutez un service **PostgreSQL** au projet.
4. Dans les variables du service Django, ajoutez `DATABASE_URL` en utilisant
   la référence Railway `${{Postgres.DATABASE_URL}}`.
5. Ajoutez aussi :

```text
DJANGO_SECRET_KEY=<clé secrète forte>
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=<domaine Railway ou personnalisé>
```

Railway fournira automatiquement `PORT` et `RAILWAY_PUBLIC_DOMAIN`. Le projet
applique les migrations, collecte les fichiers statiques puis démarre Gunicorn.

Pour les fichiers téléversés, utilisez un volume Railway monté sur
`/app/media` ou configurez un stockage objet avant d’ouvrir le site au public.
