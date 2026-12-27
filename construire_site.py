# -*- coding: utf-8 -*-
"""
construire_site.py — Construit le site antoninatger.com dans `_site/`.

Entrées (tout est du texte, versionné) :
  · site.yaml                     réglages, menu, pied de page, formulaires
  · contenu/pages/*.md            les pages (accueil, contact, formations, jeux, livres…)
  · contenu/interventions/*.md    une fiche par intervention
  · contenu/blog/*.md             les billets (importés depuis WordPress par importer_blog.py)
  · contenu/categories.yaml       correspondance anciennes → nouvelles catégories
  · contenu/references.yaml       « Ils m'ont fait confiance », témoignages, références
  · contenu/redirections.yaml     anciennes adresses WordPress → nouvelles
  · contenu/themes.yaml           thèmes des chroniques (page /chroniques/)
  · contenu/ecrits.yaml           page « Nouvelles et poèmes » (/ecrits/)
  · contenu/retours.yaml          retours d'intervention choisis dans Retours.xlsx (extraire_retours.py)
  · contenu/confiance.yaml        « Ils m'ont fait confiance » et compteurs, nourris par le Hub (synchroniser_confiance.py)
  · gabarits/*.html               les gabarits Jinja2
  · static/, images/              copiés tels quels
  · outils/                        copié à la racine du site (pages HTML autonomes)
  · _sources/jeux, _sources/fakemetre   jeux en accès libre recopiés sous /jeux/ (site.yaml → jeux_copies)

Sortie : `_site/` — à servir tel quel (GitHub Pages, ou `python -m http.server` en local).

    python construire_site.py
    python construire_site.py --verifier     # + contrôle des liens internes

Dépendances : pip install -r requirements.txt  (markdown, jinja2, pyyaml)
"""
import argparse, datetime, html, json, math, re, shutil, sys, unicodedata, urllib.parse
from pathlib import Path

import markdown, yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

ICI = Path(__file__).resolve().parent
SORTIE = ICI / "_site"
CONF = yaml.safe_load((ICI / "site.yaml").read_text(encoding="utf-8"))
# rubrique des billets (ex-« blog ») : son adresse, réglée dans site.yaml → blog → chemin
RUBRIQUE = "/" + str(CONF["blog"].get("chemin") or "/blog/").strip("/") + "/"
CONF["blog"]["chemin"] = RUBRIQUE


def vers_rubrique(url):
    """Adresse écrite en /blog/… (redirections.yaml) → même adresse sous la rubrique actuelle."""
    for ancien in ["/blog/"] + list(CONF["blog"].get("anciens_chemins") or []):
        if isinstance(url, str) and url.startswith(ancien) and ancien != RUBRIQUE:
            return RUBRIQUE + url[len(ancien):]
    return url
MD_EXT = ["extra", "sane_lists", "smarty", "toc"]
MD_CFG = {"smarty": {"smart_dashes": False, "substitutions": {"left-double-quote": "«&nbsp;", "right-double-quote": "&nbsp;»"}}}
RE_FRONT = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)
RE_YT = re.compile(r"\{youtube:\s*([A-Za-z0-9_-]{6,})(?:\s*\|\s*([^}]*))?\}")
RE_YT_MD = re.compile(r"\[Vidéo / contenu intégré\]\(https?://(?:www\.)?youtube(?:-nocookie)?\.com/embed/([A-Za-z0-9_-]{6,})[^)]*\)")
RE_EMBED_MD = re.compile(r"\[Vidéo / contenu intégré\]\(([^)]+)\)")
RE_PLEIN_ECRAN = re.compile(r"^\s*⛶\s*(Plein écran|Full screen)\s*$", re.M)
# iframes de l'ancien site qui pointaient vers des pages désormais intégrées au site
EMBED_VERS_PAGE = {
    "Bibliographie/interventions.html": "/interventions/", "Bibliographie/publication.html": "/livres/",
    "Bibliographie/collaborations.html": "/presse-et-medias/", "Bibliographie/couverture-mediatique.html": "/presse-et-medias/",
    "Bibliographie/cv.html": "/a-propos/", "antoninatger.com/jeux-pedagogiques": "/jeux/",
}
EMBED_CADRE = ("antoninatger.github.io/", "dailymotion.com/", "videopress.com/")


# ---------------------------------------------------------------- utilitaires

def slugifier(s):
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "sans-titre"


# Compteurs écrits [[etablissements]], [[mediatheques]], [[structures]], [[interventions]], [[lieux]]
# dans les pages et references.yaml : remplacés par les chiffres de contenu/confiance.yaml.
RE_CHIFFRE = re.compile(r"\[\[(etablissements|mediatheques|structures|interventions|lieux)\]\]")
_CONFIANCE = {}


def confiance():
    if not _CONFIANCE:
        try:
            import synchroniser_confiance
            synchroniser_confiance.mettre_a_jour()
        except Exception as e:
            print(f"Confiance : non mis à jour ({e}).")
        c = yaml.safe_load((ICI / "contenu/confiance.yaml").read_text(encoding="utf-8")) or {}
        for k in ("etablissements", "mediatheques", "autres"):
            c[k] = c.get(k) or []
        c["chiffres"] = {"etablissements": len(c["etablissements"]), "mediatheques": len(c["mediatheques"]),
                         "structures": len(c["etablissements"]) + len(c["mediatheques"]),
                         # Bilan du Hub, arrondi à la dizaine inférieure : « plus de 670 », « plus de 240 ».
                         "interventions": int(c.get("interventions") or 0) // 10 * 10}
        c["chiffres"]["lieux"] = max(int(c.get("lieux") or 0), c["chiffres"]["structures"]) // 10 * 10
        _CONFIANCE.update(c)
    return _CONFIANCE


def avec_chiffres(txt):
    return RE_CHIFFRE.sub(lambda m: str(confiance()["chiffres"][m.group(1)]), txt) if "[[" in txt else txt


def lire_md(chemin):
    """→ (métadonnées, corps markdown)."""
    txt = avec_chiffres(chemin.read_text(encoding="utf-8"))
    m = RE_FRONT.match(txt)
    meta = yaml.safe_load(m.group(1)) if m else {}
    corps = txt[m.end():] if m else txt
    return (meta or {}), corps


def youtube_html(vid, titre=""):
    titre = html.escape(titre or "Vidéo")
    return (f'<div class="video" data-id="{vid}"><a class="video-lien" href="https://www.youtube.com/watch?v={vid}" '
            f'target="_blank" rel="noopener" aria-label="Lire la vidéo : {titre}">'
            f'<img loading="lazy" src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt="{titre}">'
            f'<span class="video-play" aria-hidden="true"></span></a></div>')


def embed_html(url):
    """Iframe de l'ancien site (hors YouTube) : cadre pour les jeux et vidéos, lien vers la page pour le reste."""
    for cle, page in EMBED_VERS_PAGE.items():
        if cle in url:
            return f'<p><a href="{page}">Voir la page {page}</a></p>'
    if any(h in url for h in EMBED_CADRE):
        u = html.escape(url)
        return (f'<div class="cadre-wrap"><iframe class="cadre" src="{u}" loading="lazy" allowfullscreen title="Contenu intégré"></iframe>'
                f'<p class="small"><a href="{u}" target="_blank" rel="noopener">Ouvrir en plein écran ↗</a></p></div>')
    return f'<p><a href="{html.escape(url)}" target="_blank" rel="noopener">Contenu intégré ↗</a></p>'


def rendre_md(corps):
    corps = RE_YT.sub(lambda m: youtube_html(m.group(1), (m.group(2) or "").strip()), corps)
    corps = RE_YT_MD.sub(lambda m: youtube_html(m.group(1)), corps)
    corps = RE_EMBED_MD.sub(lambda m: embed_html(m.group(1)), corps)
    corps = RE_PLEIN_ECRAN.sub("", corps)
    md = markdown.Markdown(extensions=MD_EXT, extension_configs=MD_CFG, output_format="html5")
    return lier_adresses_nues(md.convert(corps))


RE_ADRESSE_NUE = re.compile(r"(?<![\w/=\"'])https?://[^\s<>\"']+")


def _lien_nu(a):
    u, fin = a.group(0), ""
    # ponctuation finale hors du lien, sauf la parenthèse fermante d'une adresse qui en ouvre une (Wikipédia)
    while u and (u[-1] in ".,;:!?»]" or (u[-1] == ")" and u.count("(") < u.count(")"))):
        u, fin = u[:-1], u[-1] + fin
    return f'<a href="{u}">{u}</a>{fin}'


def lier_adresses_nues(h):
    """Adresses collées telles quelles dans un billet (souvent depuis LinkedIn) → liens cliquables.
    Seulement dans le texte, jamais dans une balise, un lien, du code ou un script."""
    morceaux = re.split(r"(<[^>]+>)", h)
    dans = 0
    for i, m in enumerate(morceaux):
        if m.startswith("<"):
            t = re.match(r"</?\s*([a-zA-Z0-9]+)", m)
            if t and t.group(1).lower() in ("a", "code", "pre", "script", "style", "iframe", "textarea"):
                if m.startswith("</"):
                    dans = max(0, dans - 1)
                elif not m.endswith("/>"):
                    dans += 1
        elif not dans and "http" in m:
            morceaux[i] = RE_ADRESSE_NUE.sub(_lien_nu, m)
    return "".join(morceaux)


def extrait_de(html_txt, n=200):
    t = re.sub(r"<[^>]+>", " ", html_txt)
    t = re.sub(r"https?://\S+", " ", html.unescape(t))   # adresses nues : illisibles dans un résumé
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[: n].rsplit(" ", 1)[0] + "…"


def date_fr(d):
    if isinstance(d, str):
        d = datetime.datetime.fromisoformat(d[:19])
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
    return f"{d.day} {mois[d.month - 1]} {d.year}"


def ecrire(chemin_url, contenu):
    """/a/b/ → _site/a/b/index.html ; /x.xml → _site/x.xml"""
    if chemin_url.endswith("/"):
        dest = SORTIE / chemin_url.strip("/") / "index.html"
    else:
        dest = SORTIE / chemin_url.lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(contenu, encoding="utf-8")


# ---------------------------------------------------------------- chargement

def charger_pages():
    pages = {}
    for f in sorted((ICI / "contenu/pages").glob("*.md")):
        meta, corps = lire_md(f)
        meta.setdefault("slug", f.stem)
        meta.setdefault("url", "/" if f.stem == "accueil" else f"/{meta['slug']}/")
        meta["html"] = rendre_md(corps)
        meta.setdefault("gabarit", "page.html")
        meta.setdefault("description", extrait_de(meta["html"], 160))
        # questions fréquentes (« faq: » dans l'en-tête) : affichées par page.html et balisées FAQPage
        for item in meta.get("faq") or []:
            item["r_html"] = rendre_md(item["r"])
        meta["faq_ld"] = [{"@type": "Question", "name": i["q"], "acceptedAnswer": {"@type": "Answer", "text": extrait_de(i["r_html"], 1000)}} for i in meta.get("faq") or []]
        pages[f.stem] = meta
    return pages


# ── Filtres de la page Interventions (27 septembre 2026) ──────────────────────
# Âge, cadre, durée et mode sont DÉDUITS des champs déjà écrits dans chaque fiche
# (publics, duree, distance). Une fiche peut les imposer elle-même, en clair :
#   ages: [primaire, college, lycee, superieur, adultes]
#   cadre: [scolaire, hors-scolaire]
#   formats: [1h, 2h]
#   presentiel: false        (intervention uniquement à distance)
AGES = ["primaire", "college", "lycee", "superieur", "adultes"]
_ADULTES = ("adulte", "parent", "famille", "senior", "enseignant", "cpe", "documentaliste", "formateur",
            "entreprise", "collectivite", "professionnel", "encadrant", "grand public", "teacher", "professional")


def _sans_accents(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if unicodedata.category(c) != "Mn")


def _ages_de(public):
    p = _sans_accents(public)
    trouves = []
    if re.search(r"\bcm[12]\b|primaire|\becole\b", p): trouves.append("primaire")
    if "college" in p: trouves.append("college")
    if re.search(r"lycee|\b2de\b|\bbts\b", p): trouves.append("lycee")
    if re.search(r"superieur|student|etudiant|\bbts\b", p): trouves.append("superieur")
    if any(m in p for m in _ADULTES): trouves.append("adultes")
    if "etablissements scolaires" in p or "schools" in p: trouves += ["college", "lycee"]
    # « CM1 → lycée » : tout ce qu'il y a entre les deux bouts.
    if "→" in p and len(trouves) >= 2:
        rangs = sorted(AGES.index(a) for a in trouves)
        trouves = AGES[rangs[0]:rangs[-1] + 1]
    return trouves


def facettes(meta):
    publics = meta.get("publics") or []
    ages = meta.get("ages")
    if not ages:
        ages = []
        for pub in publics:
            ages += [a for a in _ages_de(pub) if a not in ages]
    ages = [a for a in AGES if a in ages]
    cadre = meta.get("cadre")
    if not cadre:
        texte = _sans_accents(" ".join(map(str, publics)))
        cadre = []
        if any(a in ages for a in ("primaire", "college", "lycee")) or "scolaire" in texte or "enseignant" in texte:
            cadre.append("scolaire")
        if "adultes" in ages or "superieur" in ages or re.search(r"mediath|entreprise|collectivit|parent|famille|senior|grand public", texte):
            cadre.append("hors-scolaire")
    formats = meta.get("formats")
    if not formats:
        d = _sans_accents(meta.get("duree", ""))
        minutes = []
        for h, m in re.findall(r"(\d+)\s*h(?:\s*(\d+))?", d):
            minutes.append(int(h) * 60 + int(m or 0))
        minutes += [int(m) for m in re.findall(r"(\d+)\s*min", d)]
        formats = []
        if any(x <= 75 for x in minutes): formats.append("1h")
        if any(x >= 90 for x in minutes) or "demi-journee" in d: formats.append("2h")
    modes = []
    if meta.get("presentiel", True) is not False: modes.append("presentiel")
    if meta.get("distance"): modes.append("distanciel")
    return {"ages": ages, "cadre": cadre, "formats": formats, "modes": modes}


# Retours : à quelle intervention et dans quel type de lieu (22 octobre 2026).
# Sert aux filtres « Intervention » et « Lieu » des retours (page Interventions et fiches).
# Le lieu vient de la colonne « Cadre » de Retours.xlsx quand elle est remplie, sinon du
# nom de l'établissement ; un retour sans lieu reconnaissable prend celui des autres retours
# de la même séance (même date, même intervention).
LIEUX = [  # (slug, libellé au pluriel pour le filtre, motif reconnu dans « Cadre » ou l'établissement)
    ("scolaire", "Établissements scolaires", r"scolaire|college|lycee|ecole|\berea\b|\blp\b|institution|cite scolaire|\bbts\b|universit"),
    ("mediatheque", "Médiathèques", r"mediath|biblioth|\bmemo\b"),
    ("centre-social", "Centres sociaux", r"centre social|centres sociaux|\bmjc\b|maison de quartier|maison pour tous"),
    ("entreprise", "Entreprises", r"entreprise|societe"),
    ("collectivite", "Collectivités", r"collectivit|mairie|metropole|departement|region"),
]


def _lieu_de(*textes):
    t = _sans_accents(" ".join(str(x or "") for x in textes))
    for slug, _, motif in LIEUX:
        if re.search(motif, t):
            return slug
    return ""


def classer_retours(retours, fiches):
    titres = [(_sans_accents(f["titre"]), f) for f in fiches]
    for r in retours:
        r["intervention"] = r["intervention_titre"] = r["lieu"] = ""
        if r.get("type") == "jeu":
            continue
        sujet = _sans_accents(r.get("sujet")).strip()
        f = next((f for t, f in titres if t == sujet), None) or next((f for t, f in titres if sujet and t.startswith(sujet)), None)
        if f:
            r["intervention"], r["intervention_titre"] = f["slug"], f["titre"]
        r["lieu"] = _lieu_de(r.get("cadre")) or _lieu_de(r.get("etablissement")) or ("scolaire" if r.get("type") == "eleve" else "")
    for r in retours:
        if r.get("type") != "jeu" and not r["lieu"]:
            r["lieu"] = next((x["lieu"] for x in retours if x["lieu"] and x.get("date") == r.get("date")
                              and x.get("sujet") == r.get("sujet")), "")
    libelles = {slug: lib for slug, lib, _ in LIEUX}
    for r in retours:
        r["lieu_libelle"] = libelles.get(r["lieu"], "")
    return retours


def filtres_retours(liste):
    """Les choix des filtres : seulement ce qui a au moins un retour, dans l'ordre des fiches et de LIEUX."""
    interventions = list(dict.fromkeys((r["intervention"], r["intervention_titre"].split(" : ")[0]) for r in liste if r["intervention"]))
    lieux = [(slug, lib) for slug, lib, _ in LIEUX if any(r["lieu"] == slug for r in liste)]
    return {"intervention": interventions, "lieu": lieux}


def charger_interventions():
    fiches = []
    for f in sorted((ICI / "contenu/interventions").glob("*.md")):
        meta, corps = lire_md(f)
        meta.setdefault("slug", f.stem)
        meta["url"] = f"/interventions/{meta['slug']}/"
        meta["html"] = rendre_md(corps)
        meta.setdefault("ordre", 99)
        meta.setdefault("description", meta.get("sous_titre") or extrait_de(meta["html"], 160))
        meta["facettes"] = facettes(meta)
        fiches.append(meta)
    fiches.sort(key=lambda m: (m["ordre"], m["titre"]))
    return fiches


def charger_categories():
    p = ICI / CONF["blog"]["categories_fichier"]
    return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {"correspondance": {}, "surcharges": {}, "categories": {}}


def _maintenant_paris():
    """Heure de Paris, sans fuseau (les dates des billets sont écrites ainsi)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
    except Exception:
        return datetime.datetime.now()


def avec_fuseau(dt):
    """Date d'un billet (heure de Paris, écrite sans fuseau) → même instant, fuseau compris :
    le flux RSS et les données pour Google donnent alors la bonne heure (sinon décalée d'une ou deux heures)."""
    try:
        from zoneinfo import ZoneInfo
        return dt.replace(tzinfo=ZoneInfo("Europe/Paris"))
    except Exception:
        return dt.replace(tzinfo=datetime.timezone.utc)


def date_rss(dt):
    """Date au format des flux RSS (RFC 822), en anglais quelle que soit la langue de l'ordinateur."""
    import email.utils
    if dt.tzinfo is None:
        dt = avec_fuseau(dt)
    return email.utils.format_datetime(dt)


def cdata(h):
    """Texte placé dans <![CDATA[ … ]]> : seule la suite « ]]> » doit être coupée."""
    return Markup(str(h).replace("]]>", "]]]]><![CDATA[>"))


def charger_billets(cats):
    corr = cats.get("correspondance", {})
    surch = cats.get("surcharges", {}) or {}
    defaut = cats.get("par_defaut", "Décryptage d'actualité")
    billets = []
    for f in sorted((ICI / "contenu/blog").glob("*.md")):
        meta, corps = lire_md(f)
        if meta.get("brouillon"):
            continue
        d = meta.get("date")
        if isinstance(d, (datetime.date, datetime.datetime)):
            dt = d if isinstance(d, datetime.datetime) else datetime.datetime(d.year, d.month, d.day)
        else:
            dt = datetime.datetime.fromisoformat(str(d)[:19])
        if dt > _maintenant_paris():    # billet programmé (Séquenceur) : il attend sa date
            continue
        meta["dt"] = dt
        meta["date_fr"] = date_fr(dt)
        if not meta.get("slug"):   # absent ou vide (article créé dans le back-office) : on le tire du nom du fichier
            meta["slug"] = f.stem[11:] if re.match(r"\d{4}-\d{2}-\d{2}-", f.stem) else f.stem
        meta["url"] = f"/{dt:%Y/%m/%d}/{meta['slug']}/"
        # catégories : surcharge par slug, sinon correspondance, sinon défaut
        if meta["slug"] in surch:
            nouvelles = surch[meta["slug"]]
        else:
            nouvelles = []
            for c in meta.get("categories") or []:
                n = corr.get(c, c)
                if n and n not in nouvelles:
                    nouvelles.append(n)
            nouvelles = [c for c in nouvelles if c]
        meta["categories"] = nouvelles or [defaut]
        meta["html"] = rendre_md(corps)
        # extraits WordPress du type « Découvrez ici… Continuer la lecture → » : trop pauvres
        # pour Google, on reprend alors le début du billet
        meta["extrait"] = re.sub(r"\s*Continuer la lecture\s*(→|&rarr;)?\s*$", "", meta.get("extrait") or "").strip()
        meta["extrait"] = re.sub(r"\s+", " ", re.sub(r"https?://\S+", " ", meta["extrait"])).strip()   # adresses nues : illisibles (et trop larges sur téléphone)
        if len(meta["extrait"]) < 70:   # (sans les citations, souvent un tweet en tête de billet)
            meta["extrait"] = extrait_de(re.sub(r"<blockquote.*?</blockquote>", "", meta["html"], flags=re.S), 220)
        meta["image_une"] = normaliser_image(meta.get("image_une") or "")
        # vignette (accueil) : l'image à la une, sinon la première image du billet
        m_img = re.search(r'<img[^>]+src="([^"]+)"', meta["html"])
        meta["vignette"] = meta["image_une"] or (normaliser_image(m_img.group(1)) if m_img else "")
        billets.append(meta)
    billets.sort(key=lambda m: m["dt"], reverse=True)
    return billets


def texte_en_html(t):
    """Texte brut d'un commentaire → paragraphes HTML (échappés : aucun balisage des visiteurs ne passe)."""
    blocs = [b.strip() for b in re.split(r"\n\s*\n|\n", str(t or "").strip()) if b.strip()]
    return "".join("<p>" + html.escape(b) + "</p>" for b in blocs)


def attacher_commentaires(billets):
    """Commentaires sous chaque billet : ceux de l'ancien WordPress (par id_wordpress) puis ceux
    validés dans contenu/commentaires.yaml (par slug), dans l'ordre chronologique."""
    ancien = ICI / "contenu/commentaires_wordpress.json"
    nouveaux = ICI / "contenu/commentaires.yaml"
    wp = json.loads(ancien.read_text(encoding="utf-8")) if ancien.exists() else {}
    conf = (yaml.safe_load(nouveaux.read_text(encoding="utf-8")) or {}) if nouveaux.exists() else {}
    serveur = ICI / "contenu/commentaires.json"          # écrit par le serveur (bouton « Publier » du mail, page de modération)
    publies = json.loads(serveur.read_text(encoding="utf-8")) if serveur.exists() else {}
    masques = {str(m) for m in (conf.get("masques") or [])} | {str(m.get("cle")) for m in (publies.get("masques") or [])}
    par_slug = {}
    for c in (conf.get("commentaires") or []) + [dict(c, id=c.get("id")) for c in (publies.get("publies") or [])]:
        par_slug.setdefault(str(c.get("billet", "")).strip("/"), []).append(c)
    for b in billets:
        liste = []
        for c in wp.get(str(b.get("id_wordpress", "")), []):
            cle = "wp-" + str(c.get("date", ""))
            if c.get("type", "comment") != "comment" or str(c.get("date")) in masques or cle in masques:
                continue
            liste.append({"cle": cle, "texte": str(c.get("contenu") or ""), "nom": c.get("auteur") or "Anonyme", "dt": str(c.get("date", "")), "html": texte_en_html(c.get("contenu")),
                          "reponse": bool(c.get("en_reponse_a")), "auteur_site": (c.get("auteur") or "").strip() == "Antonin Atger"})
        for c in par_slug.get(b["slug"], []):
            d = str(c.get("date", ""))
            cle = str(c.get("id") or ("site-" + d + "-" + str(c.get("nom", ""))))
            if cle in masques:
                continue
            liste.append({"cle": cle, "texte": str(c.get("texte") or ""), "nom": c.get("nom") or "Anonyme", "dt": d, "html": texte_en_html(c.get("texte")), "reponse": False, "auteur_site": False})
            if c.get("reponse"):
                liste.append({"cle": cle + "-reponse", "texte": str(c.get("reponse") or ""), "nom": "Antonin Atger", "dt": d + "~", "html": texte_en_html(c.get("reponse")), "reponse": True, "auteur_site": True})
        liste.sort(key=lambda c: c["dt"])
        for c in liste:
            try:
                c["date_fr"] = date_fr(c["dt"].rstrip("~")[:10])
            except ValueError:
                c["date_fr"] = ""
        b["commentaires"] = liste


def copier_dossier(src, dst):
    """Copie `src` dans `dst` en sautant les fichiers déjà présents et identiques
    (même taille, pas plus anciens) : une reconstruction ne recopie que le neuf."""
    import os
    for racine, _, fichiers in os.walk(src):
        cible = Path(dst) / Path(racine).relative_to(src)
        cible.mkdir(parents=True, exist_ok=True)
        for nom in fichiers:
            a, b = Path(racine) / nom, cible / nom
            try:
                sa, sb = a.stat(), b.stat()
                if sa.st_size == sb.st_size and sb.st_mtime >= sa.st_mtime - 1:
                    continue
            except FileNotFoundError:
                pass
            shutil.copy2(a, b)


# ---------------------------------------------------------------- jeux copiés depuis leurs dépôts

JEUX_EXCLUS = {".git", ".github", ".claude", "_prive", "__pycache__"}
JEUX_EXT_EXCLUES = {".md", ".py", ".ps1", ".bat", ".docx", ".txt", ".pst", ".xlsx"}
JEUX_TEXTE = {".html", ".js", ".css"}
RE_CANONIQUE = re.compile(r'<link[^>]+rel=["\']canonical', re.I)
RE_CANONIQUE_URL = re.compile(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', re.I)


def trouver_depot(nom):
    """_sources/nom (GitHub Actions), sinon le dossier voisin ..\\nom ou ..\\jeux\\nom (poste d'Antonin)."""
    for d in (ICI / "_sources" / nom, ICI.parent / nom, ICI.parent / "jeux" / nom):
        if d.is_dir() and any(d.glob("*.html")):
            return d
    return None


JEUX_ABSENTS = []   # préfixes (/jeux/…) des dépôts introuvables en local : copiés en ligne par GitHub Actions


def copier_jeux():
    """Recopie les jeux en accès libre (site.yaml → jeux_copies) sous /jeux/…, adresses réécrites vers antoninatger.com.
    Renvoie les adresses des pages copiées, pour le plan du site."""
    import urllib.parse
    urls = []
    for bloc in CONF.get("jeux_copies") or []:
        src = trouver_depot(bloc["depot"])
        if not src:
            print(f"  jeux : dépôt « {bloc['depot']} » absent en local : pas copié ici, GitHub le recopie à la mise en ligne")
            JEUX_ABSENTS.append(bloc["vers"])
            continue
        vers = bloc["vers"]
        ancienne = f"https://antoninatger.github.io/{bloc['depot']}/"
        exclus = JEUX_EXCLUS | set(bloc.get("exclure") or [])
        elements = bloc.get("elements")
        # adresses github.io à réécrire : tout le dépôt, ou seulement les éléments copiés
        remplacements = [("https://antoninatger.github.io/jeux/partage.js", "/jeux/partage.js")]
        if elements:
            for e in elements:
                for forme in {e, urllib.parse.quote(e)}:
                    remplacements.append((ancienne + forme, CONF["url"] + vers + forme))
        else:
            remplacements.append((ancienne, CONF["url"] + vers))
        remplacements.append(("https://antoninatger.github.io/fakemetre/", CONF["url"] + "/jeux/fakemetre/"))
        fichiers = []
        for e in elements or [p.name for p in src.iterdir()]:
            p = src / e
            if p.name in exclus or not p.exists():
                if not p.exists():
                    print(f"  ! jeux : {bloc['depot']}/{e} n'existe pas")
                continue
            fichiers += [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file()]
        n = 0
        for f in fichiers:
            rel = f.relative_to(src)
            if any(part in exclus or part.startswith("_") for part in rel.parts) or f.suffix.lower() in JEUX_EXT_EXCLUES:
                continue
            dest = SORTIE / vers.strip("/") / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if f.suffix.lower() in JEUX_TEXTE:
                s = f.read_text(encoding="utf-8")
                for a, b in remplacements:
                    s = s.replace(a, b)
                url_page = vers + "/".join(urllib.parse.quote(x) for x in rel.parts)
                if f.suffix.lower() == ".html":
                    if url_page.endswith("/index.html"):
                        url_page = url_page[:-len("index.html")]
                    # pas dans le plan du site : les redirections, et les pages dont l'adresse
                    # canonique en désigne une autre (faux-messages.html → /jeux/fausses-conversations/creer/)
                    canon = RE_CANONIQUE_URL.search(s)
                    ailleurs = canon and urllib.parse.unquote(canon.group(1)) != urllib.parse.unquote(CONF["url"] + url_page)
                    if 'http-equiv="refresh"' not in s and not ailleurs:
                        urls.append(url_page)
                    if 'http-equiv="refresh"' not in s:
                        if not RE_CANONIQUE.search(s):
                            s = s.replace("</head>", f'<link rel="canonical" href="{CONF["url"]}{url_page}">\n</head>', 1)
                dest.write_text(s, encoding="utf-8")
            else:
                shutil.copy2(f, dest)
            n += 1
        print(f"  jeux : {n} fichiers de « {bloc['depot']} » → {vers}")
    return urls


GALERIE_DEPOT = ICI / "galerie-a-ajouter"
GALERIE_IMG = ICI / "images" / "galerie"
GALERIE_YAML = ICI / "contenu" / "galerie.yaml"


def preparer_galerie():
    """Photos déposées dans galerie-a-ajouter/ : réduites dans images/galerie/ (grande + vignette)
    et inscrites en tête de contenu/galerie.yaml avec une légende vide (donc pas encore affichées)."""
    if not GALERIE_DEPOT.is_dir():
        return
    photos = sorted(p for p in GALERIE_DEPOT.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    a_faire = [p for p in photos if not (GALERIE_IMG / f"{slugifier(p.stem) or 'photo'}.jpg").exists()]
    if not a_faire:
        return
    try:
        from PIL import Image, ImageOps
    except ImportError:
        print("Galerie : Pillow n'est pas installé, lancez « 0 - Installer » puis reconstruisez.")
        return
    GALERIE_IMG.mkdir(parents=True, exist_ok=True)
    nouvelles = []
    for p in a_faire:
        nom = slugifier(p.stem) or "photo"
        try:
            im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        except Exception as e:
            print(f"Galerie : {p.name} illisible ({e}).")
            continue
        for suffixe, larg in (("", 1600), ("-vignette", 720)):
            c = im.copy()
            c.thumbnail((larg, larg * 2), Image.LANCZOS)
            c.save(GALERIE_IMG / f"{nom}{suffixe}.jpg", quality=80, optimize=True, progressive=True)
        nouvelles.append(nom)
    if not nouvelles:
        return
    texte = GALERIE_YAML.read_text(encoding="utf-8") if GALERIE_YAML.exists() else "photos:\n"
    bloc = "".join(f'  - fichier: {n}\n    legende: ""\n    credit: ""\n' for n in nouvelles)
    if re.search(r"^photos:[ \t]*(\[\])?[ \t]*$", texte, re.M):
        texte = re.sub(r"^photos:[ \t]*(\[\])?[ \t]*\n?", "photos:\n" + bloc, texte, count=1, flags=re.M)
    else:
        texte += "\nphotos:\n" + bloc
    GALERIE_YAML.write_text(texte, encoding="utf-8", newline="")
    print(f"Galerie : {len(nouvelles)} photo(s) ajoutée(s). Écrivez leur légende dans contenu/galerie.yaml ; "
          "elles restent cachées en attendant.")


def charger_galerie():
    if not GALERIE_YAML.exists():
        return []
    photos = (yaml.safe_load(GALERIE_YAML.read_text(encoding="utf-8")) or {}).get("photos") or []
    ok, sans = [], 0
    for p in photos:
        if not p or not p.get("fichier"):
            continue
        if not str(p.get("legende") or "").strip():
            sans += 1
            continue
        if not (GALERIE_IMG / f"{p['fichier']}.jpg").exists():
            print(f"Galerie : image introuvable pour « {p['fichier']} ».")
            continue
        ok.append(p)
    if sans:
        print(f"Galerie : {sans} photo(s) sans légende, non affichée(s) (contenu/galerie.yaml).")
    return ok


def normaliser_image(src):
    if not src:
        return ""
    src = src.replace("../images/", "/images/uploads/")
    return src


# ---------------------------------------------------------------- miniatures

MINI_CACHE = ICI / "_miniatures"          # réutilisées d'une construction à l'autre sur le PC (non versionné)
MINI_URL = "/images/mini"
MINI_FAITES = set()


def _source_image(src):
    """Chemin du fichier d'une image du site (/images/…, /static/…), ou None."""
    if not src or not src.startswith("/") or src.startswith("//"):
        return None
    chemin = urllib.parse.unquote(src.split("?")[0].split("#")[0]).lstrip("/")
    for f in (ICI / chemin, ICI / "static" / chemin):
        if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            return f
    return None


LOURDE = 150_000   # octets : au-delà, une image déjà petite en pixels est quand même convertie en WebP


_TAILLES_SOURCES = None


def _tailles_sources():
    """Poids des images d'origine au moment où leurs miniatures ont été faites (_miniatures/sources.json).
    Sur GitHub, les fichiers fraîchement récupérés sont tous « plus récents » que les miniatures gardées
    en cache : c'est ce poids qui dit si l'image a vraiment changé."""
    global _TAILLES_SOURCES
    if _TAILLES_SOURCES is None:
        try:
            _TAILLES_SOURCES = json.loads((MINI_CACHE / "sources.json").read_text(encoding="utf-8"))
        except Exception:
            _TAILLES_SOURCES = {}
    return _TAILLES_SOURCES


def _perimee(f, cache, largeur, rel):
    cle = f"{largeur}/{rel.as_posix()}"
    taille = f.stat().st_size
    connue = _tailles_sources().get(cle)
    if connue is not None:
        perimee = connue != taille
    else:
        perimee = cache.stat().st_mtime < f.stat().st_mtime
    _tailles_sources()[cle] = taille
    return perimee


def miniature(src, largeur):
    """Version réduite (WebP) d'une image du site, à `largeur` pixels au plus. Renvoie son adresse,
    ou l'image d'origine si elle est déjà assez petite (en pixels et en poids) ou ne peut pas être réduite."""
    f = _source_image(src)
    if not f:
        return src
    rel = f.relative_to(ICI).with_suffix(".webp")
    cache = MINI_CACHE / str(largeur) / rel
    try:
        if not cache.exists() or _perimee(f, cache, largeur, rel):
            from PIL import Image, ImageOps
            with Image.open(f) as im:
                if im.width <= largeur * 1.15 and f.stat().st_size < LOURDE:   # gain négligeable : on garde l'original
                    return src
                im = ImageOps.exif_transpose(im)
                im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
                im.thumbnail((largeur, largeur * 4), Image.LANCZOS)
                cache.parent.mkdir(parents=True, exist_ok=True)
                im.save(cache, "WEBP", quality=80, method=4)
                _tailles_sources()[f"{largeur}/{rel.as_posix()}"] = f.stat().st_size
    except Exception as e:
        print(f"  ! miniature impossible pour {src} ({e})")
        return src
    MINI_FAITES.add((largeur, rel))
    return f"{MINI_URL}/{largeur}/" + urllib.parse.quote(rel.as_posix())


def image_reduite(src, largeurs, sizes, original=False):
    """Attributs src, srcset et sizes d'une <img> : le navigateur choisit la plus petite version suffisante
    pour la taille à l'écran (sizes) et la densité de l'écran."""
    f = _source_image(src)
    if not f:
        return Markup(f'src="{escape(src)}"')
    try:
        from PIL import Image
        with Image.open(f) as im:
            larg_orig = im.width
    except Exception:
        return Markup(f'src="{escape(src)}"')
    choix = [(miniature(src, l), l) for l in largeurs if l * 1.15 < larg_orig]
    if not choix and f.stat().st_size >= LOURDE:
        # petite en pixels mais lourde (souvent une capture PNG) : même taille, en WebP
        choix = [(miniature(src, larg_orig), larg_orig)]
    choix = [(u, l) for u, l in choix if u != src]      # réduction impossible (fichier abîmé…) : écartée
    if original and choix and choix[-1][1] < larg_orig:
        # pleine largeur aussi (écrans haute densité), en WebP si l'original est lourd
        choix.append((miniature(src, larg_orig), larg_orig))
    if not choix:
        return Markup(f'src="{escape(src)}"')
    srcset = ", ".join(f"{escape(u)} {l}w" for u, l in choix)
    return Markup(f'src="{escape(choix[-1][0])}" srcset="{srcset}" sizes="{escape(sizes)}"')


RE_IMG = re.compile(r"<img\b[^>]*>", re.I)


def dimensions_image(src):
    """(largeur, hauteur) d'une image du site, ou None."""
    f = _source_image(src)
    if not f:
        return None
    try:
        from PIL import Image
        with Image.open(f) as im:
            return im.size
    except Exception:
        return None


def alleger_images(h, sizes="(min-width: 800px) 720px, 100vw", largeurs=(480, 800, 1200), premiere_visible=True):
    """Images d'un billet : version WebP à la bonne taille (srcset), dimensions (la page ne saute pas
    pendant le chargement), chargement différé hors de la première. Le fichier d'origine n'est pas touché ;
    seule la page servie change. Les images d'autres sites restent telles quelles (chargement différé en plus)."""
    compte = [0]

    def une(m):
        balise = m.group(0)
        compte[0] += 1
        ms = re.search(r'\ssrc="([^"]+)"', balise)
        if not ms or "srcset=" in balise:
            return balise
        src = html.unescape(ms.group(1))
        attrs = ""
        if src.startswith("/") and not src.startswith("//"):
            dims = dimensions_image(src)
            if dims and not re.search(r"\swidth=", balise):
                attrs += f' width="{dims[0]}" height="{dims[1]}"'
            reduite = str(image_reduite(src, list(largeurs), sizes, original=True))
            if "srcset=" in reduite:
                balise = balise.replace(ms.group(0), " " + reduite, 1)
        if "loading=" not in balise:
            attrs += ' decoding="async"' if (premiere_visible and compte[0] == 1) else ' loading="lazy" decoding="async"'
        return balise[:-1].rstrip("/").rstrip() + attrs + ">"

    return RE_IMG.sub(une, h)


def copier_miniatures():
    if _TAILLES_SOURCES:
        MINI_CACHE.mkdir(exist_ok=True)
        (MINI_CACHE / "sources.json").write_text(json.dumps(_TAILLES_SOURCES, sort_keys=True), encoding="utf-8")
    for largeur, rel in MINI_FAITES:
        dest = SORTIE / MINI_URL.strip("/") / str(largeur) / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(MINI_CACHE / str(largeur) / rel, dest)
    if MINI_FAITES:
        print(f"  miniatures : {len(MINI_FAITES)} images réduites")


# ---------------------------------------------------------------- construction

def construire(verifier=False):
    if SORTIE.exists():
        try:
            shutil.rmtree(SORTIE)
        except PermissionError:
            print("(_site/ ne peut pas être vidé ici : les fichiers sont réécrits par-dessus)")
    SORTIE.mkdir(exist_ok=True)
    env = Environment(loader=FileSystemLoader(str(ICI / "gabarits")), autoescape=select_autoescape(["html", "xml"]), trim_blocks=True, lstrip_blocks=True)
    env.filters["date_fr"] = date_fr
    env.filters["slug"] = slugifier
    env.filters["avec_fuseau"] = avec_fuseau
    env.filters["date_rss"] = date_rss
    env.filters["cdata"] = cdata
    env.globals["site"] = CONF
    env.globals["annee"] = datetime.date.today().year
    env.globals["youtube"] = lambda vid, titre="": youtube_html(vid, titre)
    env.globals["image_reduite"] = image_reduite
    env.globals["dimensions"] = dimensions_image
    env.filters["miniature"] = miniature

    preparer_galerie()
    pages = charger_pages()
    fiches = charger_interventions()
    cats = charger_categories()
    billets = charger_billets(cats)
    refs = yaml.safe_load(avec_chiffres((ICI / "contenu/references.yaml").read_text(encoding="utf-8")))
    redirs = yaml.safe_load((ICI / "contenu/redirections.yaml").read_text(encoding="utf-8")) or {}
    redirs = {a: vers_rubrique(v) for a, v in redirs.items()}
    # Retours d'intervention : relus dans Retours.xlsx quand il est là (sur le PC),
    # sinon on garde le retours.yaml déjà publié (sur GitHub).
    try:
        import extraire_retours
        extraire_retours.mettre_a_jour()
    except Exception as e:
        print(f"Retours : non mis à jour ({e}).")
    f_retours = ICI / "contenu/retours.yaml"
    retours = (yaml.safe_load(f_retours.read_text(encoding="utf-8")) or {}).get("retours", []) if f_retours.exists() else []
    classer_retours(retours, fiches)
    env.globals["filtres_retours"] = filtres_retours

    # catégories du blog : nom → {slug, description, billets}
    categories = {}
    for nom, info in (cats.get("categories") or {}).items():
        categories[nom] = {"nom": nom, "slug": info.get("slug") or slugifier(nom), "anciens_slugs": info.get("anciens_slugs") or [], "description": info.get("description", ""), "billets": [], "ordre": info.get("ordre", 99), "pilier": info.get("pilier", ""), "voir_tout": info.get("voir_tout") or ""}
    for b in billets:
        for c in b["categories"]:
            categories.setdefault(c, {"nom": c, "slug": slugifier(c), "description": "", "billets": [], "ordre": 99})
            categories[c]["billets"].append(b)
    for c in categories.values():
        c["url"] = f"{RUBRIQUE}{c['slug']}/"
    cats_ordonnees = sorted(categories.values(), key=lambda c: (c["ordre"], c["nom"]))
    env.globals["categories"] = cats_ordonnees
    env.globals["interventions"] = fiches
    env.globals["pages"] = pages
    env.globals["refs"] = refs
    env.globals["retours"] = retours
    env.globals["confiance"] = confiance()
    env.globals["galerie_accueil"] = charger_galerie()[:6]   # accueil : bande qui défile au scroll
    # vrai si le fichier existe dans le site (ex. image pas encore rapatriée → on ne l'affiche pas)
    env.tests["existe"] = lambda chemin: bool(chemin) and ((ICI / chemin.lstrip("/")).exists() or (ICI / "static" / chemin.lstrip("/")).exists())
    env.globals["existe"] = lambda chemin: bool(chemin) and ((ICI / chemin.lstrip("/")).exists() or (ICI / "static" / chemin.lstrip("/")).exists())
    env.globals["derniers_billets"] = billets[:4]

    # chroniques : thèmes (contenu/themes.yaml + « themes: » dans l'en-tête d'un billet)
    f_themes = ICI / "contenu/themes.yaml"
    th = yaml.safe_load(f_themes.read_text(encoding="utf-8")) if f_themes.exists() else {}
    defs, classement = th.get("themes") or {}, th.get("billets") or {}
    for b in billets:
        cles = list(b.get("themes") or []) + list(classement.get(b["slug"], []))
        vus = []
        for k in cles:
            if k in defs and k not in vus: vus.append(k)
        b["themes"] = [{"cle": k, "nom": defs[k]["nom"], "description": defs[k].get("description", "")} for k in vus]
        b["annee"] = b["dt"].year
    chroniques = [b for b in billets if b["themes"]]
    themes_liste = [{"cle": k, "nom": d["nom"], "description": d.get("description", ""),
                     "nombre": sum(1 for b in chroniques if any(t["cle"] == k for t in b["themes"]))} for k, d in defs.items()]
    env.globals["themes_liste"] = themes_liste

    # page « Nouvelles et poèmes »
    f_ecrits = ICI / "contenu/ecrits.yaml"
    par_slug = {b["slug"]: b for b in billets}
    ecrits = []
    for g in (yaml.safe_load(f_ecrits.read_text(encoding="utf-8")) or {}).get("groupes", []) if f_ecrits.exists() else []:
        elements = []
        for nom in g.get("pages") or []:
            p = pages.get(nom)
            if p: elements.append({"titre": p.get("titre", nom), "url": p["url"], "date": "", "extrait": p.get("description", "")})
        for s in g.get("billets") or []:
            b = par_slug.get(s)
            if b: elements.append({"titre": b["titre"], "url": b["url"], "date": b["date_fr"], "extrait": b["extrait"]})
            else: print(f"Nouvelles et poèmes : billet introuvable « {s} » (contenu/ecrits.yaml)")
        ecrits.append({**g, "elements": elements})

    def rendre(gabarit, url, **ctx):
        ctx.setdefault("url", url)
        ctx.setdefault("canonique", CONF["url"].rstrip("/") + url)
        ecrire(url, env.get_template(gabarit).render(**ctx))

    # pages ; « photos: » dans l'en-tête = noms de fichiers de la galerie, affichés sous le texte
    galerie_par_nom = {g["fichier"]: g for g in charger_galerie()}
    for nom, p in pages.items():
        p["galerie"] = [galerie_par_nom[f] for f in p.get("photos") or [] if f in galerie_par_nom]
        image = p.get("image") or (f"/images/galerie/{p['galerie'][0]['fichier']}.jpg" if p["galerie"] else None)
        rendre(p["gabarit"], p["url"], page={**p, "html": alleger_images(p.get("html") or "", premiere_visible=False)} if p.get("html") else p, titre=p.get("titre", ""), description=p.get("description", ""), image=image)
    # interventions
    rendre("interventions.html", "/interventions/", titre="Interventions", titre_seo="Interventions scolaires sur les fake news, la désinformation et l'esprit critique", description="Conférences et ateliers d'esprit critique, du CM1 au lycée, en médiathèque, en centre social et en entreprise. À Lyon, à Paris, et à distance partout ailleurs.", fiches=fiches, galerie=charger_galerie())
    # fiche PDF à transmettre, une par intervention (fiches_pdf.py, gabarits/fiche-pdf.html)
    import fiches_pdf
    fiches_pdf.generer(fiches, env, CONF, refs, retours, confiance()["chiffres"], SORTIE)
    for i, f in enumerate(fiches):
        autres = [x for x in fiches if x is not f and not x.get("hors_catalogue")][:3]
        rendre("intervention.html", f["url"], page=f, titre=f["titre"], description=f["description"], image=f.get("image") or f.get("visuel"), autres=autres)
    # blog : liste paginée, catégories, billets
    par_page = int(CONF["blog"].get("par_page", 12))
    def paginer(liste, base, gabarit, **ctx):
        n = max(1, math.ceil(len(liste) / par_page))
        for p in range(1, n + 1):
            url = base if p == 1 else f"{base}page/{p}/"
            rendre(gabarit, url, billets=liste[(p - 1) * par_page: p * par_page], page_num=p, pages_total=n, base=base, **ctx)
    paginer(billets, RUBRIQUE, "blog.html", titre=CONF["blog"]["titre"], description="Analyses, actualités des interventions, conseils d'écriture et textes d'Antonin Atger.")
    for c in cats_ordonnees:
        # « voir_tout » (categories.yaml) : une page du site liste déjà tous les billets de la catégorie
        # (Écrits → /ecrits/). Les pages de la catégorie la désignent comme adresse canonique, sinon
        # Google les tient pour des doublons et choisit seul (Search Console, 14 décembre 2026).
        extra = {"canonique": CONF["url"].rstrip("/") + c["voir_tout"]} if c.get("voir_tout") else {}
        paginer(c["billets"], c["url"], "blog.html", titre=c["nom"], description=c["description"] or f"Les billets de la catégorie {c['nom']}.", categorie=c, **extra)
    rendre("chroniques.html", "/chroniques/", titre="Chroniques de l'actualité",
           description="Complotisme, rhétorique, désinformation, réseaux sociaux : les chroniques d'Antonin Atger, classées par thème.",
           chroniques=chroniques)
    rendre("ecrits.html", "/ecrits/", titre="Nouvelles et poèmes",
           description="Les nouvelles, poèmes et textes d'Antonin Atger publiés depuis 2012, dont les Nouvelles du confinement.",
           ecrits=ecrits)
    attacher_commentaires(billets)
    for i, b in enumerate(billets):
        precedent = billets[i + 1] if i + 1 < len(billets) else None
        suivant = billets[i - 1] if i > 0 else None
        cats_b = [categories[c] for c in b["categories"] if c in categories]
        rendre("billet.html", b["url"], page={**b, "html": alleger_images(b["html"], premiere_visible=not b["image_une"])}, titre=b["titre"], description=b["extrait"][:160], image=b["image_une"] or b["vignette"], precedent=precedent, suivant=suivant, cats=cats_b)
    # flux, plan, robots, 404, redirections, CNAME
    ecrire("/feed.xml", env.get_template("feed.xml").render(billets=billets[:20], maj=datetime.datetime.now(datetime.timezone.utc)))
    urls = ["/", "/interventions/", RUBRIQUE, "/chroniques/", "/ecrits/"] + [p["url"] for p in pages.values() if p["url"] != "/" and not p.get("noindex")] + [f["url"] for f in fiches] + [c["url"] for c in cats_ordonnees if not c.get("voir_tout")] + [b["url"] for b in billets]
    urls += copier_jeux()
    dates = {b["url"]: f"{b['dt']:%Y-%m-%d}" for b in billets}
    ecrire("/sitemap.xml", env.get_template("sitemap.xml").render(urls=urls, dates=dates))
    copier_miniatures()
    ecrire("/robots.txt", f"User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: {CONF['url']}/sitemap.xml\n")
    # index des commentaires affichés (pour la page de modération du serveur), les plus récents d'abord
    index = [{"cle": c["cle"], "titre": b["titre"], "url": b["url"], "nom": c["nom"], "date_fr": c.get("date_fr", ""), "dt": c["dt"],
              "extrait": (c["texte"][:140] + "…") if len(c["texte"]) > 140 else c["texte"]} for b in billets for c in b.get("commentaires", [])]
    index.sort(key=lambda c: c["dt"], reverse=True)
    ecrire("/commentaires-index.json", json.dumps(index, ensure_ascii=False))
    # back-office : /admin/ (Decap CMS), réglé par site.yaml → admin → serveur
    themes_bo = (yaml.safe_load((ICI / "contenu/themes.yaml").read_text(encoding="utf-8")) or {}).get("themes", {})
    simples = [{"nom": n, "titre": p.get("titre", n)} for n, p in sorted((p["slug"], p) for p in pages.values())
               if n not in ("accueil", "livres")]
    ecrire("/admin/config.yml", env.get_template("admin-config.yml").render(site=CONF, themes=themes_bo, pages_simples=simples))
    ecrire("/admin/", env.get_template("admin.html").render(site=CONF))
    (SORTIE / "404.html").write_text(env.get_template("404.html").render(titre="Page introuvable", url="/404.html", canonique=CONF["url"] + "/404.html"), encoding="utf-8")
    for ancienne, nouvelle in anciennes_adresses_wordpress(billets, categories, redirs).items():
        if not (SORTIE / ancienne.strip("/") / "index.html").exists():
            ecrire(ancienne, env.get_template("redirection.html").render(vers=nouvelle))
    for ancienne, nouvelle in redirs.items():
        ecrire(ancienne if ancienne.endswith("/") else ancienne + "/", env.get_template("redirection.html").render(vers=nouvelle))
    if (ICI / "CNAME").exists():
        shutil.copy(ICI / "CNAME", SORTIE / "CNAME")
    (SORTIE / ".nojekyll").write_text("")
    # fichiers statiques
    copier_dossier(ICI / "static", SORTIE / "static")
    # outils autonomes (pages HTML complètes) servis à leur chemin : outils/jeux/x/ → /jeux/x/
    if (ICI / "outils").exists():
        copier_dossier(ICI / "outils", SORTIE)
    if (ICI / "images").exists():
        copier_dossier(ICI / "images", SORTIE / "images")

    # PDF de l'ancien WordPress encore demandés à leur adresse d'origine (/wp-content/uploads/…) :
    # une meta refresh ne marche pas pour un PDF, on en sert une copie (3 fichiers, moins de 4 Mo).
    for pdf in (ICI / "images" / "uploads").rglob("*.pdf"):
        dest = SORTIE / "wp-content" / "uploads" / pdf.relative_to(ICI / "images" / "uploads")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, dest)
    completer_balises()

    n_html = sum(1 for _ in SORTIE.rglob("*.html"))
    print(f"Site construit : {n_html} pages HTML, {len(billets)} billets, {len(fiches)} interventions, {len(cats_ordonnees)} catégories → {SORTIE}")
    if verifier:
        verifier_liens()


def slug_wordpress(s):
    """Slug d'étiquette à la manière de WordPress : apostrophes supprimées (« L'odyssée » → lodyssee)."""
    return slugifier(re.sub(r"['’]", "", str(s)))


def anciennes_adresses_wordpress(billets, categories, redirs):
    """Archives de l'ancien WordPress que Google visite encore (export Search Console des 404, 9 novembre 2026) :
    étiquettes, pages d'archives, pages auteur et flux de chaque billet. Une page de redirection pour chacune,
    vers l'équivalent le plus proche. Les entrées écrites à la main dans redirections.yaml restent prioritaires.
    Les paramètres (?share=twitter, ?mon=7&yr=2023…) n'ont pas besoin d'être traités : GitHub Pages les ignore."""
    par_nom = {c["nom"]: c["url"] for c in categories.values()}
    vers = {}
    # /page/N/ (accueil paginé) et /author/antoninatger/page/N/ → le blog
    n_pages = max(2, math.ceil(len(billets) / 10)) + 5
    for n in range(2, n_pages + 1):
        vers[f"/page/{n}/"] = RUBRIQUE
        vers[f"/author/antoninatger/page/{n}/"] = RUBRIQUE
    # /category/x/page/N/ → même destination que /category/x/
    for ancienne, nouvelle in redirs.items():
        if ancienne.startswith("/category/"):
            for n in range(2, n_pages + 1):
                vers[f"{ancienne.rstrip('/')}/page/{n}/"] = nouvelle
    # anciennes adresses de la rubrique (/blog/, /blog/page/N/, /blog/categorie/…) → la nouvelle
    for ancien in CONF["blog"].get("anciens_chemins") or []:
        if ancien == RUBRIQUE:
            continue
        par_page = int(CONF["blog"].get("par_page", 12))
        n_rub = max(1, math.ceil(len(billets) / par_page))
        vers[ancien] = RUBRIQUE
        for n in range(2, n_rub + 4):   # quelques pages de plus : le nombre de pages a pu baisser
            vers[f"{ancien}page/{n}/"] = f"{RUBRIQUE}page/{n}/" if n <= n_rub else RUBRIQUE
        for c in categories.values():
            n_cat = max(1, math.ceil(len(c["billets"]) / par_page))
            vers[f"{ancien}{c['slug']}/"] = c["url"]
            for n in range(2, n_rub + 4):
                vers[f"{ancien}{c['slug']}/page/{n}/"] = f"{c['url']}page/{n}/" if n <= n_cat else c["url"]
    # catégories renommées : ancien slug (sous la rubrique actuelle et ses anciens chemins) → la catégorie
    for c in categories.values():
        n_cat = max(1, math.ceil(len(c["billets"]) / int(CONF["blog"].get("par_page", 12))))
        for base in [RUBRIQUE] + list(CONF["blog"].get("anciens_chemins") or []):
            for s in c.get("anciens_slugs") or []:
                vers[f"{base}{s}/"] = c["url"]
                for n in range(2, n_cat + 4):
                    vers[f"{base}{s}/page/{n}/"] = f"{c['url']}page/{n}/" if n <= n_cat else c["url"]
    # /AAAA/MM/JJ/billet/feed/ → le billet
    for b in billets:
        vers[b["url"].rstrip("/") + "/feed/"] = b["url"]
    # /tag/x/ (et ses pages, son flux) → la catégorie la plus fréquente parmi les billets qui portaient l'étiquette
    compte = {}
    for b in billets:
        for e in b.get("etiquettes") or []:
            slug = slug_wordpress(e)
            if slug == "sans-titre":
                continue
            c = compte.setdefault(slug, {})
            for nom in b["categories"]:
                c[nom] = c.get(nom, 0) + 1
            c[""] = c.get("", 0) + 1
    for slug, c in compte.items():
        total = c.pop("")
        cible = par_nom.get(max(c, key=c.get), RUBRIQUE) if c else RUBRIQUE
        vers[f"/tag/{slug}/"] = cible
        vers[f"/tag/{slug}/feed/"] = cible
        for n in range(2, math.ceil(total / 10) + 1):
            vers[f"/tag/{slug}/page/{n}/"] = cible
    return {a: v for a, v in vers.items() if a not in redirs}


RE_ROBOTS_NOINDEX = re.compile(r'<meta[^>]+name=["\']robots["\'][^>]*noindex[^>]*>\n?', re.I)
RE_CANONIQUE_HREF = re.compile(r'(<link[^>]+rel=["\']canonical["\'][^>]*href=["\'])([^"\']+)', re.I)


RE_OG_IMAGE = re.compile(r'<meta[^>]+property=["\']og:image["\']', re.I)
RE_META_DESC = re.compile(r'<meta[^>]+name=["\']description["\'][^>]*content="([^"]*)"', re.I)
RE_TITRE_HTML = re.compile(r'<title[^>]*>([^<]*)</title>', re.I)


def completer_partage_jeu(s, url_page):
    """Page de jeu autonome sous /jeux/… sans image de partage : on lui ajoute titre, description,
    image, adresse et carte X (Open Graph), d'après site.yaml → partage_jeux (préfixe le plus long).
    Ce que la page dit déjà d'elle-même (titre, description) passe avant ce qui est écrit dans site.yaml."""
    import urllib.parse
    if RE_OG_IMAGE.search(s):
        return s
    chemin = urllib.parse.unquote(url_page)
    cles = [k for k in (CONF.get("partage_jeux") or {}) if chemin.startswith(k)]
    if not cles:
        return s
    reglage = CONF["partage_jeux"][max(cles, key=len)]
    m = RE_TITRE_HTML.search(s)
    titre = html.unescape(m.group(1)).strip() if m and "${" not in m.group(1) else ""
    titre = reglage.get("titre") or titre or CONF["titre"]
    m = RE_META_DESC.search(s)
    desc = html.unescape(m.group(1)).strip() if m else ""
    desc = desc or reglage.get("description") or CONF["description"]
    a = lambda v: html.escape(str(v), quote=True)
    url = CONF["url"] + url_page
    balises = []
    if not m:
        balises.append(f'<meta name="description" content="{a(desc)}">')
    balises += [
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{a(titre)}">',
        f'<meta property="og:description" content="{a(desc)}">',
        f'<meta property="og:url" content="{a(url)}">',
        f'<meta property="og:image" content="{a(CONF["url"] + reglage["image"])}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:site_name" content="{a(CONF["titre"])}">',
        '<meta property="og:locale" content="fr_FR">',
        '<meta name="twitter:card" content="summary_large_image">',
    ]
    bloc = "\n".join(balises)
    if "</head>" in s:
        return s.replace("</head>", bloc + "\n</head>", 1)
    # pages sans </head> (Sésame, oursons) : juste après le jeu de caractères
    t = re.sub(r'(<meta charset=[^>]*>)', lambda m: m.group(1) + "\n" + bloc, s, count=1, flags=re.I)
    return t


def completer_balises():
    """Dernière passe sur _site/, pour Google (Search Console, 9 novembre 2026) :
    · pages de redirection (meta refresh à 0) : sans « noindex », que Google les traite comme des
      redirections permanentes vers la nouvelle adresse, avec une adresse canonique absolue ;
    · autres pages sans adresse canonique (outils autonomes copiés tels quels depuis outils/) :
      on leur donne la leur, sinon Google choisit seul entre pages voisines (« doublon sans URL
      canonique sélectionnée par l'utilisateur »).
    Les pages volontairement en « noindex » (404, admin, écran d'attente de Sésame) restent telles quelles."""
    import urllib.parse
    for f in SORTIE.rglob("*.html"):
        rel = f.relative_to(SORTIE).as_posix()
        if rel.startswith("google") or rel == "404.html":
            continue
        s = f.read_text(encoding="utf-8", errors="replace")
        url_page = "/" + "/".join(urllib.parse.quote(x) for x in rel.split("/"))
        if url_page.endswith("/index.html"):
            url_page = url_page[:-len("index.html")]
        avant = s
        if url_page.startswith("/jeux/") and not re.search(r'http-equiv=["\']refresh["\']', s, re.I):
            s = completer_partage_jeu(s, url_page)
        t = s
        if re.search(r'http-equiv=["\']refresh["\']', s, re.I):
            t = RE_ROBOTS_NOINDEX.sub("", t)
            def absolue(m):
                cible = urllib.parse.urljoin(CONF["url"] + url_page, m.group(2))
                if cible.endswith("/index.html"):
                    cible = cible[:-len("index.html")]
                return m.group(1) + cible
            t = RE_CANONIQUE_HREF.sub(absolue, t, count=1)
        elif not RE_CANONIQUE.search(s) and not RE_ROBOTS_NOINDEX.search(s):
            balise = f'<link rel="canonical" href="{CONF["url"]}{url_page}">'
            if "</head>" in s:
                t = s.replace("</head>", balise + "\n</head>", 1)
            else:
                t = re.sub(r'(<meta charset=[^>]*>)', lambda m: m.group(1) + "\n" + balise, s, count=1, flags=re.I)
        if t != avant:
            f.write_text(t, encoding="utf-8")


def verifier_liens():
    """Chaque lien interne doit mener à un fichier de _site/."""
    import urllib.parse
    casses, images, en_ligne = {}, {}, set()
    for f in SORTIE.rglob("*.html"):
        s = f.read_text(encoding="utf-8")
        for h in re.findall(r'(?:href|src)="(/[^"#?]*)', s):
            if h.startswith("//"):
                continue
            chemin = urllib.parse.unquote(h)
            cible = SORTIE / chemin.lstrip("/")
            if chemin.endswith("/"):
                cible = cible / "index.html"
            if not cible.exists() and not (cible.with_suffix("") / "index.html").exists():
                if any(chemin.startswith(v) for v in JEUX_ABSENTS):
                    en_ligne.add(h)   # jeu recopié seulement en ligne : pas vérifiable ici
                    continue
                (images if chemin.startswith("/images/") else casses).setdefault(h, []).append(str(f.relative_to(SORTIE)))
    if images:
        print(f"\n{len(images)} image(s) manquante(s) sous /images/ (lancer « 1 - Importer le blog.bat » ; sinon, fichier absent de l'export) :")
        for h, pages in sorted(images.items())[:15]:
            print(f"  {h}   ← {pages[0]}")
        if len(images) > 15:
            print(f"  … et {len(images) - 15} autres")
    if en_ligne:
        print(f"\n{len(en_ligne)} lien(s) vers les jeux non vérifié(s) ici : les jeux sont ajoutés par GitHub à la mise en ligne.")
    if casses:
        print(f"\n{len(casses)} lien(s) interne(s) cassé(s) :")
        for h, pages in sorted(casses.items()):
            print(f"  {h}   ← {pages[0]}" + (f" (+{len(pages) - 1})" if len(pages) > 1 else ""))
    else:
        print("Liens internes (hors images) : tous valides.")
    return casses


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verifier", action="store_true")
    a = ap.parse_args()
    construire(verifier=a.verifier)
