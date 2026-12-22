# Abonnement aux billets, sans WordPress (décembre 2026)

La liste des abonnés et les envois sont gérés par le site lui-même :

| Quoi | Où |
|---|---|
| Liste des abonnés, billets annoncés, journal des e-mails | Supabase, projet « Site antoninatger.com » (Paris), tables `abonnes`, `billets_annonces`, `mails_envoyes` |
| Inscription, confirmation, désinscription, envoi des billets | Fonction Supabase `abonnement` (copie : `abonnement/index.ts`) |
| Envoi des e-mails | Brevo (gratuit jusqu'à 300 e-mails par jour), clé dans les secrets de la fonction (`BREVO_API_KEY`) |
| Formulaire du site | `gabarits/_abonnement.html` + `static/js/site.js` ; adresse de la fonction dans `site.yaml` → `blog.abonnement_api` |
| Page où mènent les liens des e-mails | `/abonnement/` (`contenu/pages/abonnement.md`, `gabarits/abonnement.html`), non indexée |

## Comment ça marche

1. Le visiteur saisit son adresse : elle entre « en attente » et un e-mail de confirmation part.
2. Le lien de l'e-mail ouvre `/abonnement/?confirmer=…` : l'abonnement est confirmé.
3. Toutes les heures (à h17), Supabase lit le flux `https://antoninatger.com/feed.xml`. Un billet qui n'y était pas
   encore et qui a moins de 3 jours est envoyé à chaque abonné confirmé, une seule fois. Rien à faire de plus que
   publier le billet comme d'habitude (y compris les billets programmés).
4. Chaque e-mail contient un lien de désabonnement (`/abonnement/?desinscrire=…`, avec un bouton à cliquer) et
   l'en-tête de désabonnement en un clic reconnu par Gmail et Outlook.

Le quota quotidien (280 par défaut, secret `QUOTA_JOUR`) compte confirmations et billets : si la liste dépasse le
quota, la suite part au passage horaire suivant après minuit.

## Anciens abonnés (liste Brevo)

Les abonnés repris de WordPress sont importés par Antonin lui-même dans Brevo, liste **« Abonnés antoninatger.com »**
(Contacts → Listes). À chaque passage horaire, les contacts de cette liste deviennent abonnés confirmés (source `brevo`),
une seule fois : un désabonné n'est jamais réinscrit, un contact en liste noire chez Brevo est désabonné. Pour ajouter
des abonnés plus tard, il suffit de les importer dans la même liste.

## Voir ou corriger la liste

Supabase → projet « Site antoninatger.com » → Table Editor → `abonnes`. `statut` vaut `en_attente`, `confirme` ou
`desabonne` ; `source` dit d'où vient l'abonné (page du site, ou `wordpress` pour la liste reprise de WordPress.com).
Nombre d'abonnés confirmés : `select count(*) from abonnes where statut = 'confirme';` (SQL Editor).

## Secrets de la fonction

Supabase → Edge Functions → Secrets : `BREVO_API_KEY` (obligatoire), et si besoin `EXPEDITEUR_EMAIL`
(par défaut billets@antoninatger.com, adresse d'un domaine authentifié chez Brevo), `EXPEDITEUR_NOM`
(Antonin Atger), `REPONDRE_A` (adresse qui reçoit les réponses), `QUOTA_JOUR`.
