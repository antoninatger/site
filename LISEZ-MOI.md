# Site antoninatger.com — version 1 (générateur statique)

*Créé le 6 septembre 2026. Ce dossier est le futur dépôt GitHub `antoninatger/site`. Tout est du texte : les pages sont des fichiers Markdown, le site est reconstruit en quelques secondes, et GitHub Pages le publie à chaque `push`. Aucun WordPress, aucune base de données.*

## Les fichiers

| Quoi | Où |
|---|---|
| Réglages (titre, menu, pied de page, formulaires) | `site.yaml` |
| Les pages (accueil, contact, formations, jeux, livres, à propos, presse, parcours, mentions…) | `contenu/pages/*.md` |
| Une fiche par intervention (15) | `contenu/interventions/*.md` |
| Les billets du blog (importés de WordPress) | `contenu/blog/*.md` |
| Catégories du blog (4 au lieu de 14) | `contenu/categories.yaml` |
| Références, témoignages, jeux | `contenu/references.yaml` |
| « Ils m'ont fait confiance » et compteurs (nourris par le Hub) | `contenu/confiance.yaml` |
| Anciennes adresses WordPress → nouvelles | `contenu/redirections.yaml` |
| Mise en page (Jinja2) | `gabarits/*.html` |
| Style, script, favicon | `static/` |
| Photos et PDF (importés de WordPress) | `images/uploads/` |
| Le site construit (ne pas modifier, ne pas versionner) | `_site/` |
| Outil de relecture (serveur local, barre de commentaires, remarques) | `relecture/` |

## Les fichiers .bat

0. **Installer** — une fois : `pip install -r requirements.txt` (markdown, jinja2, pyyaml, pillow).
1. **Importer le blog** — copie `..\blog\export\` (billets + images réduites à 1600 px) dans `contenu/blog/` et `images/uploads/`. À relancer après un nouvel export ; seuls les fichiers nouveaux sont retraités. (Fait le 6 septembre : 233 billets, 662 fichiers, 481 Mo → 172 Mo.)
1b. **Rapatrier les visuels du site** — télécharge depuis antoninatger.com les 57 images que les pages utilisent mais qui n'étaient pas dans les billets (couvertures des tomes 2 et 3, logos des partenaires, photos des anciennes pages). Une fois, avec Internet, avant de quitter WordPress.
2. **Construire le site** — génère `_site/` et vérifie les liens internes. Le compte-rendu s'affiche ; « Liens internes (hors images) : tous valides » est ce qu'on veut.
3. **Voir le site** — ouvre http://localhost:8791/ sur le site construit.
4. **Publier** — construit, vérifie, `git add`, `commit`, `push`. GitHub Actions reconstruit et met en ligne dans les deux minutes.
5. **Relire le site** — construit le site et l'ouvre sur http://localhost:8792/ avec une barre « Relecture » en bas à droite (voir ci-dessous).

## Relire et commenter (5 - Relire le site.bat)

Le site s'affiche normalement, avec une barre noire en bas à droite. **Commenter** passe en mode remarque : on survole, un cadre rouge montre l'élément, on clique, on choisit une catégorie (Texte, Mise en page, Couleur / police, Supprimer, Déplacer, Ajouter, Autre), on écrit, on enregistre. Une épingle numérotée reste sur l'élément ; on la clique pour modifier, marquer faite ou supprimer. **Remarque sur la page** sert pour ce qui ne tient pas à un élément précis ; le lien **N remarques à traiter** ouvre le tableau de toutes les remarques, avec un champ pour les remarques sur tout le site. Échap quitte le mode. Réduire la fenêtre à moins de 700 px permet de commenter la version téléphone (la largeur d'écran est enregistrée avec chaque remarque).

Tout s'écrit dans `relecture/relecture.json`, résumé lisible dans `relecture/RELECTURE.md` (régénéré à chaque enregistrement). **Une session Claude lit `RELECTURE.md`**, applique les corrections, puis marque les remarques faites (tableau, ou `statut: fait` dans le JSON, avec une `reponse` si utile). Rien de tout cela n'existe sur le site en ligne : la barre n'est injectée que par le serveur local.

## Écrire

**Un billet** : un fichier `contenu/blog/AAAA-MM-JJ-mon-titre.md` :

```
---
titre: "Mon titre"
date: "2026-09-10T09:00:00"
categories: ["Esprit critique"]
image_une: "/images/uploads/2026/09/ma-photo.jpg"
---
Le texte, en Markdown. Une vidéo YouTube : {youtube: IDENTIFIANT | Titre}
```

L'adresse sera `/2026/09/10/mon-titre/`. `categories` : Esprit critique, Actualités, Conseils d'écriture, Écrits. `brouillon: true` cache le billet. Les photos vont dans `images/uploads/AAAA/MM/`.

**Une fiche d'intervention** : copier une fiche existante. Les champs de l'en-tête : `titre`, `sous_titre`, `duree`, `publics` (liste), `groupe` (scolaire / adultes / autres), `ordre`, `adage` (vrai si l'offre existe sur ADAGE), `distance` (vrai si possible en visio), `video` (identifiant YouTube), `programmes` (liste), `materiel`, `ou`, `pdf`. Les témoignages liés à une fiche sont dans `references.yaml` (champ `intervention` = nom du fichier de la fiche).

**Une page** : `contenu/pages/nom.md` → `/nom/`. En-tête : `titre`, `eyebrow`, `lead`, `description` (pour Google et les partages), `image` (partage), `large: true` pour une page sans colonne de lecture.

**Le pied de page, le menu, l'adresse du formulaire** : `site.yaml`.

## Ce qui est branché et ce qui attend

- **Formulaires de contact et listes d'attente** : Web3Forms, le même service et la même clé que les jeux (`site.yaml`, `formulaires`). Les messages arrivent dans Outlook, avec un objet qui commence par `[Contact site]` ou `[Liste d'attente formations]`. Gratuit jusqu'à 250 envois par mois.
- **Case « Je ne suis pas un robot »** (formulaire de contact seulement, depuis le 2 novembre 2026) : hCaptcha, fourni gratuitement par Web3Forms (`gabarits/contact.html`, contrôle dans `static/js/site.js`). Pour que Web3Forms refuse aussi les envois faits sans passer par la page, il faut l'activer dans le tableau de bord Web3Forms ; mais la clé étant partagée avec les jeux, les commentaires et la liste d'attente, ces formulaires-là seraient alors refusés aussi : il faut d'abord donner une clé à part au formulaire de contact.
- **Abonnement aux billets** : liste et envois gérés par le site, sans WordPress (Supabase pour la liste, Brevo pour les e-mails) ; un nouveau billet est envoyé aux abonnés dans l'heure qui suit sa mise en ligne. Tout est expliqué dans `serveur-abonnement/LISEZ-MOI.md`.
- **Mise en ligne** : dépôt GitHub → Settings → Pages → Source « GitHub Actions » ; domaine `antoninatger.com` (le fichier `CNAME` est prêt) et DNS chez le registrar (voir `A-FAIRE-ANTONIN.md`).
- **Jeux** : les jeux en accès libre (Fakemètre, Radar'naque, Agorateur à `/jeux/agorateur/`, Planète connaissance, Fausses conversations) sont servis sur `antoninatger.com/jeux/…`. Ils restent écrits dans les dépôts `jeux` et `fakemetre` ; à chaque construction, le site recopie les fichiers listés dans `site.yaml` → `jeux_copies` (GitHub Actions récupère les dépôts dans `_sources/` ; en local, le script les cherche dans `..\jeux` et `..\fakemetre`). Une modification d'un jeu apparaît donc sur le site à la construction suivante (au plus tard dans l'heure). Les anciennes adresses `antoninatger.github.io/…` renvoient vers les nouvelles (`partage.js` du dépôt `jeux`). Pour ajouter un jeu libre : l'ajouter à `jeux_copies`, et à la liste de `partage.js`.
- **Image de partage par défaut** : `images/site/partage.jpg` (1200 × 630), pour les pages sans image. Un billet sans `image_une` prend sa première image.
- **Mesure d'audience** : Cloudflare Web Analytics, sans cookie (`site.yaml`, `mesure_audience`).

## Vérifier avant la mise en ligne

`2 - Construire le site.bat` doit finir sans lien cassé ; la liste des images manquantes doit être vide après l'import (les 14 images que l'export n'a pas pu récupérer sont listées dans `blog/export/RAPPORT.txt` : elles resteront cassées dans les vieux billets, sauf à les remettre à la main dans `images/uploads/`).

## Filtres de la page Interventions (27 septembre 2026)

La page `/interventions/` se filtre par **âge** (primaire, collège, lycée, supérieur, adultes), **cadre**
(scolaire, hors scolaire), **durée** (1 h, 2 h) et **format** (présentiel, à distance). Dans un même groupe
les choix s'additionnent, entre groupes ils se cumulent ; l'adresse garde les filtres
(`/interventions/?age=college&mode=distanciel`), on peut donc envoyer un lien déjà filtré.

Rien à remplir : tout est déduit de `publics`, `duree` et `distance`. Si une déduction est fausse, on
l'impose dans l'en-tête de la fiche :

    ages: [college, lycee]            # primaire, college, lycee, superieur, adultes
    cadre: [scolaire]                 # scolaire, hors-scolaire
    formats: [1h]                     # 1h, 2h
    presentiel: false                 # seulement à distance (cas de « Intervention à distance »)

## Ajouter des photos à la galerie « En intervention »

La galerie est en bas de la page Interventions.

1. Déposez les photos (même lourdes) dans le dossier `galerie-a-ajouter`.
2. Lancez « 2 - Construire le site » : elles sont réduites et ajoutées en tête de `contenu/galerie.yaml`.
3. Écrivez leur légende dans ce fichier (et le photographe dans `credit`), puis reconstruisez.
   Une photo sans légende n'est pas affichée : vérifiez qu'aucun visage d'élève n'est reconnaissable.

Pour retirer ou réordonner une photo, supprimez ou déplacez ses trois lignes dans `contenu/galerie.yaml`.

## Établissements et compteurs nourris par le Hub (30 octobre 2026)

La liste « Ils m'ont fait confiance » (`/a-propos/#confiance`) et les chiffres du site (établissements,
médiathèques, structures, séances) viennent tous de `contenu/confiance.yaml`. Dans les pages et
`references.yaml`, on écrit `[[etablissements]]`, `[[mediatheques]]`, `[[structures]]` (les deux
additionnés) ou `[[interventions]]` : la construction remplace par le bon nombre.

Le Hub reste privé. Il écrit seulement `Web apps\Interventions-site.json` (nom de l'établissement, type,
date, nombre de séances ; rien d'autre). À chaque construction sur le PC, `synchroniser_confiance.py`
lit ce fichier : un établissement nouveau entre dans la liste, et le compteur augmente de 1 ou 2 selon
les séances, une seule fois par intervention et seulement une fois la date passée. Sur GitHub, le
fichier n'existe pas : c'est le `confiance.yaml` publié qui sert. `4 - Publier.bat` met donc le site à jour.
Format du fichier : voir l'en-tête de `synchroniser_confiance.py`.

## Fiche PDF à transmettre (18 décembre 2026)

Chaque page d'intervention propose « Télécharger la fiche PDF » (`/fiches/antonin-atger-<fiche>.pdf`) : deux pages
A4 pour un enseignant, une direction ou un organisateur, avec le visuel, les informations pratiques (durée, publics,
format, lieu, matériel, financement ADAGE ou devis, programmes), la présentation et le programme repris de la fiche,
les témoignages et la note moyenne des retours, une présentation de l'intervenant, les étapes pour organiser la
séance, le téléphone, l'e-mail et un QR code vers la page. Les PDF sont refaits à **chaque construction** à partir
de la fiche Markdown : modifier la fiche suffit. Mise en page : `gabarits/fiche-pdf.html` ; textes communs
(téléphone, e-mail, présentation) : `site.yaml` → `fiche_pdf` ; code : `fiches_pdf.py`. Une fiche trop longue est
resserrée automatiquement pour tenir sur deux pages. `langue: en` dans une fiche donne une fiche en anglais ;
`sans_fiche_pdf: true` la retire ; `pdf:` remplace la fiche générée par un PDF fait à la main.
Il faut Chrome ou Edge sur la machine (Playwright les trouve seul) ; sans eux, le site se construit sans les fiches.
