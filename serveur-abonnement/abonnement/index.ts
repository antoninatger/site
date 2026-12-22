// Abonnement aux billets d'antoninatger.com, sans WordPress.
// Fonction Supabase « abonnement » (projet « Site antoninatger.com ») ; copie de référence dans le dépôt du site.
//
// Appels (POST, corps JSON) :
//   {action: "inscrire", email, site}     inscription ; « site » est un champ piège laissé vide par les humains
//   {action: "confirmer", jeton}          lien de l'e-mail de confirmation (page /abonnement/ du site)
//   {action: "desinscrire", jeton}        lien de désinscription (page /abonnement/ du site)
//   {action: "envoyer"}                   lancé toutes les heures par pg_cron : reprend la liste Brevo, puis annonce
//                                         les nouveaux billets du flux RSS (en-tête x-cle = reglages.cle_cron)
//   {action: "test", email}               envoie un billet d'essai à cette adresse (même en-tête x-cle)
//   POST ?desinscrire=JETON               désinscription en un clic depuis Gmail, Outlook… (en-tête List-Unsubscribe)
//
// Secrets (Supabase → Edge Functions → Secrets) : BREVO_API_KEY (obligatoire pour envoyer),
// facultatifs : EXPEDITEUR_EMAIL, EXPEDITEUR_NOM, REPONDRE_A, QUOTA_JOUR (300 e-mails par jour chez Brevo gratuit),
// LISTE_BREVO (noms de listes Brevo séparés par « | » ; toutes celles qui existent sont reprises ;
// par défaut « Abonnés antoninatger.com », « Abonnés du site » et « Votre première liste »).
//   {action: "listes"}                    noms et tailles des listes Brevo (même en-tête x-cle)
//
// Liste Brevo : Antonin y importe lui-même ses anciens abonnés (export WordPress). À chaque passage horaire,
// ses contacts entrent dans la table `abonnes` comme confirmés (source « brevo »), une seule fois : quelqu'un
// qui s'est désabonné n'est jamais réinscrit, et un contact mis en liste noire chez Brevo est désabonné.
import { createClient } from "npm:@supabase/supabase-js@2";

const SITE = (Deno.env.get("SITE_URL") ?? "https://antoninatger.com").replace(/\/$/, "");
const FLUX = Deno.env.get("FLUX_URL") ?? `${SITE}/feed.xml`;
const EXPEDITEUR = {
  email: Deno.env.get("EXPEDITEUR_EMAIL") ?? "billets@antoninatger.com",
  name: Deno.env.get("EXPEDITEUR_NOM") ?? "Antonin Atger",
};
const REPONDRE_A = Deno.env.get("REPONDRE_A") ?? "";
const QUOTA_JOUR = Number(Deno.env.get("QUOTA_JOUR") ?? "280");
const CONFIRMATIONS_PAR_HEURE = 30; // garde-fou contre qui voudrait inonder des adresses de confirmations
const FONCTION = `${Deno.env.get("SUPABASE_URL")}/functions/v1/abonnement`;
// Listes Brevo reprises (« Votre première liste » est celle que Brevo crée d'office).
const LISTES_BREVO = (Deno.env.get("LISTE_BREVO") ?? "Abonnés antoninatger.com|Abonnés du site|Votre première liste|Your first list").split("|");

const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
  auth: { persistSession: false },
});

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "content-type, authorization, apikey, x-client-info, x-cle",
};
const repondre = (corps: unknown, statut = 200) =>
  new Response(JSON.stringify(corps), { status: statut, headers: { ...CORS, "Content-Type": "application/json" } });

const RE_EMAIL = /^[^\s@<>()",;]+@[^\s@<>()",;]+\.[a-z]{2,}$/i;
const RE_JETON = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// Supabase ne renvoie que 1 000 lignes par requête : on lit par tranches.
async function toutes<T>(requete: (de: number, a: number) => PromiseLike<{ data: T[] | null; error: unknown }>) {
  const lignes: T[] = [];
  for (let de = 0; ; de += 1000) {
    const { data, error } = await requete(de, de + 999);
    if (error) throw error;
    lignes.push(...(data ?? []));
    if (!data || data.length < 1000) return lignes;
  }
}

// « envoyer » et « test » ne sont acceptés que de la tâche horaire (clé rangée dans la table reglages).
async function autorise(req: Request) {
  const donnee = req.headers.get("x-cle") ?? "";
  if (!donnee) return false;
  const { data } = await db.from("reglages").select("valeur").eq("cle", "cle_cron").maybeSingle();
  return !!data?.valeur && data.valeur === donnee;
}

// ---------- e-mails ----------

const echapper = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function gabarit(contenu: string, pied: string) {
  return `<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;background:#f4f6f8;font-family:'Segoe UI',Helvetica,Arial,sans-serif;color:#14222c">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6f8"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid #dce3e8;border-radius:6px">
<tr><td style="padding:20px 28px;border-bottom:1px solid #dce3e8"><a href="${SITE}/" style="color:#14222c;text-decoration:none;font-weight:700;font-size:17px">Antonin Atger</a></td></tr>
<tr><td style="padding:24px 28px;font-size:16px;line-height:1.55">${contenu}</td></tr>
</table>
<p style="max-width:600px;font-size:12px;line-height:1.5;color:#586874;margin:16px auto 0">${pied}</p>
</td></tr></table></body></html>`;
}

const bouton = (lien: string, texte: string) =>
  `<p style="margin:24px 0 8px"><a href="${lien}" style="background:#1b6a8f;color:#ffffff;text-decoration:none;padding:12px 22px;border-radius:4px;display:inline-block;font-weight:600">${texte}</a></p>`;

async function envoyerMail(a: string, sujet: string, html: string, texte: string, desinscription?: string) {
  const cle = Deno.env.get("BREVO_API_KEY");
  if (!cle) throw new Error("BREVO_API_KEY manquant");
  const corps: Record<string, unknown> = {
    sender: EXPEDITEUR,
    to: [{ email: a }],
    subject: sujet,
    htmlContent: html,
    textContent: texte,
  };
  if (REPONDRE_A) corps.replyTo = { email: REPONDRE_A, name: EXPEDITEUR.name };
  if (desinscription) {
    corps.headers = { "List-Unsubscribe": `<${desinscription}>`, "List-Unsubscribe-Post": "List-Unsubscribe=One-Click" };
  }
  const r = await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST",
    headers: { "api-key": cle, "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(corps),
  });
  if (!r.ok) throw new Error(`Brevo ${r.status} : ${(await r.text()).slice(0, 300)}`);
}

async function mailsAujourdhui() {
  const minuit = new Date();
  minuit.setUTCHours(0, 0, 0, 0);
  const { count } = await db.from("mails_envoyes").select("id", { count: "exact", head: true })
    .gte("envoye_le", minuit.toISOString()).is("erreur", null);
  return count ?? 0;
}

async function envoyerConfirmation(ab: { id: number; email: string; jeton: string }) {
  const lien = `${SITE}/abonnement/?confirmer=${ab.jeton}`;
  const html = gabarit(
    `<h1 style="font-size:22px;margin:0 0 12px">Confirmez votre abonnement</h1>
<p>Bonjour,</p><p>Vous avez demandé à recevoir mes nouveaux billets par e-mail. Pour activer l'abonnement, cliquez sur le bouton ci-dessous.</p>
${bouton(lien, "Je confirme mon abonnement")}
<p style="font-size:14px;color:#586874">Si vous n'avez rien demandé, ignorez ce message : sans confirmation, votre adresse ne recevra rien et sera oubliée.</p>`,
    `Vous recevez ce message parce que votre adresse a été saisie sur <a href="${SITE}/" style="color:#586874">antoninatger.com</a>.`,
  );
  const texte = `Bonjour,\n\nVous avez demandé à recevoir mes nouveaux billets par e-mail. Pour activer l'abonnement, ouvrez ce lien :\n${lien}\n\nSi vous n'avez rien demandé, ignorez ce message.\n\nAntonin Atger\n${SITE}/`;
  await envoyerMail(ab.email, "Confirmez votre abonnement aux billets d'Antonin Atger", html, texte);
  await db.from("abonnes").update({ confirmation_envoyee_le: new Date().toISOString() }).eq("id", ab.id);
  await db.from("mails_envoyes").insert({ abonne_id: ab.id, type: "confirmation" });
}

// ---------- actions ----------

async function inscrire(corps: Record<string, unknown>) {
  if (corps.site) return repondre({ etat: "attente" }); // champ piège rempli : un robot, on fait semblant
  const email = String(corps.email ?? "").trim().toLowerCase();
  if (email.length > 254 || !RE_EMAIL.test(email)) return repondre({ etat: "invalide" }, 400);

  const { data: existant } = await db.from("abonnes").select("*").eq("email", email).maybeSingle();
  if (existant?.statut === "confirme") return repondre({ etat: "deja" });
  if (existant?.statut === "en_attente" && existant.confirmation_envoyee_le &&
      Date.now() - Date.parse(existant.confirmation_envoyee_le) < 15 * 60_000) {
    return repondre({ etat: "attente" });
  }

  const ilYaUneHeure = new Date(Date.now() - 3600_000).toISOString();
  const { count } = await db.from("mails_envoyes").select("id", { count: "exact", head: true })
    .eq("type", "confirmation").gte("envoye_le", ilYaUneHeure);
  if ((count ?? 0) >= CONFIRMATIONS_PAR_HEURE) return repondre({ etat: "trop" }, 429);

  let ab = existant;
  if (!ab) {
    const source = String(corps.source ?? "").slice(0, 300) || null;
    const { data, error } = await db.from("abonnes").insert({ email, source }).select().single();
    if (error) return repondre({ etat: "erreur" }, 500);
    ab = data;
  } else if (ab.statut === "desabonne") {
    await db.from("abonnes").update({ statut: "en_attente", desabonne_le: null }).eq("id", ab.id);
  }
  try {
    await envoyerConfirmation(ab);
  } catch (e) {
    console.error("confirmation", email, e);
    return repondre({ etat: "erreur" }, 502);
  }
  return repondre({ etat: "attente" });
}

async function confirmer(jeton: string) {
  if (!RE_JETON.test(jeton)) return repondre({ etat: "inconnu" }, 404);
  const { data: ab } = await db.from("abonnes").select("id, statut").eq("jeton", jeton).maybeSingle();
  if (!ab) return repondre({ etat: "inconnu" }, 404);
  if (ab.statut !== "confirme") {
    await db.from("abonnes").update({ statut: "confirme", confirme_le: new Date().toISOString(), desabonne_le: null })
      .eq("id", ab.id);
  }
  return repondre({ etat: "confirme" });
}

async function desinscrire(jeton: string) {
  if (!RE_JETON.test(jeton)) return repondre({ etat: "inconnu" }, 404);
  const { data: ab } = await db.from("abonnes").select("id, statut").eq("jeton", jeton).maybeSingle();
  if (!ab) return repondre({ etat: "inconnu" }, 404);
  if (ab.statut !== "desabonne") {
    await db.from("abonnes").update({ statut: "desabonne", desabonne_le: new Date().toISOString() }).eq("id", ab.id);
  }
  return repondre({ etat: "desabonne" });
}

// ---------- annonce des nouveaux billets ----------

const entites: Record<string, string> = {
  amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", rsquo: "’", lsquo: "‘", ldquo: "“", rdquo: "”",
  laquo: "«", raquo: "»", hellip: "…", ndash: "–", mdash: "—", rarr: "→", euro: "€", eacute: "é", egrave: "è",
  ecirc: "ê", agrave: "à", acirc: "â", ccedil: "ç", icirc: "î", ocirc: "ô", ucirc: "û", ugrave: "ù", Eacute: "É",
};
const decoder = (s: string) =>
  s.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(Number(d)))
    .replace(/&([a-z]+);/gi, (m, n) => entites[n] ?? entites[n.toLowerCase()] ?? m)
    .trim();
const balise = (bloc: string, nom: string) => {
  const m = bloc.match(new RegExp(`<${nom}>([\\s\\S]*?)</${nom}>`));
  return m ? decoder(m[1]) : "";
};

async function lireFlux() {
  const r = await fetch(FLUX, { headers: { "User-Agent": "abonnement-antoninatger" } });
  if (!r.ok) throw new Error(`flux ${r.status}`);
  const xml = await r.text();
  return [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)].map((m) => ({
    titre: balise(m[1], "title"),
    url: balise(m[1], "link"),
    date: new Date(balise(m[1], "pubDate")),
    extrait: balise(m[1], "description").replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim(),
    contenu: balise(m[1], "content:encoded"),
  })).filter((b) => b.url.startsWith(SITE));
}

async function imageDuBillet(url: string) {
  try {
    const page = await (await fetch(url)).text();
    const m = page.match(/<meta[^>]+property="og:image"[^>]+content="([^"]+)"/);
    return m ? decoder(m[1]) : "";
  } catch {
    return "";
  }
}

// Texte entier du billet (HTML du flux) mis en forme pour une messagerie : images à la largeur de l'e-mail,
// sans cadres intégrés ni scripts.
function corpsPourMail(h: string) {
  return h
    .replace(/<(script|style|iframe)[\s\S]*?<\/\1>/gi, "")
    .replace(/<img\b([^>]*)>/gi, (_, a: string) =>
      `<img${a.replace(/\s(width|height|style|srcset|sizes|loading|decoding)="[^"]*"/gi, "")} width="544" style="width:100%;max-width:544px;height:auto;border-radius:4px;display:block;margin:16px 0">`)
    .replace(/<a\b(?![^>]*style=)/gi, '<a style="color:#1b6a8f"')
    .replace(/<blockquote\b/gi, '<blockquote style="margin:16px 0;padding:4px 0 4px 16px;border-left:3px solid #dce3e8;color:#3b4a55"')
    .replace(/<h([2-4])\b/gi, '<h$1 style="font-size:19px;line-height:1.3;margin:24px 0 8px"');
}

const enTexte = (h: string) =>
  decoder(h.replace(/<\/(p|h[1-6]|li|blockquote|div)>/gi, "\n\n").replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, ""))
    .replace(/[ \t]+/g, " ").replace(/\n\s*\n\s*/g, "\n\n").trim();

// En bas de chaque billet envoyé : les interventions d'abord, puis les jeux.
const lienPromo = (lien: string, titre: string, texte: string) =>
  `<tr><td style="padding:10px 0"><a href="${SITE}${lien}" style="color:#1b6a8f;text-decoration:none;font-weight:600;font-size:16px">${titre} →</a><br><span style="font-size:14px;color:#586874">${texte}</span></td></tr>`;
const PROMO = `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:28px;border-top:1px solid #dce3e8">
<tr><td style="padding:18px 0 4px;font-size:13px;color:#586874;text-transform:uppercase;letter-spacing:.04em">Aussi sur le site</td></tr>
${lienPromo("/interventions/", "Découvrez mes interventions", "Fake news, désinformation, rhétorique, arnaques en ligne : conférences et ateliers, du CM1 à l'entreprise, en présentiel ou à distance.")}
${lienPromo("/jeux/", "Découvrez mes jeux en ligne", "Gratuits, pour s'entraîner à repérer les fausses informations, en classe ou chez soi.")}
<tr><td style="padding:14px 0 0;font-size:14px;color:#586874">Suivez-moi aussi sur
<a href="https://www.linkedin.com/in/antonin-atger-68254217/" style="color:#1b6a8f;font-weight:600">LinkedIn</a>,
<a href="https://www.instagram.com/antoninatgerauteur/" style="color:#1b6a8f;font-weight:600">Instagram</a> et
<a href="https://bsky.app/profile/antoninatger.bsky.social" style="color:#1b6a8f;font-weight:600">Bluesky</a>.</td></tr>
</table>`;

function mailBillet(b: { titre: string; url: string; extrait: string; image: string; contenu?: string }, jeton: string) {
  const desinscription = `${SITE}/abonnement/?desinscrire=${jeton}`;
  // La photo du billet va toujours en haut de l'e-mail ; si le texte commence par la même, elle n'y est pas répétée.
  const fichier = (u: string) => decodeURIComponent(u.split("?")[0].split("/").pop() ?? "");
  let contenu = b.contenu ?? "";
  if (b.image && contenu) {
    let retiree = false;
    contenu = contenu.replace(/<img\b[^>]*\ssrc="([^"]+)"[^>]*>/gi, (m, src: string) => {
      if (retiree || fichier(src) !== fichier(b.image)) return m;
      retiree = true;
      return "";
    }).replace(/<p>\s*<\/p>/g, "");
  }
  b = { ...b, contenu };
  const image = b.image
    ? `<a href="${b.url}"><img src="${echapper(b.image)}" alt="" width="544" style="width:100%;max-width:544px;height:auto;border-radius:4px;display:block;margin:0 0 18px"></a>`
    : "";
  const html = gabarit(
    `${image}<p style="margin:0 0 6px;font-size:13px;color:#586874;text-transform:uppercase;letter-spacing:.04em">Nouveau billet</p>
<h1 style="font-size:23px;line-height:1.25;margin:0 0 14px"><a href="${b.url}" style="color:#14222c;text-decoration:none">${echapper(b.titre)}</a></h1>
${b.contenu ? `<div style="font-size:16px;line-height:1.6">${corpsPourMail(b.contenu)}</div>` : `<p style="margin:0">${echapper(b.extrait)}</p>`}
${bouton(b.url, b.contenu ? "Lire et commenter sur le site" : "Lire le billet")}
${PROMO}`,
    `Vous recevez cet e-mail parce que vous êtes abonné(e) aux billets d'<a href="${SITE}/" style="color:#586874">antoninatger.com</a>.<br>
Vous ne souhaitez plus les recevoir ? Un clic suffit, sans rien à remplir.</p>
<p style="max-width:600px;margin:12px auto 0"><a href="${desinscription}" style="display:inline-block;border:1px solid #586874;border-radius:4px;padding:8px 16px;color:#14222c;text-decoration:none;font-size:14px;font-weight:600">Me désabonner</a>`,
  );
  const texte = `Nouveau billet : ${b.titre}\n\n${b.contenu ? enTexte(b.contenu) : b.extrait}\n\nSur le site : ${b.url}\n\nDécouvrez mes interventions : ${SITE}/interventions/\nDécouvrez mes jeux en ligne : ${SITE}/jeux/\n\n--\nSe désabonner : ${desinscription}`;
  return { html, texte, unclic: `${FONCTION}?desinscrire=${jeton}` };
}

async function brevo(chemin: string, options: RequestInit = {}) {
  const cle = Deno.env.get("BREVO_API_KEY");
  if (!cle) throw new Error("BREVO_API_KEY manquant");
  const r = await fetch(`https://api.brevo.com/v3${chemin}`, {
    ...options,
    headers: { "api-key": cle, "Content-Type": "application/json", Accept: "application/json" },
  });
  if (!r.ok) throw new Error(`Brevo ${r.status} : ${(await r.text()).slice(0, 300)}`);
  return r.status === 204 ? {} : await r.json();
}

// Listes du compte Brevo : nom, identifiant, nombre de contacts (jamais les adresses).
const nomListe = (n: string) => n.normalize("NFC").trim().replace(/\s+/g, " ").toLowerCase();
async function listesBrevo(): Promise<{ id: number; name: string; totalSubscribers: number }[]> {
  const toutes: { id: number; name: string; totalSubscribers: number }[] = [];
  for (let offset = 0; ; offset += 50) {
    const r = await brevo(`/contacts/lists?limit=50&offset=${offset}`);
    toutes.push(...(r.lists ?? []).map((l: { id: number; name: string; totalSubscribers: number }) =>
      ({ id: l.id, name: l.name, totalSubscribers: l.totalSubscribers })));
    if ((r.lists ?? []).length < 50) return toutes;
  }
}

// Listes Brevo des abonnés : celles des LISTES_BREVO qui existent.
async function listesAbonnes() {
  const voulues = LISTES_BREVO.map(nomListe);
  return (await listesBrevo()).filter((x) => voulues.includes(nomListe(x.name)));
}

// Contacts de la liste Brevo → abonnés confirmés (sans jamais réinscrire un désabonné).
async function reprendreListeBrevo() {
  const listes = await listesAbonnes();
  if (!listes.length) return { listes_cherchees: LISTES_BREVO, introuvable: true };
  const actifs: string[] = [], noirs: string[] = [];
  for (const { id } of listes) {
    for (let offset = 0; ; offset += 500) {
      const r = await brevo(`/contacts/lists/${id}/contacts?limit=500&offset=${offset}`);
      for (const c of r.contacts ?? []) {
        const email = String(c.email ?? "").trim().toLowerCase();
        if (!RE_EMAIL.test(email)) continue;
        (c.emailBlacklisted ? noirs : actifs).push(email);
      }
      if ((r.contacts ?? []).length < 500) break;
    }
  }
  const maintenant = new Date().toISOString();
  for (let i = 0; i < actifs.length; i += 500) {
    await db.from("abonnes").upsert(
      actifs.slice(i, i + 500).map((email) => ({ email, statut: "confirme", source: "brevo", confirme_le: maintenant })),
      { onConflict: "email", ignoreDuplicates: true },
    );
  }
  for (let i = 0; i < noirs.length; i += 500) {
    await db.from("abonnes").update({ statut: "desabonne", desabonne_le: maintenant })
      .in("email", noirs.slice(i, i + 500)).neq("statut", "desabonne");
  }
  return { listes: listes.map((l) => l.name), contacts: actifs.length, liste_noire: noirs.length };
}

async function annoncer() {
  const rapport: Record<string, unknown> = {};
  try {
    rapport.brevo = await reprendreListeBrevo();
  } catch (e) {
    console.error("liste Brevo", e);
    rapport.brevo = { erreur: String(e).slice(0, 300) };
  }
  const flux = await lireFlux();
  const { count: dejaVus } = await db.from("billets_annonces").select("url", { count: "exact", head: true });
  const premierPassage = (dejaVus ?? 0) === 0;
  const maintenant = Date.now();
  // Un billet nouveau dans le flux est annoncé s'il a moins de 3 jours ; les autres (et tous au premier passage) sont seulement notés.
  const lignes = flux.map((b) => {
    const ancien = premierPassage || maintenant - b.date.getTime() > 3 * 86400_000;
    return {
      url: b.url, titre: b.titre, publie_le: isNaN(b.date.getTime()) ? null : b.date.toISOString(),
      initial: ancien, termine_le: ancien ? new Date().toISOString() : null,
    };
  });
  if (lignes.length) await db.from("billets_annonces").upsert(lignes, { onConflict: "url", ignoreDuplicates: true });

  // confirmations qui n'ont pas pu partir (service d'envoi pas encore branché, panne…)
  let reste = QUOTA_JOUR - await mailsAujourdhui();
  const { data: enAttente } = await db.from("abonnes").select("id, email, jeton")
    .eq("statut", "en_attente").is("confirmation_envoyee_le", null).limit(Math.max(0, Math.min(reste, 50)));
  for (const ab of enAttente ?? []) {
    try { await envoyerConfirmation(ab); reste--; } catch (e) { console.error("confirmation", e); break; }
  }

  const { data: aEnvoyer } = await db.from("billets_annonces").select("*").is("termine_le", null).order("publie_le");
  for (const billet of aEnvoyer ?? []) {
    const infos = flux.find((b) => b.url === billet.url);
    if (!infos) continue;
    const image = await imageDuBillet(billet.url);
    let envoyes = 0, erreurs = 0;
    // abonnés confirmés qui n'ont pas encore reçu ce billet (lus par tranches de 1 000)
    const deja = await toutes<{ abonne_id: number }>((de, a) =>
      db.from("mails_envoyes").select("abonne_id").eq("billet_url", billet.url).eq("type", "billet").order("id").range(de, a));
    const exclus = new Set(deja.map((d) => d.abonne_id));
    const abonnes = await toutes<{ id: number; email: string; jeton: string }>((de, a) =>
      db.from("abonnes").select("id, email, jeton").eq("statut", "confirme").order("id").range(de, a));
    const suivants = abonnes.filter((a) => !exclus.has(a.id));
    let fini = true;
    for (const ab of suivants) {
      if (reste <= 0) { fini = false; break; }   // quota du jour atteint : la suite au prochain passage
      // on « réserve » l'envoi d'abord : deux passages simultanés ne peuvent pas envoyer deux fois
      const { data: pris } = await db.from("mails_envoyes")
        .upsert({ abonne_id: ab.id, billet_url: billet.url, type: "billet" }, { onConflict: "billet_url,abonne_id", ignoreDuplicates: true })
        .select("id");
      if (!pris?.length) continue;
      const m = mailBillet({ ...infos, image }, ab.jeton);
      try {
        await envoyerMail(ab.email, infos.titre, m.html, m.texte, m.unclic);
        envoyes++;
      } catch (e) {
        erreurs++;
        await db.from("mails_envoyes").update({ erreur: String(e).slice(0, 500) }).eq("id", pris[0].id);
        if (String(e).includes("BREVO_API_KEY")) {
          await db.from("mails_envoyes").delete().eq("id", pris[0].id); // rien n'est parti : on réessaiera
          reste = 0;
          fini = false;
          break;
        }
      }
      reste--;
    }
    if (fini) await db.from("billets_annonces").update({ termine_le: new Date().toISOString() }).eq("url", billet.url);
    rapport[billet.url] = { envoyes, erreurs };
  }
  rapport.quota_restant = reste;
  return repondre({ etat: "ok", premier_passage: premierPassage, ...rapport });
}

// Billet d'essai (le plus récent du flux) envoyé à une seule adresse, sans rien enregistrer.
async function essai(email: string) {
  email = email.trim().toLowerCase();
  if (!RE_EMAIL.test(email)) return repondre({ etat: "invalide" }, 400);
  const [dernier] = await lireFlux();
  if (!dernier) return repondre({ etat: "flux vide" }, 500);
  const m = mailBillet({ ...dernier, image: await imageDuBillet(dernier.url) }, "00000000-0000-0000-0000-000000000000");
  try {
    await envoyerMail(email, `[Essai] ${dernier.titre}`, m.html, m.texte);
    return repondre({ etat: "envoye", billet: dernier.url, brevo: await reprendreListeBrevo() });
  } catch (e) {
    return repondre({ etat: "erreur", detail: String(e).slice(0, 300) }, 502);
  }
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS });
  const url = new URL(req.url);
  try {
    // désinscription « en un clic » demandée par la messagerie (RFC 8058)
    const unclic = url.searchParams.get("desinscrire");
    if (unclic && req.method === "POST") return await desinscrire(unclic);
    if (req.method !== "POST") return repondre({ etat: "methode" }, 405);

    const corps = await req.json().catch(() => ({})) as Record<string, unknown>;
    switch (corps.action) {
      case "inscrire": return await inscrire(corps);
      case "confirmer": return await confirmer(String(corps.jeton ?? ""));
      case "desinscrire": return await desinscrire(String(corps.jeton ?? ""));
      case "envoyer": return await autorise(req) ? await annoncer() : repondre({ etat: "refuse" }, 403);
      case "listes": return await autorise(req) ? repondre({ listes: await listesBrevo() }) : repondre({ etat: "refuse" }, 403);
      case "test": return await autorise(req) ? await essai(String(corps.email ?? "")) : repondre({ etat: "refuse" }, 403);
      default: return repondre({ etat: "action inconnue" }, 400);
    }
  } catch (e) {
    console.error(e);
    return repondre({ etat: "erreur" }, 500);
  }
});
