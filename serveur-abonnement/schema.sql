-- Base du projet Supabase « Site antoninatger.com » (référence ; déjà appliquée).
create table public.abonnes (
  id bigint generated always as identity primary key,
  email text not null unique check (email = lower(email) and position('@' in email) > 1),
  statut text not null default 'en_attente' check (statut in ('en_attente', 'confirme', 'desabonne')),
  jeton uuid not null default gen_random_uuid() unique,
  source text,
  cree_le timestamptz not null default now(),
  confirme_le timestamptz,
  desabonne_le timestamptz,
  confirmation_envoyee_le timestamptz
);
create table public.billets_annonces (
  url text primary key,
  titre text not null,
  publie_le timestamptz,
  repere_le timestamptz not null default now(),
  termine_le timestamptz,
  initial boolean not null default false
);
create table public.mails_envoyes (
  id bigint generated always as identity primary key,
  abonne_id bigint references public.abonnes(id) on delete cascade,
  billet_url text references public.billets_annonces(url) on delete cascade,
  type text not null check (type in ('confirmation', 'billet')),
  envoye_le timestamptz not null default now(),
  erreur text
);
create unique index mails_billet_abonne_unique on public.mails_envoyes (billet_url, abonne_id);
create index mails_par_jour on public.mails_envoyes (envoye_le);
-- RLS sans aucune règle : seule la fonction (clé de service) lit et écrit.
alter table public.abonnes enable row level security;
alter table public.billets_annonces enable row level security;
alter table public.mails_envoyes enable row level security;

-- Clé de la tâche horaire : « envoyer » et « test » ne sont acceptés qu'avec l'en-tête x-cle (22 décembre 2026)
create table public.reglages (cle text primary key, valeur text not null);
alter table public.reglages enable row level security;
insert into public.reglages (cle, valeur) values ('cle_cron', replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', ''));

-- Passage toutes les heures (extensions pg_net et pg_cron)
select cron.schedule('annoncer-nouveaux-billets', '17 * * * *', $$select net.http_post(
  url := 'https://oyygxgjamkgyafbdbtxr.supabase.co/functions/v1/abonnement',
  body := '{"action":"envoyer"}'::jsonb,
  headers := jsonb_build_object('Content-Type', 'application/json', 'x-cle', (select valeur from public.reglages where cle = 'cle_cron')),
  timeout_milliseconds := 120000)$$);
